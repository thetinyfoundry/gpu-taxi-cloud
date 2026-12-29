"""Google Colab Public API: runtimes, remote execution, SSH bridge, llama-server.

The Public API never swaps the requested GPU for a smaller one. When the GPU is
not available the request fails at no cost.
"""

from __future__ import annotations

import argparse
import datetime
import json
import os
import pathlib
import re
import shlex
import shutil
import subprocess
import sys
import threading
import time
import urllib.parse
import uuid
from typing import Any, Callable

import requests
import websocket
from colab_cli.client import COLAB_CLIENT_AGENT_HEADER
from google.auth.exceptions import TransportError

from . import auth
from .config import CONFIG, ROOT, STATE_FILE, load_json, remove_file, save_json, tr

API_BASE = "https://colaboratory.googleapis.com/v1beta/"
MCP_URL = "https://colaboratory.googleapis.com/mcp"
CCU_URL = "https://colab.research.google.com/tun/m/ccu-info?authuser=0"

LLAMA_TAG = "b13795"
_LLAMA_BASE = f"https://github.com/ggml-org/llama.cpp/releases/download/{LLAMA_TAG}/"
LLAMA_BIN_URL = f"{_LLAMA_BASE}llama-{LLAMA_TAG}-bin-ubuntu-cuda-12.8-x64.tar.gz"
LLAMA_BIN_SHA256 = "0f6f8ee367ecdcd643de9c1b2e9458220c82f412dfef5830d9fd6de3735d42d3"
LLAMA_CUDA_URL = f"{_LLAMA_BASE}cudart-llama-{LLAMA_TAG}-bin-ubuntu-cuda-12.8-x64.tar.gz"
LLAMA_CUDA_SHA256 = "652442ee3ccae02b4fc7a93928d19eb75fb16b038153ec5ce079f2de9b47e704"

# rate: compute units per hour. rate_exact is False where it was never measured.
GPUS: dict[str, dict[str, Any]] = {
    "T4-HM": {"name": "T4", "accelerator": "T4", "shape": "SHAPE_HIGHMEM", "vram": 16, "rate": 2.17, "rate_exact": True},
    "L4": {"name": "L4", "accelerator": "L4", "shape": "SHAPE_STANDARD", "vram": 24, "rate": 2.73, "rate_exact": True},
    "A100": {"name": "A100", "accelerator": "A100", "shape": "SHAPE_STANDARD", "vram": 40, "rate": 9.59, "rate_exact": True},
    "A100-80": {"name": "A100 80", "accelerator": "A100", "shape": "SHAPE_HIGHMEM", "vram": 80, "rate": 12.0, "rate_exact": False},
    "G4": {"name": "G4", "accelerator": "G4", "shape": "SHAPE_STANDARD", "vram": 96, "rate": 13.0, "rate_exact": False},
}

SEARCH_S = 600  # how long to keep asking when every GPU is taken
PAUSE_S = 30
LATE_S = 1800  # a GPU can still arrive this long after its request
ASKED: dict[str, float] = {}  # requests made since the app opened: name -> time

SSH_ARGS = ["StrictHostKeyChecking=no", f"UserKnownHostsFile={'NUL' if os.name == 'nt' else '/dev/null'}",
            "ServerAliveInterval=15", "ServerAliveCountMax=6", "ExitOnForwardFailure=yes",
            "IdentitiesOnly=yes", "BatchMode=yes", "ForwardAgent=no", "ForwardX11=no", "LogLevel=ERROR"]
APP_KEY = pathlib.Path.home() / ".ssh" / "gpu_taxi_cloud_ed25519"


class ForeignSession(RuntimeError):
    """A Colab session that this app did not create. It is never touched."""


class AllBusy(RuntimeError):
    """Every requested GPU stayed taken for the whole search."""


class Cancelled(RuntimeError):
    """The user stopped the search."""


class StillPending(RuntimeError):
    """Google has not answered yet: the GPU could still arrive."""


class ApiError(RuntimeError):
    def __init__(self, status: int, message: str) -> None:
        super().__init__(message)
        self.status = status


def api(path: str, method: str = "GET", **kwargs: Any) -> dict[str, Any]:
    r = auth.session().request(method, API_BASE + path, timeout=100, **kwargs)
    if not r.ok:
        try:
            detail = r.json()["error"]["message"]
        except Exception:
            detail = r.text[:300]
        raise ApiError(r.status_code, f"HTTP {r.status_code}: {detail}")
    return r.json() if r.content else {}


