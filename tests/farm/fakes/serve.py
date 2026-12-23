"""Everything CamAlert talks to, pretended, in one container that shares the network of the enigma2 under test.

    go2rtc          tests/fakes/go2rtc.py on 127.0.0.1:1984, with broken pictures on request
    MQTT broker     tests/fakes/broker.py on a free port
    Home Assistant  a webhook on 127.0.0.1:8123 that records what it gets

Tests steer it with ctl.py. It ends when its input closes, so it never outlives the test.
"""
import json
import os
import socket
import sys
import threading
import urllib.error
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [os.path.join(HERE, "repo", "tests"), os.path.join(HERE, "repo", "tests", "fakes")]
import broker  # noqa: E402
import go2rtc  # noqa: E402

CONTROL_PORT = 9099


class Cameras(go2rtc.Handler):
    """go2rtc whose pictures can be broken: `server.broken` = {camera: kind}."""

    def _send(self, code, ctype, body):
        name = self.path.partition("src=")[2].partition("&")[0]
        kind = self.server.broken.get(name)
        if kind and code == 200 and "/api/frame.jpeg" in self.path:
            body = {"cut off": body[:len(body) // 3], "empty": b"", "garbage": b"\x00\x01no picture" * 400,
                    "web page": b"<html><body>Bad gateway</body></html>"}[kind]
        go2rtc.Handler._send(self, code, ctype, body)


class HomeAssistant(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_POST(self):
        body = self.rfile.read(int(self.headers.get("Content-Length") or 0))
        self.server.received.append({"path": self.path, "body": body.decode("utf-8", "replace")})
        self.send_response(200)
        self.send_header("Content-Length", "0")
        self.end_headers()


class World(object):
    def __init__(self):
        self.cameras = go2rtc.FakeGo2rtc(port=1984)
        self.cameras.RequestHandlerClass = Cameras
        self.cameras.broken = {}
        self.cameras.start()
        self.home = ThreadingHTTPServer(("127.0.0.1", 8123), HomeAssistant)
        self.home.received = []
        threading.Thread(target=self.home.serve_forever, daemon=True).start()
        self.broker = None

    def cameras_set(self, unreachable=None, **values):
        if unreachable is not None:
            self.cameras.unreachable = set(unreachable)
        for name, value in values.items():
            if not hasattr(self.cameras, name):
                raise ValueError("go2rtc has no %s" % name)
            setattr(self.cameras, name, value)

    def cameras_asked(self):
        with self.cameras.lock:
            return list(self.cameras.requests)

    def broker_start(self, user=None, password=None, port=None):
        """port: the one of a broker that stopped, so that it comes back at the same address."""
        self.broker = broker.Broker(user, password)
        if port:
            self.broker.sock.close()
            self.broker.sock = socket.create_server(("127.0.0.1", port))
            self.broker.sock.settimeout(0.2)
            self.broker.port = port
        self.broker.thread.start()
        return self.broker.port

    def broker_stop(self):
        self.broker.stop()

    def broker_publish(self, topic, payload):
        self.broker.publish(topic, payload)

    def broker_seen(self):
        return {"connects": [who["client_id"] for who in self.broker.connects],
                "retained": {t: p.decode("utf-8", "replace") for t, (p, _c) in self.broker.retained.items()},
                "messages": [[m.topic, m.text] for m in list(self.broker.messages)]}

    def home_received(self):
        return list(self.home.received)

    def call(self, method, path, token=None, port=8099, body=None):
        """A call to the API of CamAlert, as Home Assistant does it."""
        headers = {"User-Agent": "HomeAssistant/2026.12 CamAlert"}
        if token is not None:
            headers["X-CamAlert-Token"] = token
        data = None
        if method == "POST":
            data = json.dumps(body or {}).encode()
            headers["Content-Type"] = "application/json"
        req = urllib.request.Request("http://127.0.0.1:%d/camalert/%s" % (port, path), data, headers, method=method)
        try:
            with urllib.request.urlopen(req, timeout=20) as r:
                status, text = r.status, r.read().decode("utf-8", "replace")
        except urllib.error.HTTPError as e:
            status, text = e.code, e.read().decode("utf-8", "replace")
        except OSError as e:
            return {"status": 0, "text": str(e)}
        return {"status": status, "text": text}


class Control(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_POST(self):
        name, arguments = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        try:
            answer = {"result": getattr(self.server.world, name)(**arguments)}
        except Exception as e:  # noqa: BLE001 - the test shows it
            answer = {"error": "%s: %s" % (type(e).__name__, e)}
        data = json.dumps(answer).encode()
        self.send_response(200)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)


if __name__ == "__main__":
    control = ThreadingHTTPServer(("127.0.0.1", CONTROL_PORT), Control)
    control.world = World()
    threading.Thread(target=control.serve_forever, daemon=True).start()
    print("ready", flush=True)
    sys.stdin.read()
