"""Deterministic adjudication: deductibles, coinsurance, OOP caps and COB.

All arithmetic uses Decimal rupees. Claims are processed in date-of-service
order so that deductible and out-of-pocket credit rolls forward between claims
and between family members.
"""

import copy
from decimal import Decimal

from ..money import ZERO, money
from .rules import CobError


class Ledger:
    """Accumulators for one plan."""

    def __init__(self, insurer: str, terms: dict, accumulators: dict):
        self.insurer = insurer
        self.terms = terms
        family = accumulators.get("family", {})
        self.family = {k: money(family.get(k, 0)) for k in ("deductible", "oop", "sum_insured_used")}
        self.members = {
            name: {k: money(v.get(k, 0)) for k in ("deductible", "oop")}
            for name, v in accumulators.get("members", {}).items()
        }

    def member(self, name):
        return self.members.setdefault(name, {"deductible": ZERO, "oop": ZERO})

    def snapshot(self, name):
        m = self.member(name)
        return {
            "member_deductible": m["deductible"],
            "family_deductible": self.family["deductible"],
            "member_oop": m["oop"],
            "family_oop": self.family["oop"],
            "sum_insured_used": self.family["sum_insured_used"],
        }

    def _remaining(self, name, bucket):
        m = self.member(name)
        limit = "deductible" if bucket == "deductible" else "oop_max"
        individual = money(self.terms[f"{limit}_individual"]) - m[bucket]
        family = money(self.terms[f"{limit}_family"]) - self.family[bucket]
        return max(ZERO, min(individual, family))

    def calculate(self, name, allowed: Decimal, preauth_penalty=False):
        """What this plan would pay if it were the only coverage (no commit)."""
        deductible = min(allowed, self._remaining(name, "deductible"))
        coinsurance = money((allowed - deductible) * Decimal(self.terms["patient_coinsurance"]))
        oop_room = self._remaining(name, "oop")
        share = min(deductible + coinsurance, oop_room)
        deductible = min(deductible, share)
        coinsurance = share - deductible
        benefit = allowed - share
        penalty = ZERO
        if preauth_penalty:
            penalty = money(benefit * Decimal(self.terms["no_preauth_benefit_reduction"]))
            benefit -= penalty
        sum_left = max(ZERO, money(self.terms["sum_insured"]) - self.family["sum_insured_used"])
        over_limit = max(ZERO, benefit - sum_left)
        benefit -= over_limit
        return {
            "allowed": allowed,
            "deductible": deductible,
            "coinsurance": coinsurance,
            "penalty": penalty,
            "over_sum_insured": over_limit,
            "plan_pays": benefit,
            "member_share": allowed - benefit,
        }

    def commit(self, name, deductible, oop, paid):
        m = self.member(name)
        m["deductible"] += deductible
        m["oop"] += oop
        self.family["deductible"] += deductible
        self.family["oop"] += oop
        self.family["sum_insured_used"] += paid


def allowed_amount(claim, terms):
    """Contracted allowable per line: fee schedule cap and multiple-procedure rule."""
    schedule = terms.get("fee_schedule", {})
    factor = Decimal(terms.get("multiple_procedure_secondary_pct", "1.00"))
    surgical = sorted((x for x in claim["lines"] if claim["type"] == "surgery"), key=lambda x: -x["amount"])
    total = ZERO
    for line in claim["lines"]:
        billed = money(line["amount"])
        cap = money(schedule[line["cpt"]]) if line["cpt"] in schedule else billed
        value = min(billed, cap)
        if surgical and line is not surgical[0]:
            value = money(value * factor)
        total += value
    return total


