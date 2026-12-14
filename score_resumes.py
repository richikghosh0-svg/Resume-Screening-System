"""
Scoring and ranking (Step 3 of the Resume Screening System).

Compares parsed resumes (from resume_parser.py) against job criteria
(from jd_parser.py) and writes a ranked shortlist with an explanation
for each candidate.

Usage:
  python score_resumes.py out.json data_scientist.txt
  python score_resumes.py out.json jd.json ranked.csv
  python score_resumes.py out.json data_scientist.txt --reveal   (show file names)
  python score_resumes.py out.json data_scientist.txt --semantic (credit related skills)

Candidates are shown as C01, C02... by default (blind review). The mapping from
ID to file is saved in id_map.json for the person making the final decision.

Scoring uses ONLY skills, years of experience and education level.
Name, email, phone and links are never read by the scoring function.
"""
from __future__ import annotations

import argparse
import csv
import json
import sys
from pathlib import Path

from jd_parser import JobCriteria, parse_jd, EDU_LEVELS

# ---- weights (sum to 100): edit these to change what matters ----
W_REQUIRED = 50
W_EXPERIENCE = 20
W_EDUCATION = 15
W_PREFERRED = 15

# Candidates matching less than this share of required skills are "not shortlisted".
MIN_SKILL_FIT = 0.40
# False: experience = months actually worked (career breaks reduce it).
# True: experience = first job to last job (career breaks are not penalised).
EXPERIENCE_COUNTS_GAPS = False

EDU_RANK = {name: rank for rank, name, _ in EDU_LEVELS}   # diploma=1 ... phd=4


def resume_education_level(education: list[dict]) -> str | None:
    """Highest degree level found in the parsed education lines."""
    best = 0
    for entry in education:
        for rank, _name, rx in EDU_LEVELS:
            if rx.search(entry.get("line", "")):
                best = max(best, rank)
    return next((n for n, r in EDU_RANK.items() if r == best), None) if best else None


def score_candidate(resume: dict, crit: JobCriteria, embedder=None) -> dict:
    skills = set(resume.get("skills", []))
    exp = resume.get("experience", {})
    years = (exp.get("span_years") if EXPERIENCE_COUNTS_GAPS else exp.get("total_years")) or 0
    edu = resume_education_level(resume.get("education", []))

    # 1) required skills
    req = crit.required_skills
    req_hit = [s for s in req if s in skills]
    req_miss = [s for s in req if s not in skills]
    pref = crit.preferred_skills
    pref_hit = [s for s in pref if s in skills]
    pref_miss = [s for s in pref if s not in skills]

    # optional related-skill matching: partial credit for a closely related skill
    rel_req: dict = {}
    rel_pref: dict = {}
    if embedder is not None:
        from semantic import related_credits
        rel_req = related_credits(req_miss, sorted(skills), embedder)
        rel_pref = related_credits(pref_miss, sorted(skills), embedder)
    req_units = len(req_hit) + sum(v["credit"] for v in rel_req.values())
    pref_units = len(pref_hit) + sum(v["credit"] for v in rel_pref.values())
    s_req = W_REQUIRED * (req_units / len(req)) if req else W_REQUIRED

    # 2) experience: full marks at/above the minimum, proportional below, and scaled by
    #    required-skill fit so years in an unrelated field cannot carry a candidate
    fit = req_units / len(req) if req else 1.0
    need = crit.min_years_experience
    s_exp = W_EXPERIENCE * fit * (1.0 if not need else min(1.0, years / need))

    # 3) education: 80% for meeting the minimum, 100% for meeting the preferred level
    have = EDU_RANK.get(edu, 0)
    need_e = EDU_RANK.get(crit.min_education, 0)
    pref_e = EDU_RANK.get(crit.preferred_education, 0)
    if need_e == 0:
        s_edu = W_EDUCATION * 0.8 if have == 0 else W_EDUCATION
    elif have >= need_e:
        s_edu = W_EDUCATION if (pref_e and have >= pref_e) else W_EDUCATION * 0.8
        if not pref_e:
            s_edu = W_EDUCATION
    else:
        s_edu = W_EDUCATION * 0.8 * (have / need_e)

    # 4) preferred skills
    s_pref = W_PREFERRED * (pref_units / len(pref)) if pref else 0

    total = s_req + s_exp + s_edu + s_pref
    if fit < MIN_SKILL_FIT:
        status = "not_shortlisted"
    elif need and years < need:
        status = "review"
    else:
        status = "shortlisted"
    notes = []
    notes.append(f"{len(req_hit)}/{len(req)} required skills" +
                 (f" (+{sum(v['credit'] for v in rel_req.values()):g} from related skills)" if rel_req else ""))
    if need:
        notes.append(f"{years:g} yrs experience vs {need} needed" +
                     ("" if years >= need else " (below minimum)"))
    notes.append(f"education: {edu or 'not detected'}")
    if pref:
        notes.append(f"{len(pref_hit)}/{len(pref)} preferred skills")
    if req_miss:
        notes.append("missing required: " + ", ".join(req_miss))
    related = ([{"kind": "required", "skill": k, **v} for k, v in rel_req.items()] +
               [{"kind": "preferred", "skill": k, **v} for k, v in rel_pref.items()])
    if related:
        notes.append("related: " + ", ".join(f"{r['skill']} ~ {r['via']} ({r['similarity']:g})" for r in related))

    return {
        "file": resume.get("file"),
        "status": status,
        "skill_fit": round(fit, 2),
        "score": round(total, 1),
        "breakdown": {"required": round(s_req, 1), "experience": round(s_exp, 1),
                      "education": round(s_edu, 1), "preferred": round(s_pref, 1)},
        "matched_required": req_hit, "missing_required": req_miss,
        "matched_preferred": pref_hit,
        "related": related,
        "years": years, "education": edu,
        "explanation": "; ".join(notes),
        "flags": resume.get("warnings", []),
    }


