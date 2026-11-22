"""Tiny client for the live GUI helper socket (for Kiro's own tests).

  from hcall import call; call(op="input", actions=[...])
"""
import json
import os
import socket

SOCK = os.path.join(os.environ.get("XDG_RUNTIME_DIR", "/run/user/%d" % os.getuid()), "muse-gui/helper.sock")


def call(sock=SOCK, **req):
    s = socket.socket(socket.AF_UNIX)
    s.settimeout(120)
    s.connect(sock)
    s.sendall(json.dumps(req).encode() + b"\n")
    buf = b""
    while not buf.endswith(b"\n"):
        c = s.recv(1 << 20)
        if not c:
            break
        buf += c
    s.close()
    return json.loads(buf)


def one(action):
    """One input action; returns its result, or the error response."""
    r = call(op="input", actions=[action])
    return r["result"]["results"][0] if r.get("status") == 200 and "results" in r.get("result", {}) else r
