"""The app icon is drawn once (generate_icons.py) and reaches the web app and the APK."""
import json
import pathlib
import struct

ROOT = pathlib.Path(__file__).resolve().parents[2]


def png_size(path):
    data = path.read_bytes()
    assert data[:8] == b"\x89PNG\r\n\x1a\n", path
    return struct.unpack(">II", data[16:24])


def test_the_web_icons_are_the_sizes_the_manifest_declares():
    manifest = json.loads((ROOT / "frontend" / "manifest.json").read_text(encoding="utf-8"))
    for icon in manifest["icons"]:
        width, height = map(int, icon["sizes"].split("x"))
        assert png_size(ROOT / "frontend" / icon["src"]) == (width, height)


def test_the_android_sources_are_square_and_big_enough_for_every_density():
    for name in ("icon-only", "icon-foreground", "icon-background"):
        width, height = png_size(ROOT / "assets" / f"{name}.png")
        assert width == height >= 1024, name


def test_the_release_build_makes_the_android_icons_before_syncing():
    workflow = (ROOT / ".github/actions/android-project/action.yml").read_text(encoding="utf-8")
    assert workflow.index("npx cap add android") < workflow.index("capacitor-assets generate --android") \
        < workflow.index("npx cap sync android")


def test_the_local_build_makes_the_android_icons_too():
    assert "capacitor-assets generate --android" in (ROOT / "build-apk.sh").read_text(encoding="utf-8")
