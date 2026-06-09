"""Agent runners — the only abstraction over *how* Claude is invoked.

Everything else in the framework is runner-agnostic, which is what lets the
deterministic MockRunner give full test coverage with zero API calls.
"""

from automated.runner.base import (
    AgentRunner,
    RunOptions,
    RunResult,
    parse_agent_signal,
)

__all__ = ["AgentRunner", "RunOptions", "RunResult", "parse_agent_signal"]
