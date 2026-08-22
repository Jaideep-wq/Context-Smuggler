from typing import cast

from google.adk.agents import LlmAgent
from google.adk.models import Gemini

from context_smuggler.agent.schemas import MeetingBriefOutput
from context_smuggler.agent.synthesis import AGENT_NAME, build_adk_app
from context_smuggler.config import Settings


def test_one_adk_agent_uses_required_gemini_model_and_structured_output() -> None:
    settings = Settings.model_validate(
        {"MODEL_MODE": "adk", "GOOGLE_CLOUD_PROJECT": "synthetic-project"}
    )

    app = build_adk_app(settings)
    root_agent = cast(LlmAgent, app.root_agent)

    assert root_agent.name == AGENT_NAME
    assert isinstance(root_agent.model, Gemini)
    assert root_agent.model.model == "gemini-3.5-flash"
    assert root_agent.tools == []
    assert root_agent.output_schema is MeetingBriefOutput
