"""
Resume parser (Step 1 of the Resume Screening System).

Extracts raw text from PDF / DOCX / TXT resumes, then pulls out structured
fields: contact info, sections, skills, education, experience.

Install:  pip install pdfplumber python-docx
Usage:    python resume_parser.py resume.pdf            # prints JSON
          python resume_parser.py resumes_dir/ out.json # parses a folder
"""
from __future__ import annotations

import json
import re
import sys
from dataclasses import dataclass, field, asdict
from pathlib import Path

# ---------------------------------------------------------------- extraction

def extract_text(path: Path) -> str:
    suffix = path.suffix.lower()
    if suffix == ".pdf":
        return _extract_pdf(path)
    if suffix == ".docx":
        return _extract_docx(path)
    if suffix in {".txt", ".md"}:
        return path.read_text(encoding="utf-8", errors="ignore")
    raise ValueError(f"Unsupported file type: {suffix}")


def _extract_pdf(path: Path) -> str:
    import pdfplumber

    pages = []
    with pdfplumber.open(path) as pdf:
        for page in pdf.pages:
            pages.append(page.extract_text() or "")
    text = "\n".join(pages)
    if len(text.strip()) < 50:
        # Likely a scanned image PDF; needs OCR (pytesseract) - flag it.
        raise ValueError(f"{path.name}: no extractable text (scanned PDF? needs OCR)")
    return text


def _extract_docx(path: Path) -> str:
    import docx

    d = docx.Document(path)
    parts = [p.text for p in d.paragraphs]
    # Resumes often put content in tables (two-column layouts).
    for table in d.tables:
        for row in table.rows:
            for cell in row.cells:
                parts.append(cell.text)
    return "\n".join(parts)


def clean_text(text: str) -> str:
    text = text.replace("\u2022", "-").replace("\u2013", "-").replace("\u2014", "-")
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()

# ------------------------------------------------------------------ sections

SECTION_ALIASES = {
    "summary": ["summary", "profile", "objective", "about me", "professional summary"],
    "experience": ["experience", "work experience", "professional experience",
                   "employment history", "work history", "internships"],
    "education": ["education", "academic background", "qualifications", "academics"],
    "skills": ["skills", "technical skills", "core competencies", "key skills",
               "technologies", "tools"],
    "projects": ["projects", "personal projects", "academic projects"],
    "certifications": ["certifications", "certificates", "licenses", "courses"],
    "publications": ["publications", "research", "papers"],
    "awards": ["awards", "achievements", "honors", "honours"],
}
_HEADER_LOOKUP = {a: k for k, v in SECTION_ALIASES.items() for a in v}


def split_sections(text: str) -> dict[str, str]:
    """Split on lines that look like section headers."""
    sections: dict[str, list[str]] = {"header": []}
    current = "header"
    for line in text.splitlines():
        key = line.strip().strip(":").lower()
        if key in _HEADER_LOOKUP and len(line.strip()) < 40:
            current = _HEADER_LOOKUP[key]
            sections.setdefault(current, [])
            continue
        sections[current].append(line)
    return {k: "\n".join(v).strip() for k, v in sections.items() if "".join(v).strip()}

# ------------------------------------------------------------------- fields

EMAIL_RE = re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+")
PHONE_RE = re.compile(r"(?:\+?\d{1,3}[\s-]?)?(?:\(?\d{2,5}\)?[\s-]?)?\d{3,5}[\s-]?\d{4,5}")
LINKEDIN_RE = re.compile(r"(?:https?://)?(?:www\.)?linkedin\.com/in/[\w-]+", re.I)
GITHUB_RE = re.compile(r"(?:https?://)?(?:www\.)?github\.com/[\w-]+", re.I)

# Extend this list for your target roles; later steps can use a taxonomy/ESCO.
SKILL_VOCAB = [
    "python", "java", "javascript", "typescript", "c++", "c#", "go", "rust", "sql",
    "r", "matlab", "scala", "kotlin", "swift", "bash",
    "react", "angular", "vue", "node.js", "django", "flask", "fastapi", "spring",
    "pandas", "numpy", "scikit-learn", "tensorflow", "pytorch", "keras",
    "machine learning", "deep learning", "nlp", "computer vision",
    "data analysis", "data engineering", "etl", "statistics",
    "aws", "azure", "gcp", "docker", "kubernetes", "terraform", "ci/cd", "git",
    "postgresql", "mysql", "mongodb", "redis", "spark", "hadoop", "kafka", "airflow",
    "tableau", "power bi", "excel", "linux", "rest api", "graphql",
    "agile", "scrum", "project management", "communication", "leadership",
]

DEGREE_RE = re.compile(
    r"\b(ph\.?d|doctorate|m\.?tech|m\.?sc|m\.?s\b|mba|master'?s?|b\.?tech|b\.?e\b|"
    r"b\.?sc|b\.?s\b|bachelor'?s?|b\.?com|m\.?com|bca|mca|diploma)\b", re.I)
YEAR_RE = re.compile(r"\b(19|20)\d{2}\b")
DATE_RANGE_RE = re.compile(
    r"((?:jan|feb|mar|apr|may|jun|jul|aug|sep|sept|oct|nov|dec)[a-z]*\.?\s*\d{4}|\d{1,2}/\d{4}|\b(?:19|20)\d{2})"
    r"\s*(?:-|to)\s*"
    r"((?:jan|feb|mar|apr|may|jun|jul|aug|sep|sept|oct|nov|dec)[a-z]*\.?\s*\d{4}|\d{1,2}/\d{4}|\b(?:19|20)\d{2}|present|current|ongoing|now)",
    re.I)
