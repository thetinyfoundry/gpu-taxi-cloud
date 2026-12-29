"""A stand-in for Google Colab: no account, no network, no compute units.

    python tests/fake_colab.py        run the full app against it, to work on the UI

Ports and data are separate from a real installation.
"""

import json
import os
import pathlib
import random
import subprocess
import sys
import tempfile
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

HERE = pathlib.Path(__file__).resolve()
SHIFT = int(os.environ.get("GPU_TAXI_TEST_SHIFT", 0))  # lets parts of the tests run side by side
PANEL, LLM, TUNNEL = 28099 + SHIFT, 28091 + SHIFT, 28092 + SHIFT

RUNTIMES: dict[str, dict] = {}
CALLS: list[str] = []
BUSY = "CreateAssignment: generic::resource_exhausted: assignWithRetry: after 1 retries: context deadline exceeded"
MODE = {"refusal": BUSY, "allocation_s": 0.3, "load_s": 0.5, "fail_gpus": set(), "fail_launch": False, "drop_logs": 0, "taken": False}
ALIAS = pathlib.Path()  # the model the fake server is running, set by install()


SEEN: list[dict[str, str]] = []  # headers that reached the fake GPU


class FakeLlama(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, *args):
        pass

    def _json(self, obj):
        data = json.dumps(obj).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        alias = (pathlib.Path(sys.argv[2]).read_text(encoding="utf-8"))
        if not alias:
            return self.send_error(503)
        if self.path == "/seen":
            return self._json(SEEN[-1])
        self._json({"status": "ok"} if self.path == "/health" else {"data": [{"id": alias, "meta": {"n_ctx": 16384}}]})

    def do_POST(self):
        self.rfile.read(int(self.headers["Content-Length"]))
        SEEN.append({k.lower(): v for k, v in self.headers.items()})
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream")
        self.send_header("Transfer-Encoding", "chunked")
        self.end_headers()
        demo = os.environ.get("GPU_TAXI_DEMO")
        n, speed = (random.randint(40, 90), random.uniform(48, 66)) if demo else (4, 62.31)
        end = 'data: {"timings":{"prompt_n":%d,"predicted_n":%d,"predicted_per_second":%.2f}}\n\n' % (900 if demo else 30, n, speed)
        for i in range(n + 1):
            part = f'data: {{"n":{i}}}\n\n' if i < n else end
            self.wfile.write(f"{len(part):x}\r\n{part}\r\n".encode())
            self.wfile.flush()
            time.sleep(1 / speed if demo else 0.2)
        self.wfile.write(b"0\r\n\r\n")


