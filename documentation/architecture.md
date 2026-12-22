# Architecture

```
React (5173) --Axios--> FastAPI (8000) --> PostgreSQL (Docker, local)
                            |--> storage/ (audio, work checkpoints, exports)
                            '--> Redis (Docker, local) --> Celery worker --> ai_engine.pipeline
                                                                   |- audio_processing   (ffmpeg)
                                                                   |- transcription      (Whisper via faster-whisper)
                                                                   |- speaker_diarization(pyannote.audio 3.1)
                                                                   |- transcript_alignment
                                                                   |- summarization      (BART-family, map-reduce)
                                                                   |- decision_extraction / action_extraction (Qwen2.5 + dateparser)
                                                                   '- minutes_generation  (assembly, PDF, DOCX)
```

## Pipeline and progress

| % | Stage | Checkpoint file (storage/work/<meeting_id>/) |
|---|-------|---|
| 0-5 | preprocess | meta.json, audio.wav, playback.mp3 |
| 5-45 | transcribe | transcript.json |
| 45-70 | diarize | diarization.json |
| 70-73 | align, store transcript | (database) |
| 73-85 | summarise | summary.json |
| 85-97 | extract decisions, actions | extraction.json |
| 97-100 | minutes | (database) |

A failed job resumes from the last checkpoint ("Retry"). "Reprocess / Start over" deletes the checkpoints.

## Database tables
users, meetings, audio_files, processing_jobs, speakers, transcript_segments, minutes, discussion_points,
decisions, action_items, exports. Every extracted item carries `start_sec`, which drives audio-synced playback.
Tables are created automatically at API start-up (SQLAlchemy `create_all`).

## API (see http://localhost:8000/docs)
POST /api/auth/register, POST /api/auth/login (form), GET /api/auth/me
POST /api/meetings (multipart), GET /api/meetings, GET|DELETE /api/meetings/{id}
GET /api/meetings/{id}/status|transcript|audio, POST /api/meetings/{id}/reprocess
PATCH /api/meetings/{id}/minutes, PATCH /api/meetings/{id}/speakers/{sid}
POST /api/meetings/{id}/export?format=pdf|docx

## Design decisions
* faster-whisper runs the same OpenAI Whisper weights with half the memory and much faster on CPU.
* Whisper's own VAD + streamed segments handle long recordings without loading everything into memory;
  models are loaded one at a time and released between stages.
* Summaries are hierarchical, so recording length is not limited by the model's input size.
* Extraction answers are checked: JSON is parsed defensively, items not grounded in the transcript are dropped,
  and a rule-based fallback runs if the model output is unusable.
