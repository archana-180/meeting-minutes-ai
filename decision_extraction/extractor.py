"""Extract decisions made in the meeting (local LLM, with a rule-based fallback if the model output is unusable)."""
import re
from typing import Callable, List, Optional

from ai_engine.utils import dedupe, grounded, parse_ts, sentences

SYSTEM = (
    "You are a meticulous meeting secretary. From the meeting transcript excerpt, list ONLY the decisions the "
    "participants explicitly made or agreed on. Do not include open discussion, suggestions that were not accepted, "
    "or tasks assigned to people. Reply with a JSON array and nothing else. Each element must look like "
    '{"decision": "<one clear sentence>", "speaker": "<who announced or confirmed it>", "time": "HH:MM:SS"}. '
    "If the excerpt contains no decisions, reply with []."
)

CUE = re.compile(
    r"\b(we(?:'ve| have)? decided|we decide|decision is|we(?:'ll| will| are going to|'re going to) go with|"
    r"let'?s go with|we agreed|agreed to|we(?:'ll| will) proceed|approved|finali[sz]ed|settled on|"
    r"final decision|it'?s settled|going forward we)\b", re.I)


def rule_based(chunk: dict) -> List[dict]:
    out = []
    for u in chunk["utterances"]:
        for s in sentences(u["text"]):
            if CUE.search(s):
                out.append({"text": s, "speaker": u["speaker_name"], "start_sec": u["start"]})
    return out


def _normalize(data: list, chunk: dict) -> List[dict]:
    out = []
    for d in data:
        if not isinstance(d, dict):
            continue
        text = d.get("decision") or d.get("text")
        if not isinstance(text, str) or len(text.strip()) < 8 or not grounded(text, chunk["text"]):
            continue
        t = parse_ts(d.get("time"))
        if t is None or not (chunk["start_sec"] - 5 <= t <= chunk["end_sec"] + 5):
            t = chunk["start_sec"]
        spk = d.get("speaker")
        out.append({"text": text.strip(), "speaker": spk if isinstance(spk, str) else None, "start_sec": t})
    return out


def extract_decisions(llm, chunks: List[dict], progress_cb: Optional[Callable[[float], None]] = None) -> List[dict]:
    results: List[dict] = []
    for i, c in enumerate(chunks):
        data = llm.ask_json(SYSTEM, f"Transcript excerpt:\n{c['text_ts']}\n\nJSON array of decisions:")
        results.extend(rule_based(c) if data is None else _normalize(data, c))
        if progress_cb:
            progress_cb((i + 1) / len(chunks))
    return dedupe(results, "text")
