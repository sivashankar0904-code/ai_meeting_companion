from __future__ import annotations

import signal
import sys
import threading
from typing import Callable, Sequence
from uuid import UUID

from PyQt6.QtCore import QTimer
from PyQt6.QtWidgets import QApplication

from ai_meeting_companion.config import PROJECT_ROOT, Settings
from ai_meeting_companion.core.agent import BaseAgent
from ai_meeting_companion.core.bus import Bus
from ai_meeting_companion.core.orchestrator import Orchestrator
from ai_meeting_companion.llm.key_check import check_api_key
from ai_meeting_companion.memory.session_memory import SessionMemory
from ai_meeting_companion.session.store import SessionStore
from ai_meeting_companion.ui.forwarder import BusForwarder
from ai_meeting_companion.ui.hotkeys import start_hotkeys
from ai_meeting_companion.ui.overlay import OverlayController, OverlayWindow


def run_overlay(
    settings: Settings,
    store: SessionStore,
    build_agents: Callable[[Bus, SessionMemory], Sequence[BaseAgent]],
    title: str | None = None,
    context_files: Sequence[str] = (),
) -> UUID:
    """Run one session with the overlay as the UI. Blocks until the overlay is quit.

    ``context_files`` are the background files that were loaded; shown at the top of the feed,
    since the windowed exe has no console to print them to."""
    app = QApplication.instance() or QApplication(sys.argv)
    app.setQuitOnLastWindowClosed(False)  # hiding the overlay (hotkey) must not end the program
    controller = OverlayController()
    window = OverlayWindow(
        controller,
        opacity=settings.overlay_opacity,
        hide_from_capture=settings.overlay_hide_from_capture,
        ai_enabled=settings.ai_enabled,
    )

    def agents(bus: Bus, memory: SessionMemory) -> list[BaseAgent]:
        return [*build_agents(bus, memory), BusForwarder(bus, controller.event_received.emit)]

    orch = Orchestrator(store, agents, title=title)
    window.set_publisher(orch.bus.publish)

    controller.quit_requested.connect(app.quit)
    # Let Ctrl+C in the terminal quit cleanly: Python only runs signal handlers when the interpreter runs.
    signal.signal(signal.SIGINT, lambda *_: app.quit())
    keepalive = QTimer()
    keepalive.timeout.connect(lambda: None)
    keepalive.start(200)

    hotkeys = start_hotkeys(
        {
            settings.overlay_toggle_hotkey: controller.toggle_visibility.emit,
            settings.overlay_clickthrough_hotkey: controller.toggle_click_through.emit,
            settings.overlay_focus_hotkey: controller.focus_input.emit,
            settings.suggest_hotkey: controller.suggest_requested.emit,
            settings.overlay_quit_hotkey: controller.quit_requested.emit,
            settings.overlay_move_left_hotkey: lambda: controller.move_tile.emit("left"),
            settings.overlay_move_right_hotkey: lambda: controller.move_tile.emit("right"),
            settings.overlay_move_up_hotkey: lambda: controller.move_tile.emit("up"),
            settings.overlay_move_down_hotkey: lambda: controller.move_tile.emit("down"),
        }
    )

    thread_id = orch.start()
    if context_files:
        window.add_note("context", "Using " + ", ".join(context_files))
    else:
        folder = PROJECT_ROOT / settings.context_dir
        window.add_note("context", f"No context files: answers cannot use your resume. Add .md files to `{folder}` and restart.", warning=True)
    if not settings.ai_enabled:
        window.add_note("ai", "AI off: record only. The meeting is transcribed and saved; nothing is sent to Claude. Click the sparkle to switch it on.")
    window.show()
    # Off the GUI thread: the check is a network call (up to 10 s when offline).
    def report_key() -> None:
        problem = check_api_key(settings.anthropic_api_key)
        if problem:
            print(f"API key: {problem}", flush=True)
        try:
            controller.key_status.emit(problem)
        except RuntimeError:  # the overlay was already closed
            pass

    threading.Thread(target=report_key, name="api-key-check", daemon=True).start()
    try:
        app.exec()
    finally:
        print("\nStopping and saving the session...", flush=True)
        hotkeys.stop()
        orch.stop()
        window.close()
    return thread_id