def ccu_info() -> dict[str, Any]:
    """Compute unit balance, hourly burn rate and number of active sessions."""
    r = auth.session().get(CCU_URL, timeout=30, headers={
        "Accept": "application/json",
        COLAB_CLIENT_AGENT_HEADER["key"]: COLAB_CLIENT_AGENT_HEADER["value"],
    })
    if not r.ok:
        raise ApiError(r.status_code, f"HTTP {r.status_code}")
    data = json.loads(r.text.removeprefix(")]}'\n"))

    sessions = data.get("assignmentsCount") or 0
    return {
        "balance": round(float(data.get("currentBalance") or 0), 4),
        "rate": round(float(data.get("consumptionRateHourly") or 0), 4),
        "sessions": len(sessions) if isinstance(sessions, list) else int(sessions),
    }


def list_runtimes() -> list[dict[str, Any]]:
    return api("runtimes").get("runtimes", []) or []


def is_gone(info: dict[str, Any]) -> bool:
    """True only when Google says that this runtime does not exist, not when a list is incomplete."""
    try:
        api(f"runtimes/{info['runtimeId']}")
        return False
    except ApiError as exc:
        return exc.status == 404


def _delete(name: str) -> None:
    try:
        res = api(name, "DELETE")
    except ApiError as exc:
        if exc.status != 404:
            raise
        return
    if str(res.get("name", "")).startswith("operations/"):
        _wait_operation(res, timeout_s=120)


def delete_late() -> list[str]:
    """Turn off the GPUs that this app asked for and nobody is waiting for any more.

    An answer lost on the network can hide a request that Google went on to satisfy.
    """
    recent = {name for name, asked in list(ASKED.items()) if time.time() - asked < LATE_S}
    if not recent:
        return []
    live = {r.get("name", "") for r in list_runtimes()}  # read before the state: a new request writes the state first
    current = (read_state() or {}).get("runtimeName")
    late = sorted((live & recent) - {current})
    for name in late:
        _delete(name)
    return late


def eligible_gpus() -> dict[str, dict[str, Any]]:
    """GPU ids enabled on this account, with the API key needed to request them."""
    keys = {(s["key"].get("accelerator"), s["key"].get("shape")): s["key"]
            for s in api("runtimespecs").get("runtimeSpecs", [])
            if s.get("eligible") and s["key"].get("variant") == "VARIANT_GPU"}
    return {gid: keys[(g["accelerator"], g["shape"])] for gid, g in GPUS.items()
            if (g["accelerator"], g["shape"]) in keys}


def _wait_operation(op: dict[str, Any], timeout_s: int = 240) -> dict[str, Any]:
    deadline = time.monotonic() + timeout_s
    while not op.get("done"):
        if time.monotonic() > deadline:
            raise StillPending(tr("Google non ha ancora risposto alla richiesta, riprova tra un minuto",
                                  "Google has not answered the request yet, try again in a minute"))
        time.sleep(4)
        try:
            op = api(op["name"])
        except (requests.RequestException, TransportError):
            continue  # a network hiccup says nothing about the request: ask again
        except ApiError as exc:
            if exc.status != 429 and exc.status < 500:
                raise
    if op.get("error"):
        raise ApiError(0, op["error"].get("message") or json.dumps(op["error"]))
    return op


def _still_open(name: str) -> bool:
    try:
        return not api(name).get("done")
    except ApiError as exc:
        if exc.status != 404:
            raise
        return False  # forgotten by Google: it ended long ago


def read_state() -> dict[str, Any] | None:
    return load_json(STATE_FILE, None)


def write_state(info: dict[str, Any]) -> None:
    save_json(STATE_FILE, {k: v for k, v in info.items() if k != "token"})


def clear_state() -> None:
    remove_file(STATE_FILE)


def gpu_id_of(info: dict[str, Any]) -> str:
    for gid, g in GPUS.items():
        if (g["accelerator"], g["shape"]) == (info.get("accelerator"), info.get("shape")):
            return gid
    return info.get("accelerator", "?")


def _is_ours(name: str) -> bool:
    return name.startswith(tuple(f"runtimes/{p}" for p in CONFIG["adopt_prefixes"]))


