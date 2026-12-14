# Resume Screening System

Screens a batch of resumes against a job description and produces a ranked shortlist with the
reasons behind every score. It runs entirely on your own computer.

It is a **screening aid, not a decision maker**. A person must read the resumes of every
candidate, shortlisted or not, before any hiring decision is made.

## What it does

| Feature | How |
|---|---|
| Reads PDF, DOCX and TXT resumes | `resume_parser.py` extracts contact details, skills, education and years of experience |
| Reads a job description | `jd_parser.py` separates required skills, preferred skills, minimum years and education |
| Scores and ranks candidates | `score_resumes.py` gives a 0 to 100 score and a status for each candidate |
| Bulk screening | A whole folder, or up to 200 uploaded files per run in the app |
| Ranking dashboard | `app_streamlit.py`: filters, charts, skills matrix, candidate details |
| Interview questions | `interview_questions.py`: questions tailored to each candidate's strengths and gaps |
| Reports | `make_report.py` (HTML) and `pdf_report.py` (PDF) |
| Fairness checks | `fairness_check.py`: blind-scoring test, personal-details scan, career-break check, optional group audit |
| Related-skill matching | `semantic.py`: partial credit for closely related skills using a sentence-embedding model |

## Setup

1. Install Python 3.10 or newer.
2. In a terminal, from the project folder (Windows Command Prompt shown):

```
python -m venv venv
venv\Scripts\activate
pip install -r requirements.txt
```

Related-skill matching is optional and needs a large extra install (it includes PyTorch):

```
pip install -r requirements-semantic.txt
```

## Quick start

**Web app (easiest)**
```
streamlit run app_streamlit.py
```
Upload resumes, paste a job description (first line is the job title, then headings such as
"Requirements" and "Nice to have"), and click **Screen resumes**. Uploaded files are written to a
temporary folder that is deleted as soon as screening finishes.

**One command**
```
python run_all.py resume data_scientist.txt
```
`resume` is a folder of resumes and `data_scientist.txt` is the job description. Results go to a
`results` folder. Options: `--out FOLDER`, `--reveal` (show file names instead of candidate IDs),
`--groups groups.csv` (group audit), `--semantic` (related-skill matching).

**Individual steps**
```
python resume_parser.py resume out.json
python score_resumes.py out.json data_scientist.txt
python make_report.py ranked.json data_scientist.txt
python pdf_report.py ranked.json data_scientist.txt --fairness fairness_report.json
python fairness_check.py out.json data_scientist.txt
python interview_questions.py ranked.json data_scientist.txt
```

## Output files

| File | Contents |
|---|---|
| `report.html` | Shortlist report to open in a browser |
| `report.pdf` | The same report as a PDF (from `pdf_report.py` or the app) |
| `ranked.csv` / `ranked.json` | Scores, status, matched and missing skills, explanation per candidate |
| `id_map.json` | Candidate ID (C01, C02...) to file name, for the final reviewer |
| `fairness_report.json` | Results of the fairness checks |
| `interview_questions.md` | Tailored questions per candidate |

## How scoring works

Each candidate gets 0 to 100 points, using skills, years of experience and education level only:

| Part | Points | Rule |
|---|---|---|
| Required skills | 50 | share of required skills on the resume |
| Experience | 20 | full marks at the minimum years, proportional below, scaled by required-skill fit |
| Education | 15 | meets the minimum level, with a bonus for the preferred level |
| Preferred skills | 15 | share of preferred skills on the resume |

**Status**
- `not_shortlisted`: matches under 40% of required skills
- `review`: enough skills, but below the minimum years of experience
- `shortlisted`: everything else

Ranking is ordered by status first (shortlisted, review, not shortlisted), then by score.
The weights and the 40% cutoff are constants at the top of `score_resumes.py`.

## Fairness design

- Name, email, phone and links are never read by the scoring function. Candidates are shown as
  C01, C02... unless you pass `--reveal`.
- `fairness_check.py` proves this by swapping identities between resumes and redacting text, then
  confirming no score changes.
- It lists resumes that contain age, gender, marital status and similar details (ignored by
  scoring), so you can hide them from reviewers.
