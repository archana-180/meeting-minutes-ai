"""Speaker diarization with pyannote.audio (who spoke when)."""
import logging
from typing import Callable, List, Optional

from ai_engine.utils import free_memory
from backend.config import settings

log = logging.getLogger("mm")
PIPELINE_ID = "pyannote/speaker-diarization-3.1"


class Diarizer:
    def __init__(self, device: str):
        import torch
        from pyannote.audio import Pipeline

        self.torch, self.device = torch, device
        log.info("Loading pyannote diarization pipeline on %s", device)
        pipeline = Pipeline.from_pretrained(PIPELINE_ID, use_auth_token=settings.HF_TOKEN or None)
        if pipeline is None:
            raise RuntimeError(
                "Could not load the pyannote model. Check that HF_TOKEN in .env is valid and that you accepted the "
                "terms on https://huggingface.co/pyannote/speaker-diarization-3.1 and "
                "https://huggingface.co/pyannote/segmentation-3.0"
            )
        self.pipeline = pipeline.to(torch.device(device))

    def diarize(self, wav_path: str, num_speakers: Optional[int] = None,
                progress_cb: Optional[Callable[[float], None]] = None) -> List[dict]:
        import soundfile as sf

        # Load audio ourselves (avoids torchaudio backend problems on Windows).
        data, sr = sf.read(wav_path, dtype="float32", always_2d=True)
        audio = {"waveform": self.torch.from_numpy(data.T.copy()), "sample_rate": sr}

        def hook(step_name, step_artifact, file=None, total=None, completed=None):
            base = {"segmentation": 0.0, "embeddings": 0.45}.get(step_name)
            if progress_cb and base is not None and total and completed is not None:
                progress_cb(min(base + 0.45 * completed / total, 0.95))

        kwargs = {"num_speakers": num_speakers} if num_speakers else {}
        result = self.pipeline(audio, hook=hook, **kwargs)
        turns = [{"start": float(t.start), "end": float(t.end), "speaker": spk}
                 for t, _, spk in result.itertracks(yield_label=True)]
        return sorted(turns, key=lambda x: x["start"])

    def unload(self) -> None:
        self.pipeline = None
        free_memory()