_MONTHS = {m: i for i, m in enumerate(
    ["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"], 1)}


def extract_contact(text: str) -> dict:
    head = "\n".join(text.splitlines()[:15])  # contact info lives at the top
    email = EMAIL_RE.search(text)
    phone = next((m.group().strip() for m in PHONE_RE.finditer(head)
                  if len(re.sub(r"\D", "", m.group())) >= 10), None)
    linkedin = LINKEDIN_RE.search(text)
    github = GITHUB_RE.search(text)
    # Name is kept for display only; strip it before scoring (fairness step).
    name = next((l.strip() for l in text.splitlines()
                 if l.strip() and not EMAIL_RE.search(l) and not re.search(r"\d", l)
                 and 1 < len(l.split()) <= 4), None)
    return {
        "name": name,
        "email": email.group() if email else None,
        "phone": phone,
        "linkedin": linkedin.group() if linkedin else None,
        "github": github.group() if github else None,
    }


def extract_skills(text: str) -> list[str]:
    lowered = text.lower()
    found = []
    for skill in SKILL_VOCAB:
        pattern = r"(?<![\w+#.])" + re.escape(skill) + r"(?![\w+#])"
        if re.search(pattern, lowered):
            found.append(skill)
    return found


def extract_education(section_text: str) -> list[dict]:
    entries = []
    for line in section_text.splitlines():
        if DEGREE_RE.search(line):
            years = [m.group() for m in YEAR_RE.finditer(line)]
            entries.append({"line": line.strip(), "years": years})
    return entries


def _to_ym(token: str, is_end: bool) -> tuple[int, int] | None:
    from datetime import date
    t = token.lower().strip()
    if t in {"present", "current", "ongoing", "now"}:
        today = date.today()
        return today.year, today.month
    m = re.match(r"([a-z]+)\.?\s*(\d{4})", t)
    if m and m.group(1)[:3] in _MONTHS:
        return int(m.group(2)), _MONTHS[m.group(1)[:3]]
    m = re.match(r"(\d{1,2})/(\d{4})", t)
    if m:
        return int(m.group(2)), int(m.group(1))
    m = re.match(r"(\d{4})$", t)
    if m:
        return int(m.group(1)), 12 if is_end else 1
    return None


def extract_experience(section_text: str) -> dict:
    """Find date ranges and estimate total months (overlaps are merged)."""
    spans = []
    for m in DATE_RANGE_RE.finditer(section_text):
        start, end = _to_ym(m.group(1), False), _to_ym(m.group(2), True)
        if start and end:
            s, e = start[0] * 12 + start[1], end[0] * 12 + end[1]
            if e >= s:
                spans.append((s, e))
    spans.sort()
    merged: list[list[int]] = []
    for s, e in spans:
        if merged and s <= merged[-1][1]:
            merged[-1][1] = max(merged[-1][1], e)
        else:
            merged.append([s, e])
    months = sum(e - s for s, e in merged)
    # Career span (first start to last end) and the gaps in between. Used only by the
    # fairness check, to show how much a career break lowers someone's counted experience.
    span = (merged[-1][1] - merged[0][0]) if merged else 0
    return {
        "date_ranges_found": len(spans),
        "total_months": months,
        "total_years": round(months / 12, 1),
        "span_months": span,
        "span_years": round(span / 12, 1),
        "gap_months": span - months,
        "raw": section_text,
    }

# --------------------------------------------------------------------- model

@dataclass
class ParsedResume:
    file: str
    contact: dict = field(default_factory=dict)
    skills: list[str] = field(default_factory=list)
    education: list[dict] = field(default_factory=list)
    experience: dict = field(default_factory=dict)
    sections: dict[str, str] = field(default_factory=dict)
    warnings: list[str] = field(default_factory=list)


def parse_resume(path: str | Path) -> ParsedResume:
    path = Path(path)
    text = clean_text(extract_text(path))
    sections = split_sections(text)
    result = ParsedResume(file=path.name, sections=sections)

    result.contact = extract_contact(text)
    # Skills: prefer the skills section, but also scan experience/projects.
    skill_source = "\n".join(sections.get(k, "") for k in
                             ("skills", "experience", "projects", "summary")) or text
    result.skills = extract_skills(skill_source)
    result.education = extract_education(sections.get("education", ""))
    result.experience = extract_experience(sections.get("experience", ""))

    if "experience" not in sections:
        result.warnings.append("no experience section detected")
    if "education" not in sections:
        result.warnings.append("no education section detected")
    if not result.skills:
        result.warnings.append("no known skills matched; extend SKILL_VOCAB")
    return result


def parse_folder(folder: str | Path) -> list[ParsedResume]:
    results = []
    for p in sorted(Path(folder).iterdir()):
        if p.suffix.lower() in {".pdf", ".docx", ".txt", ".md"}:
            try:
                results.append(parse_resume(p))
            except Exception as exc:  # keep going; report per-file failures
                results.append(ParsedResume(file=p.name, warnings=[f"failed: {exc}"]))
    return results


if __name__ == "__main__":
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    target = Path(sys.argv[1])
    if not target.exists():
        sys.exit(f"Path not found: {target.resolve()}\n"
                 "Pass a real resume file or a folder that exists.")
    out = parse_folder(target) if target.is_dir() else [parse_resume(target)]
    payload = json.dumps([asdict(r) for r in out], indent=2, ensure_ascii=False)
    if len(sys.argv) > 2:
        Path(sys.argv[2]).write_text(payload, encoding="utf-8")
        print(f"Wrote {len(out)} parsed resume(s) to {sys.argv[2]}")
    else:
        print(payload)