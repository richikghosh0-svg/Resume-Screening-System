"""
Fairness checks (Step 5 of the Resume Screening System).

Run after parsing and scoring. It does four things:
  1. Blind test      - proves name/contact/other text cannot change a score.
  2. Personal details - lists resumes that contain age, gender, marital status, etc.
                        (the scorer ignores them; you may want candidates to remove them).
  3. Career breaks   - shows who loses points because of gaps between jobs.
  4. Group audit     - OPTIONAL. If you give a groups.csv, compares shortlist rates
                        between groups using the four-fifths (80%) rule of thumb.

Usage:
  python fairness_check.py out.json data_scientist.txt
  python fairness_check.py out.json data_scientist.txt groups.csv
  python fairness_check.py out.json data_scientist.txt --semantic   (match a --semantic ranking)

groups.csv format (first column = file name or candidate ID, second = group label):
  candidate,group
  C01,A
  C02,B
"""
from __future__ import annotations

import copy
import csv
import json
import re
import sys
from pathlib import Path

import score_resumes as sr
from score_resumes import load_criteria, score_candidate, rank

PERSONAL_PATTERNS = {
    "date of birth / age": r"\b(date of birth|d\.?o\.?b\.?|born on|age\s*[:\-]?\s*\d{2})\b",
    "gender": r"\b(gender|sex)\s*[:\-]\s*\w+|\b(male|female)\s*$",
    "marital status": r"\bmarital status\b|\b(married|unmarried|single)\s*$",
    "nationality / religion": r"\b(nationality|religion|caste|community)\s*[:\-]",
    "family details": r"\b(father'?s?|mother'?s?|spouse)\s*(name|occupation)?\s*[:\-]",
    "photo mentioned": r"\b(photo|photograph)\b",
}


def blind_test(resumes, crit) -> list[str]:
    """Scrub or swap everything the scorer should not use; scores must not move."""
    problems = []
    base = {r["file"]: score_candidate(r, crit)["score"] for r in resumes}
    names = [r.get("contact", {}).get("name") for r in resumes]
    for i, r in enumerate(resumes):
        t = copy.deepcopy(r)
        t["contact"] = {"name": names[(i + 1) % len(names)], "email": "x@y.z", "phone": "0",
                        "linkedin": None, "github": None}   # swap in another person's identity
        t["sections"] = {"header": "REDACTED"}
        t["file"] = "anonymous.pdf"
        if score_candidate(t, crit)["score"] != base[r["file"]]:
            problems.append(r["file"])
    return problems


def personal_details(resumes) -> dict[str, list[str]]:
    found = {}
    for r in resumes:
        text = "\n".join(r.get("sections", {}).values())
        hits = [k for k, rx in PERSONAL_PATTERNS.items() if re.search(rx, text, re.I | re.M)]
        if hits:
            found[r["file"]] = hits
    return found


def career_breaks(resumes, crit) -> list[dict]:
    """Compare each score with and without counting gaps between jobs as experience."""
    rows = []
    original = sr.EXPERIENCE_COUNTS_GAPS
    try:
        for r in resumes:
            gap = r.get("experience", {}).get("gap_months", 0) or 0
            if gap < 3:
                continue
            sr.EXPERIENCE_COUNTS_GAPS = False
            a = score_candidate(r, crit)["score"]
            sr.EXPERIENCE_COUNTS_GAPS = True
            b = score_candidate(r, crit)["score"]
            rows.append({"file": r["file"], "gap_months": gap, "score": a,
                         "score_if_gaps_ignored": b, "points_lost": round(b - a, 1)})
    finally:
        sr.EXPERIENCE_COUNTS_GAPS = original
    return rows


def group_audit(ranked, groups_path: Path) -> list[dict]:
    lookup = {}
    with groups_path.open(encoding="utf-8-sig") as f:
        for row in csv.reader(f):
            if len(row) >= 2 and row[0].lower() not in {"candidate", "file", "id"}:
                lookup[row[0].strip()] = row[1].strip()
    tally: dict[str, list[int]] = {}
    for r in ranked:
        g = lookup.get(r["candidate_id"]) or lookup.get(r["file"])
        if g is None:
            continue
        t = tally.setdefault(g, [0, 0])
        t[0] += 1
        t[1] += r["status"] == "shortlisted"
    rates = {g: (s / n if n else 0) for g, (n, s) in tally.items()}
    best = max(rates.values()) if rates else 0
    return [{"group": g, "candidates": tally[g][0], "shortlisted": tally[g][1],
             "rate": round(rates[g], 2),
             "ratio_to_best": round(rates[g] / best, 2) if best else None,
             "flag": bool(best and rates[g] / best < 0.8)} for g in sorted(rates)]


