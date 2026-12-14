"""
PDF shortlist report for the Resume Screening System.

Builds a printable PDF from the ranking: summary, score chart, ranked table,
skills matrix, and a one-block-per-candidate breakdown.

Usage:
  python pdf_report.py ranked.json data_scientist.txt
  python pdf_report.py ranked.json data_scientist.txt --out shortlist.pdf --reveal
  python pdf_report.py ranked.json data_scientist.txt --fairness fairness_report.json

Needs:  pip install reportlab
"""
from __future__ import annotations

import argparse
import io
import json
import sys
from datetime import date
from pathlib import Path
from xml.sax.saxutils import escape

from reportlab.graphics.charts.barcharts import VerticalBarChart
from reportlab.graphics.shapes import Drawing, String
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import (KeepTogether, Paragraph, SimpleDocTemplate, Spacer, Table,
                                TableStyle)

INK = colors.HexColor("#1d1d1b")
MUTED = colors.HexColor("#6b6b66")
LINE = colors.HexColor("#d9d9d3")
ACCENT = colors.HexColor("#2f6fed")
GOOD = colors.HexColor("#1e8e4e")
GOODBG = colors.HexColor("#e4f4ea")
BAD = colors.HexColor("#b3261e")
BADBG = colors.HexColor("#fbe9e7")
NEUTRAL = colors.HexColor("#f0efea")
STATUS_COLOR = {"shortlisted": GOOD, "review": colors.HexColor("#b26a00"), "not_shortlisted": BAD}

PAGE = landscape(A4)
WIDTH = PAGE[0] - 30 * mm


def styles() -> dict[str, ParagraphStyle]:
    ss = getSampleStyleSheet()
    base = ParagraphStyle("base", parent=ss["Normal"], fontName="Helvetica", fontSize=9.5, leading=13, textColor=INK)
    return {
        "base": base,
        "small": ParagraphStyle("small", parent=base, fontSize=8.5, leading=11, textColor=MUTED),
        "cell": ParagraphStyle("cell", parent=base, fontSize=8.5, leading=11),
        "cellb": ParagraphStyle("cellb", parent=base, fontSize=8.5, leading=11, fontName="Helvetica-Bold"),
        "cellh": ParagraphStyle("cellh", parent=base, fontSize=7, leading=9, fontName="Helvetica-Bold"),
        "title": ParagraphStyle("title", parent=base, fontName="Helvetica-Bold", fontSize=22, leading=26, spaceAfter=2),
        "h2": ParagraphStyle("h2", parent=base, fontName="Helvetica-Bold", fontSize=13, leading=16, spaceBefore=12, spaceAfter=6),
        "h3": ParagraphStyle("h3", parent=base, fontName="Helvetica-Bold", fontSize=11, leading=14),
    }


def P(text, st):  # always escape user-derived text
    return Paragraph(escape(str(text)), st)


def score_chart(ranked, label) -> Drawing:
    h = 150
    d = Drawing(WIDTH, h)
    chart = VerticalBarChart()
    chart.x, chart.y, chart.width, chart.height = 30, 28, WIDTH - 50, h - 45
    chart.data = [[r["score"] for r in ranked]]
    chart.categoryAxis.categoryNames = [label(r) for r in ranked]
    chart.categoryAxis.labels.fontName = "Helvetica"
    chart.categoryAxis.labels.fontSize = 7
    chart.categoryAxis.labels.angle = 0 if len(ranked) <= 10 else 45
    chart.categoryAxis.labels.dy = -6 if len(ranked) <= 10 else -10
    chart.valueAxis.valueMin, chart.valueAxis.valueMax, chart.valueAxis.valueStep = 0, 100, 20
    chart.valueAxis.labels.fontName, chart.valueAxis.labels.fontSize = "Helvetica", 7
    chart.valueAxis.gridStrokeColor = LINE
    chart.valueAxis.visibleGrid = True
    chart.barWidth = 10 if len(ranked) > 20 else 16
    chart.barLabelFormat = "%.0f"
    chart.barLabels.fontName, chart.barLabels.fontSize = "Helvetica", 7
    chart.barLabels.nudge = 6
    chart.strokeColor = None
    chart.bars.strokeColor = None
    for i, r in enumerate(ranked):
        chart.bars[(0, i)].fillColor = STATUS_COLOR.get(r["status"], ACCENT)
    d.add(chart)
    d.add(String(30, h - 10, "Score by candidate (green = shortlisted, amber = review, red = not shortlisted)",
                 fontName="Helvetica", fontSize=8, fillColor=MUTED))
    return d


