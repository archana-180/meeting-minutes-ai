"""Speech-to-text with Whisper (via faster-whisper: same OpenAI Whisper weights, runs locally, low memory)."""
import logging
import os
from typing import Callable, Optional

from ai_engine.utils import free_memory
from backend.config import settings

log = logging.getLogger("mm")


class WhisperTranscriber:
    def __init__(self, model_size: str, device: str):
        self.model_size, self.device, self.model = model_size, device, None

    def _load(self, device: str) -> None:
        import torch  # noqa: F401  (imported first so its CUDA DLLs are available to CTranslate2 on Windows)
        from faster_whisper import WhisperModel

        compute = "float16" if device == "cuda" else "int8"
        log.info("Loading Whisper '%s' on %s (%s)", self.model_size, device, compute)
        self.model = WhisperModel(
            self.model_size, device=device, compute_type=compute,
            cpu_threads=min(os.cpu_count() or 4, 8),
            download_root=str(settings.models_dir / "whisper"),
        )

    def _run(self, wav_path: str, device: str, language: Optional[str], progress_cb) -> dict:
        if self.model is None:
            self._load(device)
        segments, info = self.model.transcribe(
            wav_path, language=language, beam_size=5, word_timestamps=True, vad_filter=True,
            vad_parameters={"min_silence_duration_ms": 500}, condition_on_previous_text=False,
        )
        total = float(info.duration or 1.0)
        out = []
        for seg in segments:  # lazy generator: long files are streamed, not held in memory
            words = [{"word": w.word, "start": float(w.start), "end": float(w.end), "prob": float(w.probability)}
                     for w in (seg.words or [])]
            out.append({"start": float(seg.start), "end": float(seg.end), "text": seg.text.strip(), "words": words})
            if progress_cb:
                progress_cb(min(seg.end / total, 1.0))
        return {"language": info.language, "duration": total, "segments": out}

    def transcribe(self, wav_path: str, language: Optional[str] = None,
                   progress_cb: Optional[Callable[[float], None]] = None) -> dict:
        try:
            return self._run(wav_path, self.device, language, progress_cb)
        except Exception as exc:
            if self.device != "cuda":
                raise
            log.warning("GPU transcription failed (%s). Falling back to CPU.", exc)
            self.unload()
            self.device = "cpu"
            return self._run(wav_path, "cpu", language, progress_cb)

    def unload(self) -> None:
        self.model = None
        free_memory()
