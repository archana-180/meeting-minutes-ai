"""Download every AI model once (needs internet). After this the app runs fully offline.
Run:  python scripts/download_models.py
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from backend.config import settings  # noqa: E402


def step(msg):
    print(f"\n=== {msg} ===", flush=True)


step(f"Whisper '{settings.WHISPER_MODEL}'")
from faster_whisper import WhisperModel  # noqa: E402

WhisperModel(settings.WHISPER_MODEL, device="cpu", compute_type="int8", download_root=str(settings.models_dir / "whisper"))
print("ok")

step(f"Summariser '{settings.SUMMARY_MODEL}'")
from transformers import AutoModelForCausalLM, AutoModelForSeq2SeqLM, AutoTokenizer  # noqa: E402

AutoTokenizer.from_pretrained(settings.SUMMARY_MODEL)
AutoModelForSeq2SeqLM.from_pretrained(
    settings.SUMMARY_MODEL,
    weights_only=False
)
print("ok")

step(f"Extraction LLM '{settings.LLM_MODEL}'")
AutoTokenizer.from_pretrained(settings.LLM_MODEL)
AutoModelForCausalLM.from_pretrained(settings.LLM_MODEL)
print("ok")

step("pyannote speaker diarization")
if not settings.HF_TOKEN:
    print("SKIPPED: HF_TOKEN is empty in .env. Speaker identification will be off until you add it (README step 4).")
else:
    from pyannote.audio import Pipeline  # noqa: E402

    p = Pipeline.from_pretrained("pyannote/speaker-diarization-3.1", use_auth_token=settings.HF_TOKEN)
    print("ok" if p else "FAILED: accept the model terms on huggingface.co (README step 4).")

print("\nDone. Models are stored in", settings.models_dir)
