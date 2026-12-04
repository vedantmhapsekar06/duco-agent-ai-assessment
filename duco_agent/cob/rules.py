"""Order-of-benefit determination."""


class CobError(Exception):
    """Raised when the coordination order or the arithmetic cannot be trusted."""


def determine_order(patient: str, eligibility: dict):
    """Apply the non-dependent / dependent rule.

    The plan covering the patient as employee (primary policyholder) pays before
    the plan covering the same patient as a dependent. (The birthday rule only
    applies to dependent children, so it is not used for this couple.)
    """
    covering = {k: v for k, v in eligibility.items() if v.get("eligible")}
    if not covering:
        raise CobError(f"{patient} is not covered by any plan")
    own = [k for k, v in covering.items() if v["role"] == "primary_policyholder"]
    others = [k for k in covering if k not in own]
    if len(covering) > 1 and len(own) != 1:
        raise CobError(f"non-dependent rule cannot order the plans for {patient}; manual review needed")
    order = own + others
    primary = order[0]
    reason = f"{patient} is the primary policyholder on {covering[primary]['plan_name']} ({primary})"
    if len(order) > 1:
        secondary = order[1]
        reason += f" and a dependent on {covering[secondary]['plan_name']} ({secondary}); non-dependent rule applies."
    return {
        "patient": patient,
        "primary": primary,
        "secondary": order[1] if len(order) > 1 else None,
        "reason": reason,
    }
