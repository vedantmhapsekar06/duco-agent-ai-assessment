"""Optional Claude planner: the model picks the next tool via tool use.

Guard rails: only tools whose preconditions hold are offered, the model gets no
patient data (only artifact names and critic feedback), money is always computed
by the deterministic engine, and any API problem falls back to the rule planner.
"""

import json

from ..llm import create_message
from .planner import RulePlanner

SYSTEM = (
    "You are the planner of a health-insurance coordination agent. "
    "Call exactly one of the offered tools: the best next step towards the unmet goals. "
    "Take the critic's feedback into account."
)


class ClaudePlanner:
    name = "claude"

    def __init__(self, client):
        self.client = client
        self.fallback = RulePlanner()

    def choose(self, state, options):
        if len(options) == 1:
            return options[0], "only one tool is applicable"
        summary = {
            "unmet_goals": [a for a in state.goal_artifacts() if a not in state.artifacts],
            "completed": sorted(state.artifacts),
            "recent_feedback": [t["problems"] for t in state.trace[-3:] if t.get("problems")],
        }
        tools = [
            {"name": t.name, "description": t.description,
             "input_schema": {"type": "object", "properties": {"reason": {"type": "string"}}, "required": ["reason"], "additionalProperties": False}}
            for t in options
        ]
        try:
            response = create_message(
                self.client, max_tokens=4000, system=SYSTEM, tools=tools,
                tool_choice={"type": "auto", "disable_parallel_tool_use": True},
                messages=[{"role": "user", "content": json.dumps(summary)}],
            )
            if response.stop_reason == "tool_use":
                for block in response.content:
                    if block.type == "tool_use":
                        match = next((t for t in options if t.name == block.name), None)
                        if match:
                            return match, f"Claude: {block.input.get('reason', 'no reason given')}"
            problem = f"no usable tool call (stop_reason={response.stop_reason})"
        except Exception as exc:  # network, auth or API error: keep the agent working
            problem = f"API error: {type(exc).__name__}"
        tool, _ = self.fallback.choose(state, options)
        return tool, f"rule fallback, {problem}"