def reconcile() -> dict[str, Any] | None:
    """Match local state with the server, adopting a runtime of ours left running."""
    live = {r.get("name", ""): r for r in list_runtimes()}
    info = read_state()
    if info:
        if f"runtimes/{info['runtimeId']}" in live:
            return info
        if info.get("op") and _still_open(info["op"]):
            raise RuntimeError(tr("Google sta ancora assegnando la GPU precedente, riprova tra un minuto",
                                  "Google is still allocating the previous GPU, try again in a minute"))
        clear_state()
    for name, rt in live.items():
        if _is_ours(name):
            spec = rt.get("runtimeSpec") or {}
            try:
                started = datetime.datetime.fromisoformat(rt["createTime"].replace("Z", "+00:00")).timestamp()
            except (KeyError, ValueError):
                started = time.time()
            info = {"runtimeId": name.split("/", 1)[1], "runtimeName": name, "startedAt": started,
                    "accelerator": spec.get("accelerator"), "shape": spec.get("shape")}
            write_state(info)
            return info
    if live:
        raise ForeignSession(tr(
            "Su questo account è già attiva una sessione Colab aperta altrove, chiudila da colab.research.google.com",
            "This account already has a Colab session opened elsewhere, close it from colab.research.google.com"))
    return None


def _taken(exc: Exception) -> bool:
    """Google has no such GPU to give right now. Any other refusal would not change by asking again."""
    return bool(re.search(r"resource_exhausted|unavailable|HTTP (429|503)", str(exc), re.IGNORECASE))


def _allocate(gid: str, spec: Any) -> dict[str, Any]:
    """Ask Google for one GPU and wait for the answer."""
    gpu, uid = GPUS[gid], str(uuid.uuid4())
    rid = CONFIG["runtime_prefix"] + uid[:8]
    info: dict[str, Any] = {"runtimeId": rid, "requestId": uid, "runtimeName": f"runtimes/{rid}", "accelerator": gpu["accelerator"],
                            "shape": gpu["shape"], "startedAt": time.time()}
    write_state(info)
    ASKED[info["runtimeName"]] = time.time()
    op = api("runtimes", "POST", params={"runtimeId": rid, "requestId": uid}, json={"runtimeSpec": spec})
    info["op"] = op["name"]
    write_state(info)
    _wait_operation(op)
    info["startedAt"] = time.time()  # waiting costs nothing, the ride starts now
    write_state(info)
    return info


def start_runtime(choices: list[str], log: Callable[[str], None], progress: Callable[[str, str], None] = lambda gid, state: None,
                  wanted: Callable[[], bool] = lambda: True) -> dict[str, Any]:
    """Request the first available GPU among ``choices``, never anything else.

    When all of them are taken it keeps asking for SEARCH_S seconds, as long as ``wanted()`` is true.
    """
    existing = reconcile()
    if existing:
        log(tr("Riuso la GPU già accesa", "Reusing the GPU that is already on"))
        return existing
    eligible = eligible_gpus()
    queue = []
    for gid in choices:
        if gid in eligible:
            queue.append(gid)
        else:
            log(f"{GPUS[gid]['name']}: " + tr("non abilitata su questo account", "not enabled on this account"))
            progress(gid, "no")
    deadline = time.monotonic() + SEARCH_S
    while queue:
        for gid in list(queue):
            if not wanted():
                raise Cancelled
            name = GPUS[gid]["name"]
            log(tr(f"Chiedo una {name} da {GPUS[gid]['vram']} GB", f"Requesting a {name} with {GPUS[gid]['vram']} GB"))
            progress(gid, "asking")
            t0 = time.monotonic()
            try:
                info = _allocate(gid, eligible[gid])
                log(tr(f"{name} assegnata in {time.monotonic() - t0:.0f} secondi", f"{name} allocated in {time.monotonic() - t0:.0f} seconds"))
                return info
            except (StillPending, requests.RequestException):
                raise  # the GPU may still arrive: asking for another one could turn two on
            except Exception as exc:
                # Never move on while a runtime may be alive and billing.
                state = read_state() or {}
                if any(r.get("name") == state.get("runtimeName") for r in list_runtimes()):
                    raise
                clear_state()
                if _taken(exc):
                    log(tr(f"{name}: nessuna libera", f"{name}: none is free"))
                    progress(gid, "busy")
                else:
                    log(f"{name}: {str(exc)[:200]}")
                    progress(gid, "no")
                    queue.remove(gid)
        if not queue:
            break
        if time.monotonic() + PAUSE_S >= deadline:
            raise AllBusy
        log(tr(f"Nessuna GPU libera, riprovo tra {PAUSE_S} secondi", f"No GPU is free, trying again in {PAUSE_S} seconds"))
        progress("", "pause")
        resume = time.monotonic() + PAUSE_S
        while wanted() and time.monotonic() < resume:
            time.sleep(0.5)
    raise RuntimeError(tr("Google non ha concesso la GPU richiesta: il motivo è nel registro, prova a sceglierne un'altra",
                          "Google refused the requested GPU: the reason is in the log, try picking another one"))


