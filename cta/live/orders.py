from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from cta.data.mt5_loader import MT5Client
from cta.live.book import LivePair
from cta.live.risk import LotPlan


@dataclass
class OrderResult:
    ok: bool
    details: list[dict[str, Any]]
    error: str | None = None


def open_spread(
    client: MT5Client,
    pair: LivePair,
    target: float,
    lots: LotPlan,
    deviation: int,
) -> OrderResult:
    """
    target +1: buy Y, sell X
    target -1: sell Y, buy X
    Order X hedge leg first, then Y; rollback X if Y fails.
    """
    if target == 0 or lots.y_lots <= 0 or lots.x_lots <= 0:
        return OrderResult(False, [], "invalid lots or flat target")

    x_side = "sell" if target > 0 else "buy"
    y_side = "buy" if target > 0 else "sell"
    details: list[dict[str, Any]] = []

    try:
        x_res = client.order_market(
            pair.x,
            x_side,
            lots.x_lots,
            pair.magic,
            comment=f"KFARB|{pair.key}|X",
            deviation=deviation,
        )
        details.append({"leg": "x", **x_res})
    except Exception as exc:  # noqa: BLE001
        return OrderResult(False, details, f"X leg failed: {exc}")

    try:
        y_res = client.order_market(
            pair.y,
            y_side,
            lots.y_lots,
            pair.magic,
            comment=f"KFARB|{pair.key}|Y",
            deviation=deviation,
        )
        details.append({"leg": "y", **y_res})
    except Exception as exc:  # noqa: BLE001
        # rollback X
        rollback_err = None
        try:
            client.close_positions_by_magic(pair.magic, deviation=deviation)
            details.append({"leg": "rollback", "ok": True})
        except Exception as rex:  # noqa: BLE001
            rollback_err = str(rex)
            details.append({"leg": "rollback", "ok": False, "error": rollback_err})
        msg = f"Y leg failed: {exc}"
        if rollback_err:
            msg += f"; rollback failed: {rollback_err}"
        return OrderResult(False, details, msg)

    return OrderResult(True, details)


def close_spread(client: MT5Client, pair: LivePair, deviation: int) -> OrderResult:
    details: list[dict[str, Any]] = []
    try:
        closed = client.close_positions_by_magic(pair.magic, deviation=deviation)
        details.extend(closed)
        leftover = client.positions_by_magic(pair.magic)
        if leftover:
            return OrderResult(
                False,
                details,
                f"close incomplete: {len(leftover)} positions remain",
            )
        return OrderResult(True, details)
    except Exception as exc:  # noqa: BLE001
        return OrderResult(False, details, str(exc))
