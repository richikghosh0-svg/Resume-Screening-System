"""
Screenr AI: Streamlit interface for the Resume Screening System (runs only on your own computer).

Start:   streamlit run app_streamlit.py
Needs:   pip install streamlit
Keep this file in the same folder as resume_parser.py, jd_parser.py, score_resumes.py,
make_report.py, fairness_check.py, run_all.py, interview_questions.py and pdf_report.py.
For the dark theme, keep the .streamlit folder (with config.toml) in the same folder too.

Uploaded resumes are written to a temporary folder that is deleted as soon as the
screening finishes, so nothing is left on disk.
"""
from __future__ import annotations

import copy
import hashlib
import importlib.util
import json
import os
import tempfile
from dataclasses import asdict
from html import escape as esc
from pathlib import Path

import streamlit as st

# Set the environment variable SCREENR_HOSTED=1 (on Streamlit Community Cloud: app Settings > Secrets,
# add  SCREENR_HOSTED = "1") when the app runs on a server instead of your own computer.
HOSTED = bool(os.environ.get("SCREENR_HOSTED"))
ALLOWED = {".pdf", ".docx", ".txt"}
MAX_FILES = 200

STATUS_LABEL = {"shortlisted": "Shortlisted", "review": "Review", "not_shortlisted": "Not Shortlisted"}
STATUS_CLASS = {"shortlisted": "ok", "review": "warn", "not_shortlisted": "bad"}

