"""Visual cost flow: how each bill travels through both plans to you."""

from datetime import date

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import FancyArrowPatch, FancyBboxPatch, Rectangle

from ..money import format_inr

# Colour follows the payer. Validated for colour-vision deficiency (light mode).
COLORS = {"Insurer1": "#257de0", "Insurer2": "#f47230", "You": "#6a4ce2"}
SURFACE, INK, MUTED, EDGE = "#ffffff", "#191919", "#666666", "#d4d4d4"


def _box(ax, x, y, w, h, accent, title, lines, big):
    ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0,rounding_size=0.8", fc=SURFACE, ec=EDGE, lw=1.2))
    if accent:
        ax.add_patch(Rectangle((x + 0.7, y + h - 1.3), w - 1.4, 0.8, fc=accent, ec="none"))
    ax.text(x + 1.4, y + h - 3.2, title, fontsize=10, color=MUTED, va="center")
    ax.text(x + 1.4, y + h - 6.4, big, fontsize=17, color=INK, weight="bold", va="center")
    for i, line in enumerate(lines):
        ax.text(x + 1.4, y + h - 9.6 - i * 2.4, line, fontsize=9, color=MUTED, va="center")


def _arrow(ax, x0, x1, y, label):
    ax.add_patch(FancyArrowPatch((x0, y), (x1, y), arrowstyle="-|>", mutation_scale=13, color=MUTED, lw=1.4))
    ax.text((x0 + x1) / 2, y + 1.6, label, fontsize=8.5, color=INK, ha="center")


def _lane(ax, claim, top):
    ax.text(1, top, f"{claim['patient']}: {claim['description']}", fontsize=12.5, color=INK, weight="bold")
    y, h, w = top - 19, 16, 19
    first, second = claim["steps"][0], claim["steps"][1]
    xs = (1, 28, 55, 80)
    status = "Estimate (planned)" if claim["type"] == "surgery" else "Bill (unpaid)"
    _box(ax, xs[0], y, w, h, None, status, [f"Service date {date.fromisoformat(claim['service_date']):%d-%b-%Y}"], format_inr(claim["billed"]))
    _box(ax, xs[1], y, w + 1, h, COLORS[first["insurer"]], f"1st: {first['insurer']} pays",
         [f"Deductible {format_inr(first['deductible'])}", f"Coinsurance {format_inr(first['coinsurance'])}"], format_inr(first["paid"]))
    _box(ax, xs[2], y, w, h, COLORS[second["insurer"]], f"2nd: {second['insurer']} pays",
         [f"Own benefit {format_inr(second['normal_liability'])}", "Pays lower of that or balance"], format_inr(second["paid"]))
    _box(ax, xs[3], y, w, h, COLORS["You"], "You pay", [f"{claim['patient_pays'] / claim['billed']:.1%} of the bill"],
         format_inr(claim["patient_pays"]))
    _arrow(ax, xs[0] + w + 0.5, xs[1] - 0.5, y + h / 2, "claim")
    _arrow(ax, xs[1] + w + 1.5, xs[2] - 0.5, y + h / 2, f"balance\n{format_inr(first['unpaid_after'])}")
    _arrow(ax, xs[2] + w + 0.5, xs[3] - 0.5, y + h / 2, f"left\n{format_inr(second['unpaid_after'])}")
    segments = [(first["insurer"], first["paid"]), (second["insurer"], second["paid"]), ("You", claim["patient_pays"])]
    x, full, gap = 1.0, 98.0, 0.25
    for name, amount in segments:
        width = full * float(amount / claim["billed"])
        if width > 0:
            ax.add_patch(Rectangle((x, y - 4.2), max(width - gap, 0.2), 2.4, fc=COLORS[name], ec="none"))
            if width > 14:
                ax.text(x + width / 2, y - 3.0, f"{name} {amount / claim['billed']:.1%}", fontsize=8.5, color=INK if name == "Insurer2" else "#ffffff", ha="center", va="center", weight="bold")
            x += width


def draw(result, path):
    claims, totals = result["claims"], result["totals"]
    height = 28 + 31 * len(claims)
    fig = plt.figure(figsize=(13, 13 * height / 100), dpi=150, facecolor=SURFACE)
    ax = fig.add_axes((0.01, 0.01, 0.98, 0.98))
    ax.set(xlim=(0, 100), ylim=(0, height))
    ax.axis("off")
    ax.text(1, height - 3, "Where every rupee goes", fontsize=19, color=INK, weight="bold")
    ax.text(1, height - 6.5, "Dual-coverage cost flow · claims in date order · estimates under mock policy terms", fontsize=10, color=MUTED)
    for i, name in enumerate(COLORS):
        ax.add_patch(Rectangle((70 + i * 10.5, height - 3.4), 1.4, 1.4, fc=COLORS[name], ec="none"))
        ax.text(72 + i * 10.5, height - 2.7, name, fontsize=10, color=INK, va="center")
    top = height - 12
    for claim in claims:
        _lane(ax, claim, top)
        top -= 31
    ax.plot([1, 99], [top + 3, top + 3], color=EDGE, lw=1)
    tiles = [("Total billed", totals["billed"], None)]
    tiles += [(f"{name} pays", paid, COLORS[name]) for name, paid in totals["paid_by"].items()]
    tiles.append(("You pay in total", totals["patient_pays"], COLORS["You"]))
    for i, (label, value, accent) in enumerate(tiles):
        _box(ax, 1 + i * 25, top - 9.5, 23, 10.5, accent, label, [], format_inr(value))
    fig.savefig(path, facecolor=SURFACE)
    plt.close(fig)


def mermaid(result) -> str:
    lines = ["flowchart LR"]
    for i, claim in enumerate(result["claims"]):
        first, second = claim["steps"]
        b, p, s, y = (f"{k}{i}" for k in "BPSY")
        lines += [
            f'  {b}["{claim["patient"]} {claim["type"]} bill<br/>{format_inr(claim["billed"])}"]',
            f'  {p}["{first["insurer"]} primary<br/>pays {format_inr(first["paid"])}"]',
            f'  {s}["{second["insurer"]} secondary<br/>pays {format_inr(second["paid"])}"]',
            f'  {y}(["You pay {format_inr(claim["patient_pays"])}"])',
            f"  {b} --> {p}", f'  {p} -->|"balance {format_inr(first["unpaid_after"])}"| {s}',
            f'  {s} -->|"left {format_inr(second["unpaid_after"])}"| {y}',
        ]
    return "\n".join(lines) + "\n"


def write_cost_flow(art, out_dir):
    result = art["adjudication"]["recommended"]
    image, source = out_dir / "cost_flow.png", out_dir / "cost_flow.mmd"
    draw(result, image)
    source.write_text(mermaid(result), encoding="utf-8")
    return [image, source]
