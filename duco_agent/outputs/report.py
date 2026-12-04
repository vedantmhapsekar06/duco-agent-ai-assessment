"""Financial breakdown in Markdown, PDF and machine-readable JSON."""

import json

from ..money import format_inr
from . import document
from .serialize import to_json

SCENARIOS = {
    "contractual_cob": "Recommended: both plans in coordination order, pre-auth obtained",
    "primary_plan_only": "Only the primary plan is claimed",
    "reverse_order_election": "Reversed order (if the policyholder elects the other insurer first)",
    "surgery_without_preauth": "Surgery done without pre-authorization (50% benefit reduction)",
}


def breakdown_blocks(art, open_items):
    result = art["adjudication"]["recommended"]
    totals = result["totals"]
    blocks = [
        ("title", "DuCO-Agent - Financial Breakdown (INR)"),
        ("text", "All data is synthetic. Figures are estimates under the mock policy terms, not a promise of payment."),
        ("heading", "Summary"),
        ("table", [["Billed", *[f"{n} pays" for n in totals["paid_by"]], "You pay"],
                   [format_inr(totals["billed"]), *[format_inr(v) for v in totals["paid_by"].values()], format_inr(totals["patient_pays"])]]),
        ("heading", "Which plan pays first"),
        ("table", [["Claim", "Primary", "Secondary", "Why"]] + [
            [c["claim_id"], art["cob_orders"][c["claim_id"]]["primary"], art["cob_orders"][c["claim_id"]]["secondary"],
             art["cob_orders"][c["claim_id"]]["reason"]] for c in result["claims"]]),
    ]
    for claim in result["claims"]:
        blocks.append(("heading", f"{claim['claim_id']}: {claim['description']} ({claim['patient']})"))
        blocks.append(("text", f"Billed {format_inr(claim['billed'])}; allowable {format_inr(claim['allowed'])}; "
                               f"provider write-off {format_inr(claim['provider_write_off'])}. Service date {claim['service_date']}."))
        rows = [["Payer", "Deductible", "Coinsurance (20%)", "Normal benefit", "Actually pays", "Unpaid after"]]
        rows += [[f"{s['insurer']} ({s['position']})", format_inr(s["deductible"]), format_inr(s["coinsurance"]),
                  format_inr(s["plan_pays"]), format_inr(s["paid"]), format_inr(s["unpaid_after"])] for s in claim["steps"]]
        blocks.append(("table", rows))
        blocks.append(("text", f"Patient pays: {format_inr(claim['patient_pays'])}"))
    ledger = [["Claim (in date order)", "Plan", "Member deductible", "Family deductible", "Member OOP", "Family OOP", "Sum insured used"]]
    for claim in result["claims"]:
        for s in claim["steps"]:
            before, after = s["accumulators_before"], s["accumulators_after"]
            ledger.append([claim["claim_id"], s["insurer"]] + [
                f"{format_inr(before[k])} → {format_inr(after[k])}"
                for k in ("member_deductible", "family_deductible", "member_oop", "family_oop", "sum_insured_used")])
    blocks += [("heading", "Deductible and out-of-pocket rollover"), ("table", ledger)]
    blocks += [("heading", "What-if scenarios"), ("table", [["Scenario", "You pay"]] + [
        [label, format_inr(art["adjudication"]["scenarios"][key]["totals"]["patient_pays"])] for key, label in SCENARIOS.items()])]
    coding_rows = [["Claim", "CPT", "Service", "Code source", "ICD-10"]]
    for claim in art["claims"]:
        seen = set()
        for line in claim["lines"]:
            if line["cpt"] not in seen:
                seen.add(line["cpt"])
                units = sum(1 for x in claim["lines"] if x["cpt"] == line["cpt"])
                supported = [c["icd10"] for c in art["clinical_check"]["checks"] if c["cpt"] == line["cpt"]]
                coding_rows.append([claim["claim_id"], f"{line['cpt']} x{units}", line["description"], line["code_source"],
                                    ", ".join(supported or claim["icd10"])])
    blocks += [("heading", "Coding"), ("table", coding_rows)]
    blocks += [("heading", "Pre-authorization requirement"), ("table", [["Claim", "Insurer", "Required", "Codes"]] + [
        [cid, name, "Yes" if r["required"] else "No", ", ".join(r["cpt_requiring_preauth"]) or "-"]
        for cid, rules in art["preauth_rules"].items() for name, r in rules.items()])]
    blocks += [("heading", "Method and assumptions"), ("bullets", [
        "Order of benefits: the plan covering the patient as policyholder pays before the plan covering them as dependent.",
        "Claims are processed by date of service, so earlier claims consume the family deductible first.",
        "Secondary payment = lower of (its benefit as if sole coverage) and (balance left by the primary).",
        "The secondary plan credits its deductible as if it were sole coverage; only money actually paid counts toward its out-of-pocket cap.",
        "The primary plan credits its own deductible and coinsurance to its out-of-pocket cap, even where the secondary later pays them.",
        "Benefit schedules, fee schedules (equal to billed charges) and the pre-auth penalty are mock assumptions in policies.json.",
        "IRDAI's 2024 Master Circular is reported to let a holder of several policies choose which to claim first; "
        "check both policy wordings before relying on the contractual order. The reverse-order scenario shows the effect.",
    ]), ("heading", "Open items before filing"), ("bullets", list(open_items))]
    return blocks


def write_breakdown(art, open_items, out_dir):
    files = document.write(breakdown_blocks(art, open_items), out_dir / "financial_breakdown")
    path = out_dir / "financial_breakdown.json"
    path.write_text(json.dumps(to_json({"orders": art["cob_orders"], **art["adjudication"]}), indent=2), encoding="utf-8")
    return files + [path]