CSS = """
<style>
:root{--bg:#0b1220;--panel:#111a2e;--panel2:#0e1627;--line:#1f2b46;--text:#e6ecf7;--muted:#8a97b2;
--blue:#3b82f6;--violet:#7c3aed;--green:#34d399;--amber:#fbbf24;--red:#f87171}
.stApp{background:var(--bg);color:var(--text)}
header[data-testid="stHeader"]{background:transparent}
.block-container{padding-top:1.1rem;max-width:1500px}
[data-testid="stSidebar"]{background:var(--panel2);border-right:1px solid var(--line)}
[data-testid="stSidebar"] .block-container{padding-top:1rem}
#MainMenu,footer{visibility:hidden}

/* header */
.brand{display:flex;align-items:center;gap:12px}
.logo{width:42px;height:42px;border-radius:12px;background:linear-gradient(135deg,#4f46e5,#2563eb);display:flex;align-items:center;justify-content:center}
.brand b{font-size:19px;display:block;line-height:1.1}.brand span{color:var(--muted);font-size:12.5px}
.badge.hosted{background:rgba(251,191,36,.10);border-color:rgba(251,191,36,.5);color:var(--amber)}
.badge{display:inline-block;padding:7px 14px;border-radius:99px;background:rgba(52,211,153,.10);border:1px solid rgba(52,211,153,.45);color:var(--green);font-size:13px}

/* sidebar sections */
.sec{font-size:17px;font-weight:700;margin:6px 0 8px}
.lbl{font-size:12.5px;color:var(--muted);margin:12px 0 6px;font-weight:600}
.field{background:#16213a;border:1px solid var(--line);border-radius:10px;padding:10px 12px;font-size:14px}
[data-testid="stFileUploaderDropzone"]{border:2px dashed #6d5bd0;background:rgba(124,58,237,.08);border-radius:14px}
button[data-testid="stBaseButton-primary"]{background:linear-gradient(90deg,#2563eb,#7c3aed);border:0;color:#fff;font-weight:700;border-radius:11px;padding:.65rem 1rem;width:100%}
button[data-testid="stBaseButton-primary"]:hover{filter:brightness(1.12)}

/* chips */
.chip{display:inline-block;padding:3px 11px;border-radius:8px;font-size:12.5px;margin:2px 4px 2px 0;background:#16213a;border:1px solid var(--line)}
.chip.miss{background:rgba(251,191,36,.12);border-color:rgba(251,191,36,.45);color:#fcd34d}
.chip.have{background:rgba(52,211,153,.12);border-color:rgba(52,211,153,.4);color:var(--green)}

/* metric cards */
.cards{display:grid;grid-template-columns:repeat(6,1fr);gap:12px;margin:6px 0 14px}
@media (max-width:1250px){.cards{grid-template-columns:repeat(3,1fr)}}
.mc{border-radius:14px;padding:14px 14px;border:1px solid var(--line);background:var(--panel);min-height:104px}
.mc .t{display:flex;justify-content:space-between;gap:6px;color:#c3cde3;font-size:12.5px;white-space:nowrap}
.mc .v{font-size:30px;font-weight:700;margin-top:4px}.mc .v small{font-size:15px;color:var(--muted);font-weight:500}
.mc .s{font-size:12px;margin-top:2px;white-space:nowrap}
.mc.blue{background:linear-gradient(160deg,#16275a,#0f1a3a);border-color:#2b4691}
.mc.green{background:linear-gradient(160deg,#0b3d33,#0c2a2a);border-color:#12896a}.mc.green .s,.mc.green .t span:last-child{color:var(--green)}
.mc.amber{background:linear-gradient(160deg,#3d2a08,#2a1e0a);border-color:#8a5a12}.mc.amber .t span:last-child{color:var(--amber)}
.mc.red{background:linear-gradient(160deg,#3a1218,#26121a);border-color:#7f2a33}.mc.red .t span:last-child{color:var(--red)}
.mc.gold{background:linear-gradient(160deg,#1c2436,#141b2b);border-color:#2c3a58}.mc.gold .t span:last-child{color:var(--amber)}
.mc.violet{background:linear-gradient(160deg,#241d57,#171638);border-color:#4a3fa0}
.bar{height:6px;border-radius:99px;background:#26324f;margin-top:10px;overflow:hidden}
.bar i{display:block;height:100%;border-radius:99px;background:linear-gradient(90deg,#3b82f6,#8b5cf6)}

/* filter boxes and panels */
.st-key-fstat,.st-key-fscore{background:var(--panel);border:1px solid var(--line);border-radius:14px;padding:12px 16px}
.panel{background:var(--panel);border:1px solid var(--line);border-radius:14px;padding:16px 18px;margin-bottom:14px}
.panel h4{margin:0 0 10px;font-size:16px}
.row{margin:10px 0}.row .rt{display:flex;justify-content:space-between;font-size:13px;color:#c3cde3;margin-bottom:4px}
.row .bar{margin-top:0}
.row .bar.warn i{background:linear-gradient(90deg,#f59e0b,#f97316)}

/* ranking table */
.tw{max-height:620px;overflow:auto;border:1px solid var(--line);border-radius:12px}
table.rk{border-collapse:collapse;width:100%;font-size:13px}
table.rk th{position:sticky;top:0;background:#14203a;color:var(--muted);font-weight:600;text-align:left;padding:9px 8px;white-space:nowrap}
table.rk td{padding:9px 8px;border-top:1px solid var(--line);vertical-align:middle}
table.rk td:not(:last-child){white-space:nowrap}
.pill{display:inline-block;padding:3px 11px;border-radius:7px;font-size:12px;font-weight:600;border:1px solid}
.pill.ok{background:rgba(52,211,153,.12);border-color:rgba(52,211,153,.5);color:var(--green)}
.pill.warn{background:rgba(251,191,36,.12);border-color:rgba(251,191,36,.5);color:var(--amber)}
.pill.bad{background:rgba(248,113,113,.12);border-color:rgba(248,113,113,.5);color:var(--red)}
.sc{min-width:100px}.sc b{font-size:14px}.sc small{color:var(--muted)}
.sc .bar{margin-top:5px;width:90px}
.sc .bar.ok i{background:linear-gradient(90deg,#10b981,#34d399)}
.sc .bar.warn i{background:linear-gradient(90deg,#f59e0b,#fbbf24)}
.sc .bar.bad i{background:linear-gradient(90deg,#ef4444,#f87171)}
.empty{background:var(--panel);border:1px dashed #2b3a5c;border-radius:16px;padding:34px;margin-top:10px}
.empty h3{margin:0 0 8px}.empty li{margin:6px 0;color:#c3cde3}

/* filter pills: clear on/off state */
button[data-testid="stBaseButton-pills"]{background:transparent;border:1px solid #2b3a5c;color:var(--muted)}
button[data-testid="stBaseButton-pillsActive"]{background:rgba(59,130,246,.22);border:1px solid #3b82f6;color:#fff}

/* sidebar: less empty space at the top */
[data-testid="stSidebarHeader"]{height:auto;padding:.6rem 1rem .2rem}
[data-testid="stSidebarUserContent"]{padding-top:0}

/* ranking row: table + side panels sit side by side only when there is room, otherwise stack */
.st-key-rankrow [data-testid="stHorizontalBlock"]{flex-wrap:wrap}
.st-key-rankrow [data-testid="stColumn"]:first-child{min-width:760px}
.st-key-rankrow [data-testid="stColumn"]:last-child{min-width:290px}

/* tabs */
button[data-baseweb="tab"]{color:var(--muted);font-weight:600}
button[data-baseweb="tab"][aria-selected="true"]{color:#60a5fa}
[data-baseweb="tab-highlight"]{background:#3b82f6}
[data-baseweb="tab-border"]{background:var(--line)}
</style>
"""

