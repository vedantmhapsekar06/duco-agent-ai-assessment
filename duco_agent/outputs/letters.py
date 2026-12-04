"""Pre-authorization requests, letters and the physiotherapy claim cover letter.

Letters only state facts found in the inputs or returned by the insurer APIs.
Anything clinical that is not in the inputs is left blank for the surgeon.
"""

from datetime import date

from ..coding import CPT, ICD10
from ..money import format_inr, money
from . import document

OPEN_ITEMS = (
    "Surgeon must examine, review and sign both pre-authorization letters (registration number required).",
    "Surgeon to add physical examination findings and any conservative treatment tried; neither is in the inputs.",
    "Ask the hospital for implant, anaesthesia, room and consumable charges: the estimate lists procedure fees only.",
)


def _pretty(iso: str) -> str:
    return date.fromisoformat(iso).strftime("%d-%b-%Y")


def _total(claim):
    return sum((money(x["amount"]) for x in claim["lines"]), money(0))


def _step(art, claim_id, position):
    claim = next(c for c in art["adjudication"]["recommended"]["claims"] if c["claim_id"] == claim_id)
    return next((s for s in claim["steps"] if s["position"] == position), None)


def build_request(claim, insurer, order, art, requested):
    """Base request plus whatever the insurer asked for that the evidence supports."""
    eligibility = art["coverage"][insurer]["eligibility"][claim["patient"]]
    position = "primary" if order["primary"] == insurer else "secondary"
    request = {
        "insurer": insurer, "claim_id": claim["claim_id"], "patient": claim["patient"], "cob_position": position,
        "member_id": eligibility["member_id"], "policy_number": eligibility["policy_number"],
        "cpt_codes": [x["cpt"] for x in claim["lines"]], "icd10_codes": claim["icd10"],
        "estimated_cost": str(_total(claim)), "surgery_date": claim["service_date"],
        "provider": claim.get("provider"), "surgeon": claim.get("surgeon"),
    }
    mri = art["mri"]
    support = {c["cpt"]: c for c in art["clinical_check"]["checks"]}
    primary = order["primary"]
    expected = _step(art, claim["claim_id"], "primary")
    builders = {
        "acl_imaging_evidence": lambda: support.get("29888", {}).get("evidence"),
        "meniscus_imaging_evidence": lambda: support.get("29881", {}).get("evidence"),
        "medical_necessity": lambda: (
            f"{mri['history']} MRI of the {mri['side']} knee dated {_pretty(mri['study_date'])} shows a complete tear "
            "of the anterior cruciate ligament with a medial meniscus tear. Arthroscopic ACL reconstruction is "
            "requested to restore knee stability, with arthroscopic meniscectomy for the meniscal tear. If "
            "intra-operative findings favour meniscal repair, an amended request will be filed."
        ) if mri.get("acl_complete_tear") else None,
        "cob_declaration": lambda: order["reason"],
        "primary_insurer_details": lambda: (
            f"{primary}, {art['coverage'][primary]['eligibility'][claim['patient']]['plan_name']}, policy "
            f"{art['coverage'][primary]['eligibility'][claim['patient']]['policy_number']}, member "
            f"{art['coverage'][primary]['eligibility'][claim['patient']]['member_id']}"
        ),
        "expected_primary_payment": lambda: str(expected["paid"]),
    }
    for field in requested:
        if field in builders and (value := builders[field]()):
            request[field] = value
    return request


