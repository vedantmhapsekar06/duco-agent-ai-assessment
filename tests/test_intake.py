from pathlib import Path

import pytest

from duco_agent import coding
from duco_agent.intake import ocr, parsers

INPUTS = Path(__file__).resolve().parents[1] / "inputs"


def test_invoice_image_is_read_and_reconciles():
    rows, _ = ocr.read_image(INPUTS / "priya_pt_invoice.png")
    invoice = parsers.parse_invoice(rows)
    assert invoice["patient"] == "Priya Sen"
    assert len(invoice["lines"]) == 10
    assert sum(x["amount"] for x in invoice["lines"]) == invoice["stated_total"] == 30000
    codes = [coding.infer_pt_cpt(x["description"]) for x in invoice["lines"]]
    assert (codes.count("97161"), codes.count("97110")) == (1, 9)
    assert coding.infer_pt_diagnoses(invoice["notes"]) == ["M54.50", "G89.29"]


def test_estimate_image():
    rows, _ = ocr.read_image(INPUTS / "surgeon_estimate.jpg")
    estimate = parsers.parse_estimate(rows)
    assert [(x["cpt"], x["amount"]) for x in estimate["lines"]] == [("29888", 350000), ("29881", 100000)]
    assert (estimate["patient"], estimate["side"], estimate["surgery_date"]) == ("Aarav Sen", "right", "2026-12-18")


def test_mri_pdf():
    mri = parsers.parse_mri(parsers.read_pdf(INPUTS / "aarav_mri_report.pdf"))
    assert mri["acl_complete_tear"].startswith("There is a complete tear")
    assert "medial meniscus tear" in mri["medial_meniscus_tear"]
    assert coding.knee_diagnoses(mri) == ["S83.511A", "S83.241A"]


def test_query_goals():
    query = parsers.parse_query(parsers.read_text(INPUTS / "user_query.txt"))
    assert query["goals"] == ["cob_order", "out_of_pocket", "preauth_letters", "pt_claim"]


@pytest.mark.parametrize("raw,fixed", [("3O,000", "30,000"), ("3,OOO", "3,000"), ("TOTAL OF 05-Oct", "TOTAL OF 05-Oct")])
def test_ocr_zero_repair(raw, fixed):
    assert parsers.repair_numbers(raw) == fixed


def test_ocr_month_confusion():
    assert parsers.parse_date("05-0ct-2026") == "2026-10-05"
