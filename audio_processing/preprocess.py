"""Audio preprocessing with ffmpeg: any input -> 16 kHz mono WAV (for AI) + small MP3 (for the browser player)."""
import shutil
import subprocess
from pathlib import Path


def _need(exe: str) -> str:
    path = shutil.which(exe)
    if not path:
        raise RuntimeError(f"'{exe}' was not found on PATH. Install FFmpeg (winget install -e --id Gyan.FFmpeg) "
                           "and restart the terminal.")
    return path


def _run(cmd: list) -> None:
    proc = subprocess.run(cmd, capture_output=True, text=True)
    if proc.returncode != 0:
        raise RuntimeError(f"ffmpeg failed: {proc.stderr[-800:]}")


def probe_duration(path: Path) -> float:
    proc = subprocess.run(
        [_need("ffprobe"), "-v", "error", "-show_entries", "format=duration", "-of", "default=nw=1:nk=1", str(path)],
        capture_output=True, text=True,
    )
    try:
        return float(proc.stdout.strip())
    except ValueError:
        raise RuntimeError("Could not read the audio file. It may be corrupt or not an audio/video file.")


def preprocess(input_path: Path, out_dir: Path) -> dict:
    """Returns {"wav_path", "playback_path", "duration"}.

    * mono, 16 kHz, 16-bit PCM (what Whisper and pyannote expect)
    * high-pass filter (removes rumble) + loudness normalisation (helps quiet speakers)
    """
    ffmpeg = _need("ffmpeg")
    out_dir.mkdir(parents=True, exist_ok=True)
    duration = probe_duration(input_path)
    wav, mp3 = out_dir / "audio.wav", out_dir / "playback.mp3"

    _run([ffmpeg, "-y", "-i", str(input_path), "-vn", "-ac", "1", "-ar", "16000",
          "-af", "highpass=f=80,loudnorm=I=-16:TP=-1.5:LRA=11", "-c:a", "pcm_s16le", str(wav)])
    _run([ffmpeg, "-y", "-i", str(input_path), "-vn", "-ac", "1", "-ar", "24000", "-b:a", "48k", str(mp3)])
    return {"wav_path": str(wav), "playback_path": str(mp3), "duration": duration}