def _letter_blocks(request, response, claim, art):
    insurer, position = request["insurer"], request["cob_position"]
    eligibility = art["coverage"][insurer]["eligibility"][request["patient"]]
    mri = art["mri"]
    step = _step(art, claim["claim_id"], position)
    other = _step(art, claim["claim_id"], "secondary" if position == "primary" else "primary")
    codes = [["CPT", "Procedure", "Supporting ICD-10", "Estimated fee"]]
    support = {c["cpt"]: c["icd10"] for c in art["clinical_check"]["checks"]}
    for line in claim["lines"]:
        icd = support[line["cpt"]]
        codes.append([line["cpt"], line["description"], f"{icd} - {ICD10[icd]}", format_inr(line["amount"])])
    codes.append(["", "Total", "", format_inr(_total(claim))])
    money_rows = [["Item", "Amount"], ["Allowable expense", format_inr(step["allowed"])]]
    if position == "primary":
        money_rows += [
            ["Deductible applied", format_inr(step["deductible"])],
            ["Member coinsurance", format_inr(step["coinsurance"])],
            [f"Expected {insurer} payment (primary)", format_inr(step["paid"])],
            ["Balance to be claimed from secondary", format_inr(step["unpaid_after"])],
        ]
    else:
        money_rows += [
            [f"Expected primary payment ({other['insurer']})", format_inr(other["paid"])],
            [f"{insurer} normal liability if it were the only plan", format_inr(step["normal_liability"])],
            [f"Expected {insurer} payment (secondary: lower of normal liability and balance)", format_inr(step["paid"])],
            ["Expected patient balance", format_inr(step["unpaid_after"])],
        ]
    blocks = [
        ("title", f"Request for Pre-Authorization - {position.title()} Coverage"),
        ("text", "DRAFT FOR TREATING SURGEON REVIEW AND SIGNATURE. Synthetic demonstration data."),
        ("text", f"Date: {date.today().strftime('%d-%b-%Y')}\nTo: Pre-Authorization Department, {insurer} ({eligibility['plan_name']})"),
        ("text", f"Subject: Pre-authorization for arthroscopic surgery of the {claim['side']} knee - "
                 f"{request['patient']}, member ID {request['member_id']}"),
        ("text", "Dear Medical Review Team,"),
        ("text", f"We request pre-authorization for the procedures below, planned for {_pretty(request['surgery_date'])} "
                 f"at {request['provider']}. {insurer} is the {position} payer for this patient."),
        ("heading", "1. Member and policy"),
        ("table", [["Field", "Detail"], ["Patient", request["patient"]], ["Member ID", request["member_id"]],
                   ["Policy number", request["policy_number"]], ["Policy year", eligibility["policy_year"]],
                   ["Policyholder", eligibility["policyholder"]],
                   ["Relationship", "Self" if eligibility["role"] == "primary_policyholder" else "Dependent spouse"],
                   ["Treating surgeon", request["surgeon"]]]),
        ("heading", "2. Procedures and diagnoses"),
        ("table", codes),
        ("heading", "3. Clinical findings (MRI)"),
        ("text", f"Study date {_pretty(mri['study_date'])}; reported by {mri['radiologist']}."),
        ("bullets", [f"\"{v}\"" for v in (request.get("acl_imaging_evidence"), request.get("meniscus_imaging_evidence")) if v]),
        ("text", f"Impression: {mri['impression']}"),
        ("heading", "4. Medical necessity"),
        ("text", request["medical_necessity"]),
        ("heading", "5. Coordination of benefits declaration"),
        ("text", request["cob_declaration"]),
    ]
    if position == "secondary":
        blocks.append(("text", f"Primary coverage: {request['primary_insurer_details']}. The primary settlement advice "
                               "will be forwarded as soon as it is issued."))
    blocks += [
        ("heading", "6. Estimated financial position (subject to policy terms)"),
        ("table", money_rows),
        ("heading", "7. To be completed by the treating surgeon"),
        ("bullets", ["Physical examination findings (e.g. Lachman / pivot-shift): ______________________",
                     "Conservative treatment tried, if any: ______________________",
                     "Implants, anaesthesia type and expected length of stay: ______________________"]),
        ("heading", "Enclosures"),
        ("bullets", ["MRI radiology report", "Surgeon's cost estimate", "Copies of both insurance cards and photo ID"]),
        ("text", f"Portal status: {response['status']} (reference {response.get('reference', 'n/a')}). {response.get('note', '')}"),
        ("text", "Please confirm authorization in writing, including approved amount and any conditions.\n\nYours sincerely,\n\n\n"
                 f"______________________\n{request['surgeon']}\nRegistration No.: __________\n\n\n______________________\n{request['patient']} (patient consent)"),
    ]
    return blocks


def write_preauth_letters(art, out_dir):
    files = []
    claims = {c["claim_id"]: c for c in art["claims"]}
    for insurer, request in art["preauth_requests"].items():
        blocks = _letter_blocks(request, art["preauth_responses"][insurer], claims[request["claim_id"]], art)
        files += document.write(blocks, out_dir / f"preauth_{insurer.lower()}_{request['cob_position']}")
    return files


def write_pt_cover(art, out_dir):
    claim = next(c for c in art["claims"] if c["type"] == "therapy")
    order = art["cob_orders"][claim["claim_id"]]
    primary, secondary = order["primary"], order["secondary"]
    first, second = _step(art, claim["claim_id"], "primary"), _step(art, claim["claim_id"], "secondary")
    ids = {n: art["coverage"][n]["eligibility"][claim["patient"]] for n in (primary, secondary)}
    needs = [n for n, r in art["preauth_rules"][claim["claim_id"]].items() if r["required"]]
    rows = [["Date", "Service", "CPT (inferred)", "Charge"]]
    rows += [[_pretty(x["date"]), x["description"], x["cpt"], format_inr(x["amount"])] for x in claim["lines"]]
    rows.append(["", "Total", "", format_inr(_total(claim))])
    blocks = [
        ("title", "Physiotherapy Claim - Coordination of Benefits Cover Letter"),
        ("text", "DRAFT - codes below were inferred from service descriptions and need clinic confirmation. Synthetic data."),
        ("text", f"Date: {date.today().strftime('%d-%b-%Y')}\nPatient: {claim['patient']}\nProvider: {claim['provider']}"),
        ("table", [["Order", "Insurer", "Member ID", "Policy number"],
                   ["1. Primary", primary, ids[primary]["member_id"], ids[primary]["policy_number"]],
                   ["2. Secondary", secondary, ids[secondary]["member_id"], ids[secondary]["policy_number"]]]),
        ("text", order["reason"]),
        ("heading", "Services"),
        ("table", rows),
        ("text", "Diagnoses (inferred from the billing note): " + "; ".join(f"{c} - {ICD10[c]}" for c in claim["icd10"])
                 + ". " + "; ".join(f"{c}: {CPT[c]}" for c in sorted({x['cpt'] for x in claim['lines']})) + "."),
        ("text", "Pre-authorization: " + (f"required by {', '.join(needs)} - request retrospective review." if needs
                 else "neither insurer's rules require it for these services.")),
        ("heading", "Expected settlement"),
        ("table", [["Payer", "Amount"], [f"{primary} (primary)", format_inr(first["paid"])],
                   [f"{secondary} (secondary)", format_inr(second["paid"])],
                   [claim["patient"], format_inr(second["unpaid_after"])]]),
        ("heading", "Submission steps"),
        ("bullets", [f"Send this letter, the invoice and the physiotherapist's notes to {primary}.",
                     f"After {primary} issues its settlement advice, send it with copies of the bills to {secondary}.",
                     "Ask the clinic for CPT/ICD-10 confirmation, session units and the referring doctor's prescription."]),
        ("text", f"\nSignature: ______________________  ({claim['patient']})"),
    ]
    return document.write(blocks, out_dir / "pt_cob_claim_cover_letter")
