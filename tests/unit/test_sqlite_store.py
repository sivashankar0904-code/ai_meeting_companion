from datetime import timezone
from uuid import uuid4

import pytest

from ai_meeting_companion import config
from ai_meeting_companion.config import ConfigError, DbSettings
from ai_meeting_companion.records import NewMessage
from ai_meeting_companion.session.store import SqlAlchemySessionStore, open_store


@pytest.fixture
def store(tmp_path):
    s = open_store(DbSettings(backend="sqlite", sqlite_path=str(tmp_path / "sub" / "sessions.db")))
    yield s
    s.close()


def _msg(text: str, parent=None) -> NewMessage:
    return NewMessage(id=uuid4(), role="user", source="audio", message_content=text, parent_message_id=parent,
                      metadata={"channel": "loopback"})


def test_sqlite_round_trip(store):
    thread = store.create_thread("Mock interview", {"k": 1})
    assert thread.status == "active" and thread.metadata == {"k": 1}
    first = _msg("Tell me about yourself")
    assert store.add_message(thread.id, first) == 1
    assert store.add_message(thread.id, _msg("I build pipelines", parent=first.id)) == 2
    store.end_thread(thread.id, summary="done")

    ended = store.get_thread(thread.id)
    assert ended.status == "ended" and ended.message_count == 2 and ended.summary == "done"
    assert ended.ended_at.tzinfo is not None and ended.created_at.utcoffset() == timezone.utc.utcoffset(None)
    messages = store.get_messages(thread.id)
    assert [m.seq for m in messages] == [1, 2]
    assert messages[0].id == first.id and messages[1].parent_message_id == first.id
    assert messages[0].metadata == {"channel": "loopback"}
    assert messages[0].created_at.tzinfo is not None
    assert [t.id for t in store.list_threads()] == [thread.id]


def test_unknown_thread_is_rejected(store):
    with pytest.raises(KeyError):
        store.add_message(uuid4(), _msg("x"))


def test_sqlite_is_the_default_and_postgres_is_optional(tmp_path):
    defaults = config.load_settings({"ANTHROPIC_API_KEY": "k"}).db
    assert defaults.is_sqlite and defaults.sqlite_file().name == "sessions.db"
    pg = config.load_settings({"ANTHROPIC_API_KEY": "k", "DB_BACKEND": "postgresql"}).db
    assert pg.backend == "postgres" and pg.url().drivername == "postgresql+psycopg"
    legacy = config.load_settings({"ANTHROPIC_API_KEY": "k", "DB_HOST": "127.0.0.1"}).db
    assert legacy.backend == "postgres"  # an old .env without DB_BACKEND stays on Postgres
    chosen = config.load_settings({"ANTHROPIC_API_KEY": "k", "DB_HOST": "127.0.0.1", "DB_BACKEND": "sqlite"}).db
    assert chosen.is_sqlite
    rel = config.load_settings({"ANTHROPIC_API_KEY": "k", "DB_SQLITE_PATH": "data/x.db"}).db
    assert rel.sqlite_file() == config.PROJECT_ROOT / "data" / "x.db"
    with pytest.raises(ConfigError):
        config.load_settings({"ANTHROPIC_API_KEY": "k", "DB_BACKEND": "mysql"})


def test_schema_is_postgres_only(tmp_path):
    with pytest.raises(ValueError):
        SqlAlchemySessionStore(DbSettings(sqlite_path=str(tmp_path / "s.db")), schema="amc_test")
