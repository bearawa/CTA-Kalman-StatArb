#!/usr/bin/env python
"""MT5 demo live runner for Kalman Top-N pairs."""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from cta.live.runner import LiveRunner


def main() -> None:
    parser = argparse.ArgumentParser(description="Kalman MT5 demo live runner")
    parser.add_argument(
        "--config",
        default=None,
        help="Path to live.yaml (default configs/live.yaml)",
    )
    args = parser.parse_args()
    runner = LiveRunner(config_path=args.config)
    runner.run()


if __name__ == "__main__":
    main()
