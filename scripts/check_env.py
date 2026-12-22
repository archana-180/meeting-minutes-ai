"""Environment check. Run from the project root:  python scripts/check_env.py"""
import importlib
import shutil
import socket
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
results = []


def check(name, ok, detail=""):
    results.append(ok)
    print(f"[{'PASS' if ok else 'FAIL'}] {name}" + (f" - {detail}" if detail else ""))


def port_open(host, port):
    try:
        with socket.create_connection((host, port), timeout=2):
            return True
    except OSError:
        return False


v = sys.version_info
check("Python 3.10 or 3.11", (3, 10) <= (v.major, v.minor) <= (3, 11), f"found {v.major}.{v.minor}")
for exe in ("ffmpeg", "ffprobe", "node", "npm"):
    check(f"{exe} on PATH", shutil.which(exe) is not None)
for mod in ("fastapi", "sqlalchemy", "celery", "redis", "faster_whisper", "pyannote.audio",
            "transformers", "soundfile", "docx", "reportlab", "dateparser"):
    try:
        importlib.import_module(mod)
        check(f"import {mod}", True)
    except Exception as e:
        check(f"import {mod}", False, str(e)[:90])
try:
    import torch

    detail = (f"{torch.cuda.get_device_name(0)}, {torch.cuda.get_device_properties(0).total_memory / 1e9:.1f} GB VRAM"
              if torch.cuda.is_available() else "no CUDA GPU -> CPU mode (works, slower)")
    check(f"torch {torch.__version__}", True, detail)
except Exception as e:
    check("torch", False, str(e)[:90])

from backend.config import settings  # noqa: E402

check(".env exists", (ROOT / ".env").exists())
check("SECRET_KEY changed from default", settings.SECRET_KEY != "change-me")
check("HF_TOKEN set (speaker identification)", bool(settings.HF_TOKEN), "optional, but without it all speech is one speaker")
check("PostgreSQL reachable (localhost:5432)", port_open("localhost", 5432), "run: docker compose up -d")
check("Redis reachable (localhost:6379)", port_open("localhost", 6379), "run: docker compose up -d")
try:
    from database.session import engine

    with engine.connect():
        pass
    check("Database login works", True)
except Exception as e:
    check("Database login works", False, str(e)[:120])

print()
print("All checks passed." if all(results) else f"{results.count(False)} check(s) failed - see README 'Troubleshooting'.")
sys.exit(0 if all(results) else 1)
