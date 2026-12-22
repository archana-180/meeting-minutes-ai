"""Run the AI pipeline on one audio file WITHOUT the web app / database, to test the models.
Usage:  python scripts/pipeline_cli.py path\\to\\meeting.mp3 [--speakers 2]
"""
import argparse
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from ai_engine.utils import fmt_ts, resolve_device  # noqa: E402
from audio_processing.preprocess import preprocess  # noqa: E402
from backend.config import settings  # noqa: E402
from transcript_alignment.aligner import align  # noqa: E402

ap = argparse.ArgumentParser()
ap.add_argument("audio")
ap.add_argument("--speakers", type=int, default=None)
args = ap.parse_args()

device = resolve_device()
print(f"Device: {device}")
work = Path(tempfile.mkdtemp(prefix="mm_cli_"))
meta = preprocess(Path(args.audio), work)
print(f"Preprocessed ({meta['duration']:.0f}s)")

from transcription.whisper_transcriber import WhisperTranscriber  # noqa: E402

tr = WhisperTranscriber(settings.WHISPER_MODEL, device).transcribe(
    meta["wav_path"], settings.WHISPER_LANGUAGE or None, lambda f: print(f"\rTranscribing {f:4.0%}", end="", flush=True))
print(f"\nLanguage: {tr['language']}, {len(tr['segments'])} segments")

turns = []
if settings.HF_TOKEN and settings.DIARIZATION_ENABLED:
    from speaker_diarization.diarizer import Diarizer  # noqa: E402

    turns = Diarizer(device).diarize(meta["wav_path"], args.speakers, lambda f: print(f"\rDiarizing {f:4.0%}", end="", flush=True))
    print(f"\nFound {len({t['speaker'] for t in turns})} speakers")
else:
    print("HF_TOKEN not set: skipping speaker identification")

for u in align(tr["segments"], turns):
    print(f"[{fmt_ts(u['start'])}] {u['speaker']}: {u['text']}")
