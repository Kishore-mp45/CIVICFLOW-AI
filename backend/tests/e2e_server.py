"""The API and worker with scripted AI, on the TEST database, for browser and load tests.

    uv run python -m tests.e2e_server --port 8010            # rebuilds the test database
    uv run python -m tests.e2e_server --port 8011 --keep     # a second instance on the same data

Nothing here spends Sarvam credit, calls a language model or a geocoder, or touches the
development database. The next `pytest` run erases whatever this leaves behind.
"""

import argparse
import os
import tempfile
import threading

import tests.conftest as conftest  # first: it points the settings at the test database


def main() -> None:
    parser = argparse.ArgumentParser(description="Run the app for browser and load tests.")
    parser.add_argument("--port", type=int, default=8010)
    parser.add_argument("--web-origin", default="http://localhost:5190")
    parser.add_argument("--keep", action="store_true", help="use the database as it is")
    args = parser.parse_args()

    os.environ.update(
        APP_ENV="development",
        COOKIE_SECURE="false",
        LOG_LEVEL="WARNING",
        ALLOWED_ORIGINS=f"{args.web_origin},http://127.0.0.1:{args.port}",
        FILE_STORAGE_PATH=os.path.join(tempfile.gettempdir(), "civicflow-e2e-storage"),
    )

    import uvicorn
    from alembic import command
    from alembic.config import Config
    from sqlalchemy import create_engine, text
    from sqlalchemy.engine import make_url
    from sqlalchemy.orm import Session

    from app.api.routes.geo import get_geocoder
    from app.core.config import get_settings
    from app.db.session import get_engine
    from app.llm.client import FakeLLMClient
    from app.main import create_app
    from app.services import sample_data
    from app.support.files.storage import LocalFileStorage
    from app.support.gis.geocoder import FakeGeocoder
    from app.support.rag.retriever import RetrievalResult
    from app.worker import Worker
    from app.workflow.runner import _ensure_checkpoint_schema
    from tests.fakes import FakeSarvam
    from tests.integration.test_agents import ANSWERS

    url = conftest.TEST_DATABASE_URL
    if not url or not (make_url(url).database or "").endswith("_test"):
        raise SystemExit("TEST_DATABASE_URL must be set to a database whose name ends in _test.")
    settings = get_settings()

    if not args.keep:
        engine = create_engine(url)
        with engine.begin() as connection:
            connection.execute(text(conftest.RESET_SQL))
            connection.execute(text("DROP SCHEMA IF EXISTS langgraph_checkpoints CASCADE"))
        config = Config("alembic.ini")
        config.attributes["url"] = url
        command.upgrade(config, "head")
        _ensure_checkpoint_schema(url)
        with Session(engine) as session:
            sample_data.seed(session, settings, dev_password=conftest.PASSWORD)
        engine.dispose()

    # No vector database here: retrieval finds nothing, and the agents must cope with that.
    from app.agents.department import tools as department_tools
    from app.agents.resolution import tools as resolution_tools

    for module in (department_tools, resolution_tools):
        setattr(  # noqa: B010
            module,
            "retrieve_policy_passages",
            lambda *_a, **_k: RetrievalResult(status="none_found", passages=[]),
        )

    stop = threading.Event()
    if not args.keep:
        worker = Worker(
            settings.model_copy(update={"worker_poll_seconds": 0.5}),
            LocalFileStorage(settings.file_storage_path),
            FakeSarvam(),
            lambda: Session(get_engine()),
            llm_client=FakeLLMClient(ANSWERS),
        )
        threading.Thread(target=worker.run_forever, args=(stop,), daemon=True).start()

    app = create_app(settings)
    geocoder = FakeGeocoder()
    app.dependency_overrides[get_geocoder] = lambda: geocoder
    try:
        uvicorn.run(app, host="127.0.0.1", port=args.port, log_level="warning")
    finally:
        stop.set()


if __name__ == "__main__":
    main()