LOGO = ('<svg width="24" height="24" viewBox="0 0 24 24" fill="none" stroke="white" stroke-width="1.8" '
        'stroke-linecap="round" stroke-linejoin="round"><path d="M14 3H7a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h4"/>'
        '<path d="M14 3l5 5v3"/><path d="M14 3v5h5"/><circle cx="16.5" cy="16.5" r="3"/><path d="M21 21l-2.4-2.4"/></svg>')


# ------------------------------------------------------------------ pipeline
# Everything runs inside this one Python process: no repeated start-ups, and the embedding
# model (if used) is loaded once and kept for later screenings.

@st.cache_resource(show_spinner=False)
def get_embedder():
    from semantic import SkillEmbedder
    return SkillEmbedder()


def parse_one(name: str, data: bytes, cache: dict | None = None) -> dict:
    """Parse one resume. Results are remembered for this browser session only (by file content),
    so screening the same resumes again against another job description skips the slow reading."""
    key = hashlib.sha256(name.encode() + b"\0" + data).hexdigest()
    if cache is not None and key in cache:
        return copy.deepcopy(cache[key])
    from resume_parser import ParsedResume, parse_resume
    with tempfile.TemporaryDirectory(prefix="resume_parse_") as tmp:
        path = Path(tmp) / name
        path.write_bytes(data)
        try:
            result = parse_resume(path)
        except Exception as exc:  # keep going; report per-file failures
            result = ParsedResume(file=name, warnings=[f"failed: {exc}"])
    parsed = asdict(result)
    if cache is not None:
        cache[key] = copy.deepcopy(parsed)
    return parsed


def screen(files: list[tuple[str, bytes]], jd_text: str, reveal: bool, semantic: bool = False,
           progress=None, cache: dict | None = None) -> dict:
    """Run the full pipeline on uploaded files and return everything the UI needs.
    progress(text, fraction) is called as work advances; cache is a dict for parsed resumes."""
    from fairness_check import compute as fairness_compute
    from jd_parser import parse_jd
    from make_report import build as build_html_report
    from score_resumes import id_map_json, rank, ranked_to_csv

    say = progress or (lambda text, frac: None)
    ok = [(n, d) for n, d in files if Path(n).suffix.lower() in ALLOWED]
    skipped = [n for n, _ in files if Path(n).suffix.lower() not in ALLOWED]
    if not ok:
        raise ValueError("None of those files are supported. Use PDF, DOCX or TXT.")

    parsed, used = [], set()
    for i, (name, data) in enumerate(ok, 1):
        say(f"Reading resumes... {i}/{len(ok)}", (i - 1) / len(ok) * 0.8)
        safe = "".join(c for c in Path(name).name if c.isalnum() or c in "._- ") or f"resume_{i}{Path(name).suffix}"
        if safe in used:
            safe = f"{i}_{safe}"
        used.add(safe)
        parsed.append(parse_one(safe, data, cache))

    say("Scoring candidates...", 0.82)
    crit = parse_jd(jd_text)
    embedder = None
    if semantic:
        say("Loading the related-skill model (first time only)...", 0.84)
        embedder = get_embedder()
    ranked = rank(parsed, crit, embedder)
    say("Building the report and fairness checks...", 0.93)
    return {
        "criteria": asdict(crit),
        "title": jd_text.strip().splitlines()[0][:80],
        "parsed": parsed,
        "ranked": ranked,
        "fair": fairness_compute(parsed, crit, ranked),
        "report_html": build_html_report(ranked, crit, reveal),
        "csv": ranked_to_csv(ranked, reveal),
        "id_map": id_map_json(ranked),
        "skipped": skipped,
        "reveal": reveal,
        "semantic": semantic,
    }


