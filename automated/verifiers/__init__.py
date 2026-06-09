"""Verifiers — a loop's ability to check its own work. Mandatory and fail-closed."""

from automated.verifiers.base import VerifyContext, Verifier, VerifyResult
from automated.verifiers.shell import ShellVerifier

__all__ = ["Verifier", "VerifyResult", "VerifyContext", "ShellVerifier"]
