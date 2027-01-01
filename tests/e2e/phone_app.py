"""Stands in for scripts/OnDevicePlugin.java in the browser tests: reads one request a line,
`[method, path, body]`, and answers each on a line. Usage: python phone_app.py DATA_DIR
"""
import contextlib
import json
import sys

from backend import on_device

for line in sys.stdin:
    with contextlib.redirect_stdout(sys.stderr):  # what the app prints is no answer
        answer = on_device.request(sys.argv[1], *json.loads(line))
    print(answer, flush=True)
