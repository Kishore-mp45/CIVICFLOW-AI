from datetime import datetime

from sqlalchemy import delete, select, update
from sqlalchemy.orm import Session

from app.db.models import PasswordResetToken


def get_by_hash_for_update(session: Session, code_hash: str) -> PasswordResetToken | None:
    return session.scalars(
        select(PasswordResetToken)
        .where(PasswordResetToken.code_hash == code_hash)
        .with_for_update()
    ).first()


def delete_unused_for_user(session: Session, user_id: int) -> None:
    session.execute(
        delete(PasswordResetToken).where(
            PasswordResetToken.user_id == user_id, PasswordResetToken.used_at.is_(None)
        )
    )


def mark_all_used_for_user(session: Session, user_id: int, when: datetime) -> None:
    session.execute(
        update(PasswordResetToken)
        .where(PasswordResetToken.user_id == user_id, PasswordResetToken.used_at.is_(None))
        .values(used_at=when)
    )
