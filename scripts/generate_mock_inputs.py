"""Generate the four synthetic input files used by DuCO-Agent.

All people, providers, insurers and identifiers are fictional.
Run:  python scripts/generate_mock_inputs.py [output_dir]
"""

import random
import sys
from pathlib import Path

import matplotlib
import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer

ROOT = Path(__file__).resolve().parents[1]
FONT_DIR = Path(matplotlib.get_data_path()) / "fonts" / "ttf"
HAND_FONTS = [Path("C:/Windows/Fonts/Inkfree.ttf"), FONT_DIR / "DejaVuSans-Oblique.ttf"]


def _font(size, bold=False):
    name = "DejaVuSans-Bold.ttf" if bold else "DejaVuSans.ttf"
    return ImageFont.truetype(str(FONT_DIR / name), size)


def _hand_font(size):
    path = next(p for p in HAND_FONTS if p.exists())
    return ImageFont.truetype(str(path), size)


def _crumple(img, seed=7):
    """Add paper waviness, creases, shading, noise and a slight skew."""
    rng = np.random.default_rng(seed)
    arr = np.asarray(img).astype(np.float32)
    h, w, _ = arr.shape
    yy, xx = np.mgrid[0:h, 0:w]
    src_y = np.clip(yy + 2.0 * np.sin(xx / 140.0), 0, h - 1).astype(int)
    src_x = np.clip(xx + 1.5 * np.sin(yy / 110.0), 0, w - 1).astype(int)
    arr = arr[src_y, src_x]
    shade = 1.0 - 0.07 * (np.sin(xx / 230.0 + yy / 310.0) ** 2)
    for _ in range(5):
        x0, slope = rng.uniform(0, w), rng.uniform(-0.8, 0.8)
        dist = xx - (x0 + slope * yy)
        shade *= 1.0 - 0.10 * np.exp(-((dist / 3.0) ** 2)) + 0.05 * np.exp(-(((dist - 7) / 4.0) ** 2))
    arr = arr * shade[..., None] + rng.normal(0, 4.0, arr.shape)
    out = Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8))
    return out.rotate(0.7, resample=Image.BICUBIC, expand=True, fillcolor=(90, 86, 80))


def make_pt_invoice(path: Path):
    img = Image.new("RGB", (1240, 1480), (250, 247, 238))
    d = ImageDraw.Draw(img)
    ink = (30, 30, 36)
    d.text((70, 50), "SPINEWELL PHYSIOTHERAPY CLINIC", font=_font(40, True), fill=ink)
    d.text((70, 108), "Bandra West, Mumbai  |  SYNTHETIC DEMO DOCUMENT", font=_font(24), fill=ink)
    d.text((70, 180), "TAX INVOICE   No: SW-2026-1187", font=_font(28, True), fill=ink)
    d.text((70, 230), "Patient Name: Priya Sen", font=_font(28), fill=ink)
    d.text((70, 275), "Invoice Date: 28-Nov-2026", font=_font(28), fill=ink)
    d.line((60, 340, 1180, 340), fill=ink, width=3)
    d.text((70, 360), "Date of Service", font=_font(26, True), fill=ink)
    d.text((360, 360), "Service Description", font=_font(26, True), fill=ink)
    d.text((980, 360), "Amount (Rs.)", font=_font(26, True), fill=ink)
    d.line((60, 410, 1180, 410), fill=ink, width=2)
    rows = [("05-Oct-2026", "Physical Therapy Evaluation")]
    dates = ["08-Oct", "13-Oct", "16-Oct", "21-Oct", "27-Oct", "03-Nov", "10-Nov", "17-Nov", "24-Nov"]
    rows += [(f"{x}-2026", "Therapeutic Exercise Session") for x in dates]
    y = 435
    for date, desc in rows:
        d.text((70, y), date, font=_font(26), fill=ink)
        d.text((360, y), desc, font=_font(26), fill=ink)
        d.text((1030, y), "3,000", font=_font(26), fill=ink)
        y += 58
    d.line((60, y + 10, 1180, y + 10), fill=ink, width=3)
    d.text((620, y + 35), "TOTAL CHARGES: Rs. 30,000", font=_font(32, True), fill=ink)
    d.text((620, y + 90), "Amount Paid: Rs. 0   (UNPAID)", font=_font(26), fill=ink)
    blue = (25, 45, 140)
    d.text((90, y + 180), "Note: chronic lower back pain - course complete.", font=_hand_font(40), fill=blue)
    d.text((90, y + 245), "Balance unpaid, patient to claim from insurance.", font=_hand_font(40), fill=blue)
    d.text((90, y + 310), "- R. Kulkarni, billing admin", font=_hand_font(36), fill=blue)
    _crumple(img).save(path)


