"""Resolution Agent package (P8-T10): drafts work orders with verified policy citations."""

from app.agents.resolution.agent import run_resolution_agent
from app.agents.resolution.prompt import PROMPT_VERSION, SYSTEM_PROMPT, build_user_prompt
from app.agents.resolution.schema import RecommendedAction, ResolutionAgentOutput
from app.agents.resolution.tools import retrieve_sop_passages

__all__ = [
    "PROMPT_VERSION",
    "RecommendedAction",
    "ResolutionAgentOutput",
    "SYSTEM_PROMPT",
    "build_user_prompt",
    "retrieve_sop_passages",
    "run_resolution_agent",
]
