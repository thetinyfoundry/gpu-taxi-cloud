"""Model catalog: presets, GGUFs already on this computer, Hugging Face search."""

from __future__ import annotations

import pathlib
import re
from collections.abc import Iterator
from typing import Any

import requests

from .config import DATA_DIR, PACKAGE_DIR, load_json, save_json, tr
from .folders import lm_studio, model_folders

ADDED_FILE = DATA_DIR / "models.json"

PRESETS: list[dict[str, Any]] = load_json(PACKAGE_DIR / "presets.json", [])

_AUX = re.compile(r"^(mmproj|dflash|dspark|mtp|imatrix)", re.IGNORECASE)
_SPLIT = re.compile(r"^(.*)-(\d{5})-of-(\d{5})\.gguf$", re.IGNORECASE)
_QUANT = re.compile(r"[-.]((?:UD-|AD-)?(?:IQ|Q|BF|F)\d[A-Za-z0-9_]*)$")
# These strings end up in a shell script on the remote VM: keep them strict.
_HF_REPO = re.compile(r"^[A-Za-z0-9][\w.-]*/[A-Za-z0-9][\w.-]*$")
_HF_LINK = re.compile(r"(?:huggingface\.co|hf\.co)/([\w.-]+/[\w.-]+)", re.IGNORECASE)
_SAFE_PATH = re.compile(r"^[\w./+-]+$")
_REV = re.compile(r"^\w+$")
_ALIAS = re.compile(r"[\w.+ ()-]+")


def _safe_path(rel: str) -> bool:
    return bool(_SAFE_PATH.fullmatch(rel)) and not rel.startswith("/") and ".." not in rel.split("/")


def check(spec: dict[str, Any]) -> dict[str, Any]:
    """Last look before the shell script: the saved list is a file that anyone can edit."""
    if not (_HF_REPO.fullmatch(spec["repo"]) and _REV.fullmatch(spec["rev"]) and _ALIAS.fullmatch(spec["alias"])
            and spec["files"] and all(_safe_path(f) for f in spec["files"])):
        raise ValueError(tr("Questo modello ha un nome non valido: scegline un altro", "This model has an invalid name: pick another one"))
    return spec


def group_files(files: list[tuple[str, int]]) -> dict[str, list[tuple[str, int]]]:
    """Complete GGUFs keyed by name, with split files grouped together."""
    groups: dict[str, tuple[int, list[tuple[str, int]]]] = {}
    for rel, size in files:
        name = pathlib.PurePosixPath(rel).name
        if not name.lower().endswith(".gguf") or _AUX.match(name) or not _safe_path(rel):
            continue
        m = _SPLIT.match(name)
        key = f"{pathlib.PurePosixPath(rel).parent}/{m.group(1)}" if m else rel[: -len(".gguf")]
        groups.setdefault(key, (int(m.group(3)) if m else 1, []))[1].append((rel, size))
    # Skip incomplete sets that miss some of the 00001..0000N shards.
    return {k: sorted(found) for k, (parts, found) in groups.items() if len(found) >= parts}


def _snapshot_groups(snap: pathlib.Path) -> dict[str, list[tuple[str, int]]]:
    files = []
    for g in snap.rglob("*.gguf"):
        try:
            files.append((g.relative_to(snap).as_posix(), g.stat().st_size))
        except OSError:  # dangling link: the blob is gone
            continue
    return group_files(files)


def _active_vram(repo: str, sizes: list[int]) -> int:
    # Qwen4 split GGUFs keep the second shard mapped in system RAM.
    return sizes[0] if "qwen4" in repo.lower() and len(sizes) == 2 else sum(sizes)


def _entry(repo: str, rev: str, key: str, files: list[tuple[str, int]], prefix: str) -> dict[str, Any]:
    if not _HF_REPO.fullmatch(repo) or (rev and not _REV.fullmatch(rev)):  # also what Hugging Face answers is checked
        raise ValueError(tr("Nome del repository non valido", "Invalid repository name"))
    stem = pathlib.PurePosixPath(key).name
    q = _QUANT.search(stem)
    sizes = [size for _, size in files]
    return {
        "id": f"{prefix}:{repo}:{files[0][0]}",
        "name": stem[: q.start()] if q else stem,
        "quant": q.group(1) if q else "",
        "repo": repo,
        "rev": rev,
        "files": [f for f, _ in files],
        "size_gb": round(sum(sizes) / 2**30, 1),
        "vram_gb": round(_active_vram(repo, sizes) / 2**30, 1),
        "alias": f"{stem} (Colab Cloud)",
        "group": "library",
    }


def _from_cache(hub: pathlib.Path) -> Iterator[tuple[str, str, str, list[tuple[str, int]]]]:
    """Hugging Face cache, also used by Unsloth: models--owner--repo/snapshots/revision/file."""
    for model_dir in sorted(hub.glob("models--*")):
        repo = model_dir.name[len("models--"):].replace("--", "/", 1)
        snaps_dir = model_dir / "snapshots"
        if not _HF_REPO.fullmatch(repo) or not snaps_dir.is_dir():
            continue
        snaps = sorted((p for p in snaps_dir.iterdir() if p.is_dir() and _REV.fullmatch(p.name)), key=lambda p: p.stat().st_mtime, reverse=True)
        found: dict[str, tuple[str, list[tuple[str, int]]]] = {}
        for snap in snaps:
            for key, files in _snapshot_groups(snap).items():
                found.setdefault(key, (snap.name, files))
        yield from ((repo, rev, key, files) for key, (rev, files) in sorted(found.items()))


