"""Local state for ol-zcode-title: config, locks, ledger and per-session memory.

Everything lives in the plugin data directory. ZCode injects ZCODE_PLUGIN_DATA
for plugin hooks; the Skill fallback resolves the same directory by convention.
"""
from __future__ import annotations

import json
import os
import shutil
import tempfile
import time
from pathlib import Path

DEFAULTS = {
    "enabled": True,
    "paused": False,
    "endpoint": "http://127.0.0.1:3425/v1/chat/completions",
    "model": "workbuddy/deepseek-v4.1-flash",
    "timeoutMs": 15000,
    # "agent" asks the running agent to call RenameSession so the sidebar
    # refreshes immediately; "db" only persists the title to SQLite.
    "applyMode": "agent",
    "fallback": "keep",
    "maxTurns": 6,
    "recentTitles": 20,
    "cooldownMs": 60000,
    "maxTitleChars": 48,
}


def data_dir() -> Path:
    for key in ("ZCODE_PLUGIN_DATA", "CLAUDE_PLUGIN_DATA"):
        value = os.environ.get(key)
        if value:
            return Path(value)
    root = Path.home() / ".zcode" / "cli" / "plugins" / "data"
    current = root / "ol-zcode-title"
    legacy = root / "oil-zcode-title"
    # One-time migration from the pre-rename directory.
    if not current.exists() and legacy.is_dir():
        try:
            shutil.copytree(legacy, current)
        except OSError:
            return legacy
    return current


def _atomic_write(path: Path, payload) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=str(path.parent), prefix=path.name + ".", suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            json.dump(payload, handle, ensure_ascii=False, indent=2)
        os.replace(tmp, path)
    except BaseException:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise


def _read(path: Path, default):
    try:
        with path.open("r", encoding="utf-8") as handle:
            value = json.load(handle)
    except (OSError, ValueError):
        return default
    return value if isinstance(value, type(default)) else default


def load_config() -> dict:
    config = dict(DEFAULTS)
    config.update(_read(data_dir() / "config.json", {}))
    return config


def save_config(patch: dict) -> dict:
    config = load_config()
    config.update(patch)
    _atomic_write(data_dir() / "config.json", config)
    return config


def load_locks() -> dict:
    return _read(data_dir() / "locks.json", {})


def lock(sid: str, title: str = "") -> None:
    locks = load_locks()
    locks[sid] = {"lockedAt": int(time.time() * 1000), "title": title}
    _atomic_write(data_dir() / "locks.json", locks)


def unlock(sid: str) -> bool:
    locks = load_locks()
    existed = sid in locks
    locks.pop(sid, None)
    _atomic_write(data_dir() / "locks.json", locks)
    return existed


def load_titles() -> dict:
    return _read(data_dir() / "titles.json", {})


def remember_title(sid: str, title: str, message_id: str = "") -> None:
    titles = load_titles()
    titles[sid] = {"title": title, "messageId": message_id, "at": int(time.time() * 1000)}
    _atomic_write(data_dir() / "titles.json", titles)


def last_auto_title(sid: str) -> str:
    return str(load_titles().get(sid, {}).get("title", ""))


def pending_path(sid: str) -> Path:
    return data_dir() / "pending" / (sid + ".json")


def save_pending(sid: str, payload: dict) -> None:
    _atomic_write(pending_path(sid), payload)


def load_pending(sid: str) -> dict:
    return _read(pending_path(sid), {})


def clear_pending(sid: str) -> None:
    try:
        pending_path(sid).unlink()
    except OSError:
        pass


def load_ledger() -> dict:
    return _read(
        data_dir() / "usage.json",
        {"calls": 0, "renamed": 0, "kept": 0, "errors": 0, "byModel": {}},
    )


def record(kind: str, model: str = "") -> None:
    ledger = load_ledger()
    ledger[kind] = int(ledger.get(kind, 0)) + 1
    if model:
        by_model = ledger.setdefault("byModel", {})
        by_model[model] = int(by_model.get(model, 0)) + 1
    _atomic_write(data_dir() / "usage.json", ledger)
