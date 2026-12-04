import pytest
from test_cob import run

from duco_agent.outputs import costflow, document
from duco_agent.outputs.audio import spoken_rupees


@pytest.mark.parametrize("value,text", [
    (450000, "4 lakh 50 thousand rupees"), (2000, "2 thousand rupees"), (0, "0 rupees"),
    (10000000, "1 crore rupees"), (1.5, "1 rupees and 50 paise"),
])
def test_spoken_rupees(value, text):
    assert spoken_rupees(value) == text


def test_cost_flow_image_and_mermaid(tmp_path):
    files = costflow.write_cost_flow({"adjudication": {"recommended": run()}}, tmp_path)
    assert files[0].stat().st_size > 20_000
    assert "You pay ₹2,000" in files[1].read_text(encoding="utf-8")


def test_document_renders_markdown_and_pdf(tmp_path):
    blocks = [("title", "T"), ("table", [["A", "B"], ["1|2", "₹1"]]), ("bullets", ["x <y>"])]
    markdown, pdf = document.write(blocks, tmp_path / "doc")
    assert "| 1/2 | ₹1 |" in markdown.read_text(encoding="utf-8")
    assert pdf.read_bytes().startswith(b"%PDF")
