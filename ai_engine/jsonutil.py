import json
import re
from typing import Any, Optional


def extract_json(text: str) -> Optional[Any]:
    """Pull a JSON array/object out of an LLM reply (handles code fences, chatter and truncated arrays)."""
    text = re.sub(r"```(?:json)?", "", text or "").strip()
    idx = [i for i in (text.find("["), text.find("{")) if i != -1]
    if not idx:
        return None
    s = min(idx)
    close_c = "]" if text[s] == "[" else "}"
    e = text.rfind(close_c)
    if e > s:
        try:
            return json.loads(text[s : e + 1])
        except json.JSONDecodeError:
            pass
    out = []  # salvage complete objects from a truncated / malformed array
    for obj in re.findall(r"\{[^{}]*\}", text[s:]):
        try:
            out.append(json.loads(obj))
        except json.JSONDecodeError:
            continue
    return out or None


def as_list(data: Any) -> Optional[list]:
    if data is None:
        return None
    if isinstance(data, list):
        return data
    if isinstance(data, dict):
        for v in data.values():
            if isinstance(v, list):
                return v
        return [data]
    return None