def _adjudicate_one(claim, order, ledgers, preauth_ok):
    patient = claim["patient"]
    billed = sum((money(x["amount"]) for x in claim["lines"]), ZERO)
    primary = ledgers[order["primary"]]
    allowed = allowed_amount(claim, primary.terms)
    penalty = claim["type"] == "surgery" and not preauth_ok
    steps = []

    before = primary.snapshot(patient)
    first = primary.calculate(patient, allowed, penalty)
    primary.commit(patient, first["deductible"], first["deductible"] + first["coinsurance"], first["plan_pays"])
    steps.append({
        "insurer": primary.insurer, "position": "primary", **first,
        "paid": first["plan_pays"], "unpaid_after": allowed - first["plan_pays"],
        "accumulators_before": before, "accumulators_after": primary.snapshot(patient),
    })
    unpaid = allowed - first["plan_pays"]

    if order.get("secondary"):
        second_plan = ledgers[order["secondary"]]
        before = second_plan.snapshot(patient)
        normal = second_plan.calculate(patient, allowed, penalty)
        method = second_plan.terms.get("cob_method", "standard")
        if method == "standard":
            paid = min(normal["plan_pays"], unpaid)
        elif method == "non_duplication":
            paid = max(ZERO, normal["plan_pays"] - first["plan_pays"])
            paid = min(paid, unpaid)
        else:
            raise CobError(f"unsupported COB method: {method}")
        # Secondary credits the deductible it would have applied on its own,
        # but only the money the member really spends counts toward its OOP cap.
        second_plan.commit(patient, normal["deductible"], unpaid - paid, paid)
        steps.append({
            "insurer": second_plan.insurer, "position": "secondary", **normal,
            "method": method, "normal_liability": normal["plan_pays"],
            "paid": paid, "unpaid_after": unpaid - paid,
            "accumulators_before": before, "accumulators_after": second_plan.snapshot(patient),
        })
        unpaid -= paid

    return {
        "claim_id": claim["claim_id"], "patient": patient, "type": claim["type"],
        "description": claim["description"], "service_date": claim["service_date"],
        "billed": billed, "allowed": allowed, "provider_write_off": billed - allowed,
        "order": order, "steps": steps, "patient_pays": unpaid,
    }


def adjudicate_claims(claims, orders, coverage, *, preauth_ok=True, primary_only=False):
    """Adjudicate every claim; returns results, totals and final accumulators.

    coverage: {insurer: {"terms": ..., "accumulators": ...}}
    orders:   {claim_id: {"primary": ..., "secondary": ...}}
    """
    ledgers = {
        name: Ledger(name, data["terms"], copy.deepcopy(data["accumulators"]))
        for name, data in coverage.items()
    }
    results = []
    for claim in sorted(claims, key=lambda c: (c["service_date"], c["claim_id"])):
        order = dict(orders[claim["claim_id"]])
        if primary_only:
            order["secondary"] = None
        results.append(_adjudicate_one(claim, order, ledgers, preauth_ok))

    paid_by = {name: ZERO for name in ledgers}
    for result in results:
        for step in result["steps"]:
            paid_by[step["insurer"]] += step["paid"]
    totals = {
        "billed": sum((r["billed"] for r in results), ZERO),
        "allowed": sum((r["allowed"] for r in results), ZERO),
        "provider_write_off": sum((r["provider_write_off"] for r in results), ZERO),
        "paid_by": paid_by,
        "patient_pays": sum((r["patient_pays"] for r in results), ZERO),
    }
    verify(results, totals)
    return {"claims": results, "totals": totals}


def verify(results, totals):
    """Independent reconciliation; raises CobError on any inconsistency."""
    for r in results:
        paid = sum((s["paid"] for s in r["steps"]), ZERO)
        if paid + r["patient_pays"] != r["allowed"]:
            raise CobError(f"{r['claim_id']}: payments plus patient share do not equal the allowed amount")
        if r["patient_pays"] < 0 or any(s["paid"] < 0 for s in r["steps"]):
            raise CobError(f"{r['claim_id']}: negative amount")
        if paid > r["allowed"]:
            raise CobError(f"{r['claim_id']}: plans pay more than the allowable expense")
    everything = sum(totals["paid_by"].values(), ZERO) + totals["patient_pays"] + totals["provider_write_off"]
    if everything != totals["billed"]:
        raise CobError("grand totals do not reconcile to the billed amount")
