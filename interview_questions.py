"""
Interview question generation for the Resume Screening System.

Builds a tailored question set for each candidate from the screening results:
questions that verify their matched skills, explore the required skills their resume
does not show, and match their experience level. Works offline (no API needed).

Usage:
  python interview_questions.py ranked.json data_scientist.txt
  python interview_questions.py ranked.json data_scientist.txt --reveal --out questions.md
  python interview_questions.py ranked.json data_scientist.txt --candidate C01

Good practice: ask every candidate the "Core questions" so interviews stay comparable,
and keep every question tied to the job. Never ask about age, family, health, religion,
or other personal matters.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

# skill -> (main question, follow-up)
SKILL_QUESTIONS: dict[str, tuple[str, str]] = {
    "python": ("Describe a Python project you are proud of. How did you structure the code and test it?",
               "How do you manage dependencies and keep a codebase maintainable as it grows?"),
    "java": ("Tell me about a Java application you built. How did you handle concurrency and error handling?",
             "How would you diagnose a memory leak in a running Java service?"),
    "javascript": ("Explain how asynchronous code works in JavaScript, and when you have used promises or async/await.",
                   "How do you track down a bug that only appears in production?"),
    "typescript": ("What does TypeScript give you over plain JavaScript, and where has it caught real bugs for you?",
                   "How do you type data coming from an API you do not control?"),
    "c++": ("Describe a C++ component you worked on. How did you manage memory and resources?",
            "When would you choose a smart pointer over a raw pointer, and why?"),
    "c#": ("Tell me about a C# project you built. Which parts of the .NET ecosystem did you rely on?",
           "How do you decide between synchronous and asynchronous code in a service?"),
    "go": ("Describe a Go service you wrote. How did you use goroutines and channels?",
           "How do you avoid race conditions in concurrent Go code?"),
    "rust": ("What problem did you solve with Rust, and how did ownership and borrowing shape your design?",
             "Where did the borrow checker slow you down, and how did you work around it?"),
    "sql": ("Walk me through a complex SQL query you wrote. What made it complex, and how did you check it was correct?",
            "How would you speed up a query that has become slow on a large table?"),
    "r": ("What analyses have you done in R, and which packages did you rely on?",
          "How do you make an R analysis reproducible for someone else?"),
    "matlab": ("Describe a MATLAB project, including the data and the outcome.",
               "How would you move a MATLAB analysis into a production workflow?"),
    "scala": ("Describe how you have used Scala, and what you like or dislike about its functional features.",
              "How have you used Scala with Spark or other data tools?"),
    "kotlin": ("Tell me about a Kotlin project. How did you use its features, such as null safety or coroutines?",
               "How do you structure an Android or backend Kotlin codebase for testing?"),
    "swift": ("Describe an iOS app or feature you built in Swift. How did you handle state and data flow?",
              "How do you track down performance problems in a Swift app?"),
    "bash": ("Describe a shell script you wrote to automate something. How did you make it safe to re-run?",
             "How do you handle errors and unexpected input in shell scripts?"),
    "react": ("Describe a React application you built. How did you manage state and avoid unnecessary re-renders?",
              "When would you choose context, a state library, or server state tooling?"),
    "angular": ("Tell me about an Angular project. How did you organise modules, services and state?",
                "How do you keep a large Angular application fast?"),
    "vue": ("Describe a Vue project you worked on. How did you share state between components?",
            "How do you decide when to split a component?"),
    "node.js": ("Describe a Node.js service you built. How did you handle load and errors?",
                "How do you stop one slow operation from blocking the event loop?"),
    "django": ("Walk me through a Django application you built. How did you design the models and handle migrations?",
               "How would you find and fix an N+1 query problem?"),
    "flask": ("Describe a Flask application you built. How did you structure it as it grew?",
              "How did you handle configuration, testing and deployment?"),
    "fastapi": ("Tell me about an API you built with FastAPI. How did you validate input and document it?",
                "How did you handle authentication and background tasks?"),
    "spring": ("Describe a Spring or Spring Boot service you built. How did you manage configuration and dependencies?",
               "How would you troubleshoot slow startup or a failing bean?"),
    "pandas": ("Describe a data-cleaning task you did with pandas. What problems did the data have?",
               "How do you handle a dataset too large for memory?"),
    "numpy": ("Where have you used NumPy, and how did vectorising your code change its performance?",
              "How do you avoid common pitfalls like unintended array copies or broadcasting errors?"),
    "scikit-learn": ("Walk me through a model you built with scikit-learn, from raw data to evaluation.",
                     "How did you prevent data leakage and choose between candidate models?"),
    "tensorflow": ("Describe a model you built in TensorFlow. How did you train, monitor and tune it?",
                   "How did you move that model from a notebook to something others could use?"),
    "pytorch": ("Tell me about a PyTorch model you built. How did you structure training and validation?",
                "How do you debug a model that is not learning?"),
    "keras": ("Describe a Keras model you built and the problem it solved.",
              "How did you decide on the architecture and training settings?"),
    "machine learning": ("Take me through an end-to-end machine learning project. How did you frame the problem and measure success?",
                         "How did you decide the model was good enough to use?"),
    "deep learning": ("Describe a deep learning project. Why did you choose that approach over simpler ones?",
                      "How did you deal with limited data or long training times?"),
    "nlp": ("Describe an NLP problem you worked on. How did you represent the text, and what model did you use?",
            "How did you evaluate quality when there was no single right answer?"),
    "computer vision": ("Tell me about a computer vision project. How did you collect, label and augment the images?",
                        "How did you check that the model worked on images unlike your training set?"),
    "data analysis": ("Describe an analysis that changed a decision. How did you go from raw data to a recommendation?",
                      "How did you check your result was not caused by bad data?"),
    "data engineering": ("Describe a data pipeline you built. How did you make it reliable and observable?",
                         "How did you handle late, duplicate or malformed data?"),
    "etl": ("Walk me through an ETL process you designed. What were the sources, transforms and targets?",
            "How did you test it and recover from a failed run?"),
    "statistics": ("Explain a statistical method you used on real data and why it was the right choice.",
                   "How do you explain uncertainty or a confidence interval to a non-technical audience?"),
    "aws": ("Which AWS services have you used in production, and how did you decide on them?",
            "How did you handle security, cost and monitoring?"),
    "azure": ("Describe a workload you ran on Azure. Which services did you pick and why?",
              "How did you handle access control and cost?"),
    "gcp": ("Describe a project on Google Cloud. Which services did you use?",
            "How did you monitor it and control its cost?"),
    "docker": ("How have you used Docker in your workflow? Walk me through a Dockerfile you wrote.",
               "How do you keep images small and secure?"),
    "kubernetes": ("Describe how you deployed and operated an application on Kubernetes.",
                   "How would you debug a pod that keeps restarting?"),
    "terraform": ("Describe infrastructure you managed with Terraform. How did you organise state and modules?",
                  "How do you review and safely apply infrastructure changes in a team?"),
    "ci/cd": ("Describe a CI/CD pipeline you built or improved. What did it check and deploy?",
              "How did you handle a deployment that went wrong?"),
    "git": ("How do you use Git in a team? Describe your branching and review approach.",
            "Tell me about a hard merge conflict and how you resolved it."),
    "postgresql": ("Describe a PostgreSQL database you designed or tuned. What were the key decisions?",
                   "How do you read a query plan and decide on an index?"),
    "mysql": ("Describe a MySQL database you worked with and any performance problems you solved.",
              "How did you handle schema changes with no downtime?"),
    "mongodb": ("Describe a MongoDB data model you designed. Why a document store rather than relational?",
                "How did you handle indexing and growth?"),
    "redis": ("How have you used Redis, for example for caching or queues?",
              "How do you keep cached data consistent with the source of truth?"),
    "spark": ("Describe a Spark job you built. How did you handle large data and tune its performance?",
              "How would you diagnose data skew in a Spark job?"),
    "hadoop": ("Describe how you have used the Hadoop ecosystem and what you moved away from, if anything.",
               "How did you decide where data should live and how it should be partitioned?"),
    "kafka": ("Describe a system where you used Kafka. How did you design topics and consumers?",
              "How did you handle ordering, retries and duplicate messages?"),
    "airflow": ("Describe a workflow you scheduled with Airflow. How did you handle failures and retries?",
                "How did you keep DAGs maintainable as the number of jobs grew?"),
    "tableau": ("Describe a dashboard you built in Tableau. Who used it, and what decisions did it support?",
                "How did you decide what to leave out?"),
    "power bi": ("Describe a Power BI report you built. How did you model the data behind it?",
                 "How did you check the numbers were right before sharing?"),
    "excel": ("Describe the most complex Excel model you built. What made it reliable?",
              "When would you stop using Excel and move to another tool?"),
    "linux": ("What Linux tasks do you handle day to day? Describe a problem you diagnosed on a server.",
              "How would you find out why a server is suddenly slow?"),
    "rest api": ("Describe a REST API you designed. How did you handle versioning, errors and authentication?",
                 "How do you decide what belongs in a single endpoint?"),
    "graphql": ("When have you used GraphQL, and what did it improve compared with REST?",
                "How do you prevent expensive queries from overloading the backend?"),
    "agile": ("How has your team practised Agile? Describe what worked and what you changed.",
              "How do you handle requirements that change mid-sprint?"),
    "scrum": ("Describe your role in a Scrum team. Which ceremonies add the most value, and which the least?",
              "How do you handle work that does not fit in a sprint?"),
    "project management": ("Tell me about a project you led from planning to delivery. What went wrong and how did you respond?",
                           "How do you keep stakeholders informed when a deadline is at risk?"),
    "communication": ("Tell me about a time you had to explain a complex technical result to a non-technical audience. What was the outcome?",
                      "How do you handle a disagreement with a colleague about an approach?"),
    "leadership": ("Describe a time you led others without formal authority. What did you do and what was the result?",
                   "How do you help a struggling teammate?"),
}
SOFT_SKILLS = {"communication", "leadership", "project management", "agile", "scrum"}

CORE_QUESTIONS = [
    "Walk me through the work in your background that is most relevant to this role, and what you personally contributed.",
    "Tell me about a hard problem you solved at work. How did you approach it, and what would you do differently?",
    "What would you want to accomplish in your first 90 days in this role?",
]


def _bank(skill: str) -> tuple[str, str]:
    if skill in SKILL_QUESTIONS:
        return SKILL_QUESTIONS[skill]
    return (f"Tell me about a project where you used {skill}. What was your role and what was the result?",
            f"What did you find hardest about {skill}, and how did you deal with it?")


def level_of(years: float) -> str:
    return "junior" if years < 2 else ("mid-level" if years < 6 else "senior")


def generate(cand: dict, crit: dict) -> dict:
    """cand: one entry from ranked.json. crit: job criteria (dict or JobCriteria)."""
    if not isinstance(crit, dict):
        crit = crit.__dict__
    years = cand.get("years", 0) or 0
    level = level_of(years)
    sections: dict[str, list[dict]] = {}

    def add(section, q, follow=None, why=None):
        sections.setdefault(section, []).append({"question": q, "follow_up": follow, "why": why})

    # core questions: same for every candidate
    for q in CORE_QUESTIONS:
        add("Core questions (ask every candidate)", q)
    req = crit.get("required_skills", [])
    tech_req = [s for s in req if s not in SOFT_SKILLS]
    if tech_req:
        add("Core questions (ask every candidate)",
            f"Here is a small scenario for this role: describe how you would approach a task that needs "
            f"{' and '.join(tech_req[:2])}. What would you check first?")

    # verify strengths
    strengths = [s for s in cand.get("matched_required", []) if s not in SOFT_SKILLS][:3]
    for s in strengths:
        q, f = _bank(s)
        add("Verify strengths (skills on the resume)", q, f, f"Resume shows {s}; confirm real depth.")

    # explore gaps
    for s in cand.get("missing_required", [])[:4]:
        if s in SOFT_SKILLS:
            q, f = _bank(s)
            add("Explore gaps (required skills not on the resume)", q, f,
                f"{s} is required but not visible on the resume.")
        else:
            add("Explore gaps (required skills not on the resume)",
                f"This role needs {s}, which the resume does not mention. What related experience do you have, "
                f"and how would you get productive with it quickly?",
                _bank(s)[0], f"{s} is required but not visible on the resume.")

    # preferred strengths
    for s in cand.get("matched_preferred", [])[:2]:
        q, f = _bank(s)
        add("Bonus skills (preferred)", q, f, f"Resume shows preferred skill {s}.")

    # soft skills
    soft = [s for s in cand.get("matched_required", []) if s in SOFT_SKILLS][:2]
    for s in soft:
        q, f = _bank(s)
        add("Behavioural (use the STAR format)", q, f)

    # level-appropriate
    need = crit.get("min_years_experience")
    if level == "junior":
        add("Experience level", "Which technical area have you learned fastest, and how did you go about learning it?",
            "Tell me about feedback you received on your work and what you changed.")
    elif level == "mid-level":
        add("Experience level", "Describe a technical decision you owned. What options did you weigh, and how did it turn out?")
    else:
        add("Experience level", "Describe a system or project where you made key design decisions. What trade-offs did you accept?",
            "How have you helped other people on your team grow?")
    if need and years < need:
        add("Experience level",
            f"This role is typically filled by someone with about {need} years of experience. "
            f"What have you done that shows you can work at that level?")

    return {"level": level, "sections": sections}


def to_markdown(label: str, title: str, qs: dict) -> str:
    lines = [f"## {label}: interview questions for {title}", "",
             f"*Experience level used to tailor questions: {qs['level']}*", ""]
    for section, items in qs["sections"].items():
        lines += [f"### {section}", ""]
        for i, it in enumerate(items, 1):
            lines.append(f"{i}. {it['question']}")
            if it.get("follow_up"):
                lines.append(f"   - Follow-up: {it['follow_up']}")
            if it.get("why"):
                lines.append(f"   - Why asked: {it['why']}")
        lines.append("")
    lines += ["---", "*Keep questions job-related. Do not ask about age, family, health, religion or other personal matters. "
              "Score every candidate against the same criteria.*", ""]
    return "\n".join(lines)


def build_all(ranked: list[dict], crit: dict, reveal: bool = False, only: str | None = None) -> str:
    title = crit.get("title") or "the role"
    label = (lambda r: r["file"]) if reveal else (lambda r: r["candidate_id"])
    parts = []
    for r in ranked:
        if only and only.lower() not in {r["candidate_id"].lower(), (r["file"] or "").lower()}:
            continue
        parts.append(to_markdown(label(r), title, generate(r, crit)))
    return "\n".join(parts)


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description="Generate tailored interview questions.")
    ap.add_argument("ranked"); ap.add_argument("jd")
    ap.add_argument("--out", default="interview_questions.md")
    ap.add_argument("--candidate", help="only this candidate ID (for example C01)")
    ap.add_argument("--reveal", action="store_true", help="use file names instead of IDs")
    a = ap.parse_args()
    from score_resumes import load_criteria
    rp = Path(a.ranked)
    if not rp.exists():
        sys.exit(f"Path not found: {rp.resolve()}")
    ranked = json.loads(rp.read_text(encoding="utf-8"))
    crit = load_criteria(a.jd).__dict__
    text = build_all(ranked, crit, a.reveal, a.candidate)
    if not text:
        sys.exit("No matching candidate found.")
    Path(a.out).write_text(text, encoding="utf-8")
    print(f"Saved {a.out}")
