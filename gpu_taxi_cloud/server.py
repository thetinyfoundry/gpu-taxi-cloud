"""Local dashboard (panel_port) and OpenAI-compatible proxy (llm_port).

client -> 127.0.0.1:llm_port -> 127.0.0.1:tunnel_port -> SSH -> llama-server on Colab

Both servers listen on the loopback interface only. The proxy keeps one fixed
address for every client and tracks real activity for the auto-shutdown.
"""

from __future__ import annotations

import functools
import html
import http.client
import json
import os
import pathlib
import platform
import re
import socket
import subprocess
import threading
import time
import urllib.parse
import urllib.request
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any

import requests
import websocket
from google.auth.exceptions import RefreshError, TransportError

from . import COFFEE, __version__, auth, colab, desktop, project
from .config import (CONFIG, DATA_DIR, HISTORY_FILE, PACKAGE_DIR, PROJECT_RE, RATES_FILE, ROOT, SETTINGS_FILE, SSH_LOG,
                     language, load_json, save_json, tr, update_config)
from .folders import model_folders
from .github import GitHub
from .models import discover_catalog, hf_search, hf_versions, pin, remember, resolve

HOST = "127.0.0.1"
REMOTE_PORT = 8081
FAST_ORDER = ["A100", "G4", "L4"]
CTX_CHOICES = [8192, 16384, 32768, 65536, 131072]
SPEND_CHOICES = [0, 5, 10, 25, 50, 100]  # units for one ride, 0 means no limit
# A GPU left on after a failed start serves nobody: turn it off after this long.
ERROR_GRACE_MIN = 10
RETRY_STOP_S = 30  # after a shutdown that Google did not confirm, doubled each time up to ten minutes
PROJECT_WAIT_S = 300
LAUNCH_SETTLE_S = 4  # time for the VM to stop the previous model
FIRST_LOG_S = 15
TUNNEL_GRACE_S = 240  # a new VM may refuse the first connections
LOW_BALANCE_H = 0.5
TAKEN = "already-active-session"  # Colab accepts one SSH connection for each GPU
TAKEN_CHECK_S = 60
INFERENCE = ("/completions", "/completion", "/responses", "/embeddings", "/embedding", "/messages", "/infill", "/rerank")


def tunnel_url(path: str) -> str:
    return f"http://{HOST}:{CONFIG['tunnel_port']}{path}"


def fits(gpu_id: str, vram_gb: float | None) -> bool:
    """Weights plus about 1 GB of working space fit entirely in GPU memory."""
    return vram_gb is None or vram_gb + 1 <= colab.GPUS[gpu_id]["vram"]


def hiccup(exc: Exception) -> bool:
    """A problem of the moment: the network, a quota, or a busy server. The GPU is still working."""
    return (isinstance(exc, (requests.RequestException, TransportError)) or getattr(exc, "status", 0) >= 500
            or bool(re.search(r"quota|rate|429|unavailable|timed? ?out", str(exc), re.IGNORECASE)))


def port_free(port: int) -> bool:
    with socket.socket() as s:
        if os.name == "nt":
            s.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        try:
            s.bind((HOST, port))
            return True
        except OSError:
            return False


def explain(exc: Exception) -> str:
    """An error in plain words, with what to do next. The technical text stays in the log."""
    text, status = str(exc), getattr(exc, "status", None)
    if isinstance(exc, (ConnectionError, TimeoutError, socket.gaierror, requests.ConnectionError, requests.Timeout,
                        TransportError, websocket.WebSocketException)):
        return tr("Google non è raggiungibile: controlla la connessione a Internet e riprova",
                  "Google cannot be reached: check your internet connection and try again")
    if isinstance(exc, RefreshError):
        status = 401
    if status is None:
        return text  # written by this app, already clear
    if status == 429 or re.search(r"quota|429", text, re.IGNORECASE):
        return tr("Troppe richieste a Google in poco tempo: aspetta un minuto e riprova",
                  "Too many requests to Google in a short time: wait a minute and try again")
    if status == 401:
        return tr("L'accesso a Google non è più valido: esci dall'account nelle impostazioni e accedi di nuovo",
                  "Your Google sign-in is no longer valid: sign out in the settings and sign in again")
    if status == 403:
        return tr("Google non ha autorizzato la richiesta: ", "Google did not authorize the request: ") + text.removeprefix("HTTP 403: ")[:300]
    if status >= 500:
        return tr("Colab ha un problema temporaneo: riprova tra qualche minuto", "Colab has a temporary problem: try again in a few minutes")
    return tr("Colab ha risposto con un errore: riprova, il dettaglio è nel registro",
              "Colab answered with an error: try again, the details are in the log")


