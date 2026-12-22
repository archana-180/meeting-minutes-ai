"""Extract action items (task, owner, deadline) with a local LLM; dateparser turns deadline phrases into dates."""
import re
from datetime import date
from typing import Callable, List, Optional

from action_extraction.deadlines import DEADLINE_RE, parse_deadline
from ai_engine.utils import dedupe, grounded, parse_ts, sentences

SYSTEM = (
    "You are a meticulous meeting secretary. From the meeting transcript excerpt, list the ACTION ITEMS: concrete "
    "tasks that someone committed to or was asked to do after the meeting. Ignore decisions and general discussion. "
    "Reply with a JSON array and nothing else. Each element must look like "
    '{"task": "<what must be done>", "assignee": "<person responsible, or null>", '
    '"deadline": "<deadline phrase exactly as spoken, e.g. next Friday, or null>", "time": "HH:MM:SS"}. '
    "If the excerpt contains no action items, reply with []."
)

CUE = re.compile(
    r"\b(i(?:'ll| will| can take| am going to|'m going to)|action item|(?:can|could|would) you|"
    r"needs? to|have to|follow up|take care of|take ownership|responsible for|please (?:send|prepare|share|update|"
    r"review|schedule|check|draft|submit|create|finish|complete))\b", re.I)
FIRST_PERSON = re.compile(r"\bi(?:'ll| will| can take| am going to|'m going to)\b", re.I)


def rule_based(chunk: dict, base: Optional[date]) -> List[dict]:
    out = []
    for u in chunk["utterances"]:
        for s in sentences(u["text"]):
            if CUE.search(s):
                m = DEADLINE_RE.search(s)
                phrase = m.group(1) if m else None
                out.append({
                    "description": s, "assignee": u["speaker_name"] if FIRST_PERSON.search(s) else None,
                    "deadline_text": phrase, "deadline": parse_deadline(phrase, base), "start_sec": u["start"],
                })
    return out


def _normalize(data: list, chunk: dict, base: Optional[date]) -> List[dict]:
    out = []
    for d in data:
        if not isinstance(d, dict):
            continue
        task = d.get("task") or d.get("description") or d.get("action")
        if not isinstance(task, str) or len(task.strip()) < 6 or not grounded(task, chunk["text"], 0.4):
            continue
        phrase = d.get("deadline") if isinstance(d.get("deadline"), str) else None
        assignee = d.get("assignee") if isinstance(d.get("assignee"), str) else None
        if assignee and assignee.strip().lower() in {"null", "none", "n/a", "unknown", ""}:
            assignee = None
        t = parse_ts(d.get("time"))
        if t is None or not (chunk["start_sec"] - 5 <= t <= chunk["end_sec"] + 5):
            t = chunk["start_sec"]
        out.append({
            "description": task.strip(), "assignee": assignee,
            "deadline_text": phrase if phrase and parse_deadline(phrase, base) else None,
            "deadline": parse_deadline(phrase, base), "start_sec": t,
        })
    return out


def extract_action_items(llm, chunks: List[dict], meeting_date: Optional[date] = None,
                         progress_cb: Optional[Callable[[float], None]] = None) -> List[dict]:
    results: List[dict] = []
    for i, c in enumerate(chunks):
        data = llm.ask_json(SYSTEM, f"Transcript excerpt:\n{c['text_ts']}\n\nJSON array of action items:")
        results.extend(rule_based(c, meeting_date) if data is None else _normalize(data, c, meeting_date))
        if progress_cb:
            progress_cb((i + 1) / len(chunks))
    return dedupe(results, "description")
