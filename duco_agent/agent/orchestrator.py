"""The agent loop: plan -> act -> reflect -> (retry | replan | escalate)."""

import json
from dataclasses import dataclass
from pathlib import Path

from ..cob import CobError
from ..insurers import TransientAPIError, load_insurers
from ..intake import ExtractionError
from ..outputs.serialize import to_json
from . import critic
from .planner import RulePlanner, candidates
from .state import AgentState
from .tools import TOOLS, _extraction_strategies

MAX_STEPS = 60
MAX_API_ATTEMPTS = 3


@dataclass
class AgentConfig:
    input_dir: Path
    output_dir: Path
    planner: str = "rules"
    allow_llm_vision: bool = False
    simulate_faults: bool = False
    synthesize_audio: bool = True
    client: object = None

    def llm_client(self):
        if self.client is None:
            from ..llm import make_client

            self.client = make_client()
        return self.client


class Agent:
    def __init__(self, config: AgentConfig, apis=None, tools=TOOLS):
        faults = {"Insurer2": 1} if config.simulate_faults else None
        self.tools = tools
        self.state = AgentState(
            Path(config.input_dir), Path(config.output_dir), apis or load_insurers(faults=faults), config
        )
        if config.planner == "claude":
            from .llm_planner import ClaudePlanner

            self.planner = ClaudePlanner(config.llm_client())
        else:
            self.planner = RulePlanner()

    def _record(self, tool, rationale, outcome, problems=()):
        self.state.trace.append({
            "step": len(self.state.trace) + 1, "phase": self.state.phase, "tool": tool.name,
            "rationale": rationale, "outcome": outcome, "problems": list(problems),
        })

    def _can_retry(self, tool_name):
        if tool_name in ("extract_invoice", "extract_estimate"):
            return self.state.attempts[tool_name] < len(_extraction_strategies(self.state))
        return self.state.attempts[tool_name] < MAX_API_ATTEMPTS

    def step(self):
        state = self.state
        options = candidates(state, self.tools)
        if not options:
            state.status = "NEEDS_HUMAN"
            return
        tool, rationale = self.planner.choose(state, options)
        state.phase = tool.phase
        try:
            value = tool.run(state)
        except TransientAPIError as exc:
            state.attempts[tool.name] += 1
            retry = self._can_retry(tool.name)
            self._record(tool, rationale, "retry" if retry else "escalate", [str(exc)])
            if not retry:
                state.status = "NEEDS_HUMAN"
            return
        except (ExtractionError, CobError, RuntimeError, OSError) as exc:
            state.attempts[tool.name] += 1
            retry = isinstance(exc, ExtractionError) and tool.name.startswith("extract_") and self._can_retry(tool.name)
            self._record(tool, rationale, "retry" if retry else "escalate", [str(exc)])
            if not retry:
                state.status = "NEEDS_HUMAN"
            return

        verdict = critic.review(tool, value, state)
        if verdict.ok:
            state.artifacts[tool.produces] = value
            self._record(tool, rationale, "accepted")
            return
        state.attempts[tool.name] += 1
        for artifact in verdict.invalidate:
            state.artifacts.pop(artifact, None)
        if verdict.retry_tool and self._can_retry(verdict.retry_tool):
            self._record(tool, rationale, f"rejected -> redo {verdict.retry_tool}", verdict.problems)
        else:
            self._record(tool, rationale, "escalate", verdict.problems)
            state.status = "NEEDS_HUMAN"

    def run(self):
        state = self.state
        state.output_dir.mkdir(parents=True, exist_ok=True)
        while state.status == "RUNNING":
            if state.goals_met():
                state.status = "COMPLETED"
            elif len(state.trace) >= MAX_STEPS:
                state.status = "NEEDS_HUMAN"
            else:
                self.step()
        self._write_trace()
        return state

    def _write_trace(self):
        state = self.state
        summary = {
            "status": state.status, "planner": self.planner.name,
            "goals": state.artifacts.get("query_intent", {}).get("goals", []),
            "steps": state.trace, "open_items": state.open_items,
        }
        (state.output_dir / "agent_trace.json").write_text(json.dumps(to_json(summary), indent=2), encoding="utf-8")
        lines = ["# Agent trace", "", f"Final status: **{state.status}** | planner: `{self.planner.name}`", "",
                 "| # | Phase | Tool | Outcome | Critic / error notes |", "|---|---|---|---|---|"]
        for t in state.trace:
            notes = "; ".join(t["problems"]).replace("|", "/")
            lines.append(f"| {t['step']} | {t['phase']} | `{t['tool']}` | {t['outcome']} | {notes} |")
        (state.output_dir / "agent_trace.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