# ------------------------------------------------------------------ html pieces
# Everything that comes from a resume or job description goes through esc().

def chips(items, cls: str = "") -> str:
    return "".join(f'<span class="chip {cls}">{esc(str(i))}</span>' for i in items)


def metric_cards(ranked: list[dict]) -> str:
    n = len(ranked)
    count = lambda s: sum(r["status"] == s for r in ranked)  # noqa: E731
    scores = [r["score"] for r in ranked]
    top = max(scores) if scores else 0
    avg = sum(scores) / n if n else 0
    rate = f"{count('shortlisted') / n:.0%} rate" if n else ""
    return (
        '<div class="cards">'
        f'<div class="mc blue"><div class="t"><span>Screened</span><span>&#9632;</span></div><div class="v">{n}</div></div>'
        f'<div class="mc green"><div class="t"><span>Shortlisted</span><span>&#10003;</span></div>'
        f'<div class="v">{count("shortlisted")}</div><div class="s">{rate}</div></div>'
        f'<div class="mc amber"><div class="t"><span>Review</span><span>!</span></div><div class="v">{count("review")}</div></div>'
        f'<div class="mc red"><div class="t"><span>Not Shortlisted</span><span>&#10005;</span></div>'
        f'<div class="v">{count("not_shortlisted")}</div></div>'
        f'<div class="mc gold"><div class="t"><span>Top Score</span><span>&#9733;</span></div>'
        f'<div class="v">{top:g}<small>/100</small></div></div>'
        f'<div class="mc violet"><div class="t"><span>Average Score</span></div><div class="v">{avg:.1f}</div>'
        f'<div class="bar"><i style="width:{min(100, avg):.0f}%"></i></div></div>'
        '</div>')


def ranking_table(view: list[dict], label) -> str:
    rows = []
    for r in view:
        cls = STATUS_CLASS[r["status"]]
        n_req = len(r["matched_required"]) + len(r["missing_required"])
        rows.append(
            f'<tr><td>{r["rank"]}</td><td><b>{esc(label(r))}</b></td>'
            f'<td><span class="pill {cls}">{STATUS_LABEL[r["status"]]}</span></td>'
            f'<td class="sc"><b>{r["score"]:g}</b><small>/100</small>'
            f'<div class="bar {cls}"><i style="width:{min(100, r["score"]):.0f}%"></i></div></td>'
            f'<td>{len(r["matched_required"])}/{n_req}</td><td>{r["years"]:g} yrs</td>'
            f'<td>{esc((r["education"] or "n/a").title())}</td>'
            f'<td>{chips(r["missing_required"], "miss") or "<span style=color:#8a97b2>none</span>"}</td></tr>')
    head = "".join(f"<th>{h}</th>" for h in
                   ("Rank", "Candidate", "Status", "Score", "Req. Skills", "Years", "Education", "Missing"))
    return f'<div class="tw"><table class="rk"><tr>{head}</tr>{"".join(rows)}</table></div>'


