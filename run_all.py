"""
One-command runner for the Resume Screening System.

Runs every step in order: parse resumes -> score and rank -> HTML report -> fairness check.

Usage:
  python run_all.py resume data_scientist.txt
  python run_all.py resume data_scientist.txt --out results
  python run_all.py resume data_scientist.txt --groups groups.csv --reveal

  resume              folder with the PDF/DOCX resumes
  data_scientist.txt  the job description (.txt) or a saved jd.json
  --out FOLDER        where results go (default: results)
  --groups FILE       optional groups.csv for the fairness group audit
  --reveal            show file names instead of candidate IDs
  --semantic          give partial credit for related skills (needs: pip install sentence-transformers)
"""
from __future__ import annotations

import argparse
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent


def run(step: str, script: str, args: list[str], cwd: Path) -> None:
    print(f"\n=== {step} ===")
    result = subprocess.run([sys.executable, str(HERE / script), *args], cwd=cwd)
    if result.returncode != 0:
        sys.exit(f"\nStopped: '{step}' failed (see the error above).")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("resumes", help="folder of resumes")
    ap.add_argument("jd", help="job description .txt or jd.json")
    ap.add_argument("--out", default="results")
    ap.add_argument("--groups")
    ap.add_argument("--reveal", action="store_true")
    ap.add_argument("--semantic", action="store_true")
    a = ap.parse_args()

    resumes, jd = Path(a.resumes).resolve(), Path(a.jd).resolve()
    for p, what in ((resumes, "Resume folder"), (jd, "Job description")):
        if not p.exists():
            sys.exit(f"{what} not found: {p}")
    if not resumes.is_dir():
        sys.exit(f"Expected a folder of resumes, got a file: {resumes}")
    out = Path(a.out).resolve()
    out.mkdir(parents=True, exist_ok=True)
    groups = str(Path(a.groups).resolve()) if a.groups else None
    reveal = ["--reveal"] if a.reveal else []
    semantic = ["--semantic"] if a.semantic else []

    run("1/4 Parsing resumes", "resume_parser.py", [str(resumes), "out.json"], out)
    run("2/4 Scoring and ranking", "score_resumes.py", ["out.json", str(jd), "ranked.csv", *reveal, *semantic], out)
    run("3/4 Building report", "make_report.py", ["ranked.json", str(jd), "report.html", *reveal], out)
    run("4/4 Fairness check", "fairness_check.py", ["out.json", str(jd), *([groups] if groups else []), *semantic], out)

    print(f"\nDone. Results are in: {out}")
    print("  report.html          open in your browser")
    print("  ranked.csv           open in Excel")
    print("  id_map.json          candidate ID -> file (for the final reviewer)")
    print("  fairness_report.json fairness check results")


if __name__ == "__main__":
    main()