class App:
    def __init__(self) -> None:
        self.lock = threading.RLock()
        self.phase = "idle"  # idle | starting | ready | stopping | error
        self.step = ""  # gpu | download | load
        self.error: str | None = None
        self.notice: str | None = None
        self.again: str | None = None  # what the retry button does: start | busy | stop
        self.search: dict[str, Any] | None = None  # GPUs being asked for, until one arrives
        self.logs: list[str] = []
        saved = load_json(SETTINGS_FILE, {})
        gpu = saved.get("gpu") or {"PRO_BEST": "auto-fast"}.get(saved.get("preset", ""), saved.get("preset"))
        self.gpu = gpu if gpu in (*colab.GPUS, "auto-fast", "auto-cheap") else "auto-cheap"
        self.model_id = saved.get("model_id", "")
        self.ctx = saved.get("ctx") if saved.get("ctx") in CTX_CHOICES else 16384
        self.idle_min = int(saved.get("idle_timeout_min", 30))
        self.spend_max = saved.get("spend_max") if saved.get("spend_max") in SPEND_CHOICES else 0
        self.github = GitHub()
        self.history: list[dict[str, Any]] = load_json(HISTORY_FILE, [])
        self.rates: dict[str, float] = load_json(RATES_FILE, {})
        self.scan_models()
        if not any(m["id"] == self.model_id for m in self.catalog):
            self.model_id = self.catalog[0]["id"] if self.catalog else ""
        self.account = ""
        self.ccu: dict[str, Any] = {}
        self.setup: dict[str, Any] = {"checked": False, "ok": False, "items": []}
        self.eligible: list[str] | None = None
        self.client_up = False
        self.client_desktop = bool(desktop.find())
        self.client_seen = 0.0  # last time a chat app asked for the model list
        self.busy = ""  # setup step running right now
        self.gpu_hw: dict[str, Any] | None = None
        self.active_model: str | None = None
        self.active_model_id: str | None = None
        self.tunnel: subprocess.Popen[bytes] | None = None
        self.tunnel_ok = False
        self.worker: threading.Thread | None = None
        self.last_activity = self.started_at = time.time()
        self.open_requests = 0
        self.reset_ride()
        self.start_balance: float | None = None
        self.last_ui = 0.0
        self.missed = 0  # times in a row Google did not list our GPU
        self.counted = ""  # llama-server's own token counters, seen last time
        self.warned = False  # the low balance notice appears once per ride
        self.ssh_said = ""
        self.dropped = False
        self.stop_reason = "manual"
        self.stop_tries, self.stop_again = 0, 0.0  # when a shutdown that failed is tried again by itself
        self._refresh_now = threading.Event()

    def reset_ride(self) -> None:
        """Counters shown while a GPU is on. They restart with every new GPU."""
        self.requests = 0
        self.speed: float | None = None  # last complete answer
        self.live: float | None = None  # answer being written right now
        self.answers: list[dict[str, Any]] = []
        self.written = self.read = 0
        self.writing_s = 0.0
        self.warned = False

    def add_answer(self, tokens: int, read: int, speed: float) -> None:
        with self.lock:
            self.speed = round(speed, 1)
            self.written += tokens
            self.read += read
            self.writing_s += tokens / speed
            self.answers = (self.answers + [{"tokens": tokens, "speed": self.speed}])[-40:]

    def average_speed(self) -> float | None:
        return round(self.written / self.writing_s, 1) if self.writing_s else None

    def scan_models(self) -> None:
        """Models can arrive at any time from Unsloth or LM Studio: scanned again when the list opens."""
        self.folders = model_folders()
        found = discover_catalog(self.folders)
        ids = {m["id"] for m in found}
        self.catalog = found + [m for m in getattr(self, "catalog", []) if m["group"] == "search" and m["id"] not in ids]

    def begin(self) -> None:
        threading.Thread(target=self._startup, daemon=True).start()
        threading.Thread(target=self._fast_loop, daemon=True).start()

    def log(self, msg: str) -> None:
        line = f"{time.strftime('%H:%M:%S')}  {msg}"
        with self.lock:
            self.logs = (self.logs + [line])[-250:]
        print(line, flush=True)

    def save_settings(self) -> None:
        save_json(SETTINGS_FILE, {"model_id": self.model_id, "ctx": self.ctx, "gpu": self.gpu, "idle_timeout_min": self.idle_min,
                                  "spend_max": self.spend_max})

    # ------------------------------------------------------------- background

    def _startup(self) -> None:
        self.check_setup()
        self._slow_loop()

    def _reconnect(self) -> None:
        """A GPU of ours may be on already. Runs after every good check: a late sign-in must find it too."""
        if self.phase != "idle":
            return
        try:
            info = colab.reconcile()
            if not info:
                return
            with self.lock:
                if self.phase != "idle":
                    return
                self.phase, self.step, self.notice = "starting", "load", None
                self.start_balance, self.started_at = None, time.time()
            self.log(tr("Trovata una GPU già accesa, mi ricollego", "Found a GPU already on, reconnecting"))
            self._guard(lambda: self._wait_ready(info, None))
        except colab.ForeignSession as exc:
            self.notice = str(exc)
        except Exception as exc:
            with self.lock:
                if self.phase == "idle":
                    self.fail(exc, again="start" if colab.read_state() else None)

    def _slow_loop(self) -> None:
        """Balance and session list from Google, rarely when nobody is watching."""
        while True:
            self.github.update()
            busy = self.phase != "idle"
            self._refresh_now.wait(45 if busy or colab.ASKED or colab.read_state() else 180)
            forced = self._refresh_now.is_set()
            self._refresh_now.clear()
            self._late_gpus()
            if not self.busy and colab.read_state() and (self.phase == "idle" or self.phase == "ready" and not self.setup["ok"]):
                self.check_setup()  # a GPU is on and Google could not be reached before: it must not be forgotten
            if not (self.setup["ok"] or busy) or not (forced or busy or time.time() - self.last_ui < 60):
                continue
            self.refresh_balance()
            if self.phase == "ready":
                self._check_runtime_alive()

    def _late_gpus(self) -> None:
        if self.phase == "stopping":
            return
        try:
            for name in colab.delete_late():
                self.log(tr(f"Arrivata in ritardo una GPU che non serviva più, l'ho spenta: {name}",
                            f"A GPU no longer needed arrived late, turned off: {name}"))
        except Exception:
            pass  # asked again at the next round

    def _check_runtime_alive(self) -> None:
        info = colab.read_state()
        try:
            alive = info and any(r.get("name") == f"runtimes/{info['runtimeId']}" for r in colab.list_runtimes())
            # An incomplete list is not a proof either: ask for this very GPU before calling it gone.
            if info and not alive:
                self.missed += 1
                if self.missed < 4 and not colab.is_gone(info):
                    return
        except Exception:
            return  # network hiccup, not a proof that the GPU is gone
        self.missed = 0
        if alive:
            try:
                self.gpu_hw = colab.remote_gpu(info) or self.gpu_hw
            except Exception:
                pass
            return
        with self.lock:
            if self.phase != "ready":
                return
            self.phase = "stopping"
        why = tr("Google ha chiuso la sessione, la GPU è spenta e non consuma", "Google closed the session, the GPU is off and not billing")
        if self.ccu.get("balance", 1) <= 0.01:
            why = tr("Le unità di calcolo sono finite: Google ha chiuso la sessione e la GPU è spenta",
                     "Your compute units ran out: Google closed the session and the GPU is off")
        self._finish_session(info, "colab", why)

    def _fast_loop(self) -> None:
        """Tunnel health, tunnel repair, client detection, auto-shutdown."""
        tick = 0
        while True:
            time.sleep(3)
            tick += 1
            try:
                if self.phase == "ready":
                    self.tunnel_ok = self._healthy()
                    if self.tunnel_ok:
                        self.dropped = False
                    if self.tunnel_ok and tick % 5 == 0:
                        self._notice_other_users()
                    if not self.tunnel_ok and (self.tunnel is None or self.tunnel.poll() is not None):
                        if self.dropped:
                            self._log_ssh()
                        else:
                            self.dropped, self.ssh_said = True, ""
                            self.log(tr("Collegamento caduto, lo riapro", "Connection dropped, reopening it"))
                        self._open_tunnel(colab.read_state() or {})
                if tick % 5 == 1 and CONFIG["client_url"]:
                    self.client_up = self._client_listening()
                self._auto_shutdown()
            except Exception as exc:
                self.log(str(exc)[:200])

    def _auto_shutdown(self) -> None:
        if self.phase == "error" and self.stop_again:
            if time.time() >= self.stop_again:
                self.stop(self.stop_reason)
            return
        with self.lock:
            if self.open_requests:
                self.last_activity = time.time()
            limit = self.idle_min if self.phase == "ready" else 0
            if self.phase == "error" and colab.read_state():
                limit = ERROR_GRACE_MIN
            expired = limit > 0 and time.time() - self.last_activity >= limit * 60
            spent = self._spent() if self.phase in ("starting", "ready", "error") and not self.search else 0
        if not expired and self.spend_max and spent >= self.spend_max:
            self.log(tr(f"Raggiunto il limite di {self.spend_max} unità, spengo la GPU", f"Reached the limit of {self.spend_max} units, turning the GPU off"))
            return self.stop("limit")
        if expired and not self.tunnel_ok and self._used_elsewhere(colab.read_state()):
            return
        if expired:
            self.log(tr(f"Nessuna attività da {limit} minuti, spengo la GPU", f"No activity for {limit} minutes, turning the GPU off"))
            self.stop("idle")

    def _spent(self) -> float:
        """Units used by the GPU that is on, from its time and rate."""
        info = colab.read_state()
        if not info:
            return 0.0
        gid = colab.gpu_id_of(info)
        rate = self.rate_of(gid)[0] if gid in colab.GPUS else self.ccu.get("rate", 0)
        return (time.time() - float(info["startedAt"])) / 3600 * rate

    def _notice_other_users(self) -> None:
        """The same GPU can be in use from another computer: llama-server's own counters tell."""
        try:
            with urllib.request.urlopen(tunnel_url("/metrics"), timeout=8) as r:
                text = r.read().decode("utf-8", "replace")
        except (OSError, http.client.HTTPException):
            return  # a GPU turned on by an older version has no counters
        self._note_activity(text)

    def _used_elsewhere(self, info: dict[str, Any] | None) -> bool:
        """Without a tunnel of our own, ask Colab whether the model answered to somebody since the last look."""
        try:
            return bool(info) and bool(self.counted) and self._note_activity(colab.remote_metrics(info, REMOTE_PORT))
        except Exception:
            return False

    def _note_activity(self, text: str) -> bool:
        now = " ".join(re.findall(r"^llamacpp:(?:prompt_tokens_total|tokens_predicted_total|requests_processing) \S+", text, re.MULTILINE))
        if now != self.counted or re.search(r"requests_processing [1-9]", now):
            self.counted, self.last_activity = now, time.time()
            return True
        return False

    def _client_listening(self) -> bool:
        u = urllib.parse.urlparse(CONFIG["client_url"])
        try:
            socket.create_connection((u.hostname or HOST, u.port or 80), timeout=1).close()
            return True
        except OSError:
            return False

    def refresh_balance(self) -> None:
        try:
            self.ccu = colab.ccu_info()
            info = colab.read_state()
            if self.phase == "ready" and self.ccu["rate"] > 0 and not self.warned and self.ccu["balance"] / self.ccu["rate"] < LOW_BALANCE_H:
                left = max(1, int(self.ccu["balance"] / self.ccu["rate"] * 60))
                self.warned = True
                self.notice = tr(f"Il saldo basta per circa {left} minuti, poi Google chiude la sessione",
                                 f"Your balance lasts about {left} more minutes, then Google closes the session")
            if info and self.ccu["sessions"] == 1 and self.ccu["rate"] > 0:
                gid = colab.gpu_id_of(info)
                if gid in colab.GPUS and self.rates.get(gid) != self.ccu["rate"]:
                    self.rates[gid] = self.ccu["rate"]
                    save_json(RATES_FILE, self.rates)
        except Exception as exc:
            self.log(tr("Saldo non aggiornato: ", "Balance not updated: ") + str(exc)[:160])

    # ------------------------------------------------------------------ setup

    def check_setup(self) -> dict[str, Any]:
        """State of every requirement. Whatever needs no decision is done on the way."""
        items: list[dict[str, Any]] = []

        def add(key: str, ok: bool, detail: str = "") -> bool:
            items.append({"id": key, "ok": ok, "detail": detail})
            return ok

        ready = False
        try:
            auth.credentials()
            self.account = auth.account_email()
            login = add("login", True, self.account)
        except Exception as exc:
            self.account = ""
            login = add("login", False, "" if isinstance(exc, auth.NotLoggedIn) else explain(exc)[:200])
        add("ssh", bool(colab.ssh_exe()))
        if login:
            try:
                if colab.ssh_exe() and not colab.ssh_key():
                    colab.create_ssh_key()
                if not CONFIG["quota_project"] and (found := project.find_ready()):
                    update_config(quota_project=found)
                if CONFIG["quota_project"]:
                    self.eligible = list(colab.eligible_gpus())
                    ready = True
                add("project", ready, CONFIG["quota_project"])
            except Exception as exc:
                add("project", False, self._project_problem(exc))
        else:
            add("project", False)
        if ready:
            try:
                self.ccu = colab.ccu_info()
                add("balance", self.ccu["balance"] > 0)
            except Exception as exc:
                add("balance", False, explain(exc)[:200])
        else:
            add("balance", False)
        self.setup = {"checked": True, "ok": all(i["ok"] for i in items), "items": items}
        if login and ready and self.phase == "idle":  # even with no balance to show: a GPU may be on
            threading.Thread(target=self._reconnect, daemon=True).start()
        return self.setup

    @staticmethod
    def _project_problem(exc: Exception) -> str:
        pid = CONFIG["quota_project"]
        if getattr(exc, "status", 0) != 403 or not pid:
            return explain(exc)[:300]
        if pid.startswith(project.PREFIX):
            return tr("Il progetto è creato, ma Google lo sta ancora attivando: aspetta qualche minuto, poi premi Riprova",
                      "The project is created, but Google is still activating it: wait a few minutes, then press Retry")
        return tr(f"Google non permette ancora di usare il progetto {pid}: riprova tra un minuto o scegline un altro",
                  f"Google does not allow the project {pid} yet: try again in a minute or pick another one")

    def run_setup(self, name: str, job: Any) -> None:
        """One setup job at a time, visible to the page while it runs."""
        with self.lock:
            if self.busy:
                raise RuntimeError(tr("Un momento, sto già lavorando", "One moment, already working"))
            self.busy = name
        try:
            job()
        finally:
            self.busy = ""

    def make_project(self) -> None:
        """Create a free project, turn Colab's API on and wait until it answers."""
        pid = CONFIG["quota_project"] or project.create()
        update_config(quota_project=pid)  # saved at once: a retry must not create a second one
        project.enable(pid)
        # A new project and its permissions take minutes to reach every Google server.
        deadline = time.monotonic() + (PROJECT_WAIT_S if pid.startswith(project.PREFIX) else 60)
        while time.monotonic() < deadline:
            try:
                colab.eligible_gpus()
                return
            except Exception:
                time.sleep(5)

    # ----------------------------------------------------------------- tunnel

    def _open_tunnel(self, info: dict[str, Any]) -> None:
        self._close_tunnel()
        if not port_free(CONFIG["tunnel_port"]):  # only this app uses it, so any other will do
            with socket.socket() as s:
                s.bind((HOST, 0))
                CONFIG["tunnel_port"] = s.getsockname()[1]
        cmd = colab.tunnel_command(info["runtimeId"], CONFIG["tunnel_port"], REMOTE_PORT)
        DATA_DIR.mkdir(parents=True, exist_ok=True)
        with open(SSH_LOG, "wb") as err:
            self.tunnel = subprocess.Popen(cmd, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=err,
                                           creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))

    def _log_ssh(self) -> str:
        """The reason given by ssh, once: it explains a blocked connection better than any guess."""
        try:
            text = SSH_LOG.read_text(encoding="utf-8", errors="replace").strip()
            said = tr("Questa GPU è già collegata a un altro computer: Colab ne accetta uno alla volta",
                      "This GPU is already connected to another computer: Colab accepts one at a time") if TAKEN in text else f"ssh: {text.splitlines()[-1][:300]}"
        except (OSError, IndexError):
            return ""
        if said != self.ssh_said:
            self.ssh_said = said
            self.log(said)
        return text

    def _close_tunnel(self) -> None:
        proc, self.tunnel, self.tunnel_ok = self.tunnel, None, False
        if proc and proc.poll() is None:
            proc.terminate()
            try:
                proc.wait(timeout=5)
            except subprocess.TimeoutExpired:
                proc.kill()

    def _healthy(self) -> bool:
        try:
            with urllib.request.urlopen(tunnel_url("/health"), timeout=8) as r:
                return json.load(r).get("status") == "ok"
        except Exception:
            return False

    def _served_alias(self) -> str | None:
        try:
            with urllib.request.urlopen(tunnel_url("/v1/models"), timeout=8) as r:
                return json.load(r)["data"][0]["id"]
        except Exception:
            return None

    # ---------------------------------------------------------------- session

    def _guard(self, job: Any) -> None:
        try:
            job()
        except colab.Cancelled:
            pass
        except colab.AllBusy:
            self._give_up()
        except Exception as exc:
            self.fail(exc)

    def fail(self, exc: Exception, again: str | None = "start") -> None:
        message = explain(exc)
        self.log(tr("Errore: ", "Error: ") + message)
        if str(exc) != message:
            self.log(str(exc)[:600])
        with self.lock:
            if self.phase == "stopping":
                return
            self.phase, self.step, self.error, self.again, self.search = "error", "", message, again, None
            self.last_activity = time.time()

    def _give_up(self) -> None:
        """No GPU was free for the whole search: nothing is broken and nothing was spent."""
        minutes = max(1, round((time.time() - self.started_at) / 60))
        msg = tr(f"Google non ha GPU libere in questo momento, ho riprovato per {minutes} min. Non hai speso nulla",
                 f"Google has no free GPU right now, I kept trying for {minutes} min. You spent nothing")
        with self.lock:
            if self.phase != "starting":
                return
            self.phase, self.step, self.notice, self.again, self.search = "idle", "", msg, "busy", None
        self.log(msg)

    def _progress(self, gid: str, state: str) -> None:
        """What the page shows while Google looks for a GPU."""
        with self.lock:
            if self.search is None:
                return
            self.search["resume"] = time.time() + colab.PAUSE_S if state == "pause" else None
            if gid:
                self.search["gpus"][gid] = state
            else:
                self.search["round"] += 1

    def candidates(self, gpu: str, spec: dict[str, Any]) -> list[str]:
        if gpu not in (*colab.GPUS, "auto-fast", "auto-cheap"):
            raise ValueError("gpu")
        vram = spec.get("vram_gb")
        if gpu == "T4-HM":
            if vram is not None and vram > 45:
                raise ValueError(tr("Questo modello non entra nella T4 nemmeno usando la RAM", "This model does not fit the T4 even using system RAM"))
            return [gpu]
        if gpu in colab.GPUS:
            if not fits(gpu, vram):
                raise ValueError(tr("Questo modello non entra nella GPU scelta", "This model does not fit the selected GPU"))
            return [gpu]
        if gpu == "auto-fast":
            pool = FAST_ORDER + ([] if fits("A100", vram) else ["A100-80"])
        else:
            # The T4 costs almost as much as the L4 and is far slower: only on explicit request
            pool = sorted((g for g in colab.GPUS if g != "T4-HM"), key=lambda g: self.rate_of(g)[0])
        pool = [g for g in pool if fits(g, vram) and (self.eligible is None or g in self.eligible)]
        if not pool:
            raise ValueError(tr("Nessuna GPU del tuo account regge questo modello", "No GPU on your account can hold this model"))
        return pool

    def rate_of(self, gid: str) -> tuple[float, bool]:
        if gid in self.rates:
            return self.rates[gid], True
        return colab.GPUS[gid]["rate"], colab.GPUS[gid]["rate_exact"]

    def start(self, req: dict[str, Any]) -> None:
        """Turn a GPU on, or load another model when one is already on."""
        ctx = int(req.get("ctx") or 16384)
        if ctx not in CTX_CHOICES:
            raise ValueError("ctx")
        spec = pin(resolve(str(req.get("model_id", "")), self.catalog))
        gpu = str(req.get("gpu", "auto-cheap"))
        with self.lock:
            if self.phase in ("starting", "stopping"):
                raise RuntimeError(tr("C'è già un'operazione in corso", "Another operation is in progress"))
            if not self.setup["ok"]:
                raise RuntimeError(tr("Completa prima la configurazione", "Complete the setup first"))
            info = colab.read_state()
            if info:
                self.candidates(colab.gpu_id_of(info), spec)
            choices = self.candidates(gpu, spec)
            self.phase, self.step = "starting", "download" if info else "gpu"
            self.error = self.notice = self.again = self.active_model = self.active_model_id = None
            self.stop_tries, self.stop_again = 0, 0.0
            self.search = None if info else {"gpus": dict.fromkeys(choices, "next"), "resume": None, "round": 1}
            self.tunnel_ok = False
            self.model_id, self.ctx, self.gpu = spec["id"], ctx, gpu
            self.last_activity = time.time()
            if not info:
                self.reset_ride()
                self.gpu_hw = None
            self.started_at = time.time()
        self.save_settings()
        spec["group"] = "library" if spec["group"] == "search" else spec["group"]
        remember(spec)
        self.worker = threading.Thread(target=lambda: self._guard(lambda: self._run(info, choices, spec, ctx)), daemon=True)
        self.worker.start()

    def _run(self, info: dict[str, Any] | None, choices: list[str], spec: dict[str, Any], ctx: int) -> None:
        if info and not (info := colab.reconcile()):
            with self.lock:
                self.step, self.search = "gpu", {"gpus": dict.fromkeys(choices, "next"), "resume": None, "round": 1}
        if not info:
            self.refresh_balance()
            if self.ccu.get("balance", 0) <= 0:
                raise RuntimeError(tr("Il saldo di unità di calcolo è zero: Colab consente questo uso solo con saldo positivo",
                                      "Your compute unit balance is zero: Colab allows this use only with a positive balance"))
            self.start_balance = self.ccu["balance"]
            info = colab.start_runtime(choices, self.log, self._progress, lambda: self.phase == "starting")
            self._refresh_now.set()
        if self.phase != "starting":
            return  # stopped by the user meanwhile
        self.step, self.search = "download", None
        if info.get("accelerator") == "T4":
            cap = 32768 if (spec.get("vram_gb") or 99) <= 10 else 8192
            if ctx > cap:
                ctx = cap
                self.log(tr(f"Contesto ridotto a {ctx} token per la memoria della T4", f"Context reduced to {ctx} tokens to fit the T4"))
        ngl = colab.recommended_ngl(info.get("accelerator"), spec)
        self.log(tr(f"Preparo {spec['alias']}", f"Preparing {spec['alias']}"))
        colab.exec_remote(colab.launch_code(spec, ctx, ngl, REMOTE_PORT), info)
        time.sleep(LAUNCH_SETTLE_S)
        self._wait_ready(info, spec)

    def _wait_ready(self, info: dict[str, Any], spec: dict[str, Any] | None) -> None:
        self._open_tunnel(info)
        deadline = time.monotonic() + 660 + 20 * ((spec or {}).get("size_gb") or 20)
        next_log, last_line = time.monotonic() + FIRST_LOG_S, ""
        opened = linked = time.monotonic()  # when this tunnel started, and when one last held
        self.ssh_said, looked, empty = "", 0.0, 0
        while True:
            if self.phase != "starting":
                return
            if self.tunnel is None or self.tunnel.poll() is not None:
                if TAKEN in self._log_ssh():
                    # Not an error: wait for our turn, and turn the GPU off only if nobody uses it.
                    linked = time.monotonic()
                    if spec is None:
                        self.step, deadline = "taken", time.monotonic() + 660
                        if time.monotonic() - looked > TAKEN_CHECK_S:
                            looked = time.monotonic()
                            if not self.counted:
                                self.counted, self.last_activity = "?", time.time()
                            self._used_elsewhere(info)
                        if self.idle_min and time.time() - self.last_activity > self.idle_min * 60:
                            self.log(tr(f"Nessuna attività da {self.idle_min} minuti, spengo la GPU", f"No activity for {self.idle_min} minutes, turning the GPU off"))
                            return self.stop("idle")
                if time.monotonic() - linked > TUNNEL_GRACE_S:
                    raise RuntimeError(tr("Il collegamento SSH con Colab non resta aperto: un antivirus, un firewall o la rete lo blocca. Prova un'altra rete, il dettaglio è nel registro",
                                          "The SSH connection to Colab does not stay open: an antivirus, a firewall or the network blocks it. Try another network, the details are in the log"))
                self._open_tunnel(info)
                opened = time.monotonic()
                time.sleep(2)
            elif time.monotonic() - opened > 30:
                linked = time.monotonic()
                self.step = "load" if self.step == "taken" else self.step
            if self._healthy():
                alias = self._served_alias()
                if alias and (spec is None or alias == spec["alias"]):
                    break
            if time.monotonic() > deadline:
                raise RuntimeError(tr("Il modello non ha risposto in tempo: riprova, oppure scegline uno più piccolo",
                                      "The model did not answer in time: try again, or pick a smaller one"))
            # execute_code has a per-minute quota: health goes through SSH, logs are read rarely.
            if time.monotonic() >= next_log:
                next_log = time.monotonic() + 35
                try:
                    out = colab.remote_log(info)
                except Exception as exc:
                    if not hiccup(exc):
                        raise
                    out = ""
                empty = empty + 1 if spec is None and "[taxi-none]" in out else 0
                if empty > 1:
                    raise RuntimeError(tr("La GPU è accesa ma non c'è nessun modello in funzione: premi Riprova per caricarne uno, oppure spegnila",
                                          "The GPU is on but no model is running: press Retry to load one, or turn it off"))
                lines = [ln.strip() for ln in out.splitlines() if ln.strip() and ln.strip() != "[taxi-none]"]
                if "[srv] loading" in out:
                    self.step = "load"
                if lines and lines[-1] != last_line:
                    last_line = lines[-1]
                    self.log(f"colab: {last_line[:200]}")
                if "[taxi-fail]" in out:
                    self.log("\n".join(lines[-8:]))
                    if re.search(r"out of memory|failed to allocate|unable to allocate", out, re.IGNORECASE):
                        raise RuntimeError(tr("Il modello non entra nella memoria della GPU: accorcia la chat o scegli un modello più piccolo",
                                              "The model does not fit in the GPU memory: shorten the chat or pick a smaller model"))
                    raise RuntimeError(tr("Il modello non è partito: riprova, oppure scegline un altro",
                                          "The model did not start: try again, or pick another one"))
            time.sleep(3)
        try:
            self.gpu_hw = colab.remote_gpu(info)
        except Exception:
            pass
        with self.lock:
            if self.phase != "starting":
                return
            self.active_model = alias
            self.active_model_id = spec["id"] if spec else next(
                (m["id"] for m in self.catalog if m["alias"] == alias), None)
            self.phase, self.step, self.error, self.tunnel_ok = "ready", "", None, True
            self.last_activity, self.missed, self.counted = time.time(), 0, ""
        took = int(time.time() - self.started_at)
        self.log(tr(f"Pronto in {took} secondi: {alias}", f"Ready in {took} seconds: {alias}"))
        self._refresh_now.set()

    def stop(self, reason: str) -> None:
        with self.lock:
            if self.phase == "stopping":
                return
            self.phase, self.step, self.error, self.again = "stopping", "", None, None
            self.stop_reason, self.stop_again = reason, 0.0
        threading.Thread(target=self._run_stop, args=(reason,), daemon=True).start()

    def _run_stop(self, reason: str) -> None:
        info = colab.read_state()
        try:
            self.log(tr("Spengo la GPU", "Turning the GPU off"))
            self._close_tunnel()
            if self.worker and self.worker.is_alive():
                # An allocation in flight would appear after the shutdown and keep billing.
                self.worker.join(timeout=340)  # longer than any single request to Colab
                info = colab.read_state()
            others = colab.stop_runtime()
            msg = tr(f"GPU spenta, verificato su Google alle {time.strftime('%H:%M')}",
                     f"GPU off, verified with Google at {time.strftime('%H:%M')}")
            if not info:
                msg = tr("Ricerca annullata, nessuna GPU accesa e nessuna spesa", "Search cancelled, no GPU is on and nothing was spent")
            if others:
                msg += tr(f", ma restano {others} sessioni Colab aperte altrove", f", but {others} Colab sessions opened elsewhere remain")
            time.sleep(2)
            self._finish_session(info, reason, msg)
        except Exception as exc:
            with self.lock:
                self.phase = "error"
            self.log(str(exc)[:600])
            self.fail(RuntimeError(tr("Spegnimento non confermato, la GPU potrebbe essere ancora accesa. ",
                                      "Shutdown not confirmed, the GPU may still be on. ") + explain(exc)), again="stop")
            with self.lock:
                self.stop_again = time.time() + min(600, RETRY_STOP_S * 2 ** self.stop_tries)
                self.stop_tries += 1

    def _finish_session(self, info: dict[str, Any] | None, reason: str, msg: str) -> None:
        self._close_tunnel()
        colab.clear_state()
        self.refresh_balance()
        spent = None
        if self.start_balance is not None and "balance" in self.ccu:
            spent = round(max(0.0, self.start_balance - self.ccu["balance"]), 3)
        with self.lock:
            if info:
                gid = colab.gpu_id_of(info)
                self.history = [{
                    "endedAt": time.strftime("%Y-%m-%d %H:%M"), "gpu": colab.GPUS.get(gid, {}).get("name", gid),
                    "model": (self.active_model or "").replace(" (Colab Cloud)", ""),
                    "seconds": int(time.time() - float(info["startedAt"])), "requests": self.requests,
                    "tokens": self.written, "speed": self.average_speed(),
                    "spent": spent, "reason": reason}, *self.history][:100]
                save_json(HISTORY_FILE, self.history)
            self.active_model = self.active_model_id = self.gpu_hw = self.start_balance = self.live = None
            self.phase, self.notice, self.search = "idle", msg, None
            self.stop_tries, self.stop_again = 0, 0.0
        self.log(msg)

    # --------------------------------------------------------------- snapshot

    def snapshot(self) -> dict[str, Any]:
        self.last_ui = time.time()
        info = colab.read_state()
        with self.lock:
            search = self.search and {"gpus": [{"name": colab.GPUS[g]["name"], "state": s} for g, s in self.search["gpus"].items()],
                                      "round": self.search["round"], "seconds": round(time.time() - self.started_at, 1),
                                      "resume": self.search["resume"] and max(0, round(self.search["resume"] - time.time(), 1))}
            if search:
                info = None  # requested, not here yet: nothing is being spent
            seconds = round(max(0, time.time() - float(info["startedAt"])), 1) if info else 0
            gid = colab.gpu_id_of(info) if info else None
            rate = (self.rate_of(gid)[0] if gid in colab.GPUS else self.ccu.get("rate", 0)) if gid else 0
            idle_left = None
            if self.phase == "ready" and self.idle_min > 0:
                idle_left = max(0, round(self.idle_min * 60 - (time.time() - self.last_activity), 1))
            return {
                "version": __version__, "lang": language(), "phase": self.phase, "step": self.step,
                "error": self.error, "notice": self.notice, "again": self.again, "search": search, "account": self.account, "setup": self.setup,
                "balance": self.ccu.get("balance"), "sessions": self.ccu.get("sessions"),
                "selection": {"gpu": self.gpu, "model_id": self.model_id, "ctx": self.ctx},
                "idleMin": self.idle_min, "idleLeft": idle_left, "spendMax": self.spend_max,
                "github": self.github.snapshot(), "coffee": COFFEE, "os": f"{platform.system()} {platform.release()}", "home": str(ROOT), "userHome": str(pathlib.Path.home()),
                "session": {"gpu": gid, "seconds": seconds, "rate": rate} if info else None,
                "gpuHw": self.gpu_hw, "activeModel": self.active_model, "activeModelId": self.active_model_id,
                "tunnelOk": self.tunnel_ok, "requests": self.requests, "speed": self.speed,
                "ride": {"live": self.live, "average": self.average_speed(), "written": self.written, "read": self.read,
                         "answers": self.answers},
                "folders": [{"path": str(p), "own": str(p) in CONFIG["model_folders"]} for p in self.folders],
                "gpus": [{"id": g, "name": d["name"], "vram": d["vram"], "rate": self.rate_of(g)[0],
                          "exact": self.rate_of(g)[1], "eligible": self.eligible is None or g in self.eligible}
                         for g, d in colab.GPUS.items()],
                "models": [{k: m.get(k) for k in ("id", "name", "quant", "repo", "group", "size_gb", "vram_gb")} for m in self.catalog],
                "endpoint": f"http://{HOST}:{CONFIG['llm_port']}/v1", "chatUrl": f"http://{HOST}:{CONFIG['llm_port']}/",
                "alias": CONFIG["universal_alias"], "project": CONFIG["quota_project"], "busy": self.busy, "onboarded": CONFIG["onboarded"], "connected": CONFIG["client_connected"],
                "clientSeen": round(time.time() - self.client_seen) if self.client_seen else None, "answering": self.open_requests > 0,
                "client": {"name": CONFIG["client_name"], "url": CONFIG["client_url"], "up": self.client_up, "desktop": self.client_desktop} if CONFIG["client_url"] else None,
                "history": self.history[:50], "logs": self.logs,
            }


