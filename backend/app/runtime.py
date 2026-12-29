"""Process-local query model, WebSocket connections and optional embedded command worker."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:  # pragma: no cover
    from .api.realtime_service import WebSocketHub, WorldReadModel
    from .workers.command_worker import CommandWorker


@dataclass
class Runtime:
    read_model: "WorldReadModel | None" = None
    hub: "WebSocketHub | None" = None
    command_worker: "CommandWorker | None" = None
    tasks: list[Any] = field(default_factory=list)
    model_calls: dict[str, Any] = field(default_factory=dict)  # user -> running planner task


rt = Runtime()