def make_surgeon_estimate(path: Path):
    img = Image.new("RGB", (1400, 880), (253, 253, 251))
    d = ImageDraw.Draw(img)
    ink = (20, 20, 24)
    d.text((60, 40), "HARBOURVIEW ORTHOPAEDIC CENTRE, MUMBAI", font=_font(36, True), fill=ink)
    d.text((60, 95), "SURGICAL ESTIMATE  |  SYNTHETIC DEMO DOCUMENT", font=_font(24), fill=ink)
    d.text((60, 160), "Patient Name: Aarav Sen", font=_font(28), fill=ink)
    d.text((60, 205), "Surgeon: Dr. Rohan Mehta, MS (Ortho)", font=_font(28), fill=ink)
    d.text((60, 250), "Proposed Surgery Date: 18-Dec-2026", font=_font(28), fill=ink)
    d.text((60, 295), "Side: Right Knee", font=_font(28), fill=ink)
    d.line((50, 355, 1350, 355), fill=ink, width=3)
    d.text((60, 375), "CPT", font=_font(26, True), fill=ink)
    d.text((220, 375), "Procedure Description", font=_font(26, True), fill=ink)
    d.text((1150, 375), "Fee (Rs.)", font=_font(26, True), fill=ink)
    d.line((50, 425, 1350, 425), fill=ink, width=2)
    d.text((60, 460), "29888", font=_font(26), fill=ink)
    d.text((220, 460), "Arthroscopically aided ACL reconstruction", font=_font(26), fill=ink)
    d.text((1150, 460), "3,50,000", font=_font(26), fill=ink)
    d.text((60, 540), "29881", font=_font(26), fill=ink)
    d.text((220, 540), "Arthroscopy, knee, surgical; with meniscectomy", font=_font(26), fill=ink)
    d.text((1150, 540), "1,00,000", font=_font(26), fill=ink)
    d.line((50, 620, 1350, 620), fill=ink, width=3)
    d.text((700, 650), "TOTAL ESTIMATE: Rs. 4,50,000", font=_font(32, True), fill=ink)
    d.text((60, 760), "Estimate only. Subject to insurer pre-authorization.", font=_font(24), fill=ink)
    img = img.rotate(-0.4, resample=Image.BICUBIC, expand=True, fillcolor=(120, 118, 112))
    img.filter(ImageFilter.GaussianBlur(0.4)).save(path, quality=88)


def make_mri_report(path: Path):
    styles = getSampleStyleSheet()
    story = []
    blocks = [
        ("Title", "MUMBAI ADVANCED IMAGING - MRI RADIOLOGY REPORT"),
        ("Italic", "SYNTHETIC DEMO DOCUMENT - not a real patient record"),
        ("Normal", "Patient Name: Aarav Sen"),
        ("Normal", "Age/Sex: 34 / Male"),
        ("Normal", "Study Date: 24-Nov-2026"),
        ("Normal", "Referring Doctor: Dr. Rohan Mehta"),
        ("Normal", "Examination: MRI of the Right Knee (non-contrast)"),
        ("Heading3", "Clinical History"),
        ("Normal", "Twisting sports injury while playing football on 21-Nov-2026. Pain, swelling and instability."),
        ("Heading3", "Findings"),
        ("Normal", "There is a complete tear of the anterior cruciate ligament (ACL) with discontinuity of fibres at the mid-substance."),
        ("Normal", "There is a medial meniscus tear involving the posterior horn, extending to the inferior articular surface."),
        ("Normal", "Bone contusion of the lateral femoral condyle and posterolateral tibial plateau. Moderate joint effusion."),
        ("Normal", "Posterior cruciate ligament, collateral ligaments and lateral meniscus are intact."),
        ("Heading3", "Impression"),
        ("Normal", "1. Complete tear of the anterior cruciate ligament (ACL)."),
        ("Normal", "2. Medial meniscus tear (posterior horn)."),
        ("Normal", "3. Associated bone contusions and moderate joint effusion."),
        ("Heading3", "Reported by"),
        ("Normal", "Dr. Neha Iyer, MD (Radiodiagnosis)"),
    ]
    for style, text in blocks:
        story += [Paragraph(text, styles[style]), Spacer(1, 5)]
    SimpleDocTemplate(str(path), pagesize=A4, invariant=1).build(story)


USER_QUERY = (
    "Hi DuCO-Agent, I need to get my knee operated on soon, and Priya has some physical therapy bills "
    "lying around. We have Insurer1 (Plan A) and Insurer2 (Plan B). Can you help us figure out which plan "
    "pays first for my surgery and her bills? How much will we actually have to pay out of our own pocket? "
    "Also, we need the pre-auth letters generated for both insurers so we don't end up with a claim "
    "rejection. Please help!\n"
)


def generate(out_dir: Path):
    random.seed(7)
    out_dir.mkdir(parents=True, exist_ok=True)
    make_pt_invoice(out_dir / "priya_pt_invoice.png")
    make_mri_report(out_dir / "aarav_mri_report.pdf")
    make_surgeon_estimate(out_dir / "surgeon_estimate.jpg")
    (out_dir / "user_query.txt").write_text(USER_QUERY, encoding="utf-8")


if __name__ == "__main__":
    target = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "inputs"
    generate(target)
    print(f"Synthetic inputs written to {target}")