def side_panels(view: list[dict]) -> str:
    from score_resumes import W_EDUCATION, W_EXPERIENCE, W_PREFERRED, W_REQUIRED
    n = len(view)
    comps = (("Required skills", "required", W_REQUIRED), ("Experience", "experience", W_EXPERIENCE),
             ("Education", "education", W_EDUCATION), ("Preferred skills", "preferred", W_PREFERRED))
    html = '<div class="panel"><h4>Score Components</h4>'
    for name, key, mx in comps:
        avg = sum(r["breakdown"][key] for r in view) / n
        html += (f'<div class="row"><div class="rt"><span>{name}</span><span>{avg:.1f}/{mx}</span></div>'
                 f'<div class="bar"><i style="width:{min(100, avg / mx * 100):.0f}%"></i></div></div>')
    html += '<div style="color:#8a97b2;font-size:12px;margin-top:8px">Average points across the candidates shown.</div></div>'

    miss: dict[str, int] = {}
    for r in view:
        for s in r["missing_required"]:
            miss[s] = miss.get(s, 0) + 1
    html += '<div class="panel"><h4>Skills Gap Analysis</h4><div style="color:#8a97b2;font-size:12.5px">Most missing required skills</div>'
    if miss:
        for s, c in sorted(miss.items(), key=lambda x: -x[1])[:6]:
            html += (f'<div class="row"><div class="rt"><span>{esc(s)}</span><span>{c} of {n}</span></div>'
                     f'<div class="bar warn"><i style="width:{c / n * 100:.0f}%"></i></div></div>')
    else:
        html += '<div class="row" style="color:#34d399">Every candidate shown has all required skills.</div>'
    return html + "</div>"


def box(key: str):
    import streamlit as st
    try:
        return st.container(key=key)
    except TypeError:  # older Streamlit without keyed containers
        return st.container()


# ------------------------------------------------------------------ results

