"""Hierarchical (map-reduce) summarisation with a Hugging Face seq2seq model (BART family).

Long meetings never fit in one model call, so: summarise each chunk -> combine -> summarise again until it fits.
The per-chunk summaries (with their start time) double as the "key discussion points" timeline.
"""
import logging
import re
from typing import Callable, List, Optional

from ai_engine.utils import free_memory

log = logging.getLogger("mm")


class Summarizer:
    def __init__(self, model_name: str, device: str):
        import torch
        from transformers import AutoModelForSeq2SeqLM, AutoTokenizer

        self.torch, self.device = torch, device
        log.info("Loading summarisation model %s on %s", model_name, device)
        self.tok = AutoTokenizer.from_pretrained(model_name)
        self.model = AutoModelForSeq2SeqLM.from_pretrained(model_name).to(device).eval()
        self.max_in = min(int(getattr(self.tok, "model_max_length", 1024) or 1024), 1024)

    def summarize(self, text: str, max_new: int = 120, min_new: int = 30) -> str:
        inputs = self.tok(text, return_tensors="pt", truncation=True, max_length=self.max_in).to(self.device)
        n_in = inputs["input_ids"].shape[1]
        max_new = min(max_new, max(24, n_in // 2))
        min_new = min(min_new, max_new // 2)
        with self.torch.no_grad():
            out = self.model.generate(
                **inputs, num_beams=4, max_new_tokens=max_new, min_new_tokens=min_new, min_length=0,
                no_repeat_ngram_size=3, early_stopping=True,
            )
        return _clean(self.tok.decode(out[0], skip_special_tokens=True))

    def reduce(self, pieces: List[str], level: int = 0) -> str:
        if len(pieces) == 1:
            return pieces[0]
        joined = " ".join(pieces)
        if len(joined.split()) <= 600 or level >= 4:
            return self.summarize(joined, max_new=220, min_new=60)
        groups, cur, n = [], [], 0
        for p in pieces:
            w = len(p.split())
            if cur and n + w > 600:
                groups.append(cur)
                cur, n = [], 0
            cur.append(p)
            n += w
        groups.append(cur)
        return self.reduce([self.summarize(" ".join(g), max_new=150, min_new=40) for g in groups], level + 1)

    def unload(self) -> None:
        self.model = None
        free_memory()


def _clean(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip()


def summarize_meeting(s: Summarizer, chunks: List[dict],
                      progress_cb: Optional[Callable[[float], None]] = None) -> dict:
    """chunks from ai_engine.chunking.build_chunks -> {"summary": str, "discussion_points": [{text, start_sec}]}"""
    points = []
    for i, c in enumerate(chunks):
        n_words = len(c["text"].split())
        text = _clean(c["text"].replace("\n", " ")) if n_words < 35 else s.summarize(c["text"].replace("\n", " "), 110, 25)
        points.append({"text": text, "start_sec": c["start_sec"]})
        if progress_cb:
            progress_cb((i + 1) / (len(chunks) + 1))
    summary = s.reduce([p["text"] for p in points]) if points else ""
    if progress_cb:
        progress_cb(1.0)
    return {"summary": summary, "discussion_points": points}
