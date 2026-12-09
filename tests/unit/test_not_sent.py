"""Without a usable API key nothing is sent to Claude: the request is saved in the session DB as `not_sent`."""

from langchain_core.runnables import RunnableLambda

from ai_meeting_companion.agents.specialists.screen_analyzer import ScreenAnalyzer
from ai_meeting_companion.config import DbSettings, Settings
from ai_meeting_companion.core.bus import Bus
from ai_meeting_companion.core.events import NOT_SENT, SCREEN_TEXT, Event
from ai_meeting_companion.llm.key_check import KEY_INVALID, KEY_MISSING
from ai_meeting_companion.session.export import export_markdown
from ai_meeting_companion.session.logger import event_to_message
from ai_meeting_companion.session.store import open_store


class _Chain:
    """Stands in for the chat model; counts calls and raises instead of answering."""

    def __init__(self, error: Exception | None = None) -> None:
        self.calls, self.error = 0, error
        self.model = RunnableLambda(self._call)

    def _call(self, _prompt):
        self.calls += 1
        raise self.error or AssertionError("must not be called")


def _analyzer(chain: _Chain) -> tuple[ScreenAnalyzer, list[Event]]:
    bus = Bus()
    published: list[Event] = []
    bus.add_tap(published.append)
    return ScreenAnalyzer(bus, chain.model, "claude-sonnet-5-5"), published


def test_missing_key_stores_the_request_and_never_calls_claude(tmp_path):
    chain = _Chain()
    agent, published = _analyzer(chain)
    agent.key_problem = KEY_MISSING
    screen = Event(kind=SCREEN_TEXT, source="screen", payload={"text": "def two_sum(nums, target): ..."})
    agent.handle(screen)

    assert chain.calls == 0
    (event,) = published
    assert event.kind == NOT_SENT and event.parent_id == screen.id
    assert "two_sum" in event.text and event.payload["reason"] == KEY_MISSING

    store = open_store(DbSettings(backend="sqlite", sqlite_path=str(tmp_path / "s.db")))
    try:
        thread = store.create_thread("no key")
        store.add_message(thread.id, event_to_message(screen))
        store.add_message(thread.id, event_to_message(event))
        saved = store.get_messages(thread.id)[1]
        assert saved.role == "system" and saved.parent_message_id == screen.id
        assert saved.metadata == {"not_sent": KEY_MISSING} and "two_sum" in saved.message_content
        assert "not sent (No API key):screen_analyzer" in export_markdown(store, thread.id)
    finally:
        store.close()


def test_refused_key_switches_to_storing():
    chain = _Chain(TypeError("Anthropic authentication failed: no API key or authorization credentials were provided."))
    agent, published = _analyzer(chain)
    for _ in range(2):
        agent.handle(Event(kind=SCREEN_TEXT, source="screen", payload={"text": "SELECT 1"}))
    assert chain.calls == 1  # after the first refusal nothing more is sent
    assert [e.kind for e in published] == [NOT_SENT, NOT_SENT]
    assert published[0].payload["reason"] == KEY_INVALID


def test_factory_flags_a_missing_key():
    from ai_meeting_companion.agents.factory import build_agents
    from ai_meeting_companion.memory.documents import ContextDocs
    from ai_meeting_companion.memory.session_memory import SessionMemory

    agents = build_agents(Settings(anthropic_api_key="", db=DbSettings()), Bus(), SessionMemory(),
                          audio=False, screen=False, terminal=False, docs=ContextDocs(text="", files=[]))
    assert agents and all(a.key_problem == KEY_MISSING for a in agents)


def test_ai_switch_stores_instead_of_sending_and_can_be_switched_back():
    from ai_meeting_companion.agents.specialists.base import AI_OFF
    from ai_meeting_companion.core.events import AI_MODE, LLM_RESPONSE

    chain = _Chain(RuntimeError("model reached"))
    agent, published = _analyzer(chain)
    agent.handle(Event(kind=AI_MODE, source="overlay", payload={"enabled": False}))
    agent.handle(Event(kind=SCREEN_TEXT, source="screen", payload={"text": "SELECT 1"}))
    assert chain.calls == 0
    assert [e.kind for e in published] == [NOT_SENT] and published[0].payload["reason"] == AI_OFF
    assert event_to_message(published[0]).metadata == {"not_sent": AI_OFF}

    agent.handle(Event(kind=AI_MODE, source="overlay", payload={"enabled": True}))
    try:
        agent.handle(Event(kind=SCREEN_TEXT, source="screen", payload={"text": "SELECT 2"}))
    except RuntimeError:
        pass
    assert chain.calls == 1  # on again: the request reached the model
    assert LLM_RESPONSE not in [e.kind for e in published[1:]] and len(published) == 1


def test_ai_enabled_setting_and_overlay_button(monkeypatch):
    import os

    from ai_meeting_companion import config
    from ai_meeting_companion.core.events import AI_MODE

    assert config.load_settings({"AI_ENABLED": "false"}, require_api_key=False).ai_enabled is False
    assert config.load_settings({}, require_api_key=False).ai_enabled is True

    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PyQt6.QtWidgets import QApplication

    from ai_meeting_companion.ui.overlay import ERROR_COLOR, OK_COLOR, OverlayController, OverlayWindow

    global _APP
    _APP = QApplication.instance() or QApplication([])
    sent: list[Event] = []
    window = OverlayWindow(OverlayController(), publish=sent.append, ai_enabled=False)
    window.set_key_status("")  # key works
    assert window.ai_button.property("status_color") == ERROR_COLOR
    window.ai_button.click()
    assert window.ai_enabled and window.ai_button.property("status_color") == OK_COLOR
    assert [(e.kind, e.payload["enabled"]) for e in sent] == [(AI_MODE, True)]
    window.close()
