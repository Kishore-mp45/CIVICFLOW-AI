from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.db.models import User


def get_by_id(session: Session, user_id: int) -> User | None:
    return session.get(User, user_id)


def get_by_id_for_update(session: Session, user_id: int) -> User | None:
    return session.scalars(select(User).where(User.id == user_id).with_for_update()).first()


def get_by_email(session: Session, email: str) -> User | None:
    return session.scalars(select(User).where(User.email == email)).first()


def lock_active_admin_ids(session: Session) -> list[int]:
    """Lock every active Admin row, so two changes cannot both remove the last Admin."""
    rows = session.scalars(
        select(User.id)
        .where(User.role == "admin", User.is_active.is_(True))
        .order_by(User.id)
        .with_for_update()
    )
    return list(rows)


def list_users(
    session: Session,
    *,
    role: str | None,
    is_active: bool | None,
    search: str | None,
    page: int,
    page_size: int,
) -> tuple[list[User], int]:
    query = select(User)
    if role:
        query = query.where(User.role == role)
    if is_active is not None:
        query = query.where(User.is_active.is_(is_active))
    if search:
        escaped = search.lower().replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
        query = query.where(User.email.like(f"%{escaped}%", escape="\\"))
    total = session.scalar(select(func.count()).select_from(query.subquery())) or 0
    items = session.scalars(
        query.order_by(User.id).limit(page_size).offset((page - 1) * page_size)
    ).all()
    return list(items), total
