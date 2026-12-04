"""The agent's tool registry. Each tool declares what it needs and produces."""

from dataclasses import dataclass

from .. import coding
from ..cob import adjudicate_claims, determine_order
from ..intake import ExtractionError, ocr, parsers
from ..outputs import audio, costflow, letters, report


@dataclass(frozen=True)
class Tool:
    name: str
    phase: str
    description: str
    requires: tuple
    produces: str
    run: object


def _extraction_strategies(state):
    strategies = list(ocr.STRATEGIES)
    if state.config.allow_llm_vision:
        strategies.append("claude_vision")
    return strategies


def _read_image(state, tool_name, filename):
    strategies = _extraction_strategies(state)
    strategy = strategies[min(state.attempts[tool_name], len(strategies) - 1)]
    path = state.input_dir / filename
    if strategy == "claude_vision":
        from ..intake.vision import read_image_with_claude

        rows, confidence = read_image_with_claude(path, state.config.llm_client())
    else:
        rows, confidence = ocr.read_image(path, strategy)
    return rows, {"source": filename, "strategy": strategy, "ocr_confidence": confidence}


def understand_query(state):
    return parsers.parse_query(parsers.read_text(state.input_dir / "user_query.txt"))


def extract_mri(state):
    path = state.input_dir / "aarav_mri_report.pdf"
    return {**parsers.parse_mri(parsers.read_pdf(path)), "meta": {"source": path.name, "strategy": "pdf_text"}}


def extract_invoice(state):
    rows, meta = _read_image(state, "extract_invoice", "priya_pt_invoice.png")
    parsed = parsers.parse_invoice(rows)
    if state.config.simulate_faults and state.attempts["extract_invoice"] == 0 and parsed["lines"]:
        parsed["lines"] = parsed["lines"][:-1]
        meta["injected_fault"] = "dropped one invoice row on the first pass"
    return {**parsed, "meta": meta}


def extract_estimate(state):
    rows, meta = _read_image(state, "extract_estimate", "surgeon_estimate.jpg")
    return {**parsers.parse_estimate(rows), "meta": meta}


def code_services(state):
    invoice, estimate, mri = (state.artifacts[k] for k in ("invoice", "estimate", "mri"))
    pt_lines = [
        {**line, "cpt": coding.infer_pt_cpt(line["description"]), "code_source": "inferred from description"}
        for line in invoice["lines"]
    ]
    state.flag("PT invoice has no CPT/ICD-10 codes: inferred codes need confirmation by the physiotherapy clinic.")
    surgery_lines = [{**line, "date": estimate["surgery_date"], "code_source": "stated on estimate"} for line in estimate["lines"]]
    return [
        {
            "claim_id": "CLM-PT-PRIYA", "patient": invoice["patient"], "type": "therapy", "status": "incurred",
            "description": "Physical therapy for chronic lower back pain",
            "service_date": min((x["date"] for x in pt_lines), default=None),
            "last_service_date": max((x["date"] for x in pt_lines), default=None),
            "provider": invoice["provider"], "lines": pt_lines,
            "icd10": coding.infer_pt_diagnoses(invoice["notes"]),
        },
        {
            "claim_id": "CLM-SX-AARAV", "patient": estimate["patient"], "type": "surgery", "status": "planned",
            "description": f"Arthroscopic ACL reconstruction with meniscectomy, {estimate['side']} knee",
            "service_date": estimate["surgery_date"], "provider": estimate["provider"],
            "surgeon": estimate["surgeon"], "side": estimate["side"], "lines": surgery_lines,
            "icd10": coding.knee_diagnoses(mri),
        },
    ]


def verify_clinical(state):
    mri = state.artifacts["mri"]
    surgery = next(c for c in state.artifacts["claims"] if c["type"] == "surgery")
    checks = []
    for line in surgery["lines"]:
        support = coding.clinical_support(line["cpt"], mri)
        checks.append({
            "cpt": line["cpt"], "supported": bool(support),
            "icd10": support[0] if support else None, "evidence": support[1] if support else None,
        })
    return {"patient_match": surgery["patient"] == mri["patient"], "side_match": surgery["side"] == mri["side"], "checks": checks}


def fetch_coverage(state):
    patients = sorted({c["patient"] for c in state.artifacts["claims"]})
    coverage = {}
    for name, api in state.apis.items():
        coverage[name] = {
            "eligibility": {p: api.get_eligibility(p) for p in patients},
            "terms": api.get_benefits(),
            "accumulators": api.get_accumulators(),
        }
    return coverage


def determine_cob(state):
    coverage = state.artifacts["coverage"]
    return {
        c["claim_id"]: determine_order(c["patient"], {k: v["eligibility"][c["patient"]] for k, v in coverage.items()})
        for c in state.artifacts["claims"]
    }


def check_preauth(state):
    results = {}
    for claim in state.artifacts["claims"]:
        codes = [x["cpt"] for x in claim["lines"]]
        sessions = sum(1 for x in claim["lines"] if x["cpt"] == "97110")
        results[claim["claim_id"]] = {name: api.check_preauth(codes, sessions) for name, api in state.apis.items()}
    return results


