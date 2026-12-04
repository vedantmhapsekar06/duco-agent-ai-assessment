import shutil
from pathlib import Path
from types import SimpleNamespace

from duco_agent.agent import Agent, AgentConfig
from duco_agent.agent.llm_planner import ClaudePlanner
from duco_agent.insurers import load_insurers

INPUTS = Path(__file__).resolve().parents[1] / "inputs"


def run(tmp_path, inputs=INPUTS, apis=None, **kwargs):
    kwargs.setdefault("synthesize_audio", False)
    return Agent(AgentConfig(inputs, tmp_path / "out", **kwargs), apis=apis).run()


def outcomes(state, tool):
    return [t["outcome"] for t in state.trace if t["tool"] == tool]


def test_completes_and_writes_every_deliverable(tmp_path):
    state = run(tmp_path)
    assert state.status == "COMPLETED"
    names = {p.name for p in (tmp_path / "out").iterdir()}
    assert {"financial_breakdown.md", "financial_breakdown.pdf", "cost_flow.png", "audio_briefing.txt",
            "preauth_insurer1_secondary.pdf", "preauth_insurer2_primary.pdf", "pt_cob_claim_cover_letter.pdf",
            "agent_trace.json"} <= names


def test_insurer_feedback_drives_letter_revision(tmp_path):
    state = run(tmp_path)
    assert outcomes(state, "submit_preauth") == ["rejected -> redo draft_preauth", "accepted"]
    assert len(outcomes(state, "draft_preauth")) == 2


def test_recovers_from_injected_faults(tmp_path):
    state = run(tmp_path, simulate_faults=True)
    assert state.status == "COMPLETED"
    assert outcomes(state, "extract_invoice") == ["rejected -> redo extract_invoice", "accepted"]
    assert outcomes(state, "fetch_coverage") == ["retry", "accepted"]


def test_goals_control_which_tools_run(tmp_path):
    inputs = tmp_path / "in"
    shutil.copytree(INPUTS, inputs)
    (inputs / "user_query.txt").write_text("Which plan pays first?", encoding="utf-8")
    state = run(tmp_path, inputs=inputs)
    assert state.status == "COMPLETED"
    assert "draft_preauth" not in {t["tool"] for t in state.trace}
    assert "cob_orders" in state.artifacts


def test_unreadable_document_escalates(tmp_path):
    inputs = tmp_path / "in"
    shutil.copytree(INPUTS, inputs)
    (inputs / "surgeon_estimate.jpg").write_bytes(b"not an image")
    state = run(tmp_path, inputs=inputs)
    assert state.status == "NEEDS_HUMAN"
    assert "adjudication" not in state.artifacts


def test_persistent_outage_escalates(tmp_path):
    state = run(tmp_path, apis=load_insurers(faults={"Insurer1": 99}))
    assert state.status == "NEEDS_HUMAN"
    assert outcomes(state, "fetch_coverage") == ["retry", "retry", "escalate"]


class FakeClient:
    """Stands in for the Anthropic client: always picks the last offered tool."""

    def __init__(self, fail=False):
        self.calls, self.fail = [], fail
        self.beta = SimpleNamespace(messages=SimpleNamespace(create=self.create))

    def create(self, **kwargs):
        self.calls.append(kwargs)
        if self.fail:
            raise ConnectionError("offline")
        block = SimpleNamespace(type="tool_use", name=kwargs["tools"][-1]["name"], input={"reason": "test"})
        return SimpleNamespace(stop_reason="tool_use", content=[block])


def test_llm_planner_can_reorder_but_reaches_the_same_numbers(tmp_path):
    client = FakeClient()
    state = run(tmp_path, planner="claude", client=client)
    assert state.status == "COMPLETED"
    assert client.calls and client.calls[0]["model"] == "claude-opus-5-5"
    assert state.trace[1]["tool"] == "extract_estimate"
    assert state.artifacts["adjudication"]["recommended"]["totals"]["patient_pays"] == 2000
    assert "Priya" not in str([c["messages"] for c in client.calls])


def test_llm_planner_falls_back_when_the_api_fails(tmp_path):
    state = run(tmp_path, planner="claude", client=FakeClient(fail=True))
    assert state.status == "COMPLETED"
    assert any("rule fallback" in t["rationale"] for t in state.trace)


def test_llm_planner_type():
    assert ClaudePlanner(FakeClient()).name == "claude"
