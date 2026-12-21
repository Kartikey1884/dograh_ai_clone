"""Pipeline execution context variables.

Provides contextvars to track the current workflow run ID, organization ID,
and turn number across async execution contexts.
"""

import contextvars

run_id_var: contextvars.ContextVar[str | None] = contextvars.ContextVar(
    "run_id", default=None
)
org_id_var: contextvars.ContextVar[str | None] = contextvars.ContextVar(
    "org_id", default=None
)
turn_var: contextvars.ContextVar[int] = contextvars.ContextVar("turn", default=0)


def get_current_run_id() -> str | None:
    """Get the current workflow run ID from the context."""
    return run_id_var.get()


def set_current_run_id(run_id: str | int | None) -> None:
    """Set the current workflow run ID in the context."""
    if run_id is not None:
        run_id = str(run_id)
    run_id_var.set(run_id)


def get_current_org_id() -> str | None:
    """Get the current organization ID from the context."""
    return org_id_var.get()


def set_current_org_id(org_id: str | int | None) -> None:
    """Set the current organization ID in the context."""
    if org_id is not None:
        org_id = str(org_id)
    org_id_var.set(org_id)


def get_current_turn() -> int:
    """Get the current turn number from the context."""
    return turn_var.get()


def set_current_turn(turn: int) -> None:
    """Set the current turn number in the context."""
    turn_var.set(turn)