def ranked_to_csv(ranked: list[dict], reveal: bool = False) -> str:
    """The ranking as CSV text. Candidates appear as IDs unless reveal is True."""
    import io
    label = (lambda r: r["file"]) if reveal else (lambda r: r["candidate_id"])
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(["rank", "candidate", "status", "score", "required", "experience",
                "education", "preferred", "missing_required", "explanation"])
    for r in ranked:
        b = r["breakdown"]
        w.writerow([r["rank"], label(r), r["status"], r["score"], b["required"], b["experience"],
                    b["education"], b["preferred"], "; ".join(r["missing_required"]), r["explanation"]])
    return buf.getvalue()


def id_map_json(ranked: list[dict]) -> str:
    return json.dumps({r["candidate_id"]: r["file"] for r in ranked}, indent=2, sort_keys=True)


def load_criteria(arg: str) -> JobCriteria:
    p = Path(arg)
    if not p.exists():
        sys.exit(f"Path not found: {p.resolve()}")
    if p.suffix.lower() == ".json":
        return JobCriteria(**json.loads(p.read_text(encoding="utf-8")))
    return parse_jd(p.read_text(encoding="utf-8", errors="ignore"))


def rank(resumes: list[dict], crit: JobCriteria, embedder=None) -> list[dict]:
    results = [score_candidate(r, crit, embedder) for r in resumes]
    # stable blind IDs, assigned by file name so they do not depend on score
    for i, r in enumerate(sorted(results, key=lambda r: r["file"] or ""), 1):
        r["candidate_id"] = f"C{i:02d}"
    # order by status first (shortlisted, then review, then not shortlisted), then by score,
    # so the rank numbers always agree with the status labels
    tier = {"shortlisted": 0, "review": 1, "not_shortlisted": 2}
    results.sort(key=lambda r: (tier[r["status"]], -r["score"]))
    for i, r in enumerate(results, 1):
        r["rank"] = i
    return results


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description="Score and rank parsed resumes.")
    ap.add_argument("resumes"); ap.add_argument("jd")
    ap.add_argument("csv", nargs="?", default="ranked.csv")
    ap.add_argument("--reveal", action="store_true", help="show file names instead of IDs")
    ap.add_argument("--semantic", action="store_true",
                    help="give partial credit for related skills (needs sentence-transformers)")
    a = ap.parse_args()
    resume_path = Path(a.resumes)
    if not resume_path.exists():
        sys.exit(f"Path not found: {resume_path.resolve()}")
    resumes = json.loads(resume_path.read_text(encoding="utf-8"))
    crit = load_criteria(a.jd)
    embedder = None
    if a.semantic:
        from semantic import SemanticUnavailable, SkillEmbedder
        try:
            embedder = SkillEmbedder()
        except SemanticUnavailable as exc:
            sys.exit(str(exc))
    ranked = rank(resumes, crit, embedder)

    label = (lambda r: r["file"]) if a.reveal else (lambda r: r["candidate_id"])
    print(f"\nRole: {crit.title}")
    print(f"Required: {', '.join(crit.required_skills)}")
    print(f"Min experience: {crit.min_years_experience} yrs | Min education: {crit.min_education}")
    print(f"Shortlist rule: at least {MIN_SKILL_FIT:.0%} of required skills\n")
    print(f"{'#':<3} {'ID/File':<36} {'Score':>5}  {'Status':<16} Why")
    print("-" * 120)
    for r in ranked:
        print(f"{r['rank']:<3} {label(r):<36} {r['score']:>5}  {r['status']:<16} {r['explanation']}")

    out_csv = Path(a.csv)
    with out_csv.open("w", newline="", encoding="utf-8") as f:
        f.write(ranked_to_csv(ranked, a.reveal))
    out_csv.with_suffix(".json").write_text(json.dumps(ranked, indent=2), encoding="utf-8")
    Path("id_map.json").write_text(id_map_json(ranked), encoding="utf-8")
    print(f"\nSaved {out_csv}, {out_csv.with_suffix('.json')} and id_map.json (ID -> file; keep for the final reviewer)")