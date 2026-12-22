"""Helpers shared by routers: build the export payload and compute talk time."""
from collections import defaultdict
from typing import Dict

from sqlalchemy.orm import Session

from database.models import Meeting
from minutes_generation.builder import build_document


def talk_time(meeting: Meeting) -> Dict[int, float]:
    totals: Dict[int, float] = defaultdict(float)
    for seg in meeting.segments:
        if seg.speaker_id is not None:
            totals[seg.speaker_id] += max(0.0, seg.end_sec - seg.start_sec)
    return dict(totals)


def minutes_payload(db: Session, meeting: Meeting) -> dict:
    """Current (possibly user-edited) minutes as a plain dict for PDF/DOCX export."""
    names = {s.id: s.display_name for s in meeting.speakers}
    tt = talk_time(meeting)
    speakers = [{"name": s.display_name, "talk_time_sec": tt.get(s.id, 0.0)} for s in meeting.speakers]
    minutes = {
        "summary": meeting.minutes.summary if meeting.minutes else "",
        "discussion_points": [{"text": p.text, "start_sec": p.start_sec} for p in meeting.discussion_points],
        "decisions": [
            {"text": d.text, "speaker": names.get(d.speaker_id), "start_sec": d.start_sec} for d in meeting.decisions
        ],
        "action_items": [
            {
                "description": a.description,
                "assignee": a.assignee,
                "deadline": a.deadline.isoformat() if a.deadline else (a.deadline_text or None),
                "status": a.status,
                "start_sec": a.start_sec,
            }
            for a in meeting.action_items
        ],
    }
    info = {
        "title": meeting.title,
        "description": meeting.description,
        "date": meeting.meeting_date.isoformat() if meeting.meeting_date else meeting.created_at.date().isoformat(),
        "duration_sec": meeting.duration_sec,
    }
    return build_document(info, speakers, minutes)
