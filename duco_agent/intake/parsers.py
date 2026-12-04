"""Turn raw document text into structured, traceable facts."""

import re
from datetime import datetime
from pathlib import Path

from .errors import ExtractionError

_AMOUNT = re.compile(r"(?<![\d-])(\d{1,3}(?:,\d{2,3})+|\d{4,7})(?![\d-])")
_DATE = re.compile(r"(\d{2})\s*-\s*([A-Za-z0-9]{3})\s*-\s*(\d{4})")


def _squash(text: str) -> str:
    return re.sub(r"[^a-z0-9]", "", text.lower())


def _amount(text: str) -> int:
    return int(text.replace(",", ""))


def repair_numbers(text: str) -> str:
    """Fix the letter O read in place of zero inside amounts, e.g. '3O,000'."""
    pattern = re.compile(r"(?<=\d)[Oo](?=[\d,Oo])|(?<=\d,)[Oo]|(?<=\d[\d,])[Oo]\b")
    previous = None
    while previous != text:
        previous, text = text, pattern.sub("0", text)
    return text


def parse_date(text: str):
    """Parse dd-Mon-yyyy, repairing the common OCR confusions 0/O and 1/l."""
    match = _DATE.search(text)
    if not match:
        return None
    day, month, year = match.groups()
    month = month.replace("0", "O").replace("1", "l").title()
    try:
        return datetime.strptime(f"{day}-{month}-{year}", "%d-%b-%Y").date().isoformat()
    except ValueError:
        return None


def _patient(rows):
    for row in rows:
        match = re.search(r"Patient\s*Name\s*:\s*(.+)", row, re.I)
        if match:
            name = match.group(1).split("|")[0].strip()
            return re.sub(r"(?<=[a-z])(?=[A-Z])", " ", name)
    return None


def _stated_total(rows):
    for row in rows:
        if "total" in row.lower():
            found = _AMOUNT.findall(row)
            if found:
                return _amount(found[-1])
    return None


def parse_invoice(rows):
    """Physiotherapy invoice: one service line per dated row."""
    rows = [repair_numbers(r) for r in rows]
    lines = []
    for row in rows:
        date = parse_date(row)
        key = _squash(row)
        if not date or ("therap" not in key and "evaluation" not in key):
            continue
        amounts = _AMOUNT.findall(_DATE.sub(" ", row))
        if not amounts:
            continue
        description = next(c.strip() for c in row.split("|") if "therap" in c.lower() or "evaluation" in c.lower())
        lines.append({"date": date, "description": description, "amount": _amount(amounts[-1])})
    notes = [r for r in rows if re.search(r"note|unpaid|claim|billing", r, re.I)]
    return {
        "patient": _patient(rows),
        "provider": rows[0].strip() if rows else None,
        "lines": sorted(lines, key=lambda x: x["date"]),
        "stated_total": _stated_total(rows),
        "notes": notes,
    }


def parse_estimate(rows):
    """Surgeon estimate: CPT code, description and fee per row."""
    rows = [repair_numbers(r) for r in rows]
    lines, surgeon, side, surgery_date = [], None, None, None
    for row in rows:
        cells = [c.strip() for c in row.split("|")]
        if re.fullmatch(r"\d{5}", cells[0]) and len(cells) >= 3:
            amounts = _AMOUNT.findall(cells[-1])
            if amounts:
                lines.append({"cpt": cells[0], "description": " ".join(cells[1:-1]), "amount": _amount(amounts[-1])})
        if match := re.search(r"Surgeon\s*:\s*(.+)", row, re.I):
            surgeon = re.sub(r"Dr\.\s*", "Dr. ", match.group(1).split("|")[0].strip())
        if match := re.search(r"Side\s*:\s*(Right|Left)", row, re.I):
            side = match.group(1).lower()
        if "surgery" in row.lower() and parse_date(row):
            surgery_date = parse_date(row)
    return {
        "patient": _patient(rows),
        "provider": rows[0].split("|")[0].strip() if rows else None,
        "surgeon": surgeon,
        "side": side,
        "surgery_date": surgery_date,
        "lines": lines,
        "stated_total": _stated_total(rows),
    }


def read_pdf(path) -> str:
    try:
        from pypdf import PdfReader

        text = "\n".join(page.extract_text() or "" for page in PdfReader(str(path)).pages)
    except Exception as exc:
        raise ExtractionError(f"cannot read PDF {path}: {exc}") from exc
    if not text.strip():
        raise ExtractionError(f"PDF {path} has no text layer")
    return text


def _section(text, start, end):
    match = re.search(rf"{start}\s*\n(.*?)(?:\n\s*{end}|\Z)", text, re.S | re.I)
    return re.sub(r"\s+", " ", match.group(1)).strip() if match else ""


def parse_mri(text: str):
    """Radiology report: laterality, key findings and quoted evidence."""
    flat = re.sub(r"\s+", " ", text)
    exam = re.search(r"Examination\s*:\s*MRI of the (Right|Left) Knee", flat, re.I)
    findings = _section(text, "Findings", "Impression") or flat
    sentences = [s.strip() for s in re.split(r"(?<=\.)\s+", findings)]

    def evidence(pattern):
        return next((s for s in sentences if re.search(pattern, s, re.I) and "intact" not in s.lower()), None)

    patient = re.search(r"Patient Name\s*:\s*([A-Z][a-z]+ [A-Z][a-z]+)", flat)
    study = re.search(r"Study Date\s*:\s*(\S+)", flat)
    radiologist = re.search(r"Reported by\s*(Dr\. [A-Za-z ]+, [A-Z]+ \([A-Za-z]+\))", flat)
    return {
        "patient": patient.group(1) if patient else None,
        "study_date": parse_date(study.group(1)) if study else None,
        "side": exam.group(1).lower() if exam else None,
        "history": _section(text, "Clinical History", "Findings"),
        "impression": _section(text, "Impression", "Reported by"),
        "radiologist": radiologist.group(1).strip() if radiologist else None,
        "acl_complete_tear": evidence(r"complete tear of the anterior cruciate"),
        "medial_meniscus_tear": evidence(r"medial meniscus tear"),
    }


def parse_query(text: str):
    """Derive the user's goals from the voice-to-text transcript."""
    low = text.lower()
    if not low.strip():
        raise ExtractionError("the user query is empty")
    goals = []
    if re.search(r"pays? first|primary|which plan", low):
        goals.append("cob_order")
    if re.search(r"out of (our )?(own )?pocket|how much", low):
        goals.append("out_of_pocket")
    if re.search(r"pre-?\s?auth", low):
        goals.append("preauth_letters")
    if re.search(r"physical therapy|\bpt\b|bill", low):
        goals.append("pt_claim")
    return {"transcript": text.strip(), "goals": goals or ["cob_order", "out_of_pocket"]}


def read_text(path) -> str:
    try:
        return Path(path).read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as exc:
        raise ExtractionError(f"cannot read {path}: {exc}") from exc
