import gc
import logging
import re
from difflib import SequenceMatcher
from typing import Iterable, List, Optional

from backend.config import settings

log = logging.getLogger("mm")


def resolve_device() -> str:
    """'cuda' if an NVIDIA GPU is usable (and allowed by DEVICE in .env), else 'cpu'."""
    want = settings.DEVICE.lower()
    if want == "cpu":
        return "cpu"
    try:
        import torch

        return "cuda" if torch.cuda.is_available() else "cpu"
    except Exception:
        return "cpu"


def free_memory() -> None:
    gc.collect()
    try:
        import torch

        if torch.cuda.is_available():
            torch.cuda.empty_cache()
    except Exception:
        pass


def fmt_ts(sec: Optional[float]) -> str:
    if sec is None:
        return "--:--:--"
    sec = max(0, int(sec))
    return f"{sec // 3600:02d}:{(sec % 3600) // 60:02d}:{sec % 60:02d}"


def parse_ts(value) -> Optional[float]:
    """'HH:MM:SS' or 'MM:SS' -> seconds. Returns None when it cannot be parsed."""
    if not isinstance(value, str):
        return None
    m = re.fullmatch(r"\s*\[?(?:(\d{1,2}):)?(\d{1,2}):(\d{2})\]?\s*", value)
    if not m:
        return None
    h, mi, s = int(m.group(1) or 0), int(m.group(2)), int(m.group(3))
    return float(h * 3600 + mi * 60 + s)


def dedupe(items: List[dict], key: str, threshold: float = 0.82) -> List[dict]:
    """Drop items whose `key` text is (nearly) identical to an earlier one."""
    kept: List[dict] = []
    for it in items:
        norm = re.sub(r"\W+", " ", it[key].lower()).strip()
        if any(SequenceMatcher(None, norm, re.sub(r"\W+", " ", k[key].lower()).strip()).ratio() >= threshold
               for k in kept):
            continue
        kept.append(it)
    return kept


def grounded(text: str, source: str, min_ratio: float = 0.5) -> bool:
    """Cheap hallucination guard: enough of the extracted text's content words must occur in the source."""
    words = [w for w in re.findall(r"\w+", text.lower()) if len(w) > 3]
    if not words:
        return True
    src = set(re.findall(r"\w+", source.lower()))
    return sum(w in src for w in words) / len(words) >= min_ratio


def sentences(text: str) -> Iterable[str]:
    return [s.strip() for s in re.split(r"(?<=[.!?])\s+", text) if s.strip()]