APP: App


# Names such as api-key, x-goog-api-key, x-auth-token or cookie: no app needs to send them to Colab
PRIVATE_HEADER = re.compile(r"cookie|auth|token|secret|(^|-)key$", re.IGNORECASE)


def _is_local(url: str | None) -> bool:
    host = urllib.parse.urlparse(url or "").hostname or ""
    return host in ("127.0.0.1", "localhost", "::1") or host.endswith(".localhost")


class ProxyHandler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, format: str, *args: Any) -> None:
        pass

    def _json(self, status: int, payload: Any) -> None:
        data = json.dumps(payload).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Connection", "close")
        self._cors()
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(data)
        self.close_connection = True

    def _cors(self) -> None:
        """Chat apps that run in a browser on this computer may read the answers. Other sites were refused before."""
        if origin := self.headers.get("Origin"):
            self.send_header("Access-Control-Allow-Origin", origin)
            self.send_header("Vary", "Origin")

    def _preflight(self) -> None:
        self.send_response(204)
        self._cors()
        self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", self.headers.get("Access-Control-Request-Headers") or "Authorization, Content-Type")
        self.send_header("Access-Control-Max-Age", "600")
        self.send_header("Content-Length", "0")
        self.end_headers()

    def _offline(self) -> None:
        if self.command == "GET" and "text/html" in self.headers.get("Accept", ""):
            page = OFFLINE.format(lang=language(), title=tr("Nessuna GPU accesa", "No GPU is on"),
                                  text=tr("Accendine una in GPU Taxi Cloud, poi ricarica questa pagina",
                                          "Turn one on in GPU Taxi Cloud, then reload this page")).encode()
            self.send_response(503)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(page)))
            self.send_header("Connection", "close")
            self.end_headers()
            self.wfile.write(page)
            self.close_connection = True
            return
        self._json(503, {"error": {"type": "cloud_offline", "message": tr(
            "Nessuna GPU accesa: apri GPU Taxi Cloud e accendine una", "No GPU is on: open GPU Taxi Cloud and turn one on")}})

    def _allowed(self) -> bool:
        """Web pages from the internet must not spend compute units or read the chats.

        Desktop apps send no origin or their own scheme. Containers reach this computer as host.docker.internal.
        """
        host, origin = self.headers.get("Host", ""), self.headers.get("Origin", "")
        name = urllib.parse.urlparse(f"http://{host}").hostname or ""
        from_web = origin == "null" or origin.startswith(("http://", "https://"))
        # Images and frames of another site carry no origin, but browsers say where they come from
        if not origin and self.headers.get("Sec-Fetch-Site") == "cross-site" and self.headers.get("Sec-Fetch-Dest") != "document":
            return False
        return (not name or _is_local(f"http://{host}") or name.endswith(".internal")) and (not from_web or _is_local(origin))

    def _forward(self) -> None:
        if not self._allowed():
            return self._json(403, {"error": {"type": "forbidden_origin", "message": "Origin not allowed"}})
        if self.command == "OPTIONS":
            return self._preflight()
        if self.headers.get("Transfer-Encoding"):
            return self._json(411, {"error": {"type": "length_required", "message": "Send the request with Content-Length"}})
        length = int(self.headers.get("Content-Length") or 0)
        body = self.rfile.read(length) if length else None
        path = self.path.split("?")[0].rstrip("/")
        if self.command == "GET" and path in ("/v1/models", "/models"):
            APP.client_seen = time.time()
            if not CONFIG["client_connected"]:
                update_config(client_connected=True)
            return self._models()
        if APP.phase != "ready":
            return self._offline()
        if self.command == "POST" and path.endswith(INFERENCE):
            with APP.lock:
                APP.requests += 1
                APP.open_requests += 1
            try:
                self._relay(body)
            finally:
                with APP.lock:
                    APP.open_requests -= 1
                    APP.last_activity = time.time()
        else:
            self._relay(body)

    def _models(self) -> None:
        """One fixed model name, listed even with no GPU on, so apps are set up only once."""
        if APP.phase != "ready":
            return self._json(200, {"object": "list", "data": [
                {"id": CONFIG["universal_alias"], "object": "model", "owned_by": "gpu-taxi-cloud"}]})
        try:
            with urllib.request.urlopen(tunnel_url("/v1/models"), timeout=10) as r:
                payload = json.load(r)
            alias = CONFIG["universal_alias"]
            payload["data"].insert(0, {**payload["data"][0], "id": alias, "aliases": [alias]})
        except Exception:
            return self._offline()
        self._json(200, payload)

    def _relay(self, body: bytes | None) -> None:
        # Browsers send the cookies of every app on this computer, and apps may send a real key: neither goes to Colab.
        skip = ("host", "connection", "proxy-connection", "keep-alive", "content-length", "transfer-encoding")
        headers = {k: v for k, v in self.headers.items() if k.lower() not in skip and not PRIVATE_HEADER.search(k)}
        counted = self.command == "POST" and self.path.split("?")[0].rstrip("/").endswith(INFERENCE)
        tail, events, began = b"", 0, 0.0  # llama-server streams one event per token
        conn = http.client.HTTPConnection(HOST, CONFIG["tunnel_port"], timeout=900)
        try:
            try:
                conn.request(self.command, self.path, body=body, headers=headers)
                resp = conn.getresponse()
            except OSError:
                return self._offline()
            self.send_response(resp.status, resp.reason)
            size = resp.getheader("Content-Length")
            for k, v in resp.getheaders():
                if k.lower() not in ("connection", "keep-alive", "transfer-encoding", "vary", "set-cookie") and not k.lower().startswith("access-control-"):
                    self.send_header(k, v)
            self._cors()
            self.send_header("X-Frame-Options", "DENY")
            self.send_header("Content-Security-Policy", "frame-ancestors 'none'")
            chunked = size is None and self.command != "HEAD" and resp.status not in (204, 304)
            if chunked:
                self.send_header("Transfer-Encoding", "chunked")
            self.send_header("Connection", "close")
            self.end_headers()
            self.close_connection = True
            # read1 returns what is available: tokens reach the client one by one.
            while data := resp.read1(65536):
                self.wfile.write(b"%x\r\n%s\r\n" % (len(data), data) if chunked else data)
                self.wfile.flush()
                tail = (tail + data)[-4096:]
                if chunked and (new := data.count(b"data:")):
                    events, began = events + new, began or time.time()
                    elapsed = time.time() - began
                    if events > 5 and elapsed > 0.5:
                        APP.live = round(events / elapsed, 1)
            if chunked:
                self.wfile.write(b"0\r\n\r\n")
        except (OSError, http.client.HTTPException):
            self.close_connection = True  # client went away or tunnel dropped mid-answer
        finally:
            conn.close()
            if counted:
                APP.live = None
                self._count(tail, events, began)

    @staticmethod
    def _count(tail: bytes, events: int, began: float) -> None:
        """llama-server reports exact numbers at the end. An interrupted answer uses what went through."""
        def last(name: bytes) -> float:
            found = re.findall(rb'"' + name + rb'"\s*:\s*([\d.]+)', tail)
            return float(found[-1]) if found else 0.0

        speed = last(b"predicted_per_second") or (events > 5 and events / max(time.time() - began, 0.1)) or 0
        tokens = int(last(b"predicted_n")) or events
        if speed and tokens:
            APP.add_answer(tokens, int(last(b"prompt_n")), speed)

    do_GET = do_POST = do_OPTIONS = do_HEAD = do_DELETE = do_PUT = _forward