def install(first_run=False):
    """Point the package at temporary data and replace every call to Google."""
    tmp = pathlib.Path(tempfile.mkdtemp(prefix="gputaxi-test-"))
    os.environ["GPU_TAXI_DATA"] = str(tmp / "data")
    os.environ["GPU_TAXI_CONFIG"] = str(tmp / "taxi_config.json")
    (tmp / "taxi_config.json").write_text(json.dumps({
        "quota_project": "" if first_run else "demo-project-123456", "onboarded": not first_run, "language": os.environ.get("GPU_TAXI_LANG", "en"),
        "panel_port": PANEL, "llm_port": LLM, "tunnel_port": TUNNEL}), encoding="utf-8")
    alias_file = tmp / "alias"
    alias_file.write_text("", encoding="utf-8")
    globals()["ALIAS"] = alias_file
    sys.path.insert(0, str(HERE.parent.parent))
    from gpu_taxi_cloud import auth, colab, project, server

    def allocate(gid, spec):
        rid = f"gputaxi-{len(CALLS):04d}"
        info = {"runtimeId": rid, "runtimeName": f"runtimes/{rid}", "startedAt": time.time(),
                "accelerator": colab.GPUS[gid]["accelerator"], "shape": colab.GPUS[gid]["shape"]}
        colab.write_state(info)
        time.sleep(MODE["allocation_s"])
        if gid in MODE["fail_gpus"]:
            raise colab.ApiError(0, MODE["refusal"])
        CALLS.append(f"create {gid}")
        RUNTIMES[f"runtimes/{rid}"] = {"name": f"runtimes/{rid}", "gpu": gid}
        info["startedAt"] = time.time()
        colab.write_state(info)
        return info

    def api(path, method="GET", **_):
        if path == "runtimes":
            return {"runtimes": list(RUNTIMES.values())}
        if method == "DELETE":
            CALLS.append("delete")
            RUNTIMES.pop(path)
            alias_file.write_text("", encoding="utf-8")
        elif path.startswith("runtimes/") and path not in RUNTIMES:
            raise colab.ApiError(404, "HTTP 404: Requested entity was not found")
        return {}

    def launch(spec, ctx, ngl, port):
        colab.real_launch_code(spec, ctx, ngl, port)
        return "launch " + spec["alias"]

    def execute(code, info):
        if code.startswith("launch "):
            CALLS.append(code)
            alias_file.write_text("", encoding="utf-8")
            if not MODE["fail_launch"]:
                threading.Timer(MODE["load_s"], lambda: alias_file.write_text(code[7:], encoding="utf-8")).start()
            return ""
        if MODE["drop_logs"]:
            MODE["drop_logs"] -= 1
            raise server.requests.ConnectionError("Connection aborted")
        return "error: out of memory\n[taxi-fail] exit code 1" if MODE["fail_launch"] else "[srv] loading"

    def balance():
        rate = sum(colab.GPUS[r["gpu"]]["rate"] for r in RUNTIMES.values())
        return {"balance": 197.11 - 0.2 * CALLS.count("delete"), "rate": rate, "sessions": len(RUNTIMES)}

    colab.real_ccu_info, colab.real_allocate, colab.real_exec = colab.ccu_info, colab._allocate, colab.exec_remote
    colab.real_launch_code, colab.real_ssh_key = colab.launch_code, colab.ssh_key
    colab._allocate, colab.api, colab.launch_code = allocate, api, launch
    colab.exec_remote, colab.ccu_info = execute, balance
    colab.eligible_gpus = lambda: dict.fromkeys(colab.GPUS)
    colab.remote_gpu = lambda info: {"name": "NVIDIA L4", "total_mb": 23034, "used_mb": 15488}
    colab.ssh_exe = lambda: "ssh"
    colab.ssh_key = lambda: HERE
    colab.real_tunnel_command = colab.tunnel_command
    colab.tunnel_command = lambda *a: [sys.executable, str(HERE), *(["taken"] if MODE["taken"] else ["llama", str(alias_file), str(a[1])])]
    server.GitHub.update = lambda self: vars(self).update(stars=128)
    signed = {"in": not first_run, "project": not first_run}

    def credentials():
        if not signed["in"]:
            raise auth.NotLoggedIn("Not signed in to Google yet")

    def finish(code, state=None):
        if state not in (None, "demo"):
            raise RuntimeError("This sign-in is no longer valid, start again from the app")
        signed["in"] = True

    def logout():
        signed["in"] = False

    def create():
        CALLS.append("project")
        time.sleep(MODE["allocation_s"])
        return "gpu-taxi-demo1234"

    def terms_or_enable(pid):
        if MODE.pop("terms", False):
            raise project.TermsNeeded("Callers must accept Terms of Service")
        signed["project"] = True

    back = f"http://127.0.0.1:{PANEL}/oauth?code=demo&state=demo"
    auth.credentials, auth.finish_login, auth.logout = credentials, finish, logout
    auth.begin_login = lambda: {"url": back, "codeUrl": back}
    server.webbrowser.open = lambda url: CALLS.append("browser")
    project.find_ready = lambda: ""
    project.list_ids = lambda: ["my-first-project", "website-452310"]
    project.create, project.enable = create, terms_or_enable
    auth.account_email = lambda: "you@example.com"
    return server


if __name__ == "__main__":
    if sys.argv[1:2] == ["taken"]:  # Colab accepts one SSH connection for each GPU
        sys.exit('Colab refused the connection: HTTP 409 {"error":"already-active-session"}')
    if sys.argv[1:2] == ["llama"]:
        ThreadingHTTPServer(("127.0.0.1", int(sys.argv[3])), FakeLlama).serve_forever()
    else:
        os.environ["GPU_TAXI_DEMO"] = "1"  # answers of different length and speed
        server = install(first_run="first" in sys.argv)
        from gpu_taxi_cloud import folders
        folders._hugging_face = folders._unsloth = folders.lm_studio = lambda: []  # no personal models on screen
        MODE.update(allocation_s=6, load_s=12)
        if "busy" in sys.argv:  # every GPU is taken
            from gpu_taxi_cloud import colab
            MODE["fail_gpus"] = set(colab.GPUS)
            colab.SEARCH_S = 100
        sys.exit(server.serve())
