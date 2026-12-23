"""Asks serve.py something: python3 ctl.py < '["name", {arguments}]'."""
import sys
import urllib.request

req = urllib.request.Request("http://127.0.0.1:9099/", sys.stdin.buffer.read(), method="POST")
with urllib.request.urlopen(req, timeout=60) as r:
    sys.stdout.write(r.read().decode())
