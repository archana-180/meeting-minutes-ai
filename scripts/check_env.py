"""Environment verification for Phase 2. Run: python scripts/check_env.py"""
import importlib
import os
import shutil
import socket
import subprocess
import sys
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent.parent
load_dotenv(ROOT / ".env")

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


# Python
v = sys.version_info
check("Python 3.10 or 3.11", (3, 10) <= (v.major, v.minor) <= (3, 11), f"found {v.major}.{v.minor}")

# Executables
for exe in ("ffmpeg", "node", "git"):
    path = shutil.which(exe)
    check(f"{exe} installed", path is not None, path or "not found on PATH")

# Python packages
for mod in ("fastapi", "sqlalchemy", "celery", "redis", "faster_whisper",
            "pyannote.audio", "transformers", "pydub", "docx", "reportlab", "dateparser"):
    try:
        importlib.import_module(mod)
        check(f"import {mod}", True)
    except Exception as e:
        check(f"import {mod}", False, str(e)[:80])

# Torch and GPU
try:
    import torch
    cuda = torch.cuda.is_available()
    detail = torch.cuda.get_device_name(0) + f", {torch.cuda.get_device_properties(0).total_memory / 1e9:.1f} GB VRAM" if cuda else "no CUDA GPU, CPU mode"
    check(f"torch {torch.__version__}", True, detail)
except Exception as e:
    check("torch", False, str(e)[:80])

# Services
check("PostgreSQL reachable (localhost:5432)", port_open("localhost", 5432), "run: docker compose up -d")
check("Redis reachable (localhost:6379)", port_open("localhost", 6379), "run: docker compose up -d")

# Config
check(".env exists", (ROOT / ".env").exists())
check("SECRET_KEY set", os.getenv("SECRET_KEY", "change-me") != "change-me")
check("HF_TOKEN set (needed for pyannote)", bool(os.getenv("HF_TOKEN")))

# Storage
for d in ("storage/audio", "storage/exports", "storage/models"):
    check(f"{d} exists", (ROOT / d).is_dir())

print()
if all(results):
    print("All checks passed. Ready for Phase 3.")
else:
    print(f"{results.count(False)} check(s) failed. Fix them and re-run.")
    sys.exit(1)