def show_results(res: dict) -> None:
    import altair as alt
    import pandas as pd
    import streamlit as st

    new_api = hasattr(st, "iframe")
    stretch = {"width": "stretch"} if new_api else {"use_container_width": True}

    ranked, parsed, fair, crit = res["ranked"], res["parsed"], res["fair"], res["criteria"]
    label = (lambda r: r["file"]) if res["reveal"] else (lambda r: r["candidate_id"])
    ids = {r["file"]: r["candidate_id"] for r in ranked}
    pretty = lambda s_: STATUS_LABEL[s_]  # noqa: E731

    st.markdown(f"## Dashboard: {esc(res['title'])}", unsafe_allow_html=True)
    if res.get("semantic"):
        st.caption("Related-skill matching is on: closely related skills earn partial credit (never more than half a skill).")
    st.markdown(metric_cards(ranked), unsafe_allow_html=True)

    unreadable = [(ids.get(p["file"], p["file"]), "; ".join(p["warnings"]))
                  for p in parsed if any(w.startswith("failed") for w in p.get("warnings", []))]
    if unreadable:
        st.error("Some files could not be read properly (they are scored with no skills, so check them by hand):\n\n"
                 + "\n".join(f"- {n}: {w}" for n, w in unreadable))
    if res["skipped"]:
        st.warning("Skipped unsupported files: " + ", ".join(res["skipped"]))

    all_status = ["shortlisted", "review", "not_shortlisted"]
    f1, f2 = st.columns([3, 2])
    with f1:
        with box("fstat"):
            st.markdown('<div class="lbl" style="margin-top:0">Show Statuses</div>', unsafe_allow_html=True)
            if hasattr(st, "pills"):
                statuses = st.pills("Show statuses", all_status, selection_mode="multi", default=all_status,
                                    format_func=pretty, label_visibility="collapsed") or []
            else:
                statuses = st.multiselect("Show statuses", all_status, default=all_status, format_func=pretty,
                                          label_visibility="collapsed")
    with f2:
        with box("fscore"):
            min_score = st.slider("Minimum Score", 0, 100, 0)
    view = [r for r in ranked if r["status"] in statuses and r["score"] >= min_score]
    if not view:
        st.info("No candidates match these filters.")
        return

    t_rank, t_charts, t_matrix, t_detail, t_iq, t_fair, t_down = st.tabs(
        ["Ranking", "Charts & Analytics", "Skills Matrix", "Candidate Details", "Interview Questions",
         "Fairness & Bias", "Downloads"])

    with t_rank:
        with box("rankrow"):
            left, right = st.columns([3, 1.15])
            with left:
                st.markdown('<div class="panel"><h4>Ranking</h4>' + ranking_table(view, label) + "</div>",
                            unsafe_allow_html=True)
            with right:
                st.markdown(side_panels(view), unsafe_allow_html=True)

    with t_charts:
        order = [label(r) for r in view]
        c1, c2 = st.columns(2)
        with c1:
            st.markdown("**Score by candidate**")
            sdf = pd.DataFrame({"Candidate": order, "Score": [r["score"] for r in view],
                                "Status": [pretty(r["status"]) for r in view]})
            st.altair_chart(alt.Chart(sdf).mark_bar().encode(
                x=alt.X("Candidate:N", sort=None, title=None), y=alt.Y("Score:Q", scale=alt.Scale(domain=[0, 100])),
                color=alt.Color("Status:N", legend=alt.Legend(orient="bottom", title=None)),
                tooltip=["Candidate", "Score", "Status"]), **stretch)
        with c2:
            st.markdown("**Where each score comes from**")
            rows = [{"Candidate": label(r), "Part": nm, "Points": r["breakdown"][k]}
                    for r in view for nm, k in (("Required skills", "required"), ("Experience", "experience"),
                                                ("Education", "education"), ("Preferred skills", "preferred"))]
            st.altair_chart(alt.Chart(pd.DataFrame(rows)).mark_bar().encode(
                x=alt.X("Candidate:N", sort=order, title=None), y=alt.Y("Points:Q", title="Points"),
                color=alt.Color("Part:N", legend=alt.Legend(orient="bottom", title=None)),
                tooltip=["Candidate", "Part", "Points"]), **stretch)
        st.markdown("**Required skills most often missing**")
        miss: dict[str, int] = {}
        for r in view:
            for sk in r["missing_required"]:
                miss[sk] = miss.get(sk, 0) + 1
        if miss:
            mdf = pd.DataFrame({"Skill": list(miss), "Candidates missing it": list(miss.values())}) \
                    .sort_values("Candidates missing it", ascending=False)
            st.altair_chart(alt.Chart(mdf).mark_bar().encode(
                y=alt.Y("Skill:N", sort=None, title=None), x=alt.X("Candidates missing it:Q", axis=alt.Axis(tickMinStep=1)),
                tooltip=["Skill", "Candidates missing it"]), **stretch)
        else:
            st.success("Every candidate in view has all required skills.")

    with t_matrix:
        req, pref = crit["required_skills"], crit["preferred_skills"]
        cols = req + pref
        if not cols:
            st.info("No skills were found in the job description.")
        else:
            have = lambda r: set(r["matched_required"]) | set(r["matched_preferred"])  # noqa: E731
            mdf = pd.DataFrame([{**{"Candidate": label(r)},
                                 **{(c if c in req else c + " *"): ("✓" if c in have(r) else "–") for c in cols}}
                                for r in view]).set_index("Candidate")
            st.dataframe(mdf.style.map(lambda v: "background-color:#1e8e4e66" if v == "✓" else "color:#8a97b2"), **stretch)
            st.caption("✓ = skill found in the resume.  * = preferred skill (the others are required).")

    with t_detail:
        for r in view:
            with st.expander(f"#{r['rank']}  {label(r)}  |  {r['score']:g}  |  {pretty(r['status'])}"):
                b = r["breakdown"]
                st.write(f"**Score parts:** required skills {b['required']:g}, experience {b['experience']:g}, "
                         f"education {b['education']:g}, preferred skills {b['preferred']:g}")
                st.write("**Has (required):** " + (", ".join(r["matched_required"]) or "none"))
                st.write("**Missing (required):** " + (", ".join(r["missing_required"]) or "none"))
                st.write("**Has (preferred):** " + (", ".join(r["matched_preferred"]) or "none"))
                if r.get("related"):
                    st.write("**Related skills (partial credit):** " + ", ".join(
                        f"{x['skill']} ~ {x['via']} (similarity {x['similarity']:g}, +{x['credit']:g})" for x in r["related"]))
                st.caption(r["explanation"])

    with t_iq:
        from interview_questions import build_all, generate, to_markdown
        st.caption("Tailored to each candidate's matched and missing skills and experience level. "
                   "Ask everyone the core questions, and keep every question job-related.")
        pick = st.selectbox("Candidate", [label(r) for r in view])
        chosen = next(r for r in view if label(r) == pick)
        st.markdown(to_markdown(label(chosen), crit["title"] or "the role", generate(chosen, crit)))
        q1, q2 = st.columns(2)
        q1.download_button("Download these questions", to_markdown(label(chosen), crit["title"] or "the role",
                           generate(chosen, crit)), f"questions_{label(chosen)}.md", "text/markdown")
        q2.download_button("Download questions for everyone in view",
                           build_all(view, crit, res["reveal"]), "interview_questions.md", "text/markdown")

    with t_fair:
        if fair["blind_test_failures"]:
            st.error("Blind test FAILED for: " + ", ".join(fair["blind_test_failures"]))
        else:
            st.success("Blind test passed: names and contact details cannot change a score.")
        if fair["personal_details"]:
            st.info("Personal details found in resumes (ignored by scoring): "
                    + "; ".join(f"{k} ({', '.join(v)})" for k, v in fair["personal_details"].items()))
        if fair["career_breaks"]:
            st.info("Career breaks that lower the experience count (review manually): "
                    + ", ".join(f"{c['candidate']} ({c['gap_months']} months)" for c in fair["career_breaks"]))
        st.caption("A person should read every resume, shortlisted or not, before any decision is made.")

    with t_down:
        d1, d2, d3, d4 = st.columns(4)
        d1.download_button("ranked.csv", res["csv"], "ranked.csv", "text/csv")
        d2.download_button("report.html", res["report_html"], "report.html", "text/html")
        try:
            from pdf_report import build_pdf
            d3.download_button("report.pdf", build_pdf(view, crit, res["reveal"], fair), "report.pdf", "application/pdf")
        except ImportError:
            d3.caption("PDF needs: pip install reportlab")
        d4.download_button("id_map.json (ID to file)", res["id_map"], "id_map.json", "application/json")
        with st.expander("Full report"):
            if new_api:
                st.iframe(res["report_html"], height=800)
            else:
                import streamlit.components.v1 as components
                components.html(res["report_html"], height=800, scrolling=True)