def compute(resumes: list[dict], crit, ranked: list[dict], groups_path: Path | None = None) -> dict:
    """All fairness checks as a dict (same content as fairness_report.json), with no printing."""
    ids = {r["file"]: r["candidate_id"] for r in ranked}
    report = {
        "blind_test_failures": blind_test(resumes, crit),
        "personal_details": {ids[f]: v for f, v in personal_details(resumes).items()},
        "career_breaks": [{**r, "candidate": ids[r["file"]]} for r in career_breaks(resumes, crit)],
    }
    if groups_path:
        report["group_audit"] = group_audit(ranked, Path(groups_path))
    return report


if __name__ == "__main__":
    if len(sys.argv) < 3:
        sys.exit(__doc__)
    rp = Path(sys.argv[1])
    if not rp.exists():
        sys.exit(f"Path not found: {rp.resolve()}")
    use_semantic = "--semantic" in sys.argv
    if use_semantic:
        sys.argv.remove("--semantic")
    resumes = json.loads(rp.read_text(encoding="utf-8"))
    crit = load_criteria(sys.argv[2])
    embedder = None
    if use_semantic:
        from semantic import SemanticUnavailable, SkillEmbedder
        try:
            embedder = SkillEmbedder()
        except SemanticUnavailable as exc:
            sys.exit(str(exc))
    ranked = rank(resumes, crit, embedder)
    ids = {r["file"]: r["candidate_id"] for r in ranked}
    report: dict = {}

    print("\n1. BLIND TEST (name, contact, other text must not change scores)")
    bad = blind_test(resumes, crit)
    report["blind_test_failures"] = bad
    print("   PASS: swapping identities and redacting text changed no score." if not bad
          else f"   FAIL: scores changed for {', '.join(bad)}. Something in scoring uses non-job data.")

    print("\n2. PERSONAL DETAILS IN RESUMES (ignored by scoring)")
    pd_ = personal_details(resumes)
    report["personal_details"] = {ids[f]: v for f, v in pd_.items()}
    if pd_:
        for f, hits in pd_.items():
            print(f"   {ids[f]}: {', '.join(hits)}")
        print("   Consider asking candidates to remove these, and hide them from reviewers.")
    else:
        print("   None detected.")

    print("\n3. CAREER BREAKS (experience counts months worked, so gaps lower the score)")
    cb = career_breaks(resumes, crit)
    report["career_breaks"] = [{**r, "candidate": ids[r["file"]]} for r in cb]
    if cb:
        for r in cb:
            print(f"   {ids[r['file']]}: {r['gap_months']} months of gaps, "
                  f"{r['points_lost']:g} points lost ({r['score']} vs {r['score_if_gaps_ignored']})")
        print("   Gaps can reflect caregiving, illness or study. Review these candidates manually,")
        print("   or set EXPERIENCE_COUNTS_GAPS = True in score_resumes.py to stop penalising them.")
    else:
        print("   No gaps of 3+ months between jobs detected.")

    if len(sys.argv) > 3:
        gp = Path(sys.argv[3])
        if not gp.exists():
            sys.exit(f"Path not found: {gp.resolve()}")
        print("\n4. GROUP AUDIT (four-fifths rule of thumb)")
        ga = group_audit(ranked, gp)
        report["group_audit"] = ga
        for g in ga:
            print(f"   group {g['group']}: {g['shortlisted']}/{g['candidates']} shortlisted "
                  f"({g['rate']:.0%}), ratio to best {g['ratio_to_best']}"
                  + ("  <-- below 0.8, investigate" if g["flag"] else ""))
        if any(g["candidates"] < 20 for g in ga):
            print("   Caution: small groups make these rates unreliable. Treat as a prompt to look, not proof.")
    else:
        print("\n4. GROUP AUDIT skipped (give a groups.csv to compare shortlist rates between groups).")

    print("\nReminder: this screens by skills, experience and education only. A person should review")
    print("every shortlisted AND not-shortlisted candidate before any decision is made.")
    Path("fairness_report.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    print("Saved fairness_report.json")