# AI Meeting Minutes with Speaker Identification

Upload a meeting recording and get a transcript labelled by speaker, a summary, key discussion points, decisions,
action items with owners and deadlines, audio-synced playback, editable minutes, and PDF / Word export.

**Everything runs on your own computer.** No cloud services, no API keys for AI. Models are downloaded once from
Hugging Face and then run offline. Recordings, transcripts and the database never leave your machine.

|What|Technology|
|-|-|
|Frontend|React 18, Vite, React Router, Axios (http://localhost:5173)|
|Backend|FastAPI, Pydantic, SQLAlchemy (http://localhost:8000, docs at /docs)|
|Speech to text|OpenAI Whisper weights, run with faster-whisper|
|Who spoke when|pyannote.audio 3.1|
|Summary|Hugging Face Transformers (BART family), hierarchical for long meetings|
|Decisions / action items|Qwen2.5-Instruct (local, Transformers) + dateparser for deadlines|
|Database / queue|PostgreSQL + Redis, both in Docker on your machine|
|Background jobs|Celery worker|

\---

## Requirements

* Windows 10 or 11 (64-bit). macOS/Linux notes are at the end.
* 16 GB RAM recommended (8 GB works with smaller models, see "Choosing models").
* About 15 GB free disk space (models plus recordings).
* Internet for the one-time install and model download.
* An NVIDIA GPU is **optional**. Without one everything works, just slower (see "Speed").

\---

## Quick start (step by step)

### Step 1. Install the prerequisites (once)

Open **PowerShell** and run:

```powershell
winget install -e --id Python.Python.3.11
winget install -e --id OpenJS.NodeJS.LTS
winget install -e --id Gyan.FFmpeg
winget install -e --id Docker.DockerDesktop
```

Then:

1. **Close PowerShell and open a new one** (so the new programs are found).
2. Start **Docker Desktop** and wait until it says it is running. It may ask you to restart Windows (it needs WSL2).
3. Check everything is installed:

```powershell
py -3.11 --version
node --version
ffmpeg -version
docker --version
```

### Step 2. Unzip the project

Unzip `meeting-minutes-ai.zip` to a simple path without special characters, for example `C:\\meeting-minutes-ai`.

### Step 3. Run the setup script (once, takes 10 to 20 minutes)

Double-click **`setup.bat`**, or in PowerShell:

```powershell
cd C:\\meeting-minutes-ai
powershell -ExecutionPolicy Bypass -File scripts\\setup.ps1
```

It creates a Python virtual environment, installs PyTorch (the GPU build if it finds an NVIDIA GPU, otherwise the
CPU build), installs all Python and frontend packages, and creates your `.env` file with a random `SECRET\_KEY`.

### Step 4. Get a Hugging Face token (for speaker identification)

Speaker identification uses pyannote, which requires a free account. You do this once; afterwards it works offline.

1. Create a free account at https://huggingface.co
2. Open https://huggingface.co/settings/tokens, create a token with **Read** access and copy it.
3. Open these two pages while logged in and click the button to accept the terms:

   * https://huggingface.co/pyannote/speaker-diarization-3.1
   * https://huggingface.co/pyannote/segmentation-3.0
4. Open the `.env` file in Notepad and paste the token: `HF\_TOKEN=hf\_xxxxxxxxxxxx`

If you skip this step the app still works, but every sentence is attributed to a single speaker and the meeting
page shows a notice. You can add the token later and press **Reprocess**.

### Step 5. Download the AI models (once, 3 to 6 GB)

```powershell
cd C:\\meeting-minutes-ai
.\\.venv\\Scripts\\python.exe scripts\\download\_models.py
```

Downloads Whisper, the summariser, the extraction model and (with a token) pyannote into `storage\\models`.

### Step 6. Check your setup (optional but recommended)

Make sure Docker Desktop is running, then:

```powershell
docker compose up -d
.\\.venv\\Scripts\\python.exe scripts\\check\_env.py
```

Every line should say `PASS` (the `HF\_TOKEN` line is optional).

### Step 7. Start the application

Double-click **`start\_all.bat`**. It starts PostgreSQL and Redis, then opens three windows
(**MM API**, **MM Worker**, **MM Frontend**) and your browser.

* Application: http://localhost:5173
* API documentation: http://localhost:8000/docs

Leave the three windows open while you use the app. To stop, close them and run `stop\_all.bat`.

### Step 8. Use it

1. Click **Create an account** and sign in.
2. On the Dashboard, enter a title, choose a recording (mp3, wav, m4a, mp4, ogg, flac, webm, mkv...), and press
**Upload and generate minutes**. If you know how many people spoke, enter it; it improves speaker separation.
3. Watch the progress bar. You can leave the page. The first run is slower because models load for the first time.
4. When it is ready:

   * Click any transcript line to play the audio from that moment; the current line highlights while playing.
   * **Speakers** tab: rename "Speaker 1" to a real name once, and it changes everywhere.
   * **Minutes** tab: edit the summary, discussion points, decisions and action items (owner, deadline, done).
Press **Save changes**.
   * **Export PDF** or **Export Word** downloads the current minutes.
5. **History** lists all meetings with search and delete.

### Start the services by hand (if the scripts do not work)

Open four PowerShell windows in the project folder:

```powershell
# 1) database + queue
docker compose up -d

# 2) API
.\\.venv\\Scripts\\Activate.ps1
uvicorn backend.main:app --host 127.0.0.1 --port 8000

# 3) worker (new window; "solo" is required on Windows)
.\\.venv\\Scripts\\Activate.ps1
celery -A workers.celery\_app worker --pool=solo --loglevel=info

# 4) frontend (new window)
cd frontend
npm run dev
```

\---

## Speed and hardware

|Computer|Whisper model|Rough time for a 1-hour meeting|
|-|-|-|
|NVIDIA GPU, 8 GB+ VRAM|`medium` or `large-v3`|about 10 to 25 minutes|
|NVIDIA GPU, 4 to 6 GB VRAM|`small` or `medium`|about 15 to 35 minutes|
|CPU only, 8+ cores, 16 GB RAM|`base` or `small`|about 1 to 3 hours|

These are estimates, not measurements; your results depend on the hardware. On CPU, transcription is the slowest
step, then speaker identification, then extraction. Use the progress bar, and try a short recording first.

### Choosing models (`.env`)

|Setting|Options|
|-|-|
|`WHISPER\_MODEL`|`tiny`, `base` (fastest), `small` (default), `medium`, `large-v3` (most accurate, needs a GPU)|
|`WHISPER\_LANGUAGE`|empty = auto-detect, or `en`, `hi`, `te`, ... Setting it is faster and more accurate if you know it|
|`LLM\_MODEL`|`Qwen/Qwen2.5-0.5B-Instruct` (little RAM), `Qwen/Qwen2.5-1.5B-Instruct` (default), `Qwen/Qwen2.5-3B-Instruct` (better, needs about 12 GB RAM on CPU or 8 GB VRAM)|
|`SUMMARY\_MODEL`|default `sshleifer/distilbart-cnn-12-6` (fast). For conversations try `philschmid/bart-large-cnn-samsum`|
|`DEVICE`|`auto`, `cpu`, `cuda`|
|`DIARIZATION\_ENABLED`|`false` skips speaker identification|

After changing models run `scripts\\download\_models.py` again, restart the worker, and use **Reprocess** on a meeting.

If a GPU is present but a CUDA error occurs, transcription automatically falls back to CPU. Set `DEVICE=cpu` to force CPU.

\---

## Testing the AI without the web app

```powershell
.\\.venv\\Scripts\\python.exe scripts\\pipeline\_cli.py "C:\\path\\to\\meeting.mp3" --speakers 2
```

Prints a speaker-labelled transcript. Use this first to confirm Whisper and pyannote work on your machine.

Automated tests (no GPU or model downloads needed):

```powershell
.\\.venv\\Scripts\\python.exe -m pytest
```

\---

## Project layout

```
backend/               FastAPI app: routers (auth, meetings), schemas, security, config
database/              SQLAlchemy models and session (tables are created automatically)
workers/               Celery app and task
ai\_engine/             pipeline.py (orchestrates all stages), LLM wrapper, chunking, helpers
audio\_processing/      ffmpeg preprocessing (16 kHz mono WAV + browser MP3)
transcription/         Whisper speech-to-text
speaker\_diarization/   pyannote speaker turns
transcript\_alignment/  words + speaker turns -> speaker-labelled utterances
summarization/         hierarchical summary + discussion points
decision\_extraction/   decisions (LLM + rule fallback)
action\_extraction/     action items, owners, deadlines
minutes\_generation/    minutes assembly, PDF and DOCX export
frontend/              React app
scripts/               setup, start, check\_env, download\_models, pipeline\_cli
tests/                 pytest suite
documentation/         architecture notes
storage/               audio/, work/ (checkpoints), exports/, models/ (all local)
```

\---

## Troubleshooting

|Problem|Fix|
|-|-|
|`py` / `node` / `ffmpeg` not found|Close and reopen PowerShell after installing.|
|Script blocked|Use `powershell -ExecutionPolicy Bypass -File ...` (the .bat files already do).|
|Meeting stays on "Waiting for the worker"|The **MM Worker** window is not running or Redis is down. Start Docker Desktop and `start\_all.bat`.|
|"Could not reach the task queue"|Docker Desktop is not running. Start it, then press **Retry** on the meeting.|
|Cannot connect to the database|Run `docker compose up -d` and wait about 10 seconds. If port 5432 is already used by another PostgreSQL, stop it or change the port in `docker-compose.yml` and `.env`.|
|Speaker identification skipped|Add `HF\_TOKEN` and accept both model terms (Step 4), then **Reprocess**.|
|401/403 when downloading pyannote|You have not accepted the terms on both pyannote pages, or the token lacks Read access.|
|Out of memory (CUDA)|Use a smaller `WHISPER\_MODEL`, or `DEVICE=cpu`.|
|Out of memory (RAM)|Use `LLM\_MODEL=Qwen/Qwen2.5-0.5B-Instruct` and `WHISPER\_MODEL=base`.|
|Job failed|Open the meeting: the exact error is shown. **Retry** resumes from the last finished step.|
|Decisions or action items are missing or wrong|Small local models are imperfect. Edit them on the Minutes tab, or try a larger `LLM\_MODEL`.|
|PDF shows boxes instead of letters|The PDF uses fonts installed on your PC (Segoe UI, Nirmala UI for Indian scripts). The Word export works for all languages.|
|Port 5173 / 8000 already in use|Close the program using it.|
|`pip install` fails on a build step|Install "Microsoft C++ Build Tools" and rerun `scripts\\setup.ps1`.|

\---

## Notes and limitations

* Quality of decisions and action items depends on the local model and on recording quality. Review and edit before sharing.
* Speaker identification can mix up similar voices or crosstalk; setting the number of speakers helps.
* Reprocessing replaces speaker names and your edits for that meeting.
* Database tables are created automatically; there are no migrations. To start with a clean database:
`docker compose down -v` (this deletes all stored data).
* The default `docker-compose.yml` passwords are for local use only. Do not expose these ports to a network.
* Set a real `SECRET\_KEY` (setup does this) before using the app on a shared computer.

### macOS / Linux

Install Python 3.11, Node 18+, ffmpeg and Docker, then:

```bash
python3.11 -m venv .venv \&\& source .venv/bin/activate
pip install torch==2.5.1 torchaudio==2.5.1      # add --index-url https://download.pytorch.org/whl/cu121 for NVIDIA
pip install -r requirements.txt
cp .env.example .env                            # set SECRET\_KEY and HF\_TOKEN
(cd frontend \&\& npm install)
docker compose up -d
python scripts/download\_models.py
uvicorn backend.main:app --port 8000 \&
celery -A workers.celery\_app worker --loglevel=info \&   # on Linux/macOS you may use the default pool
(cd frontend \&\& npm run dev)
```

