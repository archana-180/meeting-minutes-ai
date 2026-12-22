
# Development Progress

- [x] Phase 1: Architecture and design (documentation/architecture.md)
- [x] Phase 2: Project structure and environment (setup.bat, scripts/check_env.py, docker-compose.yml)
- [x] Phase 3: PostgreSQL models and FastAPI skeleton (database/, backend/main.py)
- [x] Phase 4: Authentication, JWT (backend/routers/auth.py)
- [x] Phase 5: Audio upload and local storage
- [x] Phase 6: Whisper transcription (transcription/)
- [x] Phase 7: pyannote speaker diarization (speaker_diarization/)
- [x] Phase 8: Transcript and speaker alignment (transcript_alignment/)
- [x] Phase 9: Transformers summarization (summarization/)
- [x] Phase 10: Decision and action item extraction (decision_extraction/, action_extraction/)
- [x] Phase 11: Minutes generation, PDF/DOCX export (minutes_generation/)
- [x] Phase 12: React frontend (frontend/)
- [x] Phase 13: Backend and frontend integration
- [x] Phase 14: Automated tests (tests/, 26 tests)
- [x] Phase 15: Documentation (README.md, documentation/)

## Verification Status

Verified automatically in the build environment: API, auth, upload, queue failure handling, editing, speaker rename, PDF/DOCX export, alignment logic, extraction parsing, pipeline orchestration/checkpoint resume, frontend production build.

Not verifiable in the build environment (no GPU, no model downloads): real inference by Whisper, pyannote, the summarisation model and the extraction LLM, and running against a real PostgreSQL/Redis. Test these on your machine with `scripts/download_models.py` and `scripts/pipeline_cli.py` (see README).