STATIC = {"/": ("index.html", "text/html"), "/app.css": ("app.css", "text/css"), "/app.js": ("app.js", "text/javascript"),
          "/strings.js": ("strings.js", "text/javascript"), "/icon.ico": ("icon.ico", "image/x-icon")}

# Shown in place of the browser chat, which lives on the GPU itself
OFFLINE = """<!doctype html><html lang="{lang}"><meta charset="utf-8"><meta name="viewport" content="width=device-width">
<title>{title}</title><body style="margin:0;min-height:100vh;display:grid;place-items:center;background:#1a1b1d;color:#f4f3f0;font:18px system-ui">
<main style="padding:32px;text-align:center"><h1>{title}</h1><p style="color:#a9adb3">{text}</p></main></body></html>"""


@functools.cache
def asset(name: str) -> bytes:
    """Kept in memory: an update on disk must not change the page of the version that is running."""
    return (PACKAGE_DIR / "web" / name).read_bytes()


LANDING = """<!doctype html><html lang="{lang}"><meta charset="utf-8"><meta name="viewport" content="width=device-width">
<title>GPU Taxi Cloud</title><link rel="icon" href="/icon.ico"><link rel="stylesheet" href="/app.css">
<body class="landing"><main><h1>{title}</h1><p>{text}</p></main></body></html>"""