def stop_runtime() -> int:
    """Delete our runtimes, verify on the server, return how many others remain."""
    info = read_state()
    own = f"runtimes/{info['runtimeId']}" if info else None
    live = [r.get("name", "") for r in list_runtimes()]
    if info and own not in live:
        if info.get("op"):
            try:  # a request still open would deliver the GPU after the shutdown
                _wait_operation({"name": info["op"]}, timeout_s=120)
            except ApiError as exc:
                if exc.status not in (0, 404):
                    raise  # Google did not say how it ended: the GPU may still come
        live = [r.get("name", "") for r in list_runtimes()]
        if own not in live and not is_gone(info):
            live.append(own)  # the list can be incomplete
    targets = [n for n in live if n == own or _is_ours(n)]
    for name in targets:
        _delete(name)
    remaining = [r.get("name") for r in list_runtimes()]
    if any(n in remaining for n in targets):
        raise RuntimeError(tr("Google elenca ancora la GPU dopo lo spegnimento, riprova",
                              "Google still lists the GPU after shutdown, try again"))
    clear_state()
    return len(remaining)


# ---------------------------------------------------------------- remote code

def _mcp_call(name: str, **arguments: Any) -> dict[str, Any]:
    r = auth.session().post(MCP_URL, timeout=320, headers={"Accept": "application/json, text/event-stream"}, json={
        "jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": name, "arguments": arguments}})
    if not r.ok:
        raise ApiError(r.status_code, f"HTTP {r.status_code}: {r.text[:200]}")
    reply = None
    if r.text.lstrip().startswith("{"):
        reply = r.json()
    else:
        for line in reversed(r.text.splitlines()):
            if line.startswith("data:") and line[5:].strip().startswith("{"):
                item = json.loads(line[5:])
                if "id" in item:
                    reply = item
                    break
    if reply is None:
        raise ApiError(0, "Unexpected reply from Colab")
    if "error" in reply:
        raise ApiError(0, str(reply["error"])[:500])
    text = reply["result"]["content"][0]["text"]
    if reply["result"].get("isError"):
        raise ApiError(0, text[:600])
    return json.loads(text)


def exec_remote(code: str, info: dict[str, Any]) -> str:
    if not info.get("mcpSession"):
        info["mcpSession"] = _mcp_call("create_session", parent=f"runtimes/{info['runtimeId']}")["name"]
        if (read_state() or {}).get("runtimeId") == info["runtimeId"]:  # it may have been turned off meanwhile
            write_state(info)
    res = _mcp_call("execute_code", session=info["mcpSession"], code=code)
    if res.get("executionError"):
        err = res["executionError"]
        raise ApiError(0, f"{err.get('name')}: {err.get('value')}")
    return res.get("stdout", "")


# ------------------------------------------------------------------------ ssh

def ssh_exe() -> str | None:
    if os.name == "nt":  # prefer the system client over the one bundled with Git
        system = pathlib.Path(os.environ.get("SystemRoot", r"C:\Windows")) / "System32" / "OpenSSH" / "ssh.exe"
        if system.exists():
            return str(system)
    return shutil.which("ssh")


def ssh_key() -> pathlib.Path | None:
    """The key made for this app. A personal key is used only when the configuration names it."""
    chosen = [pathlib.Path(CONFIG["ssh_key"]).expanduser()] if CONFIG["ssh_key"] else []
    return next((k for k in [*chosen, APP_KEY] if k.exists() and k.with_name(k.name + ".pub").exists()), None)


