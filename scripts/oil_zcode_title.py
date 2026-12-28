#!/usr/bin/env python3
"""oil-zcode-title: keep ZCode session titles in sync with the work at hand.

The Stop hook calls ``hook`` after every turn. It reads the recent user turns
from ZCode's local SQLite store, asks a small local model for a stable
"emoji object｜goal" title, persists it, and (by default) asks the running agent
to apply it through RenameSession so the sidebar refreshes immediately.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

SCRIPT_DIR = Path(__file__).resolve().parent
PLUGIN_ROOT = SCRIPT_DIR.parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

import namer  # noqa: E402
import policy  # noqa: E402
import store  # noqa: E402
import zcode_db  # noqa: E402


def _read_hook_input() -> dict:
    try:
        if sys.stdin is None or sys.stdin.isatty():
            return {}
        raw = sys.stdin.read()
    except (OSError, ValueError):
        return {}
    if not raw or not raw.strip():
        return {}
    try:
        data = json.loads(raw)
    except ValueError:
        return {}
    return data if isinstance(data, dict) else {}


def _session_id(hook_input: dict) -> str:
    for key in ("ZCODE_SESSION_ID", "CLAUDE_SESSION_ID"):
        value = os.environ.get(key)
        if value:
            return value
    for key in ("session_id", "sessionId"):
        value = hook_input.get(key)
        if isinstance(value, str) and value:
            return value
    return ""


def _load_context(sid: str):
    conn = zcode_db.connect(read_only=True)
    try:
        session = zcode_db.get_session(conn, sid)
        config = store.load_config()
        turns = zcode_db.recent_user_turns(conn, sid, int(config.get("maxTurns", 6)))
        conflicts = zcode_db.recent_titles(
            conn,
            (session or {}).get("project_id") or "",
            sid,
            int(config.get("recentTitles", 20)),
        )
    finally:
        conn.close()
    return config, session, turns, conflicts


def process_session(sid: str, dry_run: bool = False, apply_mode: str = ""):
    """Return a small JSON-able outcome. Never raises."""
    config = store.load_config()
    locks = store.load_locks()
    try:
        config, session, turns, conflicts = _load_context(sid)
    except Exception as exc:  # database missing or locked
        store.record("errors")
        return {"action": "error", "reason": "db_unavailable: %s" % exc}

    reason = policy.skip_reason(session, turns, config, locks, store.last_auto_title(sid))
    if reason:
        return {"action": "skip", "reason": reason}

    current = session.get("title") or ""
    hint = Path(session.get("directory") or "").name
    payload = namer.build_payload(
        turns, current, hint, conflicts, int(config.get("maxTurns", 6))
    )

    model = str(config.get("model") or "")
    result = None
    try:
        text = namer.call_model(
            str(config.get("endpoint")),
            model,
            namer.load_prompt(),
            payload,
            int(config.get("timeoutMs", 15000)),
        )
        result = namer.parse_result(text)
        store.record("calls", model)
    except Exception as exc:
        store.record("errors")
        if str(config.get("fallback", "keep")) == "heuristic":
            title = namer.heuristic_title(turns)
            if title and namer.validate_title(title):
                result = {"action": "rename", "title": title, "reason": "fallback"}
        if result is None:
            return {"action": "error", "reason": "model_failed: %s" % exc}

    if result["action"] == "keep":
        store.record("kept")
        return {"action": "keep", "reason": result.get("reason", "")}

    title = result["title"]
    if not namer.validate_title(title) or title == current:
        store.record("kept")
        return {"action": "keep", "reason": "invalid_or_unchanged"}

    if dry_run:
        return {"action": "preview", "title": title, "reason": result.get("reason", "")}

    message_id = turns[-1]["id"]
    try:
        conn = zcode_db.connect(read_only=False)
        try:
            written = zcode_db.write_title(conn, sid, title, message_id)
        finally:
            conn.close()
    except Exception as exc:
        store.record("errors")
        return {"action": "error", "reason": "write_failed: %s" % exc}

    if not written:
        return {"action": "keep", "reason": "title_source_not_owned"}

    store.remember_title(sid, title, message_id)
    store.save_pending(sid, {"title": title, "messageId": message_id, "at": int(time.time() * 1000)})
    store.record("renamed")

    mode = apply_mode or str(config.get("applyMode", "agent"))
    if mode == "agent":
        return {
            "action": "renamed",
            "title": title,
            "hookOutput": {
                "decision": "block",
                "reason": (
                    "请调用 RenameSession 工具，把会话 %s 的标题设为「%s」。"
                    "不要回复用户，调用工具后立即结束。" % (sid, title)
                ),
            },
        }
    return {
        "action": "renamed",
        "title": title,
        "hookOutput": {"systemMessage": "已更新会话标题：%s" % title},
    }


def cmd_hook(args) -> int:
    hook_input = _read_hook_input()
    sid = _session_id(hook_input)
    if not sid:
        print("{}")
        return 0
    try:
        outcome = process_session(sid)
    except Exception as exc:  # never fail the turn
        outcome = {"action": "error", "reason": "unhandled: %s" % exc}
    if args.debug:
        sys.stderr.write(json.dumps(outcome, ensure_ascii=False) + "\n")
    print(json.dumps(outcome.get("hookOutput") or {}, ensure_ascii=False))
    return 0


def _target_sid(args) -> str:
    if getattr(args, "sid", ""):
        return args.sid
    return os.environ.get("ZCODE_SESSION_ID") or os.environ.get("CLAUDE_SESSION_ID") or ""


def cmd_status(args) -> int:
    config = store.load_config()
    locks = store.load_locks()
    titles = store.load_titles()
    recent = sorted(
        ({"sessionId": sid, **value} for sid, value in titles.items()),
        key=lambda item: item.get("at", 0),
        reverse=True,
    )[:5]
    print(json.dumps({
        "enabled": config.get("enabled"),
        "paused": config.get("paused"),
        "model": config.get("model"),
        "endpoint": config.get("endpoint"),
        "applyMode": config.get("applyMode"),
        "trackedSessions": len(titles),
        "lockedSessions": len(locks),
        "recent": recent,
        "dataDir": str(store.data_dir()),
        "dbPath": str(zcode_db.db_path()),
    }, ensure_ascii=False, indent=2))
    return 0


def cmd_doctor(args) -> int:
    checks = []
    db = zcode_db.db_path()
    checks.append({"name": "database", "ok": db.is_file(), "detail": str(db)})
    try:
        conn = zcode_db.connect(read_only=True)
        try:
            count = conn.execute("SELECT count(*) AS c FROM session").fetchone()["c"]
        finally:
            conn.close()
        checks.append({"name": "session_table", "ok": True, "detail": "%s sessions" % count})
    except Exception as exc:
        checks.append({"name": "session_table", "ok": False, "detail": str(exc)})

    config = store.load_config()
    try:
        with urllib.request.urlopen(config["endpoint"].rsplit("/chat/", 1)[0] + "/models", timeout=3) as resp:
            body = json.loads(resp.read().decode("utf-8", "replace"))
        models = [item.get("id") for item in body.get("data", [])]
        checks.append({
            "name": "model_gateway",
            "ok": True,
            "detail": "%s models, configured=%s, present=%s" % (
                len(models), config.get("model"), config.get("model") in models,
            ),
        })
    except Exception as exc:
        checks.append({"name": "model_gateway", "ok": False, "detail": str(exc)})

    try:
        store.data_dir().mkdir(parents=True, exist_ok=True)
        probe = store.data_dir() / ".doctor"
        probe.write_text("ok", encoding="utf-8")
        probe.unlink()
        checks.append({"name": "data_dir", "ok": True, "detail": str(store.data_dir())})
    except Exception as exc:
        checks.append({"name": "data_dir", "ok": False, "detail": str(exc)})

    hook_file = PLUGIN_ROOT / "hooks" / "hooks.json"
    checks.append({"name": "hook_manifest", "ok": hook_file.is_file(), "detail": str(hook_file)})

    print(json.dumps({"ok": all(item["ok"] for item in checks), "checks": checks}, ensure_ascii=False, indent=2))
    return 0 if all(item["ok"] for item in checks) else 1


def cmd_rename(args) -> int:
    sid = _target_sid(args)
    if not sid:
        print(json.dumps({"action": "error", "reason": "missing_session_id"}, ensure_ascii=False))
        return 1
    pending = store.load_pending(sid)
    if pending.get("title") and not args.refresh:
        outcome = {"action": "preview", "title": pending["title"], "cached": True}
    else:
        outcome = process_session(sid, dry_run=not args.apply)
    if args.apply and outcome.get("action") in ("preview", "renamed"):
        store.save_pending(sid, {
            "title": outcome["title"],
            "messageId": "",
            "at": int(time.time() * 1000),
        })
        outcome = {"action": "apply", "title": outcome["title"], "sessionId": sid}
    print(json.dumps(outcome, ensure_ascii=False, indent=2))
    return 0


def cmd_lock(args) -> int:
    sid = _target_sid(args)
    if not sid:
        print(json.dumps({"action": "error", "reason": "missing_session_id"}, ensure_ascii=False))
        return 1
    title = ""
    try:
        conn = zcode_db.connect(read_only=True)
        try:
            session = zcode_db.get_session(conn, sid)
            title = (session or {}).get("title") or ""
        finally:
            conn.close()
    except Exception:
        pass
    store.lock(sid, title)
    print(json.dumps({"action": "locked", "sessionId": sid, "title": title}, ensure_ascii=False))
    return 0


def cmd_unlock(args) -> int:
    sid = _target_sid(args)
    if not sid:
        print(json.dumps({"action": "error", "reason": "missing_session_id"}, ensure_ascii=False))
        return 1
    existed = store.unlock(sid)
    print(json.dumps({"action": "unlocked", "sessionId": sid, "wasLocked": existed}, ensure_ascii=False))
    return 0


def cmd_pause(args) -> int:
    store.save_config({"paused": True})
    print(json.dumps({"action": "paused"}, ensure_ascii=False))
    return 0


def cmd_resume(args) -> int:
    store.save_config({"paused": False})
    print(json.dumps({"action": "resumed"}, ensure_ascii=False))
    return 0


def cmd_usage(args) -> int:
    print(json.dumps(store.load_ledger(), ensure_ascii=False, indent=2))
    return 0


def cmd_configure(args) -> int:
    patch = {}
    if args.model:
        patch["model"] = args.model
    if args.endpoint:
        patch["endpoint"] = args.endpoint
    if args.apply_mode:
        patch["applyMode"] = args.apply_mode
    if args.fallback:
        patch["fallback"] = args.fallback
    if args.timeout_ms:
        patch["timeoutMs"] = args.timeout_ms
    if not patch:
        print(json.dumps({"action": "unchanged", "config": store.load_config()}, ensure_ascii=False, indent=2))
        return 0
    config = store.save_config(patch)
    print(json.dumps({"action": "configured", "config": config}, ensure_ascii=False, indent=2))
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="oil-zcode-title")
    sub = parser.add_subparsers(dest="command", required=True)

    hook = sub.add_parser("hook", help="Stop hook entry")
    hook.add_argument("--debug", action="store_true")
    hook.set_defaults(func=cmd_hook)

    sub.add_parser("status", help="show config and tracked sessions").set_defaults(func=cmd_status)
    sub.add_parser("doctor", help="check database, model gateway and data dir").set_defaults(func=cmd_doctor)
    sub.add_parser("usage", help="show model usage").set_defaults(func=cmd_usage)
    sub.add_parser("pause", help="pause auto naming").set_defaults(func=cmd_pause)
    sub.add_parser("resume", help="resume auto naming").set_defaults(func=cmd_resume)

    rename = sub.add_parser("rename", help="preview or apply a title")
    rename.add_argument("--sid", default="")
    rename.add_argument("--apply", action="store_true")
    rename.add_argument("--refresh", action="store_true")
    rename.set_defaults(func=cmd_rename)

    lock = sub.add_parser("lock", help="pin the current title")
    lock.add_argument("--sid", default="")
    lock.set_defaults(func=cmd_lock)

    unlock = sub.add_parser("unlock", help="allow auto naming again")
    unlock.add_argument("--sid", default="")
    unlock.set_defaults(func=cmd_unlock)

    configure = sub.add_parser("configure", help="change model or behaviour")
    configure.add_argument("--model", default="")
    configure.add_argument("--endpoint", default="")
    configure.add_argument("--apply-mode", dest="apply_mode", default="")
    configure.add_argument("--fallback", default="")
    configure.add_argument("--timeout-ms", dest="timeout_ms", type=int, default=0)
    configure.set_defaults(func=cmd_configure)
    return parser


def main(argv=None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        return int(args.func(args))
    except BrokenPipeError:
        return 0
    except Exception as exc:  # keep the hook harmless
        if args.command == "hook":
            print("{}")
            return 0
        sys.stderr.write("oil-zcode-title: %s\n" % exc)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
