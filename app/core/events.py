"""Lightweight typed event bus used to decouple services from the UI.

Services emit events; Qt widgets connect to them via ``connect_to`` and
dispatch on the UI thread with ``QMetaObject.invokeMethod``/signals where
needed.  The bus itself is UI-agnostic and fully testable.
"""

from __future__ import annotations

import threading
from collections import defaultdict
from typing import Any, Callable, Dict, List


class EventBus:
    def __init__(self) -> None:
        self._subscribers: Dict[str, List[Callable[..., None]]] = defaultdict(list)
        self._lock = threading.RLock()

    def subscribe(self, event: str, callback: Callable[..., None]) -> None:
        with self._lock:
            self._subscribers[event].append(callback)

    def unsubscribe(self, event: str, callback: Callable[..., None]) -> None:
        with self._lock:
            handlers = self._subscribers.get(event)
            if handlers and callback in handlers:
                handlers.remove(callback)

    def emit(self, event: str, **payload: Any) -> None:
        with self._lock:
            handlers = list(self._subscribers.get(event, ()))
        for handler in handlers:
            try:
                handler(**payload)
            except Exception:
                # One faulty subscriber must not break the emitter or others.
                import logging

                logging.getLogger("sonuai.events").exception("event handler failed for %s", event)


#: Well-known events emitted by the application.
EVENTS = {
    "hardware.detected": "hardware_info",
    "models.scanned": "models",
    "model.selected": "model_info",
    "model.load.started": "model_info",
    "model.load.progress": "stage,percent,message",
    "model.load.finished": "engine_info",
    "model.load.failed": "error",
    "model.status": "status",
    "chat.message": "role,text",
    "agent.plan": "plan",
    "agent.task": "task",
    "agent.tool_call": "tool_name,arguments",
    "agent.tool_result": "tool_name,result",
    "agent.finished": "summary",
    "terminal.output": "session_id,text",
    "terminal.finished": "session_id,exit_code",
    "project.opened": "project",
    "project.created": "project",
    "config.changed": "config",
}