def create_ssh_key() -> None:
    """Create a key used only by this app. Never overwrites an existing one."""
    keygen = shutil.which("ssh-keygen") or str(pathlib.Path(ssh_exe() or "ssh").with_name("ssh-keygen"))

    def run(*args: str) -> str:
        return subprocess.run([keygen, *args, "-f", str(APP_KEY)], check=True, stdin=subprocess.DEVNULL, capture_output=True,
                              text=True, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0)).stdout

    APP_KEY.parent.mkdir(mode=0o700, exist_ok=True)
    try:
        if APP_KEY.exists():  # only the public half is missing: it can be computed again
            APP_KEY.with_name(APP_KEY.name + ".pub").write_text(run("-y"), encoding="utf-8")
        else:
            run("-q", "-t", "ed25519", "-N", "", "-C", "gpu-taxi-cloud")
    except (OSError, subprocess.CalledProcessError) as exc:
        raise RuntimeError(tr(f"Non riesco a preparare la chiave SSH dell'app: elimina {APP_KEY} e riprova",
                              f"The app's SSH key could not be prepared: delete {APP_KEY} and try again")) from exc


def ssh_proxy_stdio(runtime_id: str, key_path: str | None = None) -> int:
    """OpenSSH ProxyCommand: stdio <-> the official /colab/ssh WebSocket."""
    key = pathlib.Path(key_path) if key_path else ssh_key()
    if key is None:
        raise RuntimeError("No SSH key")
    conn = api(f"runtimes/{runtime_id}").get("connectionInfo") or {}
    if not conn.get("url") or not conn.get("token"):
        raise RuntimeError("Runtime connectionInfo missing url or token")
    agent = COLAB_CLIENT_AGENT_HEADER
    query = urllib.parse.urlencode([("colab-runtime-proxy-token", conn["token"]),
                                    ("colab-client-agent", agent["value"]), ("colab-client-agent", "ssh-mode-proxy")])
    ws = websocket.WebSocket()
    try:
        ws.connect(f"wss://{urllib.parse.urlparse(conn['url']).netloc}/colab/ssh?{query}",
                   header=[f"X-Colab-Ssh-Pubkey: {key.with_name(key.name + '.pub').read_text(encoding='utf-8').strip()}",
                           f"{agent['key']}: {agent['value']}"],
                   suppress_origin=True, timeout=20)
    except websocket.WebSocketBadStatusException as exc:  # one readable line for ssh.log
        body = (exc.resp_body or b"").decode("utf-8", "replace") if isinstance(exc.resp_body, bytes) else str(exc.resp_body or "")
        print(f"Colab refused the connection: HTTP {exc.status_code} {body.strip()[:200]}", file=sys.stderr, flush=True)
        return 1
    except (websocket.WebSocketException, OSError, ValueError) as exc:
        # The address holds a temporary token: whatever follows the question mark stays out of the log.
        print(f"Colab connection failed: {type(exc).__name__} " + re.sub(r"\?\S*", "", str(exc))[:200], file=sys.stderr, flush=True)
        return 1
    # The connect timeout would also apply to reads and cut long prompt processing.
    ws.settimeout(None)
    stdin_fd = sys.stdin.buffer.fileno()

    def pump_in() -> None:
        try:
            while chunk := os.read(stdin_fd, 32768):
                ws.send_binary(chunk)
        except Exception:
            pass
        finally:
            ws.close()

    threading.Thread(target=pump_in, daemon=True).start()
    try:
        while True:
            opcode, frame = ws.recv_data(control_frame=True)
            if opcode == websocket.ABNF.OPCODE_CLOSE:
                break
            if opcode in (websocket.ABNF.OPCODE_BINARY, websocket.ABNF.OPCODE_TEXT):
                sys.stdout.buffer.write(frame)
                sys.stdout.buffer.flush()
    except Exception:
        pass
    return 0


def proxy_command(*parts: str) -> str:
    """One line for ssh, which gives it to the shell after replacing its own % codes."""
    quote = (lambda text: f'"{text}"') if os.name == "nt" else shlex.quote  # a Windows path cannot hold a double quote
    return " ".join(quote(p) for p in parts).replace("%", "%%")


