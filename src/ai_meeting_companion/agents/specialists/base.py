from __future__ import annotations

import time
from typing import Any, Iterable
from uuid import UUID

from langchain_core.runnables import Runnable

from ai_meeting_companion.core.agent import BaseAgent
from ai_meeting_companion.core.bus import Bus
from ai_meeting_companion.core.events import AI_MODE, LLM_RESPONSE, NOT_SENT, Event
from ai_meeting_companion.llm.key_check import KEY_INVALID, is_auth_error
from ai_meeting_companion.memory.session_memory import SessionMemory

AI_OFF = "AI off"  # not_sent reason when the user switched the AI off (record-only mode)


def content_text(content: Any) -> str:
    """AIMessage.content is a str or a list of content blocks; return the text."""
    if isinstance(content, str):
        return content
    parts = []
    for block in content:
        if isinstance(block, str):
            parts.append(block)
        elif isinstance(block, dict) and block.get("type", "text") == "text":
            parts.append(block.get("text", ""))
    return "".join(parts)


class SpecialistAgent(BaseAgent):
    """Consumes one trigger event kind, asks its chain, and publishes an llm_response.

    Every request carries the shared session timeline (``memory``), so all specialists work from
    the same picture of the meeting instead of each keeping a private history."""

    def __init__(
        self,
        bus: Bus,
        *,
        name: str,
        chain: Runnable,
        model_name: str,
        trigger_kind: str,
        memory: SessionMemory | None = None,
        memory_chars: int = 8000,
    ) -> None:
        super().__init__(bus)
        self.name = name
        self.chain = chain
        self.model_name = model_name
        self.trigger_kind = trigger_kind
        self.kinds = frozenset({trigger_kind, AI_MODE})
        self.memory = memory
        self.memory_chars = memory_chars
        # Set when the API key is missing (by the factory) or refused (first 401/403): requests are then stored as
        # `not_sent` events (saved in the DB) instead of being sent to Claude.
        self.key_problem = ""
        self.ai_enabled = True  # the AI switch (AI_ENABLED / --no-ai at start, ai_mode events at runtime)

    def handle(self, event: Event) -> None:
        if event.kind == AI_MODE:
            self.ai_enabled = bool(event.payload.get("enabled"))
        elif event.kind == self.trigger_kind:
            self.on_trigger(event)

    @property
    def will_send(self) -> bool:
        """Whether a request would go to Claude now (AI on and the key not known to be bad)."""
        return self.ai_enabled and not self.key_problem

    def on_trigger(self, event: Event) -> None:
        self.ask(event.text, parent_id=event.id, exclude=[event.id])

    def finalize(self, answer: str) -> tuple[str, dict[str, Any]] | None:
        """Turn the raw model reply into (text, extra payload), or None to publish nothing."""
        return answer, {}

    def build_input(self, text: str, exclude: Iterable[UUID] = ()) -> str:
        """The request text, preceded by the shared timeline (minus entries that are the request itself)."""
        context = ""
        if self.memory is not None and self.memory_chars > 0:
            context = self.memory.render(frozenset(exclude), self.memory_chars)
        if not context:
            return text
        return f"Session so far:\n{context}\n\n---\nNew request:\n{text}"

    def ask(
        self,
        text: str,
        parent_id: UUID | None = None,
        extra: dict[str, Any] | None = None,
        exclude: Iterable[UUID] = (),
    ) -> Event | None:
        if not self.ai_enabled:
            return self.not_sent(text, parent_id, AI_OFF)
        if self.key_problem:
            return self.not_sent(text, parent_id)
        started = time.perf_counter()
        try:
            message = self.chain.invoke({"history": [], "input": self.build_input(text, exclude)})
        except Exception as exc:
            if not is_auth_error(f"{type(exc).__name__}: {exc}"):
                raise
            self.key_problem = KEY_INVALID
            return self.not_sent(text, parent_id)
        latency_ms = int((time.perf_counter() - started) * 1000)
        final = self.finalize(content_text(message.content).strip())
        if final is None:
            return None
        answer, final_extra = final
        usage = getattr(message, "usage_metadata", None) or {}
        payload = {
            "text": answer,
            "agent": self.name,
            "model": self.model_name,
            "input_tokens": usage.get("input_tokens"),
            "output_tokens": usage.get("output_tokens"),
            "latency_ms": latency_ms,
            **final_extra,
            **(extra or {}),
        }
        response = Event(kind=LLM_RESPONSE, source=self.name, payload=payload, parent_id=parent_id)
        self.publish(response)
        return response

    def not_sent(self, text: str, parent_id: UUID | None, reason: str = "") -> None:
        """Store the request (the session logger saves it) instead of calling Claude; the UI shows why."""
        payload = {"text": text, "agent": self.name, "model": self.model_name, "reason": reason or self.key_problem}
        self.publish(Event(kind=NOT_SENT, source=self.name, payload=payload, parent_id=parent_id))
        return None
