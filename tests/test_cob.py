from decimal import Decimal

import pytest

from duco_agent.cob import CobError, Ledger, adjudicate_claims, determine_order
from duco_agent.insurers import load_insurers
from duco_agent.money import format_inr, money

PATIENTS = ("Priya Sen", "Aarav Sen")


def coverage():
    return {
        name: {
            "eligibility": {p: api.get_eligibility(p) for p in PATIENTS},
            "terms": api.get_benefits(),
            "accumulators": api.get_accumulators(),
        }
        for name, api in load_insurers().items()
    }


def claims():
    return [
        {"claim_id": "SX", "patient": "Aarav Sen", "type": "surgery", "description": "knee", "service_date": "2026-12-18",
         "lines": [{"cpt": "29888", "amount": 350000}, {"cpt": "29881", "amount": 100000}]},
        {"claim_id": "PT", "patient": "Priya Sen", "type": "therapy", "description": "pt", "service_date": "2026-10-05",
         "lines": [{"cpt": "97161", "amount": 3000}] + [{"cpt": "97110", "amount": 3000}] * 9},
    ]


def orders(cov):
    return {c["claim_id"]: determine_order(c["patient"], {k: v["eligibility"][c["patient"]] for k, v in cov.items()}) for c in claims()}


def run(**kwargs):
    cov = coverage()
    return adjudicate_claims(claims(), orders(cov), cov, **kwargs)


def by_id(result, claim_id):
    return next(c for c in result["claims"] if c["claim_id"] == claim_id)


def test_non_dependent_rule_orders_each_patient():
    result = orders(coverage())
    assert (result["SX"]["primary"], result["SX"]["secondary"]) == ("Insurer2", "Insurer1")
    assert (result["PT"]["primary"], result["PT"]["secondary"]) == ("Insurer1", "Insurer2")


def test_physiotherapy_payments_to_the_rupee():
    first, second = by_id(run(), "PT")["steps"]
    assert (first["deductible"], first["coinsurance"], first["paid"]) == (10000, 4000, 16000)
    assert (second["deductible"], second["normal_liability"], second["paid"]) == (15000, 12000, 12000)
    assert by_id(run(), "PT")["patient_pays"] == 2000


def test_family_deductible_rolls_forward_into_surgery():
    surgery = by_id(run(), "SX")
    first, second = surgery["steps"]
    # PT consumed 15,000 of Insurer2's 25,000 family deductible.
    assert first["deductible"] == 10000
    assert (first["coinsurance"], first["paid"]) == (88000, 352000)
    assert second["paid"] == 98000
    assert surgery["patient_pays"] == 0


def test_grand_totals():
    totals = run()["totals"]
    assert totals["billed"] == 480000
    assert totals["paid_by"] == {"Insurer1": Decimal(114000), "Insurer2": Decimal(364000)}
    assert totals["patient_pays"] == 2000


def test_scenarios():
    assert run(primary_only=True)["totals"]["patient_pays"] == 116000
    assert run(preauth_ok=False)["totals"]["patient_pays"] == 100000


def test_out_of_pocket_cap_limits_member_share():
    cov = coverage()
    terms = {**cov["Insurer2"]["terms"], "oop_max_individual": 50000}
    ledger = Ledger("Insurer2", terms, cov["Insurer2"]["accumulators"])
    result = ledger.calculate("Aarav Sen", money(450000))
    assert (result["member_share"], result["plan_pays"]) == (50000, 400000)


def test_sum_insured_limits_payment():
    cov = coverage()
    ledger = Ledger("Insurer2", {**cov["Insurer2"]["terms"], "sum_insured": 100000}, cov["Insurer2"]["accumulators"])
    result = ledger.calculate("Aarav Sen", money(450000))
    assert result["plan_pays"] == 100000
    assert result["member_share"] == 350000


def test_non_duplication_method_pays_only_the_difference():
    cov = coverage()
    cov["Insurer1"]["terms"]["cob_method"] = "non_duplication"
    result = adjudicate_claims(claims(), orders(cov), cov)
    assert by_id(result, "SX")["steps"][1]["paid"] == 0
    assert by_id(result, "SX")["patient_pays"] == 98000


def test_fee_schedule_reduces_allowable_without_billing_patient():
    cov = coverage()
    for data in cov.values():
        data["terms"]["multiple_procedure_secondary_pct"] = "0.50"
    result = adjudicate_claims(claims(), orders(cov), cov)
    surgery = by_id(result, "SX")
    assert (surgery["allowed"], surgery["provider_write_off"]) == (400000, 50000)


def test_unorderable_coverage_is_refused():
    both_dependent = {n: {"eligible": True, "role": "dependent", "plan_name": n} for n in ("A", "B")}
    with pytest.raises(CobError):
        determine_order("X", both_dependent)


@pytest.mark.parametrize("value,text", [(450000, "₹4,50,000"), (12345678, "₹1,23,45,678"), (999, "₹999"), ("1000.5", "₹1,000.50")])
def test_indian_number_format(value, text):
    assert format_inr(value) == text
