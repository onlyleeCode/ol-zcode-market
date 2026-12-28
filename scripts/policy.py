"""Skip rules: when the hook should leave the title alone."""
from __future__ import annotations

import re

URL_RE = re.compile(r"https?://\S+")

ACK_RE = re.compile(
    r"^\s*(好的?|好|行|可以|没问题|收到|嗯+|哦|谢谢(你)?|感谢|辛苦了?|"
    r"继续(吧|吗)?|接着(来|做)?|"
    r"ok(ay)?|yes|yep|thanks|thank you|continue|go on|sure|great|nice)"
    r"\s*[!！.。~～]*\s*$",
    re.IGNORECASE,
)


def is_pure_ack(text: str) -> bool:
    """True for greetings, confirmations and bare continuations."""
    cleaned = URL_RE.sub("", text or "").strip()
    if not cleaned:
        return True
    if len(cleaned) > 40:
        return False
    return bool(ACK_RE.match(cleaned))


def skip_reason(session, turns, config, locks, last_auto_title) -> str:
    """Return an empty string when naming should proceed, else a reason code."""
    if not session:
        return "unknown_session"
    if session.get("parent_id"):
        return "subagent"
    if session.get("time_archived"):
        return "archived"
    if session.get("time_deleted"):
        return "deleted"
    if not config.get("enabled", True):
        return "disabled"
    if config.get("paused"):
        return "paused"
    if session["id"] in locks:
        return "locked"
    if not turns:
        return "no_user_turn"

    source = session.get("title_source") or "first_input"
    title = session.get("title") or ""
    if source == "custom" and title != last_auto_title:
        return "manual_title"
    if session.get("title_message_id") and turns[-1]["id"] == session["title_message_id"]:
        return "same_turn"
    if title and is_pure_ack(turns[-1]["text"]):
        return "pure_ack"
    return ""
