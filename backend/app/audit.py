"""Journal of actions (FR-45). Store identifiers only, never clinical content."""

from sqlalchemy.orm import Session

from app.models import AuditEvent, User


def record(
    session: Session,
    user: User | None,
    action: str,
    *,
    object_type: str | None = None,
    object_id: int | None = None,
    success: bool = True,
) -> None:
    """Add an event to the current transaction. The caller commits."""
    session.add(
        AuditEvent(
            user_id=user.id if user else None,
            role=user.role if user else None,
            action=action,
            object_type=object_type,
            object_id=object_id,
            success=success,
        )
    )
