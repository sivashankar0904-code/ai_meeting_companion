# Conventions

- Python >= 3.11, src layout, type hints, small modules. The venv is managed by uv: `uv sync` (or any `uv run`) installs the app plus the default dependency groups `dev` (pytest, pyinstaller) and `gpu` (cuBLAS/cuDNN), so a sync never strips the GPU libraries. Run with `uv run ai_meeting_companion run` (both `ai_meeting_companion` and `ai-meeting-companion` exist). The `[dev]`/`[gpu]`/`[build]` extras remain for plain pip.
- Threads (no asyncio); the PyQt6 overlay receives events through Qt signals only.
- Overlay tests set `QT_QPA_PLATFORM=offscreen`; check real capture exclusion by hand (window flashes on screen).
- DB access only through `SessionStore`; SQLAlchemy models stay inside `models/` and `session/store.py`.
- Tests use fakes: `InMemorySessionStore`, `FakeListChatModel`, fake audio sources. `pytest` skips `db` tests; `pytest -m db` runs the Postgres store tests.
- Do not run `python -m ai_meeting_companion run` as a smoke test without intending to: it starts a real session (real API key, real DB row).

## Manual verification
1. Play an interview video; the Conversor prints roles and suggested answers.
2. Press the hotkey with a problem on screen; the Screen Analyzer solves it.
3. Type a question in the terminal; the Chat agent answers using recent transcript.
4. Stop, then `sessions` and `export <id>`; all events are present in Postgres.
