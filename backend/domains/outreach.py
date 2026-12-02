"""Pure outreach call input validation and normalization rules.

This module owns outreach call input normalization while the shared service
retains role checks, lock enforcement, escalation rules, SQL persistence, and
public method contracts.
"""

from typing import Optional

VALID_OUTREACH_STATUSES = (
    "new",
    "called",
    "no_answer",
    "interested",
    "in_person",
    "callback",
    "signed_up",
    "not_interested",
)


def normalize_outreach_call_input(
    status: str,
    notes: Optional[str] = "",
    next_followup_at: Optional[str] = None,
) -> tuple[str, str, Optional[str]]:
    """Validate outreach call status and normalize notes and follow-up timestamp."""
    if status not in VALID_OUTREACH_STATUSES:
        raise ValueError("Invalid outreach status.")
    clean_notes = (notes or "").strip()
    clean_followup = (next_followup_at or "").strip() or None
    return status, clean_notes, clean_followup
