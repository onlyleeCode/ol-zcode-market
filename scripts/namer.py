"""Call the local model gateway and validate the returned title."""
from __future__ import annotations

import json
import re
import urllib.request
from pathlib import Path

from policy import URL_RE

PROMPT_PATH = Path(__file__).resolve().parent / "prompts" / "naming.md"
SEPARATOR = "｜"
MAX_CHARS = 48


def load_prompt() -> str:
    try:
        return PROMPT_PATH.read_text(encoding="utf-8")
    except OSError:
        return "你是会话标题编辑器。只依据输入 JSON 返回 JSON，不调用工具。"


def build_payload(turns, current_title, project_hint, conflicting_titles, max_turns=6) -> dict:
    recent = [{"role": "user", "text": turn["text"][:1200]} for turn in turns[-max_turns:]]
    return {
        "recent_turns": recent,
        "original_goal": recent[0]["text"][:1200] if recent else "",
        "current_title": current_title or "",
        "project_hint": project_hint or "",
        "conflicting_titles": conflicting_titles or [],
    }


def call_model(endpoint, model, prompt, payload, timeout_ms=15000) -> str:
    body = {
        "model": model,
        "messages": [
            {"role": "system", "content": prompt},
            {"role": "user", "content": json.dumps(payload, ensure_ascii=False)},
        ],
        "temperature": 0.2,
        "max_tokens": 200,
        "stream": False,
    }
    request = urllib.request.Request(
        endpoint,
        data=json.dumps(body, ensure_ascii=False).encode("utf-8"),
        headers={"content-type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(request, timeout=max(1, int(timeout_ms) // 1000)) as response:
        raw = response.read().decode("utf-8", "replace")
    parsed = json.loads(raw)
    choices = parsed.get("choices") or []
    if not choices:
        raise ValueError("empty choices")
    content = (choices[0].get("message") or {}).get("content")
    if not content:
        raise ValueError("empty content")
    return content


def parse_result(text: str) -> dict:
    cleaned = (text or "").strip()
    if cleaned.startswith("```"):
        cleaned = re.sub(r"^```[a-zA-Z]*\s*", "", cleaned)
        cleaned = re.sub(r"\s*```$", "", cleaned)
    start = cleaned.find("{")
    end = cleaned.rfind("}")
    if start < 0 or end <= start:
        raise ValueError("no json object")
    obj = json.loads(cleaned[start:end + 1])
    action = str(obj.get("action", "")).strip().lower()
    title = str(obj.get("title", "")).strip()
    reason = str(obj.get("reason", "")).strip()
    if action not in ("keep", "rename"):
        raise ValueError("bad action")
    return {"action": action, "title": title, "reason": reason}


def validate_title(title: str) -> bool:
    if not title or "\n" in title or "\r" in title:
        return False
    if len(title) > MAX_CHARS:
        return False
    if title.count(SEPARATOR) != 1 or "|" in title:
        return False
    left, right = title.split(SEPARATOR)
    if not left.strip() or not right.strip():
        return False
    if left != left.strip() or right != right.strip():
        return False
    # emoji + exactly one space + object
    if not re.match(r"^\S+ \S", left):
        return False
    return True


def heuristic_title(turns) -> str:
    if not turns:
        return ""
    text = URL_RE.sub("", turns[0]["text"])
    text = re.sub(r"\s+", " ", text).strip()
    if not text:
        return ""
    if len(text) > 20:
        text = text[:20].rstrip()
    return "💬 " + text + SEPARATOR + "需求处理"
