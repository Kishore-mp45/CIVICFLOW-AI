from sqlalchemy.orm import Session

from app.db.models import Department


def get_by_id(session: Session, department_id: int) -> Department | None:
    return session.get(Department, department_id)
