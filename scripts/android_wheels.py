"""Compiles pydantic-core for the Android app, as PyPI has no Android build of it.

    python3.13 scripts/android_wheels.py        # needs Rust, and ANDROID_HOME with an NDK

The backend's only dependency that is not plain Python. Its wheel for Linux is taken from PyPI,
at the version the backend's own requirements ask for, and the compiled file in it is replaced
by one built from the same version's source. The wheels go to build/android-wheels, where
scripts/android_on_device.py has Gradle look; one that is there already is not built again.
"""
import base64
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tarfile
import tempfile
import urllib.request
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
WHEELS = ROOT / "build/android-wheels"
PYTHON = "3.13"
# The Python that Chaquopy puts in the app, to link against. Another 3.13 does as well.
TARGET = "https://repo1.maven.org/maven2/com/chaquo/python/target/3.13.16-0/target-3.13.16-0-{abi}.zip"
API = 24  # minSdkVersion in android/variables.gradle
RUST = {"arm64-v8a": "aarch64-linux-android", "x86_64": "x86_64-linux-android"}


def run(*command, **options):
    print("+", *map(str, command), flush=True)
    return subprocess.run(list(map(str, command)), check=True, **options)


def pip(*arguments, **options):
    return run(sys.executable, "-m", "pip", "--disable-pip-version-check", *arguments, **options)


def pinned(name: str) -> str:
    text = (ROOT / "backend/requirements.txt").read_text()
    return re.search(rf"^{re.escape(name)}==(\S+)$", text, re.M)[1]


def core_version() -> str:
    """The one version that the pinned pydantic works with."""
    report = pip("install", "--quiet", "--dry-run", "--ignore-installed", "--report", "-",
                 f"pydantic=={pinned('pydantic')}", stdout=subprocess.PIPE, text=True).stdout
    return next(p["metadata"]["version"] for p in json.loads(report)["install"]
                if p["metadata"]["name"].replace("_", "-") == "pydantic-core")


def wheel_name(version: str, abi: str) -> str:
    return f"pydantic_core-{version}-cp313-cp313-android_{API}_{abi.replace('-', '_')}.whl"


def compiler_folder() -> Path:
    ndk = os.environ.get("ANDROID_NDK_HOME")
    found = [Path(ndk)] if ndk else sorted(Path(os.environ["ANDROID_HOME"], "ndk").iterdir(),
                                           key=lambda p: [int(n) for n in re.findall(r"\d+", p.name)])
    return next((found[-1] / "toolchains/llvm/prebuilt").iterdir()) / "bin"


def compile_core(source: Path, abi: str, work: Path) -> Path:
    """The compiled library, for one kind of processor."""
    target = RUST[abi]
    python = work / f"python-{abi}"
    with urllib.request.urlopen(TARGET.format(abi=abi)) as answer, open(f"{python}.zip", "wb") as file:
        shutil.copyfileobj(answer, file)
    with zipfile.ZipFile(f"{python}.zip") as zipped:
        zipped.extractall(python)
    library = next(python.rglob(f"libpython{PYTHON}.so"))
    config = work / f"pyo3-{abi}.txt"
    config.write_text(f"implementation=CPython\nversion={PYTHON}\nshared=true\nabi3=false\n"
                      f"lib_name=python{PYTHON}\nlib_dir={library.parent}\npointer_width=64\n"
                      "build_flags=\nsuppress_build_script_link_lines=false\n")
    name = target.upper().replace("-", "_")
    tools = compiler_folder()
    run("rustup", "target", "add", target)
    run("cargo", "build", "--release", "--lib", "--target", target, cwd=source, env={
        **os.environ, "PYO3_CONFIG_FILE": str(config),
        f"CARGO_TARGET_{name}_LINKER": str(tools / f"{target}{API}-clang"),
        f"CC_{target.replace('-', '_')}": str(tools / f"{target}{API}-clang"),
        # Phones with 16 KB pages refuse a library laid out for 4 KB
        f"CARGO_TARGET_{name}_RUSTFLAGS": f"-C link-arg=-Wl,-z,max-page-size=16384 -C link-arg=-lpython{PYTHON} "
                                          f"-L native={library.parent} -C strip=symbols"})
    return source / "target" / target / "release/lib_pydantic_core.so"


def swap_library(linux_wheel: Path, library: Path, target: Path, work: Path):
    """The Linux wheel, with the Android library in place of its own."""
    folder = work / "wheel"
    shutil.rmtree(folder, ignore_errors=True)
    with zipfile.ZipFile(linux_wheel) as zipped:
        zipped.extractall(folder)
    compiled = [*folder.rglob("*.so")]
    if len(compiled) != 1:
        raise SystemExit(f"Expected one compiled file in {linux_wheel.name}: {compiled}")
    compiled[0].unlink()
    shutil.copyfile(library, compiled[0].with_name("_pydantic_core.so"))
    info = next(folder.glob("*.dist-info"))
    tag = target.stem.split("-", 2)[2]
    description = (info / "WHEEL").read_text()
    (info / "WHEEL").write_text(re.sub(r"^Tag: .*\n", "", description, flags=re.M).rstrip() + f"\nTag: {tag}\n")
    record_wheel(folder, info, target)


def record_wheel(folder: Path, info: Path, target: Path):
    """Zips a wheel's folder, with the list of files and checksums that pip compares."""
    record = info / "RECORD"
    record.unlink(missing_ok=True)
    lines = []
    for file in sorted(p for p in folder.rglob("*") if p.is_file()):
        digest = base64.urlsafe_b64encode(hashlib.sha256(file.read_bytes()).digest()).rstrip(b"=").decode()
        lines.append(f"{file.relative_to(folder).as_posix()},sha256={digest},{file.stat().st_size}\n")
    record.write_text("".join(lines) + f"{record.relative_to(folder).as_posix()},,\n")
    target.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED) as zipped:
        for file in sorted(p for p in folder.rglob("*") if p.is_file()):
            zipped.write(file, file.relative_to(folder).as_posix())


def main():
    version = core_version()
    missing = [abi for abi in RUST if not (WHEELS / wheel_name(version, abi)).exists()]
    if not missing:
        return print(f"pydantic-core {version} for Android is built already")
    with tempfile.TemporaryDirectory() as folder:
        work = Path(folder)
        name = f"pydantic-core=={version}"
        download_source(version, work / "source")
        pip("download", "--quiet", "--no-deps", "--only-binary", ":all:", "--python-version", PYTHON,
            "--platform", "manylinux_2_17_x86_64", name, "-d", work / "linux")
        source = next((work / "source").iterdir())
        for abi in missing:
            swap_library(next((work / "linux").glob("*.whl")), compile_core(source, abi, work),
                         WHEELS / wheel_name(version, abi), work)
            print("Built", wheel_name(version, abi))


def download_source(version: str, folder: Path):
    """Unpacked, and compared with the checksum PyPI gives. `pip download` would build it."""
    with urllib.request.urlopen(f"https://pypi.org/pypi/pydantic-core/{version}/json") as answer:
        file = next(u for u in json.load(answer)["urls"] if u["packagetype"] == "sdist")
    packed = folder.with_suffix(".tar.gz")
    with urllib.request.urlopen(file["url"]) as answer:
        packed.write_bytes(answer.read())
    if hashlib.sha256(packed.read_bytes()).hexdigest() != file["digests"]["sha256"]:
        raise SystemExit("The source of pydantic-core is not what PyPI says it is")
    with tarfile.open(packed) as tar:
        tar.extractall(folder, filter="data")


if __name__ == "__main__":
    main()
