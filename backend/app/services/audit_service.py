from typing import Optional
from uuid import UUID
from sqlalchemy.orm import Session

from app.models.user import AuditLog


def log_event(
    db: Session,
    action: str,
    user_id: Optional[UUID] = None,
    entity_type: Optional[str] = None,
    entity_id: Optional[str] = None,
    ip_address: Optional[str] = None,
    user_agent: Optional[str] = None,
    metadata: Optional[dict] = None,
) -> None:
    entry = AuditLog(
        user_id=user_id,
        action=action,
        entity_type=entity_type,
        entity_id=str(entity_id) if entity_id else None,
        ip_address=ip_address,
        user_agent=user_agent[:300] if user_agent else None,
        metadata_json=metadata,
    )
    db.add(entry)
