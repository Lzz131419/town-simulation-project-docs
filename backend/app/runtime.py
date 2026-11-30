"""Process-wide wiring: the mirror, the realtime hub and (embedded mode) the sim host."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:  # pragma: no cover
    from .api.live import Hub, WorldMirror
    from .sim.host import SimHost


@dataclass
class Runtime:
    mirror: "WorldMirror | None" = None
    hub: "Hub | None" = None
    host: "SimHost | None" = None
    tasks: list[Any] = field(default_factory=list)
    model_calls: dict[str, Any] = field(default_factory=dict)  # user -> running planner task


rt = Runtime()
