"""
Job description parser (Step 2 of the Resume Screening System).

Turns a JD into structured criteria: required skills, preferred skills,
minimum years of experience, and minimum education level.

Usage:  python jd_parser.py job_descriptions/data_scientist.txt
        python jd_parser.py job_descriptions/data_scientist.txt jd.json
Needs resume_parser.py in the same folder (shares the skill vocabulary).
"""
from __future__ import annotations

import json
import re
import sys
from dataclasses import dataclass, field, asdict
from pathlib import Path

from resume_parser import SKILL_VOCAB, extract_skills, clean_text

# Words people write in JDs/resumes that mean a vocabulary skill.
ALIASES = {
    r"\bml\b": "machine learning", r"\bsklearn\b": "scikit-learn",
    r"\bpostgres\b": "postgresql", r"\bk8s\b": "kubernetes",
    r"\bnodejs\b": "node.js", r"\bnatural language processing\b": "nlp",
    r"\bgoogle cloud\b": "gcp", r"\bpowerbi\b": "power bi",
    r"\bjs\b": "javascript", r"\brest apis?\b": "rest api",
}

REQUIRED_HEADERS = ["requirements", "required", "must have", "must-have", "qualifications",
                    "required skills", "minimum qualifications", "what you need", "what we expect",
                    "what you'll need", "basic qualifications"]
PREFERRED_HEADERS = ["nice to have", "nice-to-have", "preferred", "preferred qualifications",
                     "good to have", "bonus", "bonus points", "plus", "desired", "preferred skills",
                     "added advantage"]
OTHER_HEADERS = ["responsibilities", "about the role", "about us", "about the company",
                 "what you'll do", "benefits", "perks", "the role", "job description", "overview"]
PREFERRED_CUES = re.compile(
    r"\b(nice to have|preferred|a plus|is a plus|bonus|good to have|desirable|"
    r"added advantage|familiarity|exposure to|ideally)\b", re.I)

# Highest-first so the first match wins.
EDU_LEVELS = [
    (4, "phd", re.compile(r"\b(ph\.?d|doctorate|doctoral)\b", re.I)),
    (3, "master", re.compile(r"\b(master'?s?|m\.?tech|m\.?sc|mba|m\.?s\b|mca)\b", re.I)),
    (2, "bachelor", re.compile(r"\b(bachelor'?s?|b\.?tech|b\.?e\b|b\.?sc|bca|undergraduate|degree)\b", re.I)),
    (1, "diploma", re.compile(r"\bdiploma\b", re.I)),
]
YEARS_RE = re.compile(r"(\d{1,2})\s*(?:\+|plus)?\s*(?:-\s*\d{1,2}\s*)?(?:years?|yrs?)", re.I)


@dataclass
class JobCriteria:
    title: str | None = None
    required_skills: list[str] = field(default_factory=list)
    preferred_skills: list[str] = field(default_factory=list)
    min_years_experience: int | None = None
    min_education: str | None = None          # diploma | bachelor | master | phd
    preferred_education: str | None = None
    warnings: list[str] = field(default_factory=list)


def _normalize(text: str) -> str:
    t = text
    for pat, repl in ALIASES.items():
        t = re.sub(pat, repl, t, flags=re.I)
    return t


def _header_mode(line: str) -> str | None:
    key = line.strip().strip(":-*# ").lower()
    if not key or len(key) > 45:
        return None
    if key in PREFERRED_HEADERS:
        return "preferred"
    if key in REQUIRED_HEADERS:
        return "required"
    if key in OTHER_HEADERS:
        return "other"
    return None


def _edu_levels(line: str) -> list[tuple[int, str]]:
    """All education levels named on a line, e.g. "Bachelor's or Master's" -> both."""
    return [(rank, name) for rank, name, rx in EDU_LEVELS if rx.search(line)]


def parse_jd(text: str) -> JobCriteria:
    text = _normalize(clean_text(text))
    lines = [l for l in text.splitlines()]
    crit = JobCriteria(title=next((l.strip() for l in lines if l.strip()), None))

    mode = "other"
    required_lines: list[str] = []
    preferred_lines: list[str] = []
    saw_headers = False
    for line in lines[1:]:
        m = _header_mode(line)
        if m:
            mode, saw_headers = m, True
            continue
        if not line.strip():
            continue
        if mode == "preferred" or PREFERRED_CUES.search(line):
            preferred_lines.append(line)
        elif mode == "required":
            required_lines.append(line)
        else:
            # responsibilities / intro: skills mentioned here are context, not hard requirements
            pass

    if not saw_headers:
        crit.warnings.append("no Requirements/Preferred headers found; treating all skills as required")
        required_lines = lines[1:]

    req = extract_skills("\n".join(required_lines))
    pref = [s for s in extract_skills("\n".join(preferred_lines)) if s not in req]
    crit.required_skills, crit.preferred_skills = req, pref

    # Minimum years: largest number mentioned in required lines, else anywhere.
    def years_in(chunk_lines):
        vals = [int(m.group(1)) for l in chunk_lines for m in YEARS_RE.finditer(l)]
        return min(vals) if vals else None
    crit.min_years_experience = years_in(required_lines) or years_in(lines)

    # Education: the lowest level named in the required lines is the minimum bar
    # ("Bachelor's or Master's" -> bachelor); the highest level named in a
    # "plus/preferred" line is the preferred level.
    req_levels = [lv for l in required_lines for lv in _edu_levels(l)]
    if req_levels:
        crit.min_education = min(req_levels)[1]
    pref_levels = [lv for l in preferred_lines for lv in _edu_levels(l)]
    if pref_levels:
        crit.preferred_education = max(pref_levels)[1]

    if not crit.required_skills:
        crit.warnings.append("no required skills matched; extend SKILL_VOCAB in resume_parser.py")
    if crit.min_years_experience is None:
        crit.warnings.append("no minimum years of experience found")
    return crit


if __name__ == "__main__":
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    src = Path(sys.argv[1])
    if not src.exists():
        sys.exit(f"Path not found: {src.resolve()}")
    payload = json.dumps(asdict(parse_jd(src.read_text(encoding="utf-8", errors="ignore"))), indent=2)
    if len(sys.argv) > 2:
        Path(sys.argv[2]).write_text(payload, encoding="utf-8")
        print(f"Wrote criteria to {sys.argv[2]}")
    else:
        print(payload)
