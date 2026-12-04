"""The agent's blackboard: artifacts, attempts, hints and an audit trace."""

from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path

# Which artifacts each user goal ultimately requires.
GOAL_ARTIFACTS = {
    "cob_order": ["cob_orders"],
    "out_of_pocket": ["breakdown_files", "cost_flow_files", "audio_files"],
    "preauth_letters": ["letter_files"],
    "pt_claim": ["pt_cover_files"],
}


@dataclass
class AgentState:
    input_dir: Path
    output_dir: Path
    apis: dict
    config: object
    artifacts: dict = field(default_factory=dict)
    attempts: Counter = field(default_factory=Counter)
    hints: dict = field(default_factory=dict)
    trace: list = field(default_factory=list)
    open_items: list = field(default_factory=list)
    phase: str = "INTAKE"
    status: str = "RUNNING"

    def goal_artifacts(self):
        intent = self.artifacts.get("query_intent")
        if intent is None:
            return ["query_intent"]
        return [a for goal in intent["goals"] for a in GOAL_ARTIFACTS[goal]]

    def goals_met(self):
        return all(a in self.artifacts for a in self.goal_artifacts()) and "query_intent" in self.artifacts

    def flag(self, item: str):
        if item not in self.open_items:
            self.open_items.append(item)