def build_pdf(ranked: list[dict], crit: dict, reveal: bool = False, fair: dict | None = None) -> bytes:
    S = styles()
    label = (lambda r: r["file"]) if reveal else (lambda r: r["candidate_id"])
    title = crit.get("title") or "Role"
    req, pref = crit.get("required_skills", []), crit.get("preferred_skills", [])
    count = lambda s: sum(r["status"] == s for r in ranked)  # noqa: E731
    story = []

    story += [P(f"Shortlist report: {title}", S["title"]),
              P(f"{len(ranked)} candidates screened  |  {count('shortlisted')} shortlisted  |  "
                f"{count('review')} review  |  {count('not_shortlisted')} not shortlisted  |  "
                f"generated {date.today():%d %b %Y}", S["small"]), Spacer(1, 8)]

    crit_rows = [
        [P("Required skills", S["cellb"]), P(", ".join(req) or "none", S["cell"])],
        [P("Preferred skills", S["cellb"]), P(", ".join(pref) or "none", S["cell"])],
        [P("Minimum experience", S["cellb"]), P(f"{crit.get('min_years_experience') or 'n/a'} years", S["cell"])],
        [P("Education", S["cellb"]), P(f"minimum {crit.get('min_education') or 'n/a'}"
                                       + (f", preferred {crit['preferred_education']}" if crit.get("preferred_education") else ""), S["cell"])],
    ]
    t = Table(crit_rows, colWidths=[40 * mm, WIDTH - 40 * mm])
    t.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, -1), NEUTRAL), ("LINEBELOW", (0, 0), (-1, -2), 0.4, LINE),
                           ("VALIGN", (0, 0), (-1, -1), "TOP"), ("TOPPADDING", (0, 0), (-1, -1), 4),
                           ("BOTTOMPADDING", (0, 0), (-1, -1), 4)]))
    story += [t, Spacer(1, 6)]

    note = Table([[P("Human review required. This ranking is a screening aid built on skills, years of experience and "
                     "education level only. A person must read the resumes of every candidate, including those not "
                     "shortlisted, before any decision is made.", S["cell"])]], colWidths=[WIDTH])
    note.setStyle(TableStyle([("BOX", (0, 0), (-1, -1), 0.8, ACCENT), ("TOPPADDING", (0, 0), (-1, -1), 5),
                              ("BOTTOMPADDING", (0, 0), (-1, -1), 5), ("LEFTPADDING", (0, 0), (-1, -1), 8)]))
    story += [note, Spacer(1, 8), score_chart(ranked, label)]

    # ranked table
    story.append(P("Ranking", S["h2"]))
    head = ["#", "Candidate", "Status", "Score", "Required skills", "Years", "Education", "Missing required skills"]
    rows = [[P(h, S["cellb"]) for h in head]]
    for r in ranked:
        n_req = len(r["matched_required"]) + len(r["missing_required"])
        rows.append([P(r["rank"], S["cell"]), P(label(r), S["cellb"]),
                     Paragraph(f'<font color="{STATUS_COLOR[r["status"]].hexval().replace("0x", "#")}">'
                               f'{escape(r["status"].replace("_", " "))}</font>', S["cell"]),
                     P(f"{r['score']:g}", S["cellb"]), P(f"{len(r['matched_required'])}/{n_req}", S["cell"]),
                     P(f"{r['years']:g}", S["cell"]), P(r["education"] or "n/a", S["cell"]),
                     P(", ".join(r["missing_required"]) or "none", S["cell"])])
    cw = [10 * mm, 52 * mm, 30 * mm, 16 * mm, 26 * mm, 14 * mm, 24 * mm]
    cw.append(WIDTH - sum(cw))
    t = Table(rows, colWidths=cw, repeatRows=1)
    t.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, 0), NEUTRAL), ("LINEBELOW", (0, 0), (-1, -1), 0.4, LINE),
                           ("VALIGN", (0, 0), (-1, -1), "MIDDLE"), ("TOPPADDING", (0, 0), (-1, -1), 4),
                           ("BOTTOMPADDING", (0, 0), (-1, -1), 4)]))
    story.append(t)

    # skills matrix
    cols = req + pref
    if cols:
        story.append(P("Skills matrix", S["h2"]))
        head = [P("Candidate", S["cellb"])] + [P(c + ("" if c in req else " *"), S["cellh"]) for c in cols]
        mrows = [head]
        style = [("BACKGROUND", (0, 0), (-1, 0), NEUTRAL), ("LINEBELOW", (0, 0), (-1, -1), 0.4, LINE),
                 ("ALIGN", (1, 1), (-1, -1), "CENTER"), ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                 ("FONTSIZE", (0, 1), (-1, -1), 8.5),
                 ("LEFTPADDING", (0, 0), (-1, -1), 3), ("RIGHTPADDING", (0, 0), (-1, -1), 3)]
        for i, r in enumerate(ranked, 1):
            have = set(r["matched_required"]) | set(r["matched_preferred"])
            mrows.append([P(label(r), S["cellb"])] + ["Yes" if c in have else "-" for c in cols])
            for j, c in enumerate(cols, 1):
                style.append(("BACKGROUND", (j, i), (j, i), GOODBG if c in have else colors.white))
                style.append(("TEXTCOLOR", (j, i), (j, i), GOOD if c in have else MUTED))
        first = 24 * mm
        t = Table(mrows, colWidths=[first] + [(WIDTH - first) / len(cols)] * len(cols), repeatRows=1)
        t.setStyle(TableStyle(style))
        story += [t, P("* preferred skill; all others are required.", S["small"])]

    # per-candidate blocks
    story.append(P("Candidate details", S["h2"]))
    for r in ranked:
        b = r["breakdown"]
        color = STATUS_COLOR[r["status"]].hexval().replace("0x", "#")
        head = Table([[Paragraph(f'<b>#{r["rank"]}  {escape(label(r))}</b>', S["h3"]),
                       Paragraph(f'<font color="{color}"><b>{escape(r["status"].replace("_", " "))}</b></font>  '
                                 f'&nbsp; <b>{r["score"]:g}</b> / 100', S["cell"])]], colWidths=[WIDTH * 0.62, WIDTH * 0.38])
        head.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, -1), NEUTRAL), ("ALIGN", (1, 0), (1, 0), "RIGHT"),
                                  ("TOPPADDING", (0, 0), (-1, -1), 5), ("BOTTOMPADDING", (0, 0), (-1, -1), 5)]))
        body = Table([
            [P("Score parts", S["cellb"]), P(f"required skills {b['required']:g}, experience {b['experience']:g}, "
                                             f"education {b['education']:g}, preferred skills {b['preferred']:g}", S["cell"])],
            [P("Has (required)", S["cellb"]), P(", ".join(r["matched_required"]) or "none", S["cell"])],
            [P("Missing (required)", S["cellb"]), P(", ".join(r["missing_required"]) or "none", S["cell"])],
            [P("Has (preferred)", S["cellb"]), P(", ".join(r["matched_preferred"]) or "none", S["cell"])],
            [P("Experience / education", S["cellb"]), P(f"{r['years']:g} years  |  {r['education'] or 'not detected'}", S["cell"])],
        ] + ([[P("Related skills (partial credit)", S["cellb"]),
               P(", ".join(f"{x['skill']} ~ {x['via']} (+{x['credit']:g})" for x in r["related"]), S["cell"])]]
             if r.get("related") else []), colWidths=[38 * mm, WIDTH - 38 * mm])
        body.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "TOP"), ("LINEBELOW", (0, 0), (-1, -1), 0.3, LINE),
                                  ("TOPPADDING", (0, 0), (-1, -1), 3), ("BOTTOMPADDING", (0, 0), (-1, -1), 3)]))
        story += [KeepTogether([head, body]), Spacer(1, 7)]

    # fairness summary
    if fair:
        story.append(P("Fairness check", S["h2"]))
        fails = fair.get("blind_test_failures", [])
        story.append(P("Blind test: " + ("FAILED for " + ", ".join(fails) if fails else
                       "passed. Names and contact details cannot change a score."), S["base"]))
        if fair.get("personal_details"):
            story.append(P("Personal details found in resumes (ignored by scoring): " + "; ".join(
                f"{k} ({', '.join(v)})" for k, v in fair["personal_details"].items()), S["base"]))
        if fair.get("career_breaks"):
            story.append(P("Career breaks that lower the experience count (review manually): " + ", ".join(
                f"{c['candidate']} ({c['gap_months']} months)" for c in fair["career_breaks"]), S["base"]))

    def footer(canvas, doc):
        canvas.saveState()
        canvas.setFont("Helvetica", 8)
        canvas.setFillColor(MUTED)
        canvas.drawString(15 * mm, 8 * mm, f"Resume Screening System  |  {title}  |  screening aid, human review required")
        canvas.drawRightString(PAGE[0] - 15 * mm, 8 * mm, f"Page {doc.page}")
        canvas.restoreState()

    buf = io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=PAGE, leftMargin=15 * mm, rightMargin=15 * mm,
                            topMargin=14 * mm, bottomMargin=16 * mm, title=f"Shortlist report: {title}",
                            author="Resume Screening System")
    doc.build(story, onFirstPage=footer, onLaterPages=footer)
    return buf.getvalue()


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description="Build the PDF shortlist report.")
    ap.add_argument("ranked"); ap.add_argument("jd")
    ap.add_argument("--out", default="report.pdf")
    ap.add_argument("--fairness", help="fairness_report.json to include a fairness summary")
    ap.add_argument("--reveal", action="store_true", help="show file names instead of IDs")
    a = ap.parse_args()
    rp = Path(a.ranked)
    if not rp.exists():
        sys.exit(f"Path not found: {rp.resolve()}")
    from score_resumes import load_criteria
    fair = None
    if a.fairness:
        fp = Path(a.fairness)
        if not fp.exists():
            sys.exit(f"Path not found: {fp.resolve()}")
        fair = json.loads(fp.read_text(encoding="utf-8"))
    pdf = build_pdf(json.loads(rp.read_text(encoding="utf-8")), load_criteria(a.jd).__dict__, a.reveal, fair)
    Path(a.out).write_bytes(pdf)
    print(f"PDF saved to {Path(a.out).resolve()}")