def adjudicate(state):
    claims, orders, coverage = (state.artifacts[k] for k in ("claims", "cob_orders", "coverage"))
    reverse = {k: {**v, "primary": v["secondary"] or v["primary"], "secondary": v["primary"] if v["secondary"] else None} for k, v in orders.items()}
    recommended = adjudicate_claims(claims, orders, coverage)
    scenarios = {
        "contractual_cob": recommended,
        "primary_plan_only": adjudicate_claims(claims, orders, coverage, primary_only=True),
        "reverse_order_election": adjudicate_claims(claims, reverse, coverage),
        "surgery_without_preauth": adjudicate_claims(claims, orders, coverage, preauth_ok=False),
    }
    return {"recommended": recommended, "scenarios": scenarios}


def draft_preauth(state):
    art = state.artifacts
    requests = {}
    for claim in art["claims"]:
        needing = [n for n, r in art["preauth_rules"][claim["claim_id"]].items() if r["required"]]
        order = art["cob_orders"][claim["claim_id"]]
        for insurer in [x for x in (order["primary"], order["secondary"]) if x in needing]:
            requested = state.hints.get("draft_preauth", {}).get(insurer, [])
            requests[insurer] = letters.build_request(claim, insurer, order, art, requested)
    return requests


def submit_preauth(state):
    return {name: state.apis[name].submit_preauth(req) for name, req in state.artifacts["preauth_requests"].items()}


def write_letters(state):
    for item in letters.OPEN_ITEMS:
        state.flag(item)
    return letters.write_preauth_letters(state.artifacts, state.output_dir)


def write_pt_cover(state):
    return letters.write_pt_cover(state.artifacts, state.output_dir)


def write_breakdown(state):
    return report.write_breakdown(state.artifacts, state.open_items, state.output_dir)


def render_cost_flow(state):
    return costflow.write_cost_flow(state.artifacts, state.output_dir)


def brief_audio(state):
    return audio.write_briefing(state.artifacts, state.output_dir, with_wav=state.config.synthesize_audio)


TOOLS = (
    Tool("understand_query", "INTAKE", "Read the voice transcript and derive the user's goals.", (), "query_intent", understand_query),
    Tool("extract_mri", "INTAKE", "Read the MRI radiology PDF.", ("query_intent",), "mri", extract_mri),
    Tool("extract_invoice", "INTAKE", "OCR the physiotherapy invoice image.", ("query_intent",), "invoice", extract_invoice),
    Tool("extract_estimate", "INTAKE", "OCR the surgeon estimate image.", ("query_intent",), "estimate", extract_estimate),
    Tool("code_services", "CODING", "Build claims and assign CPT and ICD-10 codes.", ("invoice", "estimate", "mri"), "claims", code_services),
    Tool("verify_clinical", "CODING", "Check each surgical code against the MRI findings.", ("claims", "mri"), "clinical_check", verify_clinical),
    Tool("fetch_coverage", "COVERAGE", "Call both insurer APIs for eligibility, benefits and accumulators.", ("claims",), "coverage", fetch_coverage),
    Tool("determine_cob", "COVERAGE", "Decide which plan is primary for each claim.", ("claims", "coverage"), "cob_orders", determine_cob),
    Tool("check_preauth", "AUTHORIZATION", "Ask both insurers which codes need pre-authorization.", ("claims", "coverage"), "preauth_rules", check_preauth),
    Tool("adjudicate", "ADJUDICATION", "Compute payments, deductible rollover and out-of-pocket cost.", ("claims", "coverage", "cob_orders"), "adjudication", adjudicate),
    Tool("draft_preauth", "AUTHORIZATION", "Draft or revise pre-authorization requests.", ("claims", "clinical_check", "coverage", "cob_orders", "preauth_rules", "adjudication", "mri"), "preauth_requests", draft_preauth),
    Tool("submit_preauth", "AUTHORIZATION", "Submit requests to the insurer APIs for review.", ("preauth_requests",), "preauth_responses", submit_preauth),
    Tool("write_letters", "DELIVERY", "Produce the pre-authorization letters.", ("preauth_requests", "preauth_responses"), "letter_files", write_letters),
    Tool("write_pt_cover", "DELIVERY", "Produce the physiotherapy COB claim cover letter.", ("claims", "coverage", "cob_orders", "adjudication"), "pt_cover_files", write_pt_cover),
    Tool("write_breakdown", "DELIVERY", "Write the financial breakdown.", ("claims", "cob_orders", "adjudication", "clinical_check", "preauth_rules"), "breakdown_files", write_breakdown),
    Tool("render_cost_flow", "DELIVERY", "Draw the visual cost flow.", ("adjudication",), "cost_flow_files", render_cost_flow),
    Tool("brief_audio", "DELIVERY", "Write and synthesize the patient audio briefing.", ("adjudication", "cob_orders"), "audio_files", brief_audio),
)

__all__ = ["Tool", "TOOLS", "ExtractionError"]
