from __future__ import annotations

from dataclasses import dataclass
from enum import Enum


class Action(str, Enum):
    HOLD = "hold"
    OPEN = "open"
    CLOSE = "close"
    FLIP = "flip"


@dataclass(frozen=True)
class ReconcileResult:
    action: Action
    current: float
    target: float


def normalize_side(position: float) -> float:
    if position > 0:
        return 1.0
    if position < 0:
        return -1.0
    return 0.0


def reconcile(current_side: float, target_side: float) -> ReconcileResult:
    """Map current MT5 side vs target signal side to an action."""
    cur = normalize_side(current_side)
    tgt = normalize_side(target_side)
    if cur == tgt:
        return ReconcileResult(Action.HOLD, cur, tgt)
    if cur == 0.0 and tgt != 0.0:
        return ReconcileResult(Action.OPEN, cur, tgt)
    if cur != 0.0 and tgt == 0.0:
        return ReconcileResult(Action.CLOSE, cur, tgt)
    return ReconcileResult(Action.FLIP, cur, tgt)