- Experience counts months actually worked, so **career breaks lower the experience score**. The
  check lists who is affected. Set `EXPERIENCE_COUNTS_GAPS = True` in `score_resumes.py` to stop
  penalising gaps.
- The group audit compares shortlist rates between groups using the four-fifths (80%) rule of
  thumb. It needs a `groups.csv` (`candidate,group`) that you supply. Small groups give unreliable
  rates.
- Interview questions are job-related and every candidate gets the same core questions.

## Related-skill matching (optional)

With `--semantic` (or the sidebar checkbox), a candidate who lacks a required skill but has a
closely related one earns partial credit, never more than half a skill. Only skill names, via short
fixed descriptions, are embedded, never resume text.

- Install it with `pip install -r requirements-semantic.txt`; the first run downloads a ~90 MB model, then it works offline.
- It credits sibling tools well (for example TensorFlow and PyTorch, SQL and MySQL, AWS and GCP).
- It does **not** link a concept to a tool (for example machine learning and scikit-learn).
- Credit only applies within a skill family (languages, web, ML, data, cloud, soft skills).
- The thresholds were set from one job description. After changing the job, the model or the skill
  descriptions, run `python semantic.py your_job.txt` to see the similarities and adjust
  `LOW`, `HIGH` and `MAX_CREDIT` in `semantic.py`.

## Customising

- **Skills:** add skills to `SKILL_VOCAB` in `resume_parser.py`. For semantic matching also add a
  description in `DESCRIPTIONS` and a family in `FAMILIES` in `semantic.py`, and a question pair
  in `SKILL_QUESTIONS` in `interview_questions.py`.
- **Job descriptions:** save as `.txt` with the title on the first line and headings such as
  "Requirements" and "Nice to have". Skills mentioned only under "Responsibilities" are treated as
  context, not requirements.

## Deploying online

The app is designed to run locally so that resumes never leave your computer. If you put it on a
server (for example Streamlit Community Cloud), set the environment variable `SCREENR_HOSTED=1`
(on Community Cloud: app Settings, Secrets, `SCREENR_HOSTED = "1"`). The app then shows a "Hosted
demo" notice instead of "Local mode". Use sample resumes only. Real resumes are personal data, and
a public app has no login. Related-skill matching is not installed on a default deployment because
of its size.

## Known limits

- Skills are matched by exact keyword from a fixed list, unless `--semantic` is on.
- Experience years are total years across all jobs, not years in a relevant role.
- Scanned (image-only) PDFs are not read; they are flagged as unreadable and scored with no skills.
  Unusual layouts, such as heavy multi-column PDFs, can scramble section detection.
- Soft skills such as "communication" count as required skills when the job description lists them.
- It has been tested on six generated sample resumes and one sample job description. It has not
  been validated on real hiring data.
- Automated screening of job applicants may be regulated where you operate (some places require
  bias audits or candidate notice). Check the rules that apply to you before using it for real
  hiring.

## Troubleshooting

| Message | Fix |
|---|---|
| `Path not found: ...` | The file or folder is not where the command looks. Use `dir` to list the current folder and check the spelling. |
| `ModuleNotFoundError` | Activate the venv (`venv\Scripts\activate`) and run `pip install -r requirements.txt`. |
| `Related-skill matching needs the sentence-transformers package` | `pip install -r requirements-semantic.txt` (first run also needs internet). |
| A resume scores 0 skills | It may be a scanned PDF, or use skills outside the vocabulary. Check `warnings` in `out.json`. |
| `streamlit` is not recognised | Use `python -m streamlit run app_streamlit.py`. |

## Project files

```
resume_parser.py        read resumes into structured data
jd_parser.py            read a job description into criteria
score_resumes.py        scoring, status and ranking
semantic.py             optional related-skill matching
make_report.py          HTML report
pdf_report.py           PDF report
fairness_check.py       fairness checks
interview_questions.py  tailored interview questions
run_all.py              runs the whole pipeline in one command
app_streamlit.py        web app (Streamlit)
app.py                  older Flask web app, optional; the Streamlit app replaces it
requirements.txt        dependencies (core)
requirements-semantic.txt  extra dependencies for related-skill matching
```