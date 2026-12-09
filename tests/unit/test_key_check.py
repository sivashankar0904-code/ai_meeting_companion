import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import anthropic
import httpx

from ai_meeting_companion import config
from ai_meeting_companion.core.events import ERROR, Event
from ai_meeting_companion.llm.key_check import (
    KEY_INVALID, KEY_MISSING, KEY_OK, KEY_UNREACHABLE, check_api_key, is_auth_error,
)

REQUEST = httpx.Request("GET", "https://api.anthropic.com/v1/models")


def _raises(exc):
    def call(_key):
        raise exc
    return call


def test_missing_key_needs_no_network():
    assert check_api_key("  ", list_models=_raises(AssertionError("must not be called"))) == KEY_MISSING


def test_key_results():
    assert check_api_key("sk-good", list_models=lambda k: None) == KEY_OK
    refused = anthropic.AuthenticationError("invalid x-api-key", response=httpx.Response(401, request=REQUEST), body=None)
    assert check_api_key("sk-bad", list_models=_raises(refused)) == KEY_INVALID
    assert check_api_key("sk-x", list_models=_raises(anthropic.APIConnectionError(request=REQUEST))) == KEY_UNREACHABLE
    busy = anthropic.RateLimitError("slow down", response=httpx.Response(429, request=REQUEST), body=None)
    assert check_api_key("sk-x", list_models=_raises(busy)) == KEY_OK


def test_auth_errors_are_recognised_in_agent_error_text():
    assert is_auth_error("AuthenticationError: Error code: 401 - {'type': 'authentication_error'}")
    assert not is_auth_error("RateLimitError: Error code: 429")


def test_missing_key_or_env_does_not_stop_the_app(monkeypatch):
    assert config.load_settings({}, require_api_key=False).anthropic_api_key == ""
    monkeypatch.setattr(config, "find_env_file", lambda: None)
    assert config.load_settings(require_api_key=False).db.is_sqlite


def _overlay(**kwargs):
    from PyQt6.QtWidgets import QApplication

    from ai_meeting_companion.ui.overlay import OverlayController, OverlayWindow

    global _APP  # the QApplication must outlive this helper, or Qt deletes the window with it
    _APP = QApplication.instance() or QApplication([])
    controller = OverlayController()
    return controller, OverlayWindow(controller, **kwargs)


def test_header_has_status_symbols_and_no_title():
    from PyQt6.QtWidgets import QLabel

    from ai_meeting_companion.ui.overlay import CHECKING_COLOR

    _, window = _overlay()
    assert not [label for label in window.findChildren(QLabel) if label.text() == "Meeting Companion"]
    assert not hasattr(window, "key_label")  # the key state is shown on the AI button
    # eye then AI switch at the left of the header
    row = window.capture_label.parentWidget().layout()
    assert row.itemAt(0).widget() is window.capture_label and row.itemAt(1).widget() is window.ai_button
    assert window.ai_button.property("status_color") == CHECKING_COLOR


def test_ai_button_shows_the_key_state():
    from ai_meeting_companion.ui.overlay import ERROR_COLOR, OK_COLOR, WARN_COLOR

    controller, window = _overlay()
    controller.key_status.emit(KEY_MISSING)
    assert window.ai_button.property("status_color") == WARN_COLOR and "No API key" in window.ai_button.toolTip()

    controller.key_status.emit(KEY_OK)
    assert window.ai_button.property("status_color") == OK_COLOR

    window.on_event(Event(kind=ERROR, source="conversor", payload={"text": "AuthenticationError: 401", "agent": "conversor"}))
    assert window.key_status == KEY_INVALID and window.ai_button.property("status_color") == WARN_COLOR

    window.set_ai_enabled(False)  # off wins over any key problem
    assert window.ai_button.property("status_color") == ERROR_COLOR and "AI OFF" in window.ai_button.toolTip()


def test_eye_symbol_is_red_in_visible_mode():
    from ai_meeting_companion.ui.overlay import ERROR_COLOR

    _, window = _overlay(hide_from_capture=False)
    window.apply_capture_exclusion()
    assert window.capture_label.property("status_color") == ERROR_COLOR and "VISIBLE" in window.capture_label.toolTip()
