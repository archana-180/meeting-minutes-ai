"""Assemble the final meeting minutes from the individual AI outputs, and build the export document."""
from datetime import datetime
from typing import List, Optional

from ai_engine.utils import dedupe, fmt_ts


def generate_minutes(summary: str, discussion_points: List[dict], decisions: List[dict],
                     action_items: List[dict]) -> dict:
    """Clean, de-duplicate and time-order the extracted items."""
    def ordered(items: List[dict]) -> List[dict]:
        return sorted(items, key=lambda x: x.get("start_sec") or 0.0)

    return {
        "summary": (summary or "").strip(),
        "discussion_points": dedupe(ordered([p for p in discussion_points if p["text"].strip()]), "text"),
        "decisions": ordered(decisions),
        "action_items": ordered(action_items),
    }


def build_document(info: dict, speakers: List[dict], minutes: dict) -> dict:
    """Structure used by the PDF and DOCX exporters."""
    total = sum(s["talk_time_sec"] for s in speakers) or 1.0
    attendees = [
        {"name": s["name"], "talk_time_sec": s["talk_time_sec"], "share": round(100 * s["talk_time_sec"] / total)}
        for s in sorted(speakers, key=lambda s: -s["talk_time_sec"])
    ]
    dur = info.get("duration_sec")
    return {
        "title": info["title"],
        "description": info.get("description") or "",
        "date": info.get("date"),
        "duration": fmt_ts(dur) if dur else None,
        "attendees": attendees,
        "summary": minutes.get("summary", ""),
        "discussion_points": [{**p, "time": fmt_ts(p.get("start_sec"))} for p in minutes.get("discussion_points", [])],
        "decisions": [{**d, "time": fmt_ts(d.get("start_sec"))} for d in minutes.get("decisions", [])],
        "action_items": [{**a, "time": fmt_ts(a.get("start_sec"))} for a in minutes.get("action_items", [])],
        "generated_at": datetime.now().strftime("%Y-%m-%d %H:%M"),
    }