def tunnel_command(runtime_id: str, local_port: int, remote_port: int) -> list[str]:
    if not re.fullmatch(r"[A-Za-z0-9_-]+", runtime_id):
        raise ValueError("runtime id")
    ssh, key = ssh_exe(), ssh_key()
    if not ssh or not key:
        raise RuntimeError(tr("Manca OpenSSH o la chiave SSH, apri la configurazione",
                              "OpenSSH or the SSH key is missing, open setup"))
    py = pathlib.Path(sys.executable)
    if py.name.lower() == "pythonw.exe":  # the proxy needs real stdin/stdout
        py = py.with_name("python.exe")
    script = (ROOT / "taxi.py").as_posix()
    # The key travels with the command: files updated while the app runs must not change it halfway.
    proxy = proxy_command(py.as_posix(), "-X", "utf8", script, "ssh-proxy", runtime_id, key.as_posix())
    # Personal SSH settings are ignored: agent or port forwarding set there would also reach the Colab computer.
    cmd = [ssh, "-F", os.devnull, "-N", "-L", f"127.0.0.1:{local_port}:127.0.0.1:{remote_port}", "-o", f"ProxyCommand={proxy}"]
    for opt in SSH_ARGS:
        cmd += ["-o", opt]
    return cmd + ["-i", str(key), "root@colab-runtime"]


# --------------------------------------------------------------- llama-server

def recommended_ngl(accelerator: str | None, spec: dict[str, Any]) -> int:
    vram = spec.get("vram_gb")
    if accelerator != "T4" or (vram is not None and vram <= 12.5):
        return 99
    return 26 if "iq3" in str(spec.get("quant", "")).lower() else 28


def launch_code(spec: dict[str, Any], ctx: int, ngl: int, port: int) -> str:
    """Python code that starts the download and llama-server on the VM, detached."""
    lines = ["pids=''"]
    # One folder per revision: different repositories may use the same file name.
    folder = f"/content/models/{spec['rev'][:16]}"
    lines.append(f"mkdir -p {folder}")
    names = [pathlib.PurePosixPath(f).name for f in spec["files"]]
    for rel, name in zip(spec["files"], names):
        url = f"https://huggingface.co/{spec['repo']}/resolve/{spec['rev']}/{rel}"
        # A leftover .aria2 file means the previous download did not finish.
        lines.append(f"""if [ ! -f "{folder}/{name}" ] || [ -f "{folder}/{name}.aria2" ]; then
  echo "[dl] {name}"
  if command -v aria2c >/dev/null 2>&1; then
    aria2c -x 8 -s 8 -k 8M --continue=true --summary-interval=0 --console-log-level=warn -d {folder} -o "{name}" "{url}" &
  else
    (curl -fsSL --retry 3 -C - "{url}" -o "{folder}/{name}.part" && mv "{folder}/{name}.part" "{folder}/{name}") &
  fi
  pids="$pids $!"
else
  echo "[dl] cached {name}"
fi""")
    lines.append('for p in $pids; do wait "$p"; done')
    # Parts kept in system RAM are otherwise paged in from disk during the first answers.
    lines += [f'cat "{folder}/{name}" >/dev/null' for name in names]
    download = "\n".join(lines)
    model_flag = f'-m "{folder}/{names[0]}"'
    script = f"""set -eu
trap 'code=$?; [ "$code" -eq 0 ] || echo "[taxi-fail] exit code $code"' EXIT
cd /content
# Stop the previous model first, or it would keep answering during the switch.
pkill -x llama-server || true
# The engine unpacks in the background while the model downloads.
engine() {{
  [ ! -f /content/llama-server-ready ] || return 0
  curl -fsSL --retry 3 "{LLAMA_BIN_URL}" -o llama.tar.gz & a=$!
  curl -fsSL --retry 3 "{LLAMA_CUDA_URL}" -o cuda.tar.gz & b=$!
  wait "$a" && echo "{LLAMA_BIN_SHA256}  llama.tar.gz" | sha256sum -c && tar xf llama.tar.gz || return 1
  wait "$b" && echo "{LLAMA_CUDA_SHA256}  cuda.tar.gz" | sha256sum -c && tar xf cuda.tar.gz || return 1
  touch /content/llama-server-ready
}}
engine & engine_pid=$!
if ! command -v aria2c >/dev/null 2>&1; then
  (apt-get install -y -qq aria2 || {{ apt-get update -qq && apt-get install -y -qq aria2; }}) >/dev/null 2>&1 || true
fi
{download}
wait "$engine_pid"
bin=$(dirname "$(find /content -name llama-server -type f | head -1)")
export LD_LIBRARY_PATH="$(find /content -name 'libcu*.so*' -printf '%h\\n' | sort -u | paste -sd:):/usr/local/nvidia/lib64:/usr/lib64-nvidia:${{LD_LIBRARY_PATH:-}}"
export LD_LIBRARY_PATH="$bin:/usr/local/cuda/lib64:${{LD_LIBRARY_PATH:-}}"
"$bin/llama-server" --list-devices 2>&1 | grep -i 'CUDA'
echo "[srv] loading"
nohup "$bin/llama-server" {model_flag} --alias "{spec['alias']}" --jinja --no-warmup --metrics \\
  -ngl {ngl} -fa on -c {ctx} -np 1 --host 127.0.0.1 --port {port} >/content/llama_server.log 2>&1 &
pid=$!
while ! curl -sf "http://127.0.0.1:{port}/health" >/dev/null 2>&1; do
  if ! kill -0 "$pid" 2>/dev/null; then
    tail -n 12 /content/llama_server.log || true
    echo "[srv] llama-server exited"
    exit 1
  fi
  sleep 1
done
echo "[srv] ready"
"""
    # A script left over from a failed start would keep downloading and then take the port: end its whole group first.
    return ("import os, pathlib, signal, subprocess\n"
            "pid = pathlib.Path('/content/start_llama.pid')\n"
            "try:\n    os.killpg(int(pid.read_text()), signal.SIGKILL)\nexcept (OSError, ValueError):\n    pass\n"
            f"pathlib.Path('/content/start_llama.sh').write_text({script!r})\n"
            "log = open('/content/start_llama.log', 'w')\n"
            "job = subprocess.Popen(['bash', '/content/start_llama.sh'], stdout=log, stderr=log, start_new_session=True)\n"
            "pid.write_text(str(job.pid))\n")


