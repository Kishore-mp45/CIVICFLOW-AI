"""Who may see which records.

The permission matrix says how far a role's access reaches (its Scope). The repositories turn
that into database conditions here, so a query can never return a record outside the user's
scope. Code that needs complaints or work orders must go through these repositories rather than
querying the tables directly.
"""

from dataclasses import dataclass

from sqlalchemy import ColumnElement, false, true

from app.core.permissions import Scope


@dataclass(frozen=True)
class ScopeContext:
    """A user's reach for one permission: all records, their own, or their department's."""

    scope: Scope
    user_id: int
    department_id: int | None = None

    @property
    def sees_everything(self) -> bool:
        return self.scope is Scope.ALL


def match_all(context: ScopeContext) -> ColumnElement[bool]:
    return true() if context.sees_everything else false()
