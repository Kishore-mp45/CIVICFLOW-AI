"""What one agent did for one complaint: what it read, checked and decided, and what came next.

Saved on the agent's `agent_runs` row so that staff can follow the work. It is a record only:
nothing here is ever put into a prompt, the workflow state or a decision.
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from typing import Any

from app.agents.base import mask_pii
from app.db.models.workflow import AgentRun
from app.schemas.workflow import (
    ActivityCheck,
    ActivityDecision,
    ActivityRead,
    AgentActivityOut,
)

MAX_TEXT_CHARS = 600
UNREADABLE_FILE = "Nothing readable was found in this file."
CROWDED_OUT_FILE = "Not read: the evidence before it used up the space this agent has."

_FILE_LABELS = {
    "image_findings": "Photo",
    "transcript": "Voice recording",
    "document_text": "Document",
}


def shown(text: Any) -> str:
    """Text as it may be kept: personal details masked first, then cut to a short length."""
    masked = mask_pii(str(text or "").strip())
    if len(masked) <= MAX_TEXT_CHARS:
        return masked
    return masked[:MAX_TEXT_CHARS].rstrip() + "…"


@dataclass
class AgentActivity:
    """Collects one agent's steps while it runs."""

    log: AgentActivityOut = field(default_factory=AgentActivityOut)
    # The saved model call these steps belong to. `run_agent_with_retry` sets it, and the last
    # attempt wins. It stays empty when rules settle a step without calling a model.
    run: AgentRun | None = None

    def read(self, label: str, *texts: Any, file_id: int | None = None) -> None:
        """Something the agent was given, one line for each text. Empty texts are left out."""
        lines = [str(text).strip() for text in texts if text and str(text).strip()]
        if lines:
            self.log.read.append(
                ActivityRead(label=label, text=shown("\n".join(lines)), file_id=file_id)
            )

    def read_submission(self, inputs: Mapping[str, Any], prompt: str) -> None:
        """The citizen's text and what each file contained.

        Long evidence is cut to fit a prompt, so a later file can be left out. `prompt` is what
        was really sent, and a file that is not in it is recorded as not read.
        """
        self.read("Citizen's text", inputs.get("description"))
        numbers: Counter[str] = Counter()
        for part in inputs.get("parts") or []:
            label = _FILE_LABELS.get(str(part.get("kind")))
            if label is None:  # typed text, which the description already holds
                continue
            numbers[label] += 1
            content = str(part.get("content") or "").strip()
            if not content:
                content = UNREADABLE_FILE
            elif mask_pii(content)[:40] not in prompt:
                content = CROWDED_OUT_FILE
            self.read(f"{label} {numbers[label]}", content, file_id=part.get("file_id"))

    def check(self, label: str, result: str) -> None:
        """A lookup the agent ran, and what came back."""
        self.log.checked.append(ActivityCheck(label=label, result=shown(result)))

    def decide(self, result: str, reason: str | None = None) -> None:
        self.log.decided = ActivityDecision(result=shown(result), reason=shown(reason) or None)


def counted(number: int, noun: str) -> str:
    return f"{number} {noun}" if number == 1 else f"{number} {noun}s"


def describe_passages(passages: Sequence[Mapping[str, Any]], error: str | None) -> str:
    """What a policy search returned, named by document and section."""
    if error:
        return "The search was unavailable, so no policy was read."
    if not passages:
        return "No relevant passage was found."
    sources = dict.fromkeys(
        f"{p.get('document_title')} ({p['section']})"
        if p.get("section")
        else str(p.get("document_title"))
        for p in passages
    )
    return f"{counted(len(passages), 'passage')} found: {'; '.join(sources)}."