def remote_metrics(info: dict[str, Any], port: int) -> str:
    """llama-server's counters, read through Colab's API: they are reachable even when the tunnel is not."""
    return exec_remote(f"import urllib.request as u; print(u.urlopen('http://127.0.0.1:{port}/metrics', timeout=8).read().decode())", info)


# The brackets keep the search from finding its own command line.
LOG_COMMAND = ("tail -n 20 /content/start_llama.log; command -v pgrep >/dev/null && "
               "! pgrep -f 'start_llam[a][.]sh|llama-serve[r]' >/dev/null && echo '[taxi-none]'")


def remote_log(info: dict[str, Any]) -> str:
    """Last lines of the start script, plus [taxi-none] when neither it nor llama-server is running."""
    return exec_remote(f"import subprocess; print(subprocess.getoutput({LOG_COMMAND!r}))", info)


def remote_gpu(info: dict[str, Any]) -> dict[str, Any] | None:
    out = exec_remote("import subprocess; print(subprocess.getoutput('nvidia-smi --query-gpu=name,memory.total,"
                      "memory.used --format=csv,noheader,nounits'))", info).strip()
    parts = [p.strip() for p in out.splitlines()[-1].split(",")] if out else []
    return {"name": parts[0], "total_mb": int(parts[1]), "used_mb": int(parts[2])} if len(parts) == 3 else None


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(prog="taxi.py")
    sub = parser.add_subparsers(dest="cmd", required=True)
    sub.add_parser("status", help="balance and active runtimes")
    sub.add_parser("stop", help="turn off the GPU and verify")
    proxy = sub.add_parser("ssh-proxy", help="internal, used by ssh")
    proxy.add_argument("runtime_id")
    proxy.add_argument("key", nargs="?")
    args = parser.parse_args(argv)
    if args.cmd == "ssh-proxy":
        return ssh_proxy_stdio(args.runtime_id, args.key)
    if args.cmd == "stop":
        print(json.dumps({"remaining_runtimes": stop_runtime()}))
    print(json.dumps({"compute_units": ccu_info(), "runtimes": [
        {"name": r.get("name"), "spec": r.get("runtimeSpec")} for r in list_runtimes()]}, indent=2))
    return 0
