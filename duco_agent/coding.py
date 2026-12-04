"""Medical code lookup: CPT inference, ICD-10-CM mapping and clinical support."""

import re

CPT = {
    "97161": "Physical therapy evaluation, low complexity",
    "97110": "Therapeutic exercise to develop strength, endurance, range of motion and flexibility",
    "29888": "Arthroscopically aided anterior cruciate ligament repair/augmentation or reconstruction",
    "29881": "Arthroscopy, knee, surgical; with meniscectomy (medial OR lateral)",
}

ICD10 = {
    "S83.511A": "Sprain of anterior cruciate ligament of right knee, initial encounter",
    "S83.512A": "Sprain of anterior cruciate ligament of left knee, initial encounter",
    "S83.241A": "Other tear of medial meniscus, current injury, right knee, initial encounter",
    "S83.242A": "Other tear of medial meniscus, current injury, left knee, initial encounter",
    "M54.50": "Low back pain, unspecified",
    "G89.29": "Other chronic pain",
}

# Free-text service descriptions -> CPT (the PT invoice carries no codes).
_PT_KEYWORDS = (("evaluation", "97161"), ("therapeuticexercise", "97110"))


def infer_pt_cpt(description: str):
    key = re.sub(r"[^a-z]", "", description.lower())
    return next((code for word, code in _PT_KEYWORDS if word in key), None)


def infer_pt_diagnoses(notes):
    text = " ".join(notes).lower()
    codes = []
    if re.search(r"(lower|low)\s*back\s*pain", text):
        codes.append("M54.50")
    if codes and "chronic" in text:
        codes.append("G89.29")
    return codes


def knee_diagnoses(mri):
    """ICD-10-CM codes supported by the radiology findings."""
    side = {"right": "1", "left": "2"}.get(mri.get("side"))
    if side is None:
        return []
    codes = []
    if mri.get("acl_complete_tear"):
        codes.append(f"S83.51{side}A")
    if mri.get("medial_meniscus_tear"):
        codes.append(f"S83.24{side}A")
    return codes


def clinical_support(cpt: str, mri):
    """Return (diagnosis code, quoted MRI evidence) supporting a surgical CPT."""
    side = {"right": "1", "left": "2"}.get(mri.get("side"))
    table = {"29888": ("S83.51", "acl_complete_tear"), "29881": ("S83.24", "medial_meniscus_tear")}
    if side is None or cpt not in table:
        return None
    prefix, field = table[cpt]
    return (f"{prefix}{side}A", mri[field]) if mri.get(field) else None
