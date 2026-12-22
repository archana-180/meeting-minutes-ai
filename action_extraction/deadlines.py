import re
from datetime import date, datetime, time, timedelta
from typing import Optional

import dateparser

_NONE = {"", "none", "null", "n/a", "na", "not specified", "unspecified", "no deadline", "tbd", "unknown"}
_PREFIX = re.compile(r"^(?:by|before|until|till|on|due|no later than|within)\s+(?:the\s+)?", re.I)


def parse_deadline(phrase: Optional[str], base: Optional[date] = None) -> Optional[date]:
    """'by next Friday' / 'tomorrow' / 'end of the month' / '15 March' -> date (relative to the meeting date)."""
    if not phrase or not isinstance(phrase, str) or phrase.strip().lower() in _NONE:
        return None
    base = base or date.today()
    p = _PREFIX.sub("", phrase.strip())

    if re.fullmatch(r"end of (?:the )?week", p, re.I):  # upcoming Friday
        return base + timedelta(days=(4 - base.weekday()) % 7)
    if re.fullmatch(r"end of (?:the )?month", p, re.I):
        nxt = (base.replace(day=28) + timedelta(days=4)).replace(day=1)
        return nxt - timedelta(days=1)
    if re.fullmatch(r"end of (?:the )?day|eod|today", p, re.I):
        return base

    dt = dateparser.parse(
        p, settings={"RELATIVE_BASE": datetime.combine(base, time(9, 0)), "PREFER_DATES_FROM": "future"}
    )
    return dt.date() if dt else None


# Finds a deadline expression inside a sentence (used by the rule-based fallback).
DEADLINE_RE = re.compile(
    r"\b((?:by|before|until|no later than)\s+(?:the\s+)?(?:end of (?:the )?(?:day|week|month)|"
    r"(?:next\s+|this\s+)?(?:monday|tuesday|wednesday|thursday|friday|saturday|sunday)|tomorrow|tonight|"
    r"next week|next month|\d{1,2}(?:st|nd|rd|th)?(?:\s+of)?\s+[A-Za-z]+|[A-Za-z]+\s+\d{1,2}(?:st|nd|rd|th)?))",
    re.I,
)
