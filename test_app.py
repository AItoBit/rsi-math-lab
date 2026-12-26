"""Exercise the local HTTP boundary using an isolated notebook."""
from http.client import HTTPConnection
import json
from pathlib import Path
import tempfile
from threading import Thread
from time import monotonic, sleep
import unittest

from app import HOST, Handler, LocalServer
from lab import Lab


class ServerTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp = tempfile.TemporaryDirectory()
        cls.server = LocalServer((HOST, 0), Handler)
        cls.server.lab = Lab(Path(cls.temp.name))
        cls.thread = Thread(target=cls.server.serve_forever)
        cls.thread.start()

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.thread.join()
        cls.server.server_close()
        cls.temp.cleanup()

    def request(self, path, body=None, **headers):
        conn = HTTPConnection(HOST, self.server.server_port, timeout=5)
        try:
            if body is None:
                conn.request("GET", path, headers=headers)
            else:
                headers.setdefault("Content-Type", "application/json")
                conn.request("POST", path, body=json.dumps(body), headers=headers)
            res = conn.getresponse()
            raw = res.read()
            return res.status, raw
        finally:
            conn.close()

    def test_exclusive_listener(self):
        with self.assertRaises(OSError):
            with LocalServer(self.server.server_address, Handler):
                self.fail("A second worker must not be able to bind to the same port")

    def test_static_assets_only(self):
        self.assertIn(b'data-runtime="local"', self.request("/")[1])
        self.assertNotIn(b'data-runtime="browser"', self.request("/")[1])
        for path in ["/", "/ui.js", "/style.css", "/logo.svg"]:
            self.assertEqual(self.request(path)[0], 200)
        for path in ["/app.py", "/../lab.py", "/.git/config", "/api/verify"]:
            self.assertEqual(self.request(path)[0], 404)

    def test_cross_origin_and_invalid_requests(self):
        self.assertEqual(self.request("/api/state", Host="example.org")[0], 403)
        self.assertEqual(self.request("/api/state", Origin="https://example.org")[0], 403)
        self.assertEqual(self.request("/api/stop", {})[0], 403)
        headers = {"X-RSI": "1"}
        self.assertEqual(self.request("/api/run", {"expressions": ["#eval 1"],
                         "bound": 5, "limit": 1}, **headers)[0], 400)
        self.assertEqual(self.request("/api/run", {"data": "x"*17000}, **headers)[0], 400)

    def test_neural_controls_and_rollback(self):
        body = {"action": "train"}
        self.assertEqual(self.request("/api/neural", body)[0], 403)
        headers = {"X-RSI": "1"}
        self.assertEqual(self.request("/api/neural", {"action": "import"}, **headers)[0], 400)
        status, raw = self.request("/api/neural", body, **headers)
        self.assertEqual(status, 200)
        trained = json.loads(raw)
        self.assertTrue(trained["can_undo"])
        self.assertEqual(trained["version"], 1)
        self.assertNotIn("weights", trained)
        status, raw = self.request("/api/neural", {"action": "undo"}, **headers)
        self.assertEqual(status, 200)
        self.assertEqual(json.loads(raw)["version"], 0)

    def test_local_batch_and_exact_integers(self):
        status, _ = self.request("/api/run", {"expressions": ["n^2 <= 4*n+5",
                                "10000^6 + 1 = 10000^6"], "bound": 5, "limit": 0},
                                 **{"X-RSI": "1"})
        self.assertEqual(status, 200)
        until = monotonic() + 5
        while json.loads(self.request("/api/job")[1])["busy"]:
            self.assertLess(monotonic(), until)
            sleep(.01)
        state = json.loads(self.request("/api/state")[1])
        a, b = state["history"]
        self.assertEqual(a["status"], "refuted")
        self.assertEqual(a["evidence"]["lhs"], str(10000**6 + 1))
        self.assertEqual(b["status"], "open")
        self.assertEqual(state["model"]["generation"], 0)


if __name__ == "__main__":
    unittest.main()
