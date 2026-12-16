from dataclasses import dataclass
from typing import Any, Generic, TypeVar

from sqlalchemy import Select, func, select
from sqlalchemy.orm import Session

T = TypeVar("T")

MAX_PAGE_SIZE = 100
DEFAULT_PAGE_SIZE = 25


@dataclass(frozen=True)
class Page(Generic[T]):
    """One page of results. Pages are numbered from 1."""

    items: list[T]
    total: int
    page: int
    page_size: int

    @property
    def page_count(self) -> int:
        return max(1, -(-self.total // self.page_size))


def paginate(
    session: Session, query: Select[Any], *, page: int = 1, page_size: int = DEFAULT_PAGE_SIZE
) -> Page[Any]:
    """Run `query` for one page. The query must already be ordered, so pages are stable."""
    if page < 1:
        raise ValueError("page starts at 1")
    if not 1 <= page_size <= MAX_PAGE_SIZE:
        raise ValueError(f"page_size must be between 1 and {MAX_PAGE_SIZE}")
    total = session.scalar(select(func.count()).select_from(query.order_by(None).subquery())) or 0
    items = session.scalars(query.limit(page_size).offset((page - 1) * page_size)).all()
    return Page(items=list(items), total=total, page=page, page_size=page_size)


def escape_like(text: str) -> str:
    """Make user text safe inside LIKE, so '%' and '_' are matched literally."""
    return text.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
