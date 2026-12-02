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

UNANSWERED_ESCALATION_THRESHOLD = 3
UNANSWERED_ESCALATION_NOTE = "[Auto-escalated to In-Person Visit after 3 unanswered calls]"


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


def apply_unanswered_call_escalation(
    *,
    no_answer_count: int,
    phone_locked: int,
    clean_notes: str,
) -> tuple[str, int, int, bool, str]:
    """Advance unanswered-call count and escalate to in_person at threshold 3.

    Returns `(final_status, no_answer_count, phone_locked, auto_escalated, notes)`.
    """
    next_count = int(no_answer_count or 0) + 1
    next_locked = int(phone_locked or 0)
    if next_count >= UNANSWERED_ESCALATION_THRESHOLD:
        esc_note = UNANSWERED_ESCALATION_NOTE
        next_notes = f"{clean_notes} {esc_note}".strip() if clean_notes else esc_note
        return "in_person", next_count, 1, True, next_notes
    return "no_answer", next_count, next_locked, False, clean_notes
