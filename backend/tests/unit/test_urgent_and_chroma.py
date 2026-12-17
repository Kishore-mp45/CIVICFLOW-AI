"""Which complaints are emergencies, and where the vector store may run."""

import pytest
from pydantic import ValidationError

from app.core.config import Settings, get_settings
from app.support.hitl import is_urgent


@pytest.mark.parametrize(
    "text",
    [
        "A live wire is lying on the road",
        "power lines hanging low after the storm",
        "the transformer is sparking",
        "strong smell, maybe a gas leak",
        "open manhole outside the school",
        "the wall has collapsed",
    ],
)
def test_danger_to_life_is_urgent(text: str) -> None:
    assert is_urgent(text)


@pytest.mark.parametrize(
    "text",
    ["a deep pothole", "the fire hydrant drips", "garbage not collected", "streetlight is off"],
)
def test_ordinary_complaints_are_not_urgent(text: str) -> None:
    assert not is_urgent(text, None)


def test_chromadb_must_be_on_this_machine() -> None:
    values = get_settings().model_dump()
    assert Settings.model_validate({**values, "chroma_host": "127.0.0.1"})
    with pytest.raises(ValidationError, match="CHROMA_HOST"):
        Settings.model_validate({**values, "chroma_host": "10.0.0.5"})
