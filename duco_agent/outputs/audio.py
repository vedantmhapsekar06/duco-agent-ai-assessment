"""Plain-language audio briefing, synthesized offline with the Windows voices."""

import os
import shutil
import subprocess
import sys

_SYNTH = (
    "Add-Type -AssemblyName System.Speech;"
    "$s = New-Object System.Speech.Synthesis.SpeechSynthesizer;"
    "$s.Rate = -1;"
    "$s.SetOutputToWaveFile($env:DUCO_WAV);"
    "$s.Speak([IO.File]::ReadAllText($env:DUCO_TXT, [Text.Encoding]::UTF8));"
    "$s.Dispose()"
)


def spoken_rupees(value) -> str:
    """450000 -> '4 lakh 50 thousand rupees'."""
    paise_total = int(round(value * 100))
    rupees, paise = divmod(paise_total, 100)
    parts = []
    for size, word in ((10**7, "crore"), (10**5, "lakh"), (1000, "thousand")):
        count, rupees = divmod(rupees, size)
        if count:
            parts.append(f"{count} {word}")
    if rupees or not parts:
        parts.append(str(rupees))
    text = " ".join(parts) + " rupees"
    return f"{text} and {paise} paise" if paise else text


def script(art) -> str:
    result = art["adjudication"]["recommended"]
    totals = result["totals"]
    alone = art["adjudication"]["scenarios"]["primary_plan_only"]["totals"]["patient_pays"]
    risky = art["adjudication"]["scenarios"]["surgery_without_preauth"]["totals"]["patient_pays"]
    lines = ["Hello Aarav and Priya. This is your DuCO Agent briefing."]
    for claim in result["claims"]:
        first, second = claim["steps"]
        what = "knee surgery" if claim["type"] == "surgery" else "physical therapy bill"
        lines += [
            f"Now, {claim['patient'].split()[0]}'s {what}, for {spoken_rupees(claim['billed'])}.",
            f"{first['insurer']} pays first. It should pay {spoken_rupees(first['paid'])}.",
            f"Then {second['insurer']} should pay {spoken_rupees(second['paid'])}.",
            f"Your share is {spoken_rupees(claim['patient_pays'])}.",
        ]
    lines += [
        f"In total, you should pay about {spoken_rupees(totals['patient_pays'])} from your own pocket.",
        f"If you used only one plan for each bill, you would pay {spoken_rupees(alone)}.",
        "Here is what to do next.",
        "First, ask your surgeon to check and sign both pre-authorization letters.",
        "Send them to both insurers, and wait for written approval before the surgery.",
        f"Without approval, your cost could rise to {spoken_rupees(risky)}.",
        "Second, send Priya's therapy bill to her own plan first, then to the other plan.",
        "Third, ask the hospital about implant, room and anaesthesia charges. These are not in the estimate yet.",
        "These numbers are estimates, not a promise of payment. Take care, and good luck with the recovery.",
    ]
    return "\n".join(lines) + "\n"


def synthesize(text_path, wav_path) -> bool:
    """Return True if a WAV file was produced."""
    shell = shutil.which("powershell")
    if sys.platform != "win32" or not shell:
        return False
    env = {**os.environ, "DUCO_TXT": str(text_path.resolve()), "DUCO_WAV": str(wav_path.resolve())}
    try:
        subprocess.run([shell, "-NoProfile", "-NonInteractive", "-Command", _SYNTH], env=env, check=True, capture_output=True, timeout=120)
    except (subprocess.SubprocessError, OSError):
        return False
    return wav_path.exists() and wav_path.stat().st_size > 1000


def write_briefing(art, out_dir, *, with_wav=True):
    text_path = out_dir / "audio_briefing.txt"
    text_path.write_text(script(art), encoding="utf-8")
    files = [text_path]
    wav = out_dir / "audio_briefing.wav"
    if with_wav and synthesize(text_path, wav):
        files.append(wav)
    return files
