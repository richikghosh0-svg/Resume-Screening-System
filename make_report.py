"""
Shortlist report (Step 4 of the Resume Screening System).

Builds a single self-contained HTML report from the ranking produced by
score_resumes.py. Open it in any browser; use Ctrl+P to save as PDF.

Usage:
  python make_report.py ranked.json data_scientist.txt
  python make_report.py ranked.json data_scientist.txt report.html
  python make_report.py ranked.json data_scientist.txt report.html --reveal

Candidates appear as C01, C02... (blind review). --reveal shows file names instead;
id_map.json (saved by score_resumes.py) maps each ID back to its file.
"""
from __future__ import annotations

import argparse
import json
import sys
from datetime import date
from html import escape as e
from pathlib import Path

from score_resumes import load_criteria, W_REQUIRED, W_EXPERIENCE, W_EDUCATION, W_PREFERRED

CSS = """
:root{--bg:#f7f7f5;--card:#fff;--text:#1d1d1b;--muted:#6b6b66;--line:#e3e3de;
--accent:#2f6fed;--ok:#1e8e4e;--okbg:#e4f4ea;--bad:#b3261e;--badbg:#fbe9e7;--neu:#eceae4}
@media (prefers-color-scheme:dark){:root{--bg:#161615;--card:#212120;--text:#ecece8;
--muted:#9b9b94;--line:#35352f;--accent:#6c9bff;--ok:#5fcf8a;--okbg:#1c3326;
--bad:#ff8a80;--badbg:#3a211f;--neu:#2c2c29}}
*{box-sizing:border-box}
body{margin:0;background:var(--bg);color:var(--text);font:15px/1.5 system-ui,Segoe UI,Arial,sans-serif}
.wrap{max-width:1100px;margin:0 auto;padding:28px 18px 60px}
h1{font-size:26px;margin:0 0 4px} h2{font-size:18px;margin:34px 0 10px}
.sub{color:var(--muted);margin:0 0 18px}
.crit{display:flex;flex-wrap:wrap;gap:10px;margin:14px 0 0}
.box{background:var(--card);border:1px solid var(--line);border-radius:10px;padding:10px 14px}
.box b{display:block;font-size:12px;color:var(--muted);font-weight:600;text-transform:uppercase;letter-spacing:.04em}
.chip{display:inline-block;padding:2px 9px;border-radius:99px;font-size:12.5px;margin:2px 3px 2px 0;background:var(--neu)}
.chip.ok{background:var(--okbg);color:var(--ok)} .chip.bad{background:var(--badbg);color:var(--bad)}
.cand{background:var(--card);border:1px solid var(--line);border-radius:12px;padding:16px 18px;margin:12px 0}
.top{display:flex;align-items:center;gap:14px}
.rank{font-size:22px;font-weight:700;color:var(--muted);min-width:36px}
.file{font-weight:600;flex:1;word-break:break-all}
.score{font-size:26px;font-weight:700}
.bar{height:8px;background:var(--neu);border-radius:99px;overflow:hidden;margin:10px 0 12px}
.bar i{display:block;height:100%;background:var(--accent)}
.parts{display:flex;flex-wrap:wrap;gap:8px 22px;font-size:13.5px;color:var(--muted);margin-bottom:8px}
.parts b{color:var(--text)}
.row{margin:6px 0;font-size:14px} .row span.l{color:var(--muted);display:inline-block;min-width:108px}
.flag{color:var(--bad);font-size:13px;margin-top:6px}
.tag{font-size:12px;padding:2px 9px;border-radius:99px;font-weight:600}
.tag.good{background:var(--okbg);color:var(--ok)} .tag.mid{background:var(--neu);color:var(--muted)}
.tag.low{background:var(--badbg);color:var(--bad)}
.scroll{overflow-x:auto;background:var(--card);border:1px solid var(--line);border-radius:12px}
table{border-collapse:collapse;width:100%;font-size:13.5px}
th,td{padding:8px 10px;border-bottom:1px solid var(--line);text-align:center;white-space:nowrap}
th:first-child,td:first-child{text-align:left} tr:last-child td{border-bottom:0}
.y{color:var(--ok);font-weight:700} .n{color:var(--bad)}
.review{background:var(--card);border:1px solid var(--accent);border-radius:10px;padding:10px 14px;margin:16px 0 0;font-size:14px}
.cand.dim{opacity:.72}
.note{color:var(--muted);font-size:13px;margin-top:26px}
@media print{body{background:#fff}.cand{break-inside:avoid}}
"""


def tag(r: dict) -> str:
    score = r["score"]
    if r.get("status") == "not_shortlisted":
        return '<span class="tag low">Not shortlisted: low skill match</span>'
    if r.get("status") == "review":
        return '<span class="tag mid">Review: below minimum experience</span>'
    if score >= 70:
        return '<span class="tag good">Strong match</span>'
    if score >= 50:
        return '<span class="tag mid">Partial match</span>'
    return '<span class="tag low">Weak match</span>'


def chips(items, cls):
    return "".join(f'<span class="chip {cls}">{e(i)}</span>' for i in items) or '<span class="chip">none</span>'


