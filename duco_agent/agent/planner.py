"""Goal-driven planning: work backwards from the goals to applicable tools."""

from .tools import TOOLS


def candidates(state, tools=TOOLS):
    """Tools that can run now and move the agent towards a missing goal artifact."""
    producers = {t.produces: t for t in tools}
    needed, stack = set(), [a for a in state.goal_artifacts() if a not in state.artifacts]
    while stack:
        artifact = stack.pop()
        if artifact in needed:
            continue
        needed.add(artifact)
        stack += [r for r in producers[artifact].requires if r not in state.artifacts]
    return [t for t in tools if t.produces in needed and all(r in state.artifacts for r in t.requires)]


class RulePlanner:
    name = "rules"

    def choose(self, state, options):
        tool = options[0]
        return tool, f"first applicable of {len(options)} option(s) that advance an unmet goal"