class PanelHandler(BaseHTTPRequestHandler):
    def log_message(self, format: str, *args: Any) -> None:
        pass

    def _send(self, status: int, data: bytes, mime: str) -> None:
        self.send_response(status)
        self.send_header("Content-Type", f"{mime}; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Frame-Options", "DENY")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("Content-Security-Policy", "default-src 'self'; style-src 'self' 'unsafe-inline'; base-uri 'none'; form-action 'self'")
        self.end_headers()
        self.wfile.write(data)

    def _json(self, obj: Any, status: int = 200) -> None:
        self._send(status, json.dumps(obj).encode(), "application/json")

    def _allowed(self) -> bool:
        """Reject DNS rebinding and every other page, including those of other programs on this computer."""
        host, origin = self.headers.get("Host", ""), self.headers.get("Origin")
        if self.path.startswith("/api/") and self.headers.get("Sec-Fetch-Site", "none") not in ("same-origin", "none"):
            return False
        return _is_local(f"http://{host}") and origin in (None, f"http://{host}")

    def do_GET(self) -> None:
        if not self._allowed():
            return self._json({"message": "forbidden"}, 403)
        path = self.path.split("?")[0]
        if path in STATIC:
            name, mime = STATIC[path]
            return self._send(200, asset(name), mime)
        if path == "/oauth":
            return self._oauth()
        if path == "/api/ping":
            return self._json({"app": "gpu-taxi-cloud", "version": __version__, "home": str(ROOT)})
        if path == "/api/status":
            return self._json(APP.snapshot())
        self._json({"message": "not found"}, 404)

    def _oauth(self) -> None:
        """Google sends the browser back here after the consent page."""
        q = {k: v[0] for k, v in urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query).items()}
        try:
            if "code" not in q:
                raise RuntimeError(tr("Accesso annullato", "Sign-in cancelled"))
            auth.finish_login(q["code"], q.get("state", ""))
            title, text = tr("Accesso riuscito", "You are signed in"), tr("Puoi chiudere questa scheda e tornare a GPU Taxi Cloud", "You can close this tab and go back to GPU Taxi Cloud")
            threading.Thread(target=APP.run_setup, args=("check", APP.check_setup), daemon=True).start()
        except Exception as exc:
            title, text = tr("Accesso non riuscito", "Sign-in failed"), str(exc)[:300]
        page = LANDING.format(lang=language(), title=html.escape(title), text=html.escape(text))
        self._send(200, page.encode(), "text/html")

    def do_POST(self) -> None:
        # Requiring JSON forces a CORS preflight, which this server never grants.
        if not self._allowed() or self.headers.get("Content-Type", "").split(";")[0].strip().lower() != "application/json":
            return self._json({"message": "forbidden"}, 403)
        try:
            body = json.loads(self.rfile.read(int(self.headers.get("Content-Length") or 0)) or b"{}")
            action = getattr(self, "post_" + self.path.removeprefix("/api/").replace("/", "_"), None)
            if action is None:
                return self._json({"message": "not found"}, 404)
            self._json({"ok": True, **(action(body) or {})})
        except Exception as exc:
            self._json({"ok": False, "message": explain(exc)[:500]}, 400)

    def post_start(self, body: dict[str, Any]) -> None:
        APP.start(body)

    def post_stop(self, body: dict[str, Any]) -> None:
        APP.stop("manual")

    def post_hf_search(self, body: dict[str, Any]) -> dict[str, Any]:
        return {"repos": hf_search(str(body.get("query", ""))[:200])}

    def post_hf_versions(self, body: dict[str, Any]) -> dict[str, Any]:
        """Versions become selectable at once, and stay in the list once used."""
        found = hf_versions(str(body.get("repo", "")))
        with APP.lock:
            known = {(m["repo"], m["files"][0]): m["id"] for m in APP.catalog}
            APP.catalog = APP.catalog + [{**m, "group": "search"} for m in found if (m["repo"], m["files"][0]) not in known]
        return {"versions": [{**{k: m[k] for k in ("quant", "name", "vram_gb", "size_gb")},
                              "id": known.get((m["repo"], m["files"][0]), m["id"])} for m in found]}

    def post_open_client(self, body: dict[str, Any]) -> None:
        if not desktop.launch():
            raise RuntimeError(tr("Non trovo Unsloth Desktop su questo computer", "Unsloth Desktop was not found on this computer"))

    def post_models(self, body: dict[str, Any]) -> dict[str, Any]:
        """Scan again. With "add" or "remove" also change the folders chosen by the user."""
        own, before = CONFIG["model_folders"], len(APP.catalog)
        if add := str(body.get("add", "")).strip().strip('"'):
            path = pathlib.Path(add).expanduser()
            if not path.is_absolute() or not path.is_dir():
                raise ValueError(tr("Questa cartella non esiste", "This folder does not exist"))
            own = [*(p for p in own if p != str(path)), str(path)]
        if remove := body.get("remove"):
            own = [p for p in own if p != remove]
        if own != CONFIG["model_folders"]:
            update_config(model_folders=own)
        APP.scan_models()
        return {"found": len(APP.catalog) - before}

    def post_refresh(self, body: dict[str, Any]) -> None:
        APP._refresh_now.set()

    def post_settings(self, body: dict[str, Any]) -> None:
        if "idle_min" in body:
            APP.idle_min = max(0, min(240, int(body["idle_min"])))
            APP.last_activity = time.time()
            APP.save_settings()
        if body.get("spend_max") in SPEND_CHOICES:
            APP.spend_max = body["spend_max"]
            APP.save_settings()
        if isinstance(body.get("github"), bool):
            update_config(github=body["github"])
            APP.github.next = 0
            APP._refresh_now.set()
        if body.get("language") in ("it", "en"):
            update_config(language=body["language"])

    def post_dismiss(self, body: dict[str, Any]) -> None:
        with APP.lock:
            APP.notice = APP.again = None
            if APP.phase == "error" and not colab.read_state():
                APP.phase, APP.error = "idle", None

    def post_setup_check(self, body: dict[str, Any]) -> None:
        APP.run_setup("check", APP.check_setup)

    def post_setup_login(self, body: dict[str, Any]) -> dict[str, Any]:
        """The default browser is where people are usually signed in to Google already."""
        links = auth.begin_login()
        webbrowser.open(links["url"])
        return links

    def post_setup_code(self, body: dict[str, Any]) -> None:
        auth.finish_login(str(body.get("code", "")))
        APP.run_setup("check", APP.check_setup)

    def post_setup_project(self, body: dict[str, Any]) -> dict[str, Any]:
        """Without an ID the app creates the project, with one it uses that."""
        chosen = str(body.get("project", "")).strip()
        if chosen and not PROJECT_RE.match(chosen):
            raise ValueError(tr("L'ID progetto usa solo minuscole, numeri e trattini, per esempio my-project-123456",
                                "A project ID uses only lowercase letters, digits and hyphens, for example my-project-123456"))
        if chosen:
            update_config(quota_project=chosen)
        try:
            APP.run_setup("project", lambda: (APP.make_project(), APP.check_setup()))
        except project.TermsNeeded:
            return {"terms": True}
        return {}

    def post_setup_projects(self, body: dict[str, Any]) -> dict[str, Any]:
        return {"projects": project.list_ids()}

    def post_setup_done(self, body: dict[str, Any]) -> None:
        update_config(onboarded=True)

    def post_setup_logout(self, body: dict[str, Any]) -> None:
        """Forget the account on this computer and go back to the first screen."""
        busy = APP.phase in ("starting", "stopping") or (colab.read_state() and not auth.expired())
        if busy:  # with an expired sign-in the GPU can only be turned off after signing in again
            raise RuntimeError(tr("Spegni prima la GPU", "Turn the GPU off first"))
        auth.logout()
        APP._close_tunnel()
        with APP.lock:
            APP.phase, APP.error, APP.again, APP.stop_again = "idle", None, None, 0.0
        update_config(quota_project="", onboarded=False, client_connected=False)
        APP.ccu, APP.eligible = {}, None
        APP.check_setup()

    def post_quit(self, body: dict[str, Any]) -> None:
        # The uninstaller checks the GPU by itself, or asks the user, before it forces this
        if not body.get("force") and (colab.read_state() or APP.phase in ("starting", "stopping")):
            raise RuntimeError(tr("Spegni prima la GPU, altrimenti continuerebbe a consumare",
                                  "Turn the GPU off first, or it would keep billing"))
        threading.Thread(target=self.server.shutdown, daemon=True).start()


class ExclusiveServer(ThreadingHTTPServer):
    """Refuse to share the port: on Windows SO_REUSEADDR allows two listeners."""

    daemon_threads = True
    allow_reuse_address = os.name != "nt"

    def server_bind(self) -> None:
        if os.name == "nt":
            self.socket.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        super().server_bind()


def serve() -> int:
    global APP
    try:
        # Bind first: a second instance must stop here, before touching the tunnel.
        panel = ExclusiveServer((HOST, CONFIG["panel_port"]), PanelHandler)
        proxy = ExclusiveServer((HOST, CONFIG["llm_port"]), ProxyHandler)
    except OSError as exc:
        print(f"Port already in use, the app may be running: {exc}", flush=True)
        return 1
    APP = App()
    APP.begin()
    threading.Thread(target=proxy.serve_forever, daemon=True).start()
    print(f"GPU Taxi Cloud {__version__}: http://{HOST}:{CONFIG['panel_port']}/", flush=True)
    try:
        panel.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        APP._close_tunnel()
        proxy.shutdown()
    return 0
