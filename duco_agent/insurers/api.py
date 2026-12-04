"""In-process mock of two insurer APIs (eligibility, benefits, pre-authorization).

Behaves like a remote service: returns copies, can fail transiently, and reviews
pre-authorization submissions against its own checklist.
"""

import copy
import json
from pathlib import Path

POLICY_FILE = Path(__file__).with_name("policies.json")


class TransientAPIError(Exception):
    """A retryable insurer-side failure (the mock equivalent of HTTP 503)."""


class InsurerAPI:
    def __init__(self, name: str, policy: dict, fail_first: int = 0):
        self.name = name
        self._policy = policy
        self._failures_left = fail_first
        self.call_log = []

    def _call(self, endpoint: str):
        self.call_log.append(endpoint)
        if self._failures_left > 0:
            self._failures_left -= 1
            raise TransientAPIError(f"{self.name} {endpoint}: 503 service unavailable")

    def get_eligibility(self, member: str):
        self._call("eligibility")
        member_id = self._policy["members"].get(member)
        if member_id is None:
            return {"eligible": False}
        role = "primary_policyholder" if self._policy["policyholder"] == member else "dependent"
        return {
            "eligible": True,
            "member_id": member_id,
            "role": role,
            "insurer": self.name,
            "plan_name": self._policy["plan_name"],
            "policy_number": self._policy["policy_number"],
            "policy_year": self._policy["policy_year"],
            "policyholder": self._policy["policyholder"],
        }

    def get_benefits(self):
        self._call("benefits")
        return copy.deepcopy(self._policy["terms"])

    def get_accumulators(self):
        self._call("accumulators")
        return copy.deepcopy(self._policy["accumulators"])

    def check_preauth(self, cpt_codes, session_count: int = 0):
        self._call("preauth_rules")
        rules = self._policy["preauth"]
        flagged = sorted(set(cpt_codes) & set(rules["required_cpt"]))
        if session_count > rules["pt_sessions_without_preauth"]:
            flagged += sorted(set(cpt_codes) & {"97110"})
        return {"required": bool(flagged), "cpt_requiring_preauth": flagged}

    def submit_preauth(self, request: dict):
        """Review a pre-authorization request and list anything missing."""
        self._call("preauth_submit")
        required = ["member_id", "policy_number", "cpt_codes", "icd10_codes", "estimated_cost", "surgery_date", "provider"]
        cpts = request.get("cpt_codes") or []
        if "29888" in cpts:
            required += ["acl_imaging_evidence", "medical_necessity"]
        if "29881" in cpts:
            required += ["meniscus_imaging_evidence"]
        # Conditional on this insurer's position in the coordination order.
        required += ["cob_declaration"]
        if request.get("cob_position") == "secondary":
            required += ["primary_insurer_details", "expected_primary_payment"]
        missing = [field for field in required if not request.get(field)]
        if missing:
            return {"status": "PENDING_INFORMATION", "missing": missing}
        return {
            "status": "ACCEPTED_FOR_REVIEW",
            "missing": [],
            "reference": f"{self.name.upper()}-PA-{request['member_id'][-4:]}-{''.join(c[-2:] for c in cpts)}",
            "note": "Mock acknowledgement only; not an approval or a guarantee of payment.",
        }


def load_insurers(path=None, faults: dict | None = None):
    data = json.loads(Path(path or POLICY_FILE).read_text(encoding="utf-8"))
    faults = faults or {}
    return {k: InsurerAPI(k, v, faults.get(k, 0)) for k, v in data.items() if not k.startswith("_")}
