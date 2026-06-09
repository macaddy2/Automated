"""Structured run telemetry — one JSONL event per tick, plus a human-readable summary.

Keeps an auditable record of what each loop did, what it cost, and why it stopped — the
accountability layer the article insists on ("most of your job is making sure they halt").
"""

from __future__ import annotations

import json
import os
import time
from typing import Any, Optional


class Telemetry:
    def __init__(self, path: Optional[str], echo: bool = True) -> None:
        self.path = path
        self.echo = echo
        if path:
            os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)

    def event(self, kind: str, **fields: Any) -> None:
        record = {"ts": time.time(), "event": kind, **fields}
        if self.path:
            with open(self.path, "a", encoding="utf-8") as fh:
                fh.write(json.dumps(record) + "\n")
        if self.echo:
            self._echo(kind, fields)

    def _echo(self, kind: str, fields: dict[str, Any]) -> None:
        if kind == "tick":
            print(
                f"  tick {fields.get('iteration')}: "
                f"cost=${fields.get('run_cost_usd', 0):.4f} "
                f"cumulative=${fields.get('cumulative_usd', 0):.4f} "
                f"done={fields.get('verified_done')} "
                f"progress={fields.get('progress_made')}"
            )
        elif kind == "stop":
            print(f"  STOP [{fields.get('reason')}]: {fields.get('detail', '')}")
        elif kind == "start":
            print(f"loop '{fields.get('loop')}' starting (strategy={fields.get('strategy')})")
