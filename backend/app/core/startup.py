"""Checks made once when the application starts."""

from sqlalchemy.orm import Session

from app.core.config import Settings
from app.db.session import get_engine
from app.services.configuration import check_production_config


def run_startup_checks(settings: Settings) -> None:
    """Stop the application from starting in a state that must not reach real users."""
    if settings.app_env == "production":
        with Session(get_engine()) as session:
            check_production_config(session)