# ------------------------------------------------------------------ page

def main() -> None:
    import streamlit as st

    st.set_page_config(page_title="Screenr AI | Resume Screening System", page_icon="📄", layout="wide")
    st.markdown(CSS, unsafe_allow_html=True)

    try:
        h1, h2, h3 = st.columns([4, 3, 1.4], vertical_alignment="center")
    except TypeError:
        h1, h2, h3 = st.columns([4, 3, 1.4])
    h1.markdown(f'<div class="brand"><div class="logo">{LOGO}</div><div><b>Screenr AI</b>'
                f'<span>Resume Screening System</span></div></div>', unsafe_allow_html=True)
    if HOSTED:
        h2.markdown('<div style="text-align:center"><span class="badge hosted">&#9679; Hosted demo &middot; '
                    'do not upload real resumes</span></div>', unsafe_allow_html=True)
    else:
        h2.markdown('<div style="text-align:center"><span class="badge">&#9679; Local mode &middot; '
                    'files stay on this computer</span></div>', unsafe_allow_html=True)
    with (h3.popover("Settings") if hasattr(h3, "popover") else h3.expander("Settings")):
        reveal = st.checkbox("Show file names (off = blind review with candidate IDs)", value=False)
        sem_ok = importlib.util.find_spec("sentence_transformers") is not None
        semantic = st.checkbox("Related-skill matching (semantic)", value=False, disabled=not sem_ok,
                               help="Gives partial credit for closely related skills, for example PyTorch for "
                                    "TensorFlow. Needs: pip install -r requirements-semantic.txt. The first run "
                                    "downloads a ~90 MB model, so it needs internet once.")
        if not sem_ok:
            st.caption("Not available: sentence-transformers is not installed here.")
        if st.button("Clear results"):
            st.session_state.pop("result", None)
            st.session_state.pop("_parse_cache", None)
            st.rerun()

    with st.sidebar:
        if HOSTED:
            st.warning("Demo only. Files are processed on a remote server, so use the sample resumes, "
                       "not real candidates' resumes.")
        st.markdown('<div class="sec">1. Resumes Upload</div>', unsafe_allow_html=True)
        uploads = st.file_uploader("Resumes (PDF, DOCX or TXT)", type=["pdf", "docx", "txt"],
                                   accept_multiple_files=True, label_visibility="collapsed")

        st.markdown('<div class="sec" style="margin-top:18px">2. Job Description</div>', unsafe_allow_html=True)
        jd_file = st.file_uploader("Upload a .txt job description", type=["txt"])
        with st.expander("Or paste the description"):
            pasted = st.text_area("Job description", height=190, label_visibility="collapsed",
                                  placeholder="Data Scientist\n\nRequirements\n- 3+ years of experience\n"
                                              "- Strong Python and SQL\n\nNice to have\n- TensorFlow or PyTorch",
                                  help='First line is the job title. Use headings like "Requirements" and "Nice to have".')
        jd_text = jd_file.getvalue().decode("utf-8", errors="ignore") if jd_file is not None else pasted

        st.write("")
        wide = {"width": "stretch"} if hasattr(st, "iframe") else {"use_container_width": True}
        go = st.button("Screen Resumes", type="primary", **wide)

        if len(jd_text.strip()) >= 30:
            from jd_parser import parse_jd
            jc = parse_jd(jd_text)
            st.markdown('<div class="lbl">Target Role</div><div class="field">'
                        f'{esc(jc.title or "Untitled role")}</div>', unsafe_allow_html=True)
            req_chips = []
            if jc.min_years_experience:
                req_chips.append(f"{jc.min_years_experience}+ years experience")
            if jc.min_education:
                req_chips.append(f"{jc.min_education.title()} or higher")
            st.markdown('<div class="lbl">Structured Requirements</div>'
                        + chips(req_chips + jc.required_skills, "have"), unsafe_allow_html=True)
            if jc.preferred_skills or jc.preferred_education:
                nice = jc.preferred_skills + ([f"{jc.preferred_education.upper() if jc.preferred_education == 'phd' else jc.preferred_education.title()} preferred"]
                                              if jc.preferred_education else [])
                st.markdown('<div class="lbl">Nice-to-have</div>' + chips(nice), unsafe_allow_html=True)
            for w in jc.warnings:
                st.caption(f"Note: {w}")


    if go:
        if not uploads:
            st.error("Please upload at least one resume.")
        elif len(uploads) > MAX_FILES:
            st.error(f"Too many files ({len(uploads)}). The limit is {MAX_FILES} per run.")
        elif len(jd_text.strip()) < 30:
            st.error("Please add a job description (upload a .txt file or paste it).")
        else:
            bar = st.progress(0.0, text="Starting...")
            try:
                st.session_state["result"] = screen(
                    [(u.name, u.getvalue()) for u in uploads], jd_text, reveal, semantic,
                    progress=lambda text, frac: bar.progress(min(1.0, frac), text=text),
                    cache=st.session_state.setdefault("_parse_cache", {}))
            except Exception as exc:  # show the reason instead of a stack trace
                st.session_state.pop("result", None)
                st.error(f"Screening failed:\n\n{exc}")
            finally:
                bar.empty()

    if "result" in st.session_state:
        show_results(st.session_state["result"])
    else:
        st.markdown('<div class="empty"><h3>Ready to screen</h3><ol>'
                    '<li>Upload resumes (PDF, DOCX or TXT) in the panel on the left.</li>'
                    '<li>Upload or paste a job description. The requirements it finds appear under it.</li>'
                    '<li>Click <b>Screen Resumes</b> to get a ranked shortlist, charts, interview questions and reports.</li>'
                    '</ol><div style="color:#8a97b2;font-size:13px">Uploaded files are not stored by this app after screening finishes. '
                    'This is a screening aid; a person must review every candidate.</div></div>',
                    unsafe_allow_html=True)


if __name__ == "__main__":
    main()