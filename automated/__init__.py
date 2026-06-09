"""Automated — an agentic loop automation framework.

Build the loop, not the prompt. A loop is cron plus a decision-maker in the body:
a model looks at the current state, decides the next action, does it, checks whether
it worked, and decides whether to keep going — under hard guardrails, with mandatory
self-verification, and durable state in git so work survives a crash.
"""

__version__ = "0.1.0"