def _from_owner_folders(root: pathlib.Path, any_name: bool) -> Iterator[tuple[str, str, str, list[tuple[str, int]]]]:
    """LM Studio layout: owner/repo/file. The revision is unknown until the model is used."""
    for repo_dir in sorted(root.glob("*/*")):
        repo = f"{repo_dir.parent.name}/{repo_dir.name}"
        # Elsewhere owner/repo could be any pair of folders: ask for the usual -GGUF name.
        if not _HF_REPO.fullmatch(repo) or not (any_name or "gguf" in repo_dir.name.lower()):
            continue
        files = [(g.name, g.stat().st_size) for g in repo_dir.glob("*.gguf") if g.is_file()]
        yield from ((repo, "", key, group) for key, group in sorted(group_files(files).items()))


def _on_disk(folders: list[pathlib.Path]) -> Iterator[tuple[str, str, str, list[tuple[str, int]]]]:
    studio = {p.resolve() for p in lm_studio()}
    for folder in folders:
        try:
            yield from _from_cache(folder)
            yield from _from_cache(folder / "hub")
            yield from _from_owner_folders(folder, folder.resolve() in studio)
        except OSError:  # unplugged drive or no permission
            continue


def discover_catalog(folders: list[pathlib.Path] | None = None) -> list[dict[str, Any]]:
    """Recommended models, those already on this computer and those used before."""
    def key_of(repo: str, file: str) -> tuple[str, str]:
        return repo.lower(), pathlib.PurePosixPath(file).name.lower()

    presets = [{**p, "group": "preset"} for p in PRESETS]
    known = {key_of(p["repo"], p["files"][0]): p for p in presets}
    local: list[dict[str, Any]] = []
    for repo, rev, key, files in _on_disk(model_folders() if folders is None else folders):
        same = known.get(key_of(repo, files[0][0]))
        if same:
            same["group"] = "library"
            continue
        local.append(_entry(repo, rev, key, files, "local"))
        known[key_of(repo, files[0][0])] = local[-1]
    local += [m for m in load_json(ADDED_FILE, []) if key_of(m["repo"], m["files"][0]) not in known]
    return presets + local


def pin(spec: dict[str, Any]) -> dict[str, Any]:
    """Make sure Colab can download a model that is not one of the presets, before any GPU is on."""
    if spec["id"].startswith("preset:"):
        return check(spec)
    try:
        found = hf_versions(spec["repo"])
        if spec["rev"] and _still_there(spec):
            return check(spec)
    except requests.RequestException:
        raise ValueError(tr("Hugging Face non risponde, riprova tra poco", "Hugging Face is not answering, try again shortly")) from None
    names = [pathlib.PurePosixPath(f).name for f in spec["files"]]
    for v in found:
        if [pathlib.PurePosixPath(f).name for f in v["files"]] == names:
            return check({**spec, "rev": v["rev"], "files": v["files"]})
    raise ValueError(tr("Questo file non è più su Hugging Face, e Colab può scaricarlo solo da lì",
                        "This file is no longer on Hugging Face, the only place Colab can download it from"))


def _still_there(spec: dict[str, Any]) -> bool:
    """The author may have deleted that revision or that file."""
    try:
        info = _hf_get(f"models/{spec['repo']}/revision/{spec['rev']}")
    except ValueError:
        return False
    return set(spec["files"]) <= {f["rfilename"] for f in info.get("siblings", [])}


def resolve(model_id: str, catalog: list[dict[str, Any]]) -> dict[str, Any]:
    for item in catalog:
        if item["id"] == model_id:
            return item
    raise ValueError(tr("Scegli un modello dall'elenco", "Pick a model from the list"))


def remember(item: dict[str, Any]) -> None:
    """Keep a model found on Hugging Face in the list, once it has been used."""
    if item["id"].startswith("hf:"):
        added = [m for m in load_json(ADDED_FILE, []) if m["id"] != item["id"]]
        save_json(ADDED_FILE, [item, *added][:30])


# --------------------------------------------------------------- Hugging Face

def _hf_get(path: str, **params: Any) -> Any:
    r = requests.get(f"https://huggingface.co/api/{path}", params=params, timeout=20)
    if r.status_code in (401, 403, 404):
        raise ValueError(tr("Questo repository non esiste o è privato", "This repository does not exist or is private"))
    r.raise_for_status()
    return r.json()


def hf_search(query: str) -> list[dict[str, Any]]:
    """Public GGUF repositories. Accepts words, owner/repo or a full link."""
    link = _HF_LINK.search(query)
    q = link[1] if link else query.strip().split(":")[0]
    found = _hf_get("models", search=q, filter="gguf", sort="downloads", limit=20)
    return [{"repo": m["id"], "downloads": m.get("downloads", 0)} for m in found if _HF_REPO.fullmatch(m["id"])]


def hf_versions(repo: str) -> list[dict[str, Any]]:
    """Every complete GGUF version of a repository, smallest first."""
    if not _HF_REPO.fullmatch(repo):
        raise ValueError(tr("Nome del repository non valido", "Invalid repository name"))
    info = _hf_get(f"models/{repo}", blobs="true")
    if info.get("gated"):
        raise ValueError(tr("L'autore richiede un'autorizzazione: cerca una versione libera dello stesso modello",
                            "The author requires approval: look for an open version of the same model"))
    files = [(f["rfilename"], int(f.get("size") or 0)) for f in info.get("siblings", [])]
    return sorted((_entry(info["id"], info["sha"], key, group, "hf") for key, group in group_files(files).items()),
                  key=lambda m: m["vram_gb"])
