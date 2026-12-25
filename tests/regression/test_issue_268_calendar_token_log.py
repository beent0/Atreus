"""The calendar feed's token is not written to the server's log (#268)."""
import os
import socket
import subprocess
import sys
import time
from pathlib import Path

import requests

ROOT = Path(__file__).resolve().parents[2]


def test_the_access_log_hides_the_token(tmp_path):
    (tmp_path / "vault").mkdir()
    env = {**os.environ, "OBSIDIAN_VAULT_PATH": str(tmp_path / "vault"), "PYTHONPATH": str(ROOT),
           "ATREUS_DB_PATH": str(tmp_path / "activity.db")}
    env.pop("ATREUS_PASSWORD", None)
    # The app by name, so that it is imported after uvicorn sets its logging up, as the Docker image does
    code = ("import socket, sys, uvicorn; from backend import paths; from backend.routes import backups; "
            "paths.APP_DIR = sys.argv[1]; backups.BACKUP_DIR = sys.argv[1] + '/backups'; "
            "uvicorn.Server(uvicorn.Config('backend.main:app')).run(sockets=[socket.socket(fileno=int(sys.argv[2]))])")
    log = tmp_path / "server.log"
    with socket.socket() as sock, open(log, "w") as output:
        sock.bind(("127.0.0.1", 0))
        url = f"http://127.0.0.1:{sock.getsockname()[1]}"
        process = subprocess.Popen([sys.executable, "-c", code, str(tmp_path), str(sock.fileno())], env=env,
                                   pass_fds=[sock.fileno()], stdout=output, stderr=subprocess.STDOUT)
        try:
            deadline = time.monotonic() + 15
            while "Application startup complete" not in log.read_text():
                assert process.poll() is None and time.monotonic() < deadline, log.read_text()
                time.sleep(0.05)
            token = requests.post(f"{url}/api/calendar-feed", timeout=5).json()["token"]
            assert requests.get(f"{url}/calendar/{token}.ics", timeout=5).status_code == 200
            requests.get(f"{url}/calendar/{token}", timeout=5)  # a mistyped address
            requests.get(f"{url}/calendar/{token}.ics/", timeout=5)
            # Encoded spellings, which the server decodes and answers but logs as sent
            for path in (f"/calendar%2F{token}.ics", f"/c%61lendar/{token}.ics"):
                assert requests.get(f"{url}{path}", timeout=5).status_code == 200
            with socket.create_connection(("127.0.0.1", int(url.rsplit(":", 1)[1])), timeout=5) as upgrade:
                upgrade.sendall(f"GET /calendar/{token}.ics HTTP/1.1\r\nHost: x\r\nUpgrade: websocket\r\n"
                                "Connection: Upgrade\r\nSec-WebSocket-Version: 13\r\n"
                                "Sec-WebSocket-Key: dGhlIHNhbXBsZSBub25jZQ==\r\n\r\n".encode())
                while upgrade.recv(4096):
                    pass
        finally:
            process.terminate()
            process.wait(timeout=10)
    written = log.read_text()
    assert "GET /calendar/[hidden]" in written
    assert '"WebSocket /calendar/[hidden]"' in written
    assert token not in written
