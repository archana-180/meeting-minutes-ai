"""Merge Whisper words with pyannote speaker turns into speaker-labelled utterances."""
import re
from bisect import bisect_right
from typing import List, Optional

DEFAULT_SPEAKER = "SPEAKER_00"


def _index(turns: List[dict]):
    turns = sorted(turns, key=lambda t: (t["start"], t["end"]))
    starts, prefix_max, m = [], [], float("-inf")
    for t in turns:
        starts.append(t["start"])
        m = max(m, t["end"])
        prefix_max.append(m)
    return turns, starts, prefix_max


def _speaker_for(ws: float, we: float, turns, starts, prefix_max, max_gap: float) -> Optional[str]:
    """Speaker whose turn overlaps the word most; otherwise the nearest turn within `max_gap` seconds."""
    we = max(we, ws + 0.02)
    hi = bisect_right(starts, we)
    best, best_ov, i = None, 0.0, hi - 1
    while i >= 0 and prefix_max[i] > ws:  # no earlier turn can reach this word once prefix_max <= ws
        t = turns[i]
        ov = min(we, t["end"]) - max(ws, t["start"])
        if ov > best_ov:
            best, best_ov = t["speaker"], ov
        i -= 1
    if best:
        return best
    mid, nearest, dist = (ws + we) / 2, None, max_gap
    for j in (hi - 1, hi):
        if 0 <= j < len(turns):
            t = turns[j]
            d = max(t["start"] - mid, mid - t["end"], 0.0)
            if d < dist:
                nearest, dist = t["speaker"], d
    return nearest


def _flatten_words(segments: List[dict]) -> List[dict]:
    words = []
    for seg in segments:
        if seg.get("words"):
            words.extend({"text": w["word"], "start": w["start"], "end": w["end"], "prob": w.get("prob")}
                         for w in seg["words"])
        elif seg.get("text"):  # model gave no word timestamps: treat the segment as one unit
            words.append({"text": " " + seg["text"].strip(), "start": seg["start"], "end": seg["end"], "prob": None})
    return words


def align(whisper_segments: List[dict], turns: List[dict], max_pause: float = 1.5,
          max_words: int = 70, max_gap: float = 1.0) -> List[dict]:
    """Returns [{start, end, speaker, text, confidence}] ordered by time.

    1. every word gets the speaker with the largest time overlap
    2. words with no overlapping turn take the nearest turn (<= max_gap s) or inherit a neighbour's speaker
    3. one-word speaker "flicker" inside a longer turn is smoothed out
    4. consecutive words of one speaker are merged into utterances (split on long pauses / very long runs)
    """
    words = _flatten_words(whisper_segments)
    if not words:
        return []
    t, starts, pm = _index(turns) if turns else ([], [], [])
    labels = [_speaker_for(w["start"], w["end"], t, starts, pm, max_gap) if t else DEFAULT_SPEAKER for w in words]

    last = None  # forward fill, then backward fill the leading gap
    for i, lab in enumerate(labels):
        if lab is None:
            labels[i] = last
        else:
            last = lab
    first = next((l for l in labels if l), DEFAULT_SPEAKER)
    labels = [l or first for l in labels]

    for i in range(1, len(words) - 1):  # smoothing
        if labels[i - 1] == labels[i + 1] != labels[i] and (words[i]["end"] - words[i]["start"]) < 0.3:
            labels[i] = labels[i - 1]

    utterances, cur = [], None
    for w, spk in zip(words, labels):
        split = (
            cur is None or spk != cur["speaker"] or (w["start"] - cur["end"]) > max_pause
            or (cur["n"] >= max_words and re.search(r"[.!?]$", cur["text"].strip()) is not None)
            or cur["n"] >= max_words + 30
        )
        if split:
            if cur:
                utterances.append(cur)
            cur = {"start": w["start"], "end": w["end"], "speaker": spk, "text": "", "n": 0, "probs": []}
        cur["text"] += w["text"]
        cur["end"] = max(cur["end"], w["end"])
        cur["n"] += 1
        if w["prob"] is not None:
            cur["probs"].append(w["prob"])
    utterances.append(cur)

    return [
        {
            "start": round(u["start"], 2),
            "end": round(u["end"], 2),
            "speaker": u["speaker"],
            "text": re.sub(r"\s+", " ", u["text"]).strip(),
            "confidence": round(sum(u["probs"]) / len(u["probs"]), 3) if u["probs"] else None,
        }
        for u in utterances
        if u["text"].strip()
    ]
