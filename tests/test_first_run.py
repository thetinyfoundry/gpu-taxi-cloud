"""First run against the fake Google: sign-in, project, terms, sign-out."""

import http.client
import json
import pathlib
import sys
import threading
import time
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).parent))
import fake_colab as fake  # noqa: E402

fake.PANEL, fake.LLM, fake.TUNNEL = 28199, 28191, 28192  # can run beside test_app
server = fake.install(first_run=True)
from gpu_taxi_cloud import config  # noqa: E402


def call(method, path, body=None):
    c = http.client.HTTPConnection("127.0.0.1", fake.PANEL, timeout=30)
    c.request(method, path, json.dumps(body) if body is not None else None, {"Content-Type": "application/json"} if body is not None else {})
    r = c.getresponse()
    raw = r.read().decode()
    return r.status, json.loads(raw) if raw.startswith("{") else raw


def state(done):
    for _ in range(100):
        s = call("GET", "/api/status")[1]
        if s["setup"]["checked"] and not s["busy"] and done({i["id"]: i["ok"] for i in s["setup"]["items"]}):
            return s
        time.sleep(0.1)
    raise AssertionError(s["setup"])


class FirstRun(unittest.TestCase):
    def test_whole_path(self):
        threading.Thread(target=server.serve, daemon=True).start()
        for _ in range(50):
            try:
                call("GET", "/api/ping")
                break
            except OSError:
                time.sleep(0.1)
        state(lambda i: not i["login"])
        self.assertEqual(call("POST", "/api/start", {"gpu": "L4", "model_id": "preset:Qwen3-8B"})[0], 400)

        self.assertEqual(call("POST", "/api/setup/login", {})[0], 200)
        self.assertIn("browser", fake.CALLS)
        self.assertIn("Sign-in failed", call("GET", "/oauth?code=x&state=forged")[1])
        self.assertIn("Sign-in cancelled", call("GET", "/oauth?error=access_denied")[1])
        state(lambda i: not i["login"])
        self.assertIn("You are signed in", call("GET", "/oauth?code=demo&state=demo")[1])
        state(lambda i: i["login"] and not i["project"])

        # New Google Cloud account: terms first, and a retry keeps the same project
        fake.MODE["terms"] = True
        self.assertTrue(call("POST", "/api/setup/project", {})[1]["terms"])
        # A new project is refused for a while: said in plain words, then a retry goes through
        server.PROJECT_WAIT_S, ready, fake.MODE["not_yet"] = 0, server.colab.eligible_gpus, True
        def eligible():
            if fake.MODE["not_yet"]:
                raise server.colab.ApiError(403, "HTTP 403: Caller does not have required permission to use project")
            return ready()
        server.colab.eligible_gpus = eligible
        call("POST", "/api/setup/project", {})
        s = state(lambda i: i["login"] and not i["project"])
        detail = next(i["detail"] for i in s["setup"]["items"] if i["id"] == "project")
        self.assertIn("still activating", detail)
        fake.MODE["not_yet"] = False
        self.assertNotIn("terms", call("POST", "/api/setup/project", {})[1])
        s = state(lambda i: all(i.values()))
        self.assertEqual((s["project"], fake.CALLS.count("project")), ("gpu-taxi-demo1234", 1))
        self.assertTrue(s["setup"]["ok"] and not s["onboarded"])
        call("POST", "/api/setup/done", {})
        self.assertTrue(call("GET", "/api/status")[1]["onboarded"])
        self.assertEqual(call("POST", "/api/setup/project", {"project": "Bad ID"})[0], 400)

        call("POST", "/api/setup/logout", {})
        s = state(lambda i: not i["login"])
        self.assertEqual((s["account"], s["project"], config.CONFIG["quota_project"]), ("", "", ""))


if __name__ == "__main__":
    unittest.main()
