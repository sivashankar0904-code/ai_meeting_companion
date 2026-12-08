# Database (SQLite by default, PostgreSQL optional)

`DB_BACKEND=sqlite` (default): one file, `%LOCALAPPDATA%\AIMeetingCompanion\sessions.db` unless `DB_SQLITE_PATH` says otherwise; WAL mode, foreign keys on, so `sessions`/`export` can read while a meeting writes. `DB_BACKEND=postgres`: the original Postgres setup, unchanged (retry/timeouts in `open_store` apply only to it). Added 2026-12-08 for the company laptop, which cannot install WSL/Docker/Postgres. There is no copy between the two; each laptop keeps its own history.

One `chat_thread` per meeting session; every event (transcript, OCR text, typed message, agent response) is a `chat_message`. All ids are uuids made in Python (`uuid4`; the app passes the event's id so an event keeps it from bus to DB). Column types are dialect-neutral (`models/base.py`): `Uuid` (uuid on Postgres, 32-char text on SQLite), `JSON` with a `JSONB` variant on Postgres, `UtcDateTime` (timestamptz on Postgres; on SQLite stored as UTC and read back tz-aware). Timestamps are set in Python, not by `now()`. Existing Postgres tables created before this keep their server defaults; nothing relies on them.

## Code layout
- `models/`: SQLAlchemy 2.0 ORM models (`base.py`, `chat_thread.py`, `chat_message.py`). The `metadata` column is the attribute `meta` (declarative reserves `metadata`). Tables are created with `Base.metadata.create_all` when the store starts; there are no migrations yet.
- `records/`: frozen dataclasses (`NewMessage`, `Message`, `Thread`) that the rest of the app uses. ORM objects never leave `session/store.py`. No pydantic.
- `session/store.py`: `SessionStore` protocol, `SqlAlchemySessionStore` (Postgres via `postgresql+psycopg`, QueuePool sized from `DB_POOL_*`), `InMemorySessionStore` (tests).

## chat_thread
`id`, `title`, `status` (active|ended), `message_count` (incremented in the same transaction as each message insert; its value is the new message's `seq`), `summary`, `metadata jsonb`, `ended_at`, `created_at`, `updated_at`.

## chat_message
`id`, `thread_id` (FK, cascade), `parent_message_id` (the input a response answers), `seq` (per-thread order, unique with thread_id), `role` (user|assistant|system), `source` (audio|screen|manual|agent), `agent` (conversor|screen_analyzer|chat), `speaker` (interviewer|interviewee|unknown), `message_content`, `model`, `input_tokens`, `output_tokens`, `latency_ms`, `metadata jsonb`, `created_at`, `updated_at`.

Indexes: `chat_message(thread_id, seq)`, `chat_thread(created_at desc)`.

Store tests marked `db` (`pytest -m db`) run in a throwaway `amc_test` schema of the running Postgres and drop it afterwards.
