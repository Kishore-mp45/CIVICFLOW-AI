"""Versioned configuration: scoring weights, review thresholds and duplicate limits.

A saved version is never edited. A change creates the next version and makes it the active one,
and results record which version produced them, so they can always be explained later.
"""

from typing import Any, TypeVar

from pydantic import BaseModel, ValidationError
from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from app.core.errors import AppError, NotFoundError, ValidationFailedError
from app.db.models import ConfigVersion, User
from app.db.models.constants import CONFIG_KINDS
from app.schemas.configuration import CONTENT_MODELS
from app.services import audit

M = TypeVar("M", bound=BaseModel)


class ConfigurationMissingError(AppError):
    status_code = 503
    code = "configuration_missing"
    default_message = "The system is not configured yet. An administrator must set it up."


def _check_kind(kind: str) -> None:
    if kind not in CONFIG_KINDS:
        raise NotFoundError("That kind of configuration does not exist.")


def validate_content(kind: str, content: dict[str, Any]) -> dict[str, Any]:
    """Check `content` against the rules for `kind`. Returns the cleaned values."""
    _check_kind(kind)
    try:
        return CONTENT_MODELS[kind].model_validate(content).model_dump(mode="json")
    except ValidationError as error:
        fields: dict[str, str] = {}
        for item in error.errors():
            path = ".".join(str(part) for part in item["loc"]) or "content"
            message = str(item["msg"]).removeprefix("Value error, ")
            fields.setdefault(f"content.{path}" if path != "content" else path, message)
        raise ValidationFailedError(fields=fields) from error


def get_active(session: Session, kind: str) -> ConfigVersion | None:
    _check_kind(kind)
    return session.scalars(
        select(ConfigVersion).where(ConfigVersion.kind == kind, ConfigVersion.is_active.is_(True))
    ).first()


def get_active_settings(session: Session, kind: str, model: type[M]) -> tuple[M, ConfigVersion]:
    """The active values as a typed object, with the version they came from."""
    version = get_active(session, kind)
    if version is None:
        raise ConfigurationMissingError()
    return model.model_validate(version.content), version


def list_versions(session: Session, kind: str) -> list[ConfigVersion]:
    _check_kind(kind)
    return list(
        session.scalars(
            select(ConfigVersion)
            .where(ConfigVersion.kind == kind)
            .order_by(ConfigVersion.version.desc())
        )
    )


def publish(
    session: Session,
    *,
    kind: str,
    content: dict[str, Any],
    actor: User | None,
    note: str | None = None,
    is_sample: bool = False,
) -> ConfigVersion:
    """Save `content` as the next version of `kind` and make it the active one."""
    cleaned = validate_content(kind, content)

    # Locking the current version stops two people publishing at the same moment.
    current = session.scalars(
        select(ConfigVersion)
        .where(ConfigVersion.kind == kind, ConfigVersion.is_active.is_(True))
        .with_for_update()
    ).first()
    next_number = (
        session.scalar(
            select(func.coalesce(func.max(ConfigVersion.version), 0)).where(
                ConfigVersion.kind == kind
            )
        )
        or 0
    ) + 1

    if current is not None:
        session.execute(
            update(ConfigVersion).where(ConfigVersion.id == current.id).values(is_active=False)
        )
    row = ConfigVersion(
        kind=kind,
        version=next_number,
        content=cleaned,
        is_active=True,
        is_sample=is_sample,
        note=note,
        created_by=actor.id if actor else None,
    )
    session.add(row)
    session.flush()
    audit.record(
        session,
        action="config.publish",
        entity_type="config",
        entity_id=f"{kind}:{next_number}",
        actor=actor,
        before={"version": current.version} if current else None,
        after={"version": next_number, "is_sample": is_sample, "content": cleaned},
        reason=note,
    )
    session.commit()
    return row


class ProductionConfigError(RuntimeError):
    """Raised at startup when the system must not run in production as configured."""


def check_production_config(session: Session) -> None:
    """Refuse to run in production with missing or sample scoring weights (BR-16)."""
    scoring = get_active(session, "scoring")
    if scoring is None:
        raise ProductionConfigError(
            "No active scoring configuration. Publish the municipality's confirmed scoring "
            "weights (PC-05) before starting in production."
        )
    if scoring.is_sample:
        raise ProductionConfigError(
            "The active scoring configuration is SAMPLE data and must not run in production "
            "(BR-16). Publish the municipality's confirmed weights (PC-05)."
        )
