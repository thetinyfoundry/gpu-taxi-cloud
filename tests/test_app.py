"""End-to-end tests against the fake Colab: uv run tests/test_app.py"""

import http.client
import io
import json
import pathlib
import re
import socket
import sqlite3
import sys
import tempfile
import threading
import time
import unittest
from contextlib import closing
from unittest import mock

sys.path.insert(0, str(pathlib.Path(__file__).parent))
import fake_colab as fake  # noqa: E402

server = fake.install()
server.LAUNCH_SETTLE_S, server.FIRST_LOG_S = 0.3, 1
from gpu_taxi_cloud import colab, config, folders, github, launcher, models  # noqa: E402

REAL_CCU = colab.real_ccu_info


def call(method, path, body=None, port=fake.PANEL, headers=None):
    c = http.client.HTTPConnection("127.0.0.1", port, timeout=20)
    data = json.dumps(body).encode() if body is not None else None
    c.request(method, path, data, {**({"Content-Type": "application/json"} if data else {}), **(headers or {})})
    r = c.getresponse()
    raw = r.read()
    try:
        return r.status, json.loads(raw)
    except ValueError:
        return r.status, raw


def wait(phase, seconds=60):
    end = time.time() + seconds
    while time.time() < end:
        s = call("GET", "/api/status")[1]
        if s["phase"] == phase:
            return s
        time.sleep(0.2)
    raise AssertionError(f"still {s['phase']}: {s['error']} {s['logs'][-4:]}")


L4 = {"gpu": "L4", "model_id": "preset:Qwen3-8B", "ctx": 16384}


class HubTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        threading.Thread(target=server.serve, daemon=True).start()
        for _ in range(100):
            try:
                if call("GET", "/api/status")[1]["setup"]["checked"]:
                    return
            except (OSError, AttributeError):
                pass
            time.sleep(0.1)
        raise AssertionError("server did not start")

    def setUp(self):
        fake.MODE.update(allocation_s=0.3, load_s=0.5, fail_gpus=set(), fail_launch=False, refusal=fake.BUSY)
        colab.SEARCH_S, colab.PAUSE_S = 600, 30

    def tearDown(self):
        time.sleep(0.1)
        if fake.RUNTIMES or call("GET", "/api/status")[1]["phase"] != "idle":
            call("POST", "/api/stop", {})
            wait("idle")
        self.assertEqual(fake.RUNTIMES, {})

    def test_private_headers_stay_on_this_computer(self):
        call("POST", "/api/start", L4)
        wait("ready")
        secret = {"Cookie": "session=other-app", "Authorization": "Bearer sk-real", "X-Api-Key": "real", "Proxy-Authorization": "Basic real", "Api-Key": "real",
                  "X-Goog-Api-Key": "real", "X-Auth-Token": "real", "X-Kept": "yes"}
        self.assertEqual(call("POST", "/v1/chat/completions", {}, port=fake.LLM, headers=secret)[0], 200)
        seen = call("GET", "/seen", port=fake.LLM)[1]
        self.assertEqual(seen["x-kept"], "yes")
        self.assertFalse({k.lower() for k in secret if k != "X-Kept"} & set(seen))
        c = http.client.HTTPConnection("127.0.0.1", fake.LLM, timeout=20)
        c.request("GET", "/", headers={"Accept": "text/html"})
        r = c.getresponse()
        r.read()
        self.assertEqual(r.headers["X-Frame-Options"], "DENY")

    def test_personal_ssh_settings_are_ignored(self):
        with mock.patch.object(colab, "ssh_exe", lambda: "ssh"), mock.patch.object(colab, "ssh_key", lambda: pathlib.Path("key")):
            command = colab.real_tunnel_command("runtime", 1, 2)
        self.assertEqual(command[command.index("-F") + 1], colab.os.devnull)
        self.assertIn("ForwardAgent=no", command)
        self.assertTrue(command[command.index("-L") + 1].startswith("127.0.0.1:"))

    def test_hostile_names_never_reach_the_shell(self):
        self.assertEqual(call("POST", "/api/start", {**L4, "gpu": "$(id)"})[0], 400)
        bad = ('x";rm -rf ~;".gguf', "$(id).gguf", "`id`.gguf", "a b.gguf", "a\nb.gguf", "a'b.gguf", "a.gguf\n", "../a.gguf", "x/../../a.gguf", "/a.gguf")
        self.assertEqual(models.group_files([(name, 1) for name in bad]), {})
        for repo, rev in (("a/b\n", "abc"), ("a/b;id", "abc"), ("../b", "abc"), ("a/b", "abc$(id)"), ("a/b", "abc\n")):
            self.assertRaises(ValueError, models._entry, repo, rev, "m", [("m.gguf", 1)], "hf")

        good = {**models.PRESETS[0]}
        for change in ({"alias": 'x"; id #'}, {"rev": "abc;id"}, {"files": ["../x.gguf"]}, {"files": []}, {"repo": "a/b$(id)"}):
            self.assertRaises(ValueError, models.pin, {**good, **change})  # a list edited by hand on disk

    def test_other_pages_on_this_computer_cannot_use_the_dashboard(self):
        for headers in ({"Origin": "http://localhost:3000"}, {"Origin": f"http://127.0.0.1:{fake.LLM}"}, {"Origin": "http://app.localhost"},
                        {"Sec-Fetch-Site": "same-site"}, {"Sec-Fetch-Site": "cross-site"}, {"Content-Type": "text/plain; x=application/json"}):
            self.assertEqual(call("POST", "/api/refresh", {}, headers=headers)[0], 403, headers)
        self.assertEqual(call("POST", "/api/refresh", {}, headers={"Origin": f"http://127.0.0.1:{fake.PANEL}", "Sec-Fetch-Site": "same-origin",
                                                                   "Content-Type": "application/json; charset=utf-8"})[0], 200)
        # Google brings the browser back to this page from its own site
        self.assertEqual(call("GET", "/oauth?error=x", headers={"Sec-Fetch-Site": "cross-site"})[0], 200)
        # On the address for chats a picture or a frame is refused, a link that people press is not
        for kind, status in (("image", 403), ("iframe", 403), ("document", 200)):
            self.assertEqual(call("GET", "/v1/models", port=fake.LLM, headers={"Sec-Fetch-Site": "cross-site", "Sec-Fetch-Dest": kind})[0], status)

    def test_session_switch_and_streaming(self):
        created = len([x for x in fake.CALLS if x.startswith("create")])
        # Apps can be connected with the GPU off, but chatting needs one
        status, listed = call("GET", "/v1/models", port=fake.LLM)
        self.assertEqual((status, [m["id"] for m in listed["data"]]), (200, ["GPU Taxi Cloud"]))
        self.assertTrue(call("GET", "/api/status")[1]["connected"])
        self.assertEqual(call("POST", "/v1/chat/completions", {}, port=fake.LLM)[0], 503)
        self.assertEqual(call("POST", "/api/start", L4)[0], 200)
        self.assertEqual(call("POST", "/api/start", L4)[0], 400)  # one at a time
        s = wait("ready")
        self.assertIn("Qwen3-8B", s["activeModel"])
        ids = [m["id"] for m in call("GET", "/v1/models", port=fake.LLM)[1]["data"]]
        self.assertEqual(ids[0], config.CONFIG["universal_alias"])

        # Tokens must arrive one by one, not in a single burst.
        c = http.client.HTTPConnection("127.0.0.1", fake.LLM, timeout=20)
        c.request("POST", "/v1/chat/completions", b"{}", {"Content-Type": "application/json"})
        r, times = c.getresponse(), []
        while r.read1(65536):
            times.append(time.time())
        self.assertGreater(times[-1] - times[0], 0.5)
        s = call("GET", "/api/status")[1]
        self.assertEqual((s["requests"], s["speed"]), (1, 62.3))
        ride = s["ride"]
        self.assertEqual((ride["written"], ride["read"], ride["average"], ride["live"]), (4, 30, 62.3, None))
        self.assertEqual(ride["answers"], [{"tokens": 4, "speed": 62.3}])

        # Switching must not report ready while the old model still answers.
        call("POST", "/api/start", {**L4, "model_id": "preset:gemma-3-12b"})
        self.assertEqual(call("POST", "/v1/chat/completions", {}, port=fake.LLM)[0], 503)
        self.assertIn("gemma", wait("ready")["activeModel"])
        self.assertEqual(sum(x.startswith("create") for x in fake.CALLS), created + 1)

        self.assertEqual(call("POST", "/api/quit", {})[0], 400)  # GPU still on
        call("POST", "/api/stop", {})
        s = wait("idle")
        self.assertEqual((s["history"][0]["reason"], s["history"][0]["tokens"]), ("manual", 4))
        # The browser chat lives on the GPU: with none on, people get a page and apps get JSON
        status, page = call("GET", "/", port=fake.LLM, headers={"Accept": "text/html"})
        self.assertEqual((status, b"No GPU is on" in page), (503, True))

    def test_fallback_order_never_below_request(self):
        fake.MODE["fail_gpus"] = {"L4"}
        call("POST", "/api/start", {**L4, "gpu": "auto-cheap"})
        self.assertEqual(wait("ready")["session"]["gpu"], "A100")
        self.assertNotIn("T4-HM", server.APP.candidates("auto-cheap", {"vram_gb": 4}))
        spec = {"vram_gb": 24.9}
        self.assertEqual(server.APP.candidates("auto-cheap", spec), ["A100", "A100-80", "G4"])
        self.assertNotIn("T4-HM", server.APP.candidates("auto-fast", {"vram_gb": 4}))
        self.assertRaises(ValueError, server.APP.candidates, "L4", spec)

    def test_all_gpus_busy(self):
        """Google's wording never reaches the page: the app keeps asking, then says so and offers a retry."""
        fake.MODE["fail_gpus"] = set(colab.GPUS)
        colab.SEARCH_S, colab.PAUSE_S = 4, 2
        call("POST", "/api/start", {**L4, "gpu": "auto-cheap"})
        time.sleep(0.15)
        s = call("GET", "/api/status")[1]
        self.assertIsNone(s["session"])  # nothing is being spent while waiting
        self.assertEqual([g["state"] for g in s["search"]["gpus"]], ["asking", "next", "next", "next"])
        s = wait("idle")
        self.assertEqual((s["again"], s["error"], s["search"], s["session"]), ("busy", None, None, None))
        self.assertNotIn("CreateAssignment", s["notice"] + "".join(s["logs"][-12:]))

    def test_gpu_found_after_waiting(self):
        fake.MODE["fail_gpus"] = {"L4"}
        colab.PAUSE_S = 1
        call("POST", "/api/start", L4)
        time.sleep(0.8)
        self.assertIsNotNone(call("GET", "/api/status")[1]["search"]["resume"])
        fake.MODE["fail_gpus"] = set()
        s = wait("ready")
        self.assertEqual((s["session"]["gpu"], s["search"]), ("L4", None))
        self.assertLess(s["session"]["seconds"], 8)

    def test_cancel_while_waiting(self):
        fake.MODE["fail_gpus"] = {"L4"}
        call("POST", "/api/start", L4)
        time.sleep(1)
        before = len(call("GET", "/api/status")[1]["history"])
        call("POST", "/api/stop", {})
        s = wait("idle", 10)
        self.assertIn("Search cancelled", s["notice"])
        self.assertEqual(len(s["history"]), before)

    def test_other_refusals_are_not_repeated(self):
        fake.MODE.update(fail_gpus={"L4"}, refusal="permission denied")
        call("POST", "/api/start", L4)
        s = wait("error", 10)
        self.assertIn("refused", s["error"])
        self.assertEqual(s["again"], "start")
        call("POST", "/api/dismiss", {})

    def test_errors_in_plain_words(self):
        for exc, words in ((colab.ApiError(503, "HTTP 503: x"), "temporary"), (colab.ApiError(0, "Traceback"), "in the log"),
                           (colab.ApiError(401, "HTTP 401"), "sign in again"), (server.RefreshError("invalid_grant"), "sign in again"), (server.requests.ConnectionError("HTTPSConnectionPool"), "internet"),
                           (ValueError("Pick a model from the list"), "Pick a model")):
            self.assertIn(words, server.explain(exc))

    def test_stop_during_allocation(self):
        fake.MODE["allocation_s"] = 2
        call("POST", "/api/start", L4)
        time.sleep(0.3)
        call("POST", "/api/stop", {})
        wait("idle")
        time.sleep(2.5)
        self.assertEqual(fake.RUNTIMES, {})

    def test_failed_start_is_shut_down(self):
        fake.MODE["fail_launch"] = True
        call("POST", "/api/start", L4)
        s = wait("error")
        self.assertIsNotNone(s["session"])
        server.APP.last_activity -= server.ERROR_GRACE_MIN * 60
        self.assertEqual(wait("idle")["history"][0]["reason"], "idle")

    def test_idle_shutdown(self):
        call("POST", "/api/start", L4)
        wait("ready")
        server.APP.last_activity -= server.APP.idle_min * 60
        wait("idle")

    def test_session_closed_by_google(self):
        call("POST", "/api/start", L4)
        wait("ready")
        fake.RUNTIMES.clear()
        call("POST", "/api/refresh", {})
        self.assertEqual(wait("idle")["history"][0]["reason"], "colab")

    def test_other_sites_are_rejected(self):
        evil = {"Origin": "https://evil.example"}
        self.assertEqual(call("POST", "/api/start", L4, headers=evil)[0], 403)
        self.assertEqual(call("POST", "/api/stop", {}, headers={"Content-Type": "text/plain"})[0], 403)
        self.assertEqual(call("GET", "/api/status", headers={"Host": f"evil.example:{fake.PANEL}"})[0], 403)
        # A sandboxed frame hides its address, a rebound domain only shows in Host
        for headers in (evil, {"Origin": "null"}, {"Host": f"evil.example:{fake.LLM}"}):
            self.assertEqual(call("POST", "/v1/chat/completions", {}, port=fake.LLM, headers=headers)[0], 403)
            self.assertEqual(call("GET", "/v1/models", port=fake.LLM, headers=headers)[0], 403)
        for headers in ({"Origin": "http://tauri.localhost"}, {"Origin": "app://chat"}, {"Host": "host.docker.internal:8091"}, {"Origin": "http://localhost:3000"}):
            self.assertEqual(call("GET", "/v1/models", port=fake.LLM, headers=headers)[0], 200)
        self.assertEqual(call("POST", "/v1/chat/completions", port=fake.LLM, headers={"Transfer-Encoding": "chunked"})[0], 411)

    def test_network_hiccup_never_asks_for_two_gpus(self):
        lost = server.requests.ConnectionError("reset")
        answers = [lost, colab.ApiError(503, "HTTP 503"), {"done": True, "name": "op"}]
        with mock.patch.object(colab, "api", side_effect=answers), mock.patch.object(colab.time, "sleep"):
            self.assertTrue(colab._wait_operation({"name": "op"})["done"])
        with mock.patch.object(colab, "api", side_effect=colab.ApiError(404, "HTTP 404")), mock.patch.object(colab.time, "sleep"):
            self.assertRaises(colab.ApiError, colab._wait_operation, {"name": "op"})
        asked = []

        def allocate(gid, spec):
            asked.append(gid)
            raise lost
        with mock.patch.object(colab, "_allocate", allocate):
            self.assertRaises(server.requests.ConnectionError, colab.start_runtime, ["L4", "A100"], lambda line: None)
        self.assertEqual(asked, ["L4"])

    def test_both_ends_of_ssh_use_the_same_key(self):
        command = colab.real_tunnel_command("gputaxi-1", 1, 2)
        key = pathlib.Path(command[command.index("-i") + 1])
        proxy = next(part for part in command if part.startswith("ProxyCommand="))
        self.assertTrue(proxy.endswith(f'"ssh-proxy" "gputaxi-1" "{key.as_posix()}"'.replace("%", "%%")) or colab.os.name != "nt")
        for bad in ("a b", 'x" & calc "', "$(id)", "a%h", ""):
            self.assertRaises(ValueError, colab.real_tunnel_command, bad, 1, 2)
        with mock.patch.object(colab, "ssh_key", lambda: pathlib.Path("100% mine/key")):
            command = colab.real_tunnel_command("gputaxi-1", 1, 2)
        self.assertIn("100%% mine/key", next(part for part in command if part.startswith("ProxyCommand=")))
        with mock.patch.object(colab, "ssh_proxy_stdio", return_value=0) as started:
            colab.main(["ssh-proxy", "gputaxi-1", key.as_posix()])
        started.assert_called_once_with("gputaxi-1", key.as_posix())

    def test_personal_ssh_key_is_left_alone(self):
        with tempfile.TemporaryDirectory() as d:
            home = pathlib.Path(d)
            for name in ("id_ed25519", "id_ed25519.pub"):
                (home / name).write_text("personal")
            with mock.patch.object(colab, "APP_KEY", home / "gpu_taxi_cloud_ed25519"):
                self.assertIsNone(colab.real_ssh_key())
                colab.create_ssh_key()
                self.assertEqual(colab.real_ssh_key(), home / "gpu_taxi_cloud_ed25519")
                self.assertTrue((home / "gpu_taxi_cloud_ed25519.pub").read_text().strip().endswith("gpu-taxi-cloud"))
                (home / "gpu_taxi_cloud_ed25519.pub").unlink()  # half a key is repaired, not reported as ready
                self.assertIsNone(colab.real_ssh_key())
                colab.create_ssh_key()
                self.assertTrue((home / "gpu_taxi_cloud_ed25519.pub").read_text().startswith("ssh-ed25519 "))
            with mock.patch.dict(config.CONFIG, ssh_key=str(home / "id_ed25519")):
                self.assertEqual(colab.real_ssh_key(), home / "id_ed25519")

    def test_second_instance_refused(self):
        with self.assertRaises(OSError):
            server.ExclusiveServer(("127.0.0.1", fake.PANEL), server.PanelHandler)

    def test_model_input_is_validated(self):
        for bad in ('a/b"; rm -rf /', "a/$(id)", "nope", "a/b c", "../x/y"):
            self.assertRaises(ValueError, models.hf_versions, bad)
        self.assertEqual(models.group_files([('x"; id #.gguf', 1), ("a$(id).gguf", 1)]), {})
        self.assertRaises(ValueError, models.resolve, "missing", [])

    def test_hugging_face_model(self):
        repo = {"id": "someone/Tiny-GGUF", "sha": "abc", "gated": False, "siblings": [
            {"rfilename": "Tiny-Q8_0.gguf", "size": 8 * 2**30}, {"rfilename": "Tiny-Q4_K_M.gguf", "size": 4 * 2**30},
            {"rfilename": "mmproj-F16.gguf", "size": 2**30}, {"rfilename": "README.md", "size": 1}]}
        models._hf_get = lambda path, **_: repo if path.startswith("models/") else [{"id": repo["id"], "downloads": 5}]
        self.assertEqual(call("POST", "/api/hf/search", {"query": "tiny"})[1]["repos"][0]["repo"], repo["id"])
        found = call("POST", "/api/hf/versions", {"repo": repo["id"]})[1]["versions"]
        self.assertEqual([v["quant"] for v in found], ["Q4_K_M", "Q8_0"])
        self.assertEqual(call("POST", "/api/start", {**L4, "model_id": found[0]["id"]})[0], 200)
        self.assertIn("Tiny-Q4_K_M", wait("ready")["activeModel"])
        self.assertIn(found[0]["id"], [m["id"] for m in models.discover_catalog()])

    def test_incomplete_split_files_are_skipped(self):
        with tempfile.TemporaryDirectory() as d:
            snap = pathlib.Path(d)
            for name in ("ok-00001-of-00002.gguf", "ok-00002-of-00002.gguf", "half-00001-of-00002.gguf", "mmproj-x.gguf"):
                (snap / name).write_bytes(b"x")
            self.assertEqual(len(models._snapshot_groups(snap)), 1)

    def test_models_on_disk(self):
        with tempfile.TemporaryDirectory() as d:
            root = pathlib.Path(d)
            for rel in ("models--maker--Cached-GGUF/snapshots/abc123/Cached-Q4_K_M.gguf", "maker/Plain-GGUF/Plain-Q4_K_M.gguf",
                        "some/folder/Loose-Q4_K_M.gguf", "maker/Gone-GGUF/Gone-Q4_K_M.gguf"):
                (root / rel).parent.mkdir(parents=True)
                (root / rel).write_bytes(b"x")
            self.assertEqual(call("POST", "/api/models", {"add": str(root / "missing")})[0], 400)
            self.assertEqual(call("POST", "/api/models", {"add": d})[1]["found"], 3)
            s = call("GET", "/api/status")[1]
            self.assertIn({"path": d, "own": True}, s["folders"])
            mine = {m["repo"]: m for m in server.APP.catalog if m["repo"].startswith(("maker/", "some/"))}
            self.assertEqual(sorted(mine), ["maker/Cached-GGUF", "maker/Gone-GGUF", "maker/Plain-GGUF"])

            # The revision is looked up before any GPU is turned on
            original = models._hf_get
            models._hf_get = lambda path, **_: {"id": path[7:], "sha": "f" * 40, "siblings": [{"rfilename": "Q4/Plain-Q4_K_M.gguf", "size": 1}]}
            try:
                pinned = models.pin(mine["maker/Plain-GGUF"])
                self.assertEqual((pinned["rev"], pinned["files"]), ("f" * 40, ["Q4/Plain-Q4_K_M.gguf"]))
                # A version on this computer that the author has replaced: the file with the same name is used
                old = {**mine["maker/Plain-GGUF"], "rev": "a" * 40, "files": ["Plain-Q4_K_M.gguf"]}
                self.assertEqual(models.pin(old)["rev"], "f" * 40)
                self.assertEqual(models.pin({**old, "files": ["Q4/Plain-Q4_K_M.gguf"]})["rev"], "a" * 40)
                self.assertEqual(call("POST", "/api/start", {**L4, "model_id": mine["maker/Gone-GGUF"]["id"]})[0], 400)
                self.assertEqual(call("GET", "/api/status")[1]["phase"], "idle")
            finally:
                models._hf_get = original
            call("POST", "/api/models", {"remove": d})
            self.assertNotIn(d, config.CONFIG["model_folders"])

    def test_unsloth_folders_are_read(self):
        with tempfile.TemporaryDirectory() as d:
            root = pathlib.Path(d)
            (root / "chosen").mkdir()
            (root / "scanned").mkdir()
            with closing(sqlite3.connect(root / "studio.db")) as con:
                con.execute("CREATE TABLE app_settings (key TEXT, value_json TEXT)")
                con.execute("CREATE TABLE scan_folders (path TEXT)")
                con.execute("INSERT INTO app_settings VALUES ('hugging_face_cache_home', ?)", (json.dumps(str(root / "chosen")),))
                con.execute("INSERT INTO scan_folders VALUES (?)", (str(root / "scanned"),))
                con.commit()
            with mock.patch.dict("os.environ", {"UNSLOTH_STUDIO_HOME": d}):
                self.assertTrue({root / "chosen", root / "scanned"} <= set(folders.model_folders()))

    def test_gpu_left_on_is_found_after_a_late_sign_in(self):
        rid = "gputaxi-left"
        fake.RUNTIMES[f"runtimes/{rid}"] = {"name": f"runtimes/{rid}", "gpu": "L4", "runtimeSpec": {"accelerator": "L4", "shape": "SHAPE_STANDARD"}}
        fake.ALIAS.write_text("Qwen3-8B-UD-Q4_K_XL (Colab Cloud)", encoding="utf-8")
        self.assertEqual(call("POST", "/api/setup/check", {})[0], 200)
        self.assertEqual(wait("ready", 15)["session"]["gpu"], "L4")

    def test_state_survives_readers(self):
        """On Windows a file being read cannot be replaced: the page reads while the app writes."""
        with tempfile.TemporaryDirectory() as d:
            path, done, lost = pathlib.Path(d) / "x.json", threading.Event(), []
            config.save_json(path, {"n": 0})

            def read():
                while not done.is_set():
                    if config.load_json(path, None) is None:
                        lost.append(1)
            readers = [threading.Thread(target=read) for _ in range(3)]
            for r in readers:
                r.start()
            for n in range(150):
                config.save_json(path, {"n": n})
            done.set()
            for r in readers:
                r.join()
            self.assertEqual((lost, config.load_json(path, None)), ([], {"n": 149}))

    def test_stop_waits_for_a_pending_request(self):
        late, seen = {"name": "runtimes/gputaxi-late", "gpu": "L4"}, []
        colab.write_state({"runtimeId": "gputaxi-late", "op": "operations/1", "accelerator": "L4", "shape": "SHAPE_STANDARD", "startedAt": time.time()})
        inner = colab.api

        def api(path, method="GET", **kw):
            if path == "operations/1":
                seen.append(path)
                if len(seen) == 2:
                    fake.RUNTIMES[late["name"]] = late
                return {"name": path, "done": len(seen) >= 2}
            return inner(path, method, **kw)
        with mock.patch.object(colab, "api", api), mock.patch.object(colab.time, "sleep"):
            self.assertEqual(colab.stop_runtime(), 0)
        self.assertEqual((fake.RUNTIMES, colab.read_state(), len(seen)), ({}, None, 2))

    def test_unclear_answer_never_counts_as_a_shutdown(self):
        """Google busy or signed out while a request is open: the GPU could still arrive."""
        colab.write_state({"runtimeId": "gputaxi-x", "op": "operations/2", "accelerator": "L4", "shape": "SHAPE_STANDARD", "startedAt": time.time()})
        inner = colab.api
        for status, safe in ((401, False), (403, False), (404, True)):
            def api(path, method="GET", **kw):
                if path == "operations/2":
                    raise colab.ApiError(status, f"HTTP {status}")
                return inner(path, method, **kw)
            with mock.patch.object(colab, "api", api), mock.patch.object(colab.time, "sleep"):
                if not safe:
                    self.assertRaises(colab.ApiError, colab.stop_runtime)
                    self.assertIsNotNone(colab.read_state())
                else:
                    self.assertEqual(colab.stop_runtime(), 0)
        self.assertIsNone(colab.read_state())

    def test_gpu_missing_from_the_list_is_turned_off_too(self):
        info = colab._allocate("L4", None)
        with mock.patch.object(colab, "list_runtimes", return_value=[]):
            self.assertEqual(colab.stop_runtime(), 0)
        self.assertEqual((fake.RUNTIMES, info["runtimeId"].startswith("gputaxi")), ({}, True))

    def test_gpu_that_arrives_after_a_lost_answer(self):
        """The request is lost on the way back, the user gives up, then Google delivers the GPU."""
        inner = colab.api

        def api(path, method="GET", **kw):
            if method == "POST":
                raise server.requests.ConnectionError("reset")
            return inner(path, method, **kw)
        with mock.patch.object(colab, "_allocate", colab.real_allocate), mock.patch.object(colab, "api", api):
            call("POST", "/api/start", L4)
            wait("error")
            name = colab.read_state()["runtimeName"]
            call("POST", "/api/stop", {})
            wait("idle")
        fake.RUNTIMES[name] = {"name": name, "gpu": "L4"}
        fake.RUNTIMES["runtimes/gputaxi-other-pc"] = {"name": "runtimes/gputaxi-other-pc", "gpu": "L4"}
        call("POST", "/api/refresh", {})
        time.sleep(1.5)
        self.assertEqual(list(fake.RUNTIMES), ["runtimes/gputaxi-other-pc"])  # turned on elsewhere: not ours to stop

    def test_failed_shutdown_is_tried_again(self):
        call("POST", "/api/start", L4)
        wait("ready")
        inner, lost = colab.stop_runtime, [1, 1]

        def stop():
            if lost:
                lost.pop()
                raise server.requests.ConnectionError("no network after sleep")
            return inner()
        with mock.patch.object(colab, "stop_runtime", stop), mock.patch.object(server, "RETRY_STOP_S", 1):
            server.APP.last_activity -= server.APP.idle_min * 60
            self.assertEqual(wait("error")["again"], "stop")
            self.assertEqual(wait("idle", 30)["history"][0]["reason"], "idle")
        self.assertEqual((lost, server.APP.stop_again), ([], 0))

    def test_spending_limit_counts_a_slow_download(self):
        fake.MODE["load_s"] = 60
        call("POST", "/api/settings", {"spend_max": 5})
        try:
            call("POST", "/api/start", L4)
            time.sleep(2)
            colab.write_state({**colab.read_state(), "startedAt": time.time() - 2 * 3600})
            self.assertEqual(wait("idle", 20)["history"][0]["reason"], "limit")
        finally:
            call("POST", "/api/settings", {"spend_max": 0})

    def test_gpu_on_is_found_even_when_the_balance_is_not(self):
        rid = "gputaxi-left2"
        fake.RUNTIMES[f"runtimes/{rid}"] = {"name": f"runtimes/{rid}", "gpu": "L4", "runtimeSpec": {"accelerator": "L4", "shape": "SHAPE_STANDARD"}}
        fake.ALIAS.write_text("Qwen3-8B-UD-Q4_K_XL (Colab Cloud)", encoding="utf-8")
        with mock.patch.object(colab, "ccu_info", side_effect=server.requests.ConnectionError("hiccup")):
            call("POST", "/api/setup/check", {})
            self.assertFalse(wait("ready", 15)["setup"]["ok"])
        call("POST", "/api/refresh", {})
        time.sleep(1.5)
        self.assertTrue(call("GET", "/api/status")[1]["setup"]["ok"])

    def test_gpu_on_is_found_when_the_network_comes_back(self):
        colab.write_state(colab._allocate("L4", None))
        fake.ALIAS.write_text("Qwen3-8B-UD-Q4_K_XL (Colab Cloud)", encoding="utf-8")
        with mock.patch.object(server.auth, "credentials", side_effect=server.requests.ConnectionError("offline")):
            call("POST", "/api/setup/check", {})
            time.sleep(0.5)
            self.assertEqual(call("GET", "/api/status")[1]["phase"], "idle")
        call("POST", "/api/refresh", {})  # the same round runs by itself every 45 seconds
        wait("ready", 15)

    def test_empty_gpu_is_not_waited_for(self):
        """The app closed between the GPU and the model: nothing will ever answer there."""
        colab.write_state(colab._allocate("L4", None))
        with mock.patch.object(colab, "exec_remote", lambda code, info: "[taxi-none]"), mock.patch.object(server.time, "monotonic", mock.Mock(side_effect=(n * 40.0 for n in range(10**6)))):
            threading.Thread(target=server.APP._reconnect, daemon=True).start()
            self.assertIn("no model is running", wait("error", 40)["error"])

    def test_expired_sign_in_can_be_renewed_with_a_gpu_on(self):
        call("POST", "/api/start", L4)
        wait("ready")
        self.assertEqual(call("POST", "/api/setup/logout", {})[0], 400)
        with mock.patch.object(server.auth, "credentials", side_effect=server.auth.NotLoggedIn("expired")):
            self.assertEqual(call("POST", "/api/setup/logout", {})[0], 200)
            self.assertIsNotNone(colab.read_state())
        call("POST", "/api/setup/code", {"code": "demo"})
        config.update_config(quota_project="demo-project-123456", onboarded=True)
        call("POST", "/api/setup/check", {})
        wait("ready", 20)

    def test_log_search_does_not_find_itself(self):
        pattern = re.search(r"pgrep -f '([^']+)'", colab.LOG_COMMAND)[1]
        self.assertIsNone(re.search(pattern, colab.LOG_COMMAND))
        for running in ("bash /content/start_llama.sh", "/content/llama/llama-server -m x"):
            self.assertIsNotNone(re.search(pattern, running))

    def test_token_never_reaches_the_ssh_log(self):
        key = pathlib.Path(tempfile.mkdtemp()) / "key"
        key.with_name("key.pub").write_text("ssh-ed25519 test")
        said = io.StringIO()
        failed = OSError("cannot open wss://x.example/colab/ssh?colab-runtime-proxy-token=private-token&a=b now")
        with mock.patch.object(colab, "api", lambda path: {"connectionInfo": {"url": "https://x.example", "token": "private-token"}}), \
                mock.patch.object(colab.websocket.WebSocket, "connect", side_effect=failed), mock.patch.object(sys, "stderr", said):
            self.assertEqual(colab.ssh_proxy_stdio("r", str(key)), 1)
        self.assertNotIn("private-token", said.getvalue())
        self.assertIn("cannot open", said.getvalue())

    def test_new_start_ends_the_previous_script(self):
        code = colab.real_launch_code({**models.PRESETS[0]}, 8192, 99, 8081)
        compile(code, "launch", "exec")
        self.assertLess(code.index("os.killpg"), code.index("subprocess.Popen"))

    def test_network_drop_while_loading(self):
        fake.MODE.update(load_s=4, drop_logs=1)
        call("POST", "/api/start", L4)
        wait("ready", 20)
        self.assertEqual(fake.MODE["drop_logs"], 0)

    def test_balance_is_in_plain_units(self):
        reply = mock.Mock(ok=True, text=")]}'\n" + json.dumps({"currentBalance": 2000, "consumptionRateHourly": 9.59, "assignmentsCount": 1}))
        with mock.patch.object(colab.auth, "session", return_value=mock.Mock(get=lambda *a, **k: reply)):
            self.assertEqual(REAL_CCU(), {"balance": 2000.0, "rate": 9.59, "sessions": 1})

    def test_tunnel_port_taken_by_another_program(self):
        port = config.CONFIG["tunnel_port"]
        with socket.socket() as other:
            other.bind(("127.0.0.1", port))
            other.listen()
            call("POST", "/api/start", L4)
            wait("ready")
            self.assertNotEqual(config.CONFIG["tunnel_port"], port)

    def test_apps_in_a_local_browser_can_read_the_answers(self):
        c = http.client.HTTPConnection("127.0.0.1", fake.LLM, timeout=20)
        for method, path in (("OPTIONS", "/v1/chat/completions"), ("GET", "/v1/models"), ("GET", "/v1/other")):
            c.request(method, path, headers={"Origin": "http://localhost:3000"})
            r = c.getresponse()
            r.read()
            self.assertEqual(r.headers.get_all("Access-Control-Allow-Origin"), ["http://localhost:3000"])
        self.assertEqual(call("OPTIONS", "/v1/models", port=fake.LLM, headers={"Origin": "https://evil.example"})[0], 403)

    def test_spending_limit(self):
        call("POST", "/api/settings", {"spend_max": 5})
        try:
            call("POST", "/api/start", L4)
            wait("ready")
            info = colab.read_state()
            colab.write_state({**info, "startedAt": time.time() - 2 * 3600})  # two hours of L4 cost 5.46 units
            self.assertEqual(wait("idle")["history"][0]["reason"], "limit")
        finally:
            call("POST", "/api/settings", {"spend_max": 0})

    def test_gpu_in_use_from_another_computer(self):
        call("POST", "/api/start", L4)
        wait("ready")
        reply = lambda n: mock.MagicMock(__enter__=lambda s: mock.Mock(read=lambda: f"llamacpp:tokens_predicted_total {n}\nllamacpp:requests_processing 0\n".encode()))
        for n, active in ((10, True), (10, False), (25, True)):
            server.APP.last_activity = before = time.time() - 100
            with mock.patch.object(server.urllib.request, "urlopen", return_value=reply(n)):
                server.APP._notice_other_users()
            self.assertEqual(server.APP.last_activity > before + 50, active)

    def second_computer(self, metrics):
        """A GPU already on and connected elsewhere, as the app finds it when it opens on another computer."""
        colab.write_state(colab._allocate("L4", None))
        fake.MODE["taken"] = True
        self.addCleanup(fake.MODE.update, taken=False)
        for patcher in (mock.patch.object(server, "TAKEN_CHECK_S", 0), mock.patch.object(server, "TUNNEL_GRACE_S", 1),
                        mock.patch.object(colab, "remote_metrics", metrics), mock.patch.object(server.APP, "counted", "")):
            patcher.start()
            self.addCleanup(patcher.stop)
        threading.Thread(target=server.APP._reconnect, daemon=True).start()

    def test_second_computer_waits_and_then_connects(self):
        count = iter(range(10**6))
        with mock.patch.object(server.APP, "idle_min", 0.05):  # three seconds: only the use elsewhere keeps the GPU on
            self.second_computer(lambda info, port: f"llamacpp:tokens_predicted_total {next(count)}\n")
            time.sleep(8)
            s = call("GET", "/api/status")[1]
            self.assertEqual((s["phase"], s["step"], s["error"]), ("starting", "taken", None))
            self.assertEqual(len(fake.RUNTIMES), 1)
            self.assertEqual(sum("altro computer" in x or "another computer" in x for x in s["logs"][-5:]), 1)
        fake.MODE["taken"] = False
        pathlib.Path(colab.tunnel_command("", 0, 0)[3]).write_text("Qwen3-8B-UD-Q4_K_XL (Colab Cloud)", encoding="utf-8")
        wait("ready")

    def test_second_computer_turns_off_a_forgotten_gpu(self):
        with mock.patch.object(server.APP, "idle_min", 0.05):
            self.second_computer(lambda info, port: "llamacpp:tokens_predicted_total 7\n")
            time.sleep(2)
            self.assertEqual(wait("idle")["history"][0]["reason"], "idle")
        self.assertEqual(fake.RUNTIMES, {})

    def test_refused_connection_leaves_one_clear_line(self):
        refused = colab.websocket.WebSocketBadStatusException("Handshake status %d %s", 409, "Conflict", {}, b'{"error":"already-active-session"}')
        key = pathlib.Path(tempfile.mkdtemp()) / "key"
        key.with_name("key.pub").write_text("ssh-ed25519 test")
        said = io.StringIO()
        with mock.patch.object(colab, "api", lambda path: {"connectionInfo": {"url": "https://x.example", "token": "private-token"}}), \
                mock.patch.object(colab.websocket.WebSocket, "connect", side_effect=refused), mock.patch.object(sys, "stderr", said):
            self.assertEqual(colab.ssh_proxy_stdio("r", str(key)), 1)
        self.assertIn(server.TAKEN, said.getvalue())
        self.assertNotIn("private-token", said.getvalue())
        self.assertEqual(said.getvalue().count("\n"), 1)

    def test_incomplete_list_is_not_a_closed_session(self):
        call("POST", "/api/start", L4)
        wait("ready")
        with mock.patch.object(colab, "list_runtimes", return_value=[]):
            server.APP._check_runtime_alive()
        self.assertEqual(call("GET", "/api/status")[1]["phase"], "ready")

    def test_hugging_face_links(self):
        asked = []
        with mock.patch.object(models, "_hf_get", lambda path, **k: asked.append(k["search"]) or []):
            for text in ("https://huggingface.co/unsloth/Qwen3-8B-GGUF?show_file_info=x.gguf", "hf.co/unsloth/Qwen3-8B-GGUF:Q4_K_M",
                         "https://www.huggingface.co/unsloth/Qwen3-8B-GGUF/tree/main", "unsloth/Qwen3-8B-GGUF", " qwen3 8b "):
                models.hf_search(text)
        self.assertEqual(asked, ["unsloth/Qwen3-8B-GGUF"] * 4 + ["qwen3 8b"])

    def test_second_double_click_waits_for_the_first(self):
        answers = iter([False, False, False, True])
        with mock.patch.object(launcher, "is_up", lambda: next(answers)), mock.patch.object(launcher.time, "sleep"), \
                mock.patch.object(launcher.subprocess, "Popen", return_value=mock.Mock(poll=lambda: 1)):
            self.assertTrue(launcher.start_backend())

    def test_new_versions(self):
        self.assertGreater(github.number("v1.10.0-beta"), github.number("1.9.2 beta"))
        self.assertEqual(github.number("no number"), ())
        order = ["v1.1.9", "1.2.0 beta", "v1.2.0-beta.2", "v1.2.0-rc1", "v1.2.0", "v1.2.1", "v1.10"]
        self.assertEqual(sorted(reversed(order), key=github.number), order)
        self.assertEqual(github.number("v1.2.0-beta"), github.number("1.2.0 beta"))
        page = call("GET", "/api/status")[1]["github"]
        self.assertEqual((page["stars"], page["newer"]), (128, ""))

    def test_uninstall_never_leaves_a_gpu_on(self):
        from gpu_taxi_cloud import uninstall
        rid, app = "gputaxi-left", {"phase": "idle", "home": str(config.ROOT)}
        run = lambda *a: uninstall.main(list(a))  # noqa: E731
        with mock.patch.object(uninstall, "running", lambda: app), mock.patch.object(uninstall, "close_app", return_value=True) as close, \
                mock.patch.object(uninstall, "forget", return_value=uninstall.DONE) as forget:
            with mock.patch.dict(app, phase="starting"):
                self.assertEqual(run(), uninstall.GPU_ON)
            try:
                with mock.patch.dict(fake.RUNTIMES, {f"runtimes/{rid}": {"name": f"runtimes/{rid}", "gpu": "L4"}}):
                    self.assertEqual(run(), uninstall.OTHER_GPU)
                    self.assertEqual(run("--another-copy"), uninstall.KEPT_SIGN_IN)
                    colab.write_state({"runtimeId": rid})
                    close.reset_mock()
                    self.assertEqual(run(), uninstall.GPU_ON)
                with mock.patch.object(colab, "list_runtimes", side_effect=OSError("no network")):
                    self.assertEqual(run(), uninstall.UNKNOWN)
                with mock.patch.object(colab, "_still_open", return_value=True):
                    colab.write_state({"runtimeId": rid, "op": "operations/1"})
                    self.assertEqual(run(), uninstall.UNKNOWN)
                close.assert_not_called()
                forget.assert_not_called()
                colab.write_state({"runtimeId": rid})
                self.assertEqual(run(), uninstall.DONE)  # Google says that the GPU is gone
            finally:
                colab.clear_state()
            forget.reset_mock()
            app["home"] = "another folder"
            close.reset_mock()
            self.assertEqual(run(), uninstall.KEPT_SIGN_IN)
            close.assert_not_called()
            forget.assert_not_called()

    def test_foreign_runtime_untouched(self):
        fake.RUNTIMES["runtimes/someone-else"] = {"name": "runtimes/someone-else", "gpu": "L4"}
        try:
            self.assertRaises(colab.ForeignSession, colab.reconcile)
            self.assertEqual(colab.stop_runtime(), 1)
        finally:
            fake.RUNTIMES.clear()


if __name__ == "__main__":
    unittest.main()
