"""Reflection: validate every artifact before the agent is allowed to use it."""

from dataclasses import dataclass, field

from .. import coding

MAX_PREAUTH_ROUNDS = 3


@dataclass
class Verdict:
    ok: bool
    problems: list = field(default_factory=list)
    retry_tool: str | None = None
    invalidate: tuple = ()


def _line_checks(doc):
    problems = []
    if not doc.get("patient"):
        problems.append("patient name not found")
    if not doc.get("lines"):
        problems.append("no service lines found")
    total = sum(x["amount"] for x in doc.get("lines", []))
    if doc.get("stated_total") is None:
        problems.append("stated total not found")
    elif total != doc["stated_total"]:
        problems.append(f"line items add to {total} but the document total is {doc['stated_total']}")
    return problems


def check_invoice(doc, state):
    return _line_checks(doc)


def check_estimate(doc, state):
    problems = _line_checks(doc)
    problems += [f"unknown CPT code {x['cpt']}" for x in doc["lines"] if x["cpt"] not in coding.CPT]
    problems += [f"{key} not found" for key in ("surgeon", "side", "surgery_date", "provider") if not doc.get(key)]
    return problems


def check_mri(doc, state):
    problems = [f"{key} not found" for key in ("patient", "side", "study_date") if not doc.get(key)]
    if not (doc.get("acl_complete_tear") or doc.get("medial_meniscus_tear")):
        problems.append("no operative finding recognised in the report")
    return problems


def check_claims(claims, state):
    problems = []
    for claim in claims:
        problems += [f"{claim['claim_id']}: no CPT for '{x['description']}'" for x in claim["lines"] if x["cpt"] not in coding.CPT]
        if not claim["icd10"]:
            problems.append(f"{claim['claim_id']}: no ICD-10 diagnosis could be supported")
        if not claim["service_date"] or not claim["patient"]:
            problems.append(f"{claim['claim_id']}: patient or service date missing")
    return problems


def check_clinical(result, state):
    problems = []
    if not result["patient_match"]:
        problems.append("patient on the estimate differs from the MRI patient")
    if not result["side_match"]:
        problems.append("operative side on the estimate differs from the MRI side")
    problems += [f"CPT {c['cpt']} is not supported by MRI findings" for c in result["checks"] if not c["supported"]]
    return problems


def check_coverage(coverage, state):
    return [
        f"{patient} not eligible on {name}"
        for name, data in coverage.items()
        for patient, e in data["eligibility"].items()
        if not e.get("eligible")
    ]


def check_adjudication(result, state):
    problems = []
    coverage = state.artifacts["coverage"]
    for claim in result["recommended"]["claims"]:
        for step in claim["steps"]:
            terms = coverage[step["insurer"]]["terms"]
            after = step["accumulators_after"]
            if after["member_deductible"] > terms["deductible_individual"]:
                problems.append(f"{step['insurer']}: individual deductible exceeded")
            if after["family_deductible"] > terms["deductible_family"]:
                problems.append(f"{step['insurer']}: family deductible exceeded")
    scenarios = result["scenarios"]
    if scenarios["contractual_cob"]["totals"]["patient_pays"] > scenarios["primary_plan_only"]["totals"]["patient_pays"]:
        problems.append("coordination increased the patient cost, which is impossible")
    return problems


CHECKS = {
    "invoice": check_invoice,
    "estimate": check_estimate,
    "mri": check_mri,
    "claims": check_claims,
    "clinical_check": check_clinical,
    "coverage": check_coverage,
    "adjudication": check_adjudication,
}
# Document extraction can be retried with another strategy; other failures need a person.
RETRYABLE = {"invoice": "extract_invoice", "estimate": "extract_estimate"}


def review(tool, value, state) -> Verdict:
    if tool.produces == "preauth_responses":
        return _review_preauth(value, state)
    check = CHECKS.get(tool.produces)
    problems = check(value, state) if check else []
    if not problems:
        return Verdict(True)
    return Verdict(False, problems, RETRYABLE.get(tool.produces))


def _review_preauth(responses, state) -> Verdict:
    pending = {n: r["missing"] for n, r in responses.items() if r["missing"]}
    if not pending:
        return Verdict(True)
    problems = [f"{n} asks for: {', '.join(m)}" for n, m in pending.items()]
    if state.attempts["submit_preauth"] + 1 >= MAX_PREAUTH_ROUNDS:
        return Verdict(False, problems)
    hints = state.hints.setdefault("draft_preauth", {})
    for name, missing in pending.items():
        hints[name] = sorted(set(hints.get(name, [])) | set(missing))
    return Verdict(False, problems, "draft_preauth", ("preauth_requests", "preauth_responses"))
