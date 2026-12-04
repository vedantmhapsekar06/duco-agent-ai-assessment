"""Command line entry point: python -m duco_agent"""

import argparse
import sys
from pathlib import Path

from .agent import Agent, AgentConfig
from .money import format_inr


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(prog="duco_agent", description="Dual-coverage COB agent")
    parser.add_argument("--inputs", type=Path, default=Path("inputs"))
    parser.add_argument("--out", type=Path, default=Path("outputs"))
    parser.add_argument("--planner", choices=("rules", "claude"), default="rules", help="claude needs the anthropic SDK and credentials")
    parser.add_argument("--allow-llm-vision", action="store_true", help="if offline OCR fails, send the image to the Claude API")
    parser.add_argument("--simulate-faults", action="store_true", help="inject an OCR miss and an insurer outage to show recovery")
    parser.add_argument("--no-audio", action="store_true", help="write the briefing script without a WAV file")
    args = parser.parse_args(argv)
    for stream in (sys.stdout, sys.stderr):
        stream.reconfigure(encoding="utf-8", errors="replace")

    try:
        agent = Agent(AgentConfig(
            args.inputs, args.out, args.planner, args.allow_llm_vision, args.simulate_faults, not args.no_audio,
        ))
    except RuntimeError as exc:
        print(f"Cannot start: {exc}", file=sys.stderr)
        return 1
    state = agent.run()
    for t in state.trace:
        print(f"[{t['step']:>2}] {t['phase']:<13} {t['tool']:<17} {t['outcome']}")
        for problem in t["problems"]:
            print(f"       - {problem}")
    print(f"\nStatus: {state.status}")
    if "adjudication" in state.artifacts:
        totals = state.artifacts["adjudication"]["recommended"]["totals"]
        print(f"Billed {format_inr(totals['billed'])} | " + " | ".join(
            f"{k} {format_inr(v)}" for k, v in totals["paid_by"].items()) + f" | You pay {format_inr(totals['patient_pays'])}")
    print(f"Outputs in {args.out.resolve()}")
    return 0 if state.status == "COMPLETED" else 2


if __name__ == "__main__":
    sys.exit(main())