def build(ranked: list[dict], crit, reveal: bool = False) -> str:
    req, pref = crit.required_skills, crit.preferred_skills
    n_strong = sum(1 for r in ranked if r["status"] == "shortlisted")
    name = (lambda r: r["file"]) if reveal else (lambda r: r["candidate_id"])
    parts = [f"<!doctype html><html lang='en'><head><meta charset='utf-8'>"
             f"<meta name='viewport' content='width=device-width,initial-scale=1'>"
             f"<title>Shortlist: {e(crit.title or 'Role')}</title><style>{CSS}</style></head>"
             f"<body><div class='wrap'>"
             f"<h1>Shortlist: {e(crit.title or 'Role')}</h1>"
             f"<p class='sub'>{len(ranked)} candidates screened &middot; {n_strong} shortlisted &middot; "
             f"generated {date.today():%d %b %Y}</p>"
             f"<div class='crit'>"
             f"<div class='box'><b>Required skills</b>{chips(req, '')}</div>"
             f"<div class='box'><b>Preferred skills</b>{chips(pref, '')}</div>"
             f"<div class='box'><b>Min experience</b>{e(str(crit.min_years_experience or 'n/a'))} yrs</div>"
             f"<div class='box'><b>Education</b>min {e(crit.min_education or 'n/a')}"
             f"{(', preferred ' + e(crit.preferred_education)) if crit.preferred_education else ''}</div>"
             f"</div>"
             f"<div class='review'><b>Human review required.</b> This ranking is a screening aid. "
             f"A person must read the resumes of every candidate, including those not shortlisted, "
             f"before any decision is made. Candidates are shown by ID to support blind review.</div>"]

    parts.append("<h2>Ranked candidates</h2>")
    for r in ranked:
        b = r["breakdown"]
        parts.append(
            f"<div class='cand{' dim' if r['status'] == 'not_shortlisted' else ''}'><div class='top'><div class='rank'>#{r['rank']}</div>"
            f"<div class='file'>{e(name(r))} &nbsp;{tag(r)}</div>"
            f"<div class='score'>{r['score']:g}<span style='font-size:14px;color:var(--muted)'> /100</span></div></div>"
            f"<div class='bar'><i style='width:{min(100, r['score'])}%'></i></div>"
            f"<div class='parts'>"
            f"<span>Required skills <b>{b['required']:g}/{W_REQUIRED}</b></span>"
            f"<span>Experience <b>{b['experience']:g}/{W_EXPERIENCE}</b></span>"
            f"<span>Education <b>{b['education']:g}/{W_EDUCATION}</b></span>"
            f"<span>Preferred skills <b>{b['preferred']:g}/{W_PREFERRED}</b></span></div>"
            f"<div class='row'><span class='l'>Has (required)</span>{chips(r['matched_required'], 'ok')}</div>"
            f"<div class='row'><span class='l'>Missing (required)</span>{chips(r['missing_required'], 'bad') if r['missing_required'] else '<span class=\"chip ok\">none</span>'}</div>"
            f"<div class='row'><span class='l'>Has (preferred)</span>{chips(r['matched_preferred'], 'ok')}</div>"
            +
            (f"<div class='row'><span class='l'>Related skills</span>"
             + "".join(f"<span class='chip'>{e(x['skill'])} ~ {e(x['via'])} (+{x['credit']:g})</span>" for x in r["related"])
             + "</div>" if r.get("related") else "") +
            f"<div class='row'><span class='l'>Experience</span>{r['years']:g} yrs &middot; "
            f"<span class='l' style='min-width:0'>Education:</span> {e(r['education'] or 'not detected')}</div>")
        for fl in r.get("flags", []):
            parts.append(f"<div class='flag'>Parser note: {e(fl)}</div>")
        parts.append("</div>")

    if req or pref:
        cols = req + pref
        parts.append("<h2>Skills matrix</h2><div class='scroll'><table><tr><th>Candidate</th>"
                     + "".join(f"<th>{e(c)}{'' if c in req else ' *'}</th>" for c in cols) + "</tr>")
        for r in ranked:
            have = set(r["matched_required"]) | set(r["matched_preferred"])
            parts.append(f"<tr><td>#{r['rank']} {e(name(r))}</td>"
                         + "".join(f"<td class='{'y' if c in have else 'n'}'>{'&#10003;' if c in have else '&ndash;'}</td>"
                                   for c in cols) + "</tr>")
        parts.append("</table></div><p class='note'>* preferred skill</p>")

    parts.append("<p class='note'>Scores are a screening aid, not a hiring decision. They use only skills, "
                 "years of experience and education level, matched by exact keyword, so a candidate may be "
                 "under-scored if they describe a skill in different words. Review the underlying resume "
                 "before accepting or rejecting anyone. Experience counts months actually worked, so career breaks "
                 "can lower a score; see the fairness check.</p></div></body></html>")
    return "".join(parts)


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description="Build the HTML shortlist report.")
    ap.add_argument("ranked"); ap.add_argument("jd")
    ap.add_argument("out", nargs="?", default="report.html")
    ap.add_argument("--reveal", action="store_true", help="show file names instead of IDs")
    a = ap.parse_args()
    rp = Path(a.ranked)
    if not rp.exists():
        sys.exit(f"Path not found: {rp.resolve()}")
    ranked = json.loads(rp.read_text(encoding="utf-8"))
    crit = load_criteria(a.jd)
    out = Path(a.out)
    out.write_text(build(ranked, crit, a.reveal), encoding="utf-8")
    print(f"Report saved to {out.resolve()}")