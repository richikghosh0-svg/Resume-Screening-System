"""
Semantic (related-skill) matching for the Resume Screening System.

Exact matching only credits a skill when the resume names it. This module also gives
PARTIAL credit when a candidate has a closely related skill, for example "machine learning"
when the job asks for "scikit-learn". Skills are compared with a small sentence-embedding
model that runs on your own computer; only skill names are embedded, never names, contact
details or free text from the resume.

Setup (once):   pip install sentence-transformers
                The first run downloads a ~90 MB model, then it works offline.

Tune / inspect: python semantic.py data_scientist.txt
                python semantic.py data_scientist.txt --names-only   (old behaviour, for comparison)
                Prints, for every skill in the job description, the most similar skills
                and the credit each would earn, so you can adjust LOW / HIGH / MAX_CREDIT.
Use in scoring: python score_resumes.py out.json data_scientist.txt --semantic
                python run_all.py resume data_scientist.txt --semantic
"""
from __future__ import annotations

import sys

MODEL_NAME = "all-MiniLM-L6-v2"

# Similarity below LOW earns nothing; at or above HIGH earns MAX_CREDIT. In between it scales.
# A related skill never counts as much as a skill the candidate actually lists.
# Set from real similarity scores of the Data Scientist job (all-MiniLM-L6-v2 with skill descriptions):
# true sibling tools scored 0.59 to 0.83 (sql~mysql 0.72, tensorflow~pytorch 0.83, aws~gcp 0.69,
# docker~kubernetes 0.62, spark~hadoop 0.70), while weak or doubtful pairs scored 0.54 and below
# (python~java 0.54, spark~airflow 0.53, scikit-learn~pandas 0.45). To re-check after changing the
# job, the model or the descriptions, run:  python semantic.py <job description>
LOW, HIGH, MAX_CREDIT = 0.55, 0.75, 0.5

# A related skill is only credited if it sits in the same family as the wanted skill. This stops
# noisy matches between unrelated areas (for example "python" earning credit for "git").
# Edit these lists if your roles need different groupings.
FAMILIES: dict[str, set[str]] = {
    "languages": {"python", "java", "javascript", "typescript", "c++", "c#", "go", "rust", "r", "matlab",
                  "scala", "kotlin", "swift", "bash"},
    "web": {"react", "angular", "vue", "node.js", "django", "flask", "fastapi", "spring", "rest api",
            "graphql", "javascript", "typescript"},
    "ml": {"pandas", "numpy", "scikit-learn", "tensorflow", "pytorch", "keras", "machine learning",
           "deep learning", "nlp", "computer vision", "data analysis", "statistics"},
    "data": {"sql", "postgresql", "mysql", "mongodb", "redis", "spark", "hadoop", "kafka", "airflow",
             "data engineering", "etl", "tableau", "power bi", "excel", "data analysis", "pandas"},
    "cloud": {"aws", "azure", "gcp", "docker", "kubernetes", "terraform", "ci/cd", "git", "linux"},
    "soft": {"communication", "leadership", "project management", "agile", "scrum"},
}
SOFT_SKILLS = FAMILIES["soft"]
_AMBIGUOUS = {"r", "go", "c#", "c++", "c"}



# One short plain-English description per skill. The embedding model compares these descriptions
# instead of bare names, because short names like "scikit-learn" or "statistics" give it almost
# nothing to work with. Only these fixed descriptions are embedded, never anything from a resume.
DESCRIPTIONS: dict[str, str] = {
    "python": "Python, a general-purpose programming language used for scripting, data science and web backends",
    "java": "Java, an object-oriented programming language used for enterprise and backend software",
    "javascript": "JavaScript, the programming language of web browsers and web applications",
    "typescript": "TypeScript, a typed superset of JavaScript for building large web applications",
    "c++": "C++, a compiled programming language for high-performance and systems software",
    "c#": "C#, a programming language for Microsoft .NET applications",
    "go": "Go, a compiled programming language for backend services and concurrent systems",
    "rust": "Rust, a systems programming language focused on memory safety and performance",
    "r": "R, a programming language for statistics, data analysis and visualisation",
    "matlab": "MATLAB, a numerical computing environment for engineering and scientific analysis",
    "scala": "Scala, a programming language combining object-oriented and functional styles, common with Spark",
    "kotlin": "Kotlin, a programming language for Android apps and backend services",
    "swift": "Swift, a programming language for iOS and Apple platform apps",
    "bash": "Bash, a shell scripting language for automating tasks on Linux systems",
    "react": "React, a JavaScript library for building user interfaces",
    "angular": "Angular, a TypeScript framework for building web applications",
    "vue": "Vue, a JavaScript framework for building user interfaces",
    "node.js": "Node.js, a JavaScript runtime for building backend servers and APIs",
    "django": "Django, a Python web framework for building backend applications",
    "flask": "Flask, a lightweight Python web framework for building web apps and APIs",
    "fastapi": "FastAPI, a Python web framework for building fast APIs",
    "spring": "Spring, a Java framework for building backend services",
    "rest api": "REST APIs, web services that exchange data over HTTP",
    "graphql": "GraphQL, a query language for APIs that lets clients request exactly the data they need",
    "pandas": "pandas, a Python library for data manipulation and analysis with tables",
    "numpy": "NumPy, a Python library for numerical computing with arrays",
    "scikit-learn": "scikit-learn, a Python machine learning library for classification, regression, clustering and model evaluation",
    "tensorflow": "TensorFlow, a deep learning framework for building and training neural networks",
    "pytorch": "PyTorch, a deep learning framework for building and training neural networks",
    "keras": "Keras, a high-level deep learning library for building neural networks",
    "machine learning": "machine learning, building models that learn patterns from data to make predictions",
    "deep learning": "deep learning, training multi-layer neural networks on large amounts of data",
    "nlp": "natural language processing, using machine learning to work with text and language",
    "computer vision": "computer vision, using machine learning to understand images and video",
    "data analysis": "data analysis, exploring and summarising data to find insights and support decisions",
    "statistics": "statistics, using probability, hypothesis testing and regression to analyse data",
    "data engineering": "data engineering, building pipelines and systems that move and prepare data",
    "etl": "ETL, extracting, transforming and loading data between systems",
    "sql": "SQL, the query language for relational databases",
    "postgresql": "PostgreSQL, a relational database queried with SQL",
    "mysql": "MySQL, a relational database queried with SQL",
    "mongodb": "MongoDB, a document-oriented NoSQL database",
    "redis": "Redis, an in-memory key-value store used for caching",
    "spark": "Apache Spark, a distributed engine for processing large datasets",
    "hadoop": "Hadoop, a framework for distributed storage and processing of big data",
    "kafka": "Apache Kafka, a platform for streaming data between systems",
    "airflow": "Apache Airflow, a tool for scheduling and orchestrating data pipelines",
    "tableau": "Tableau, a business intelligence tool for dashboards and data visualisation",
    "power bi": "Power BI, a business intelligence tool for dashboards and reports",
    "excel": "Excel, spreadsheet software for calculations, analysis and reporting",
    "aws": "AWS, Amazon's cloud computing platform",
    "azure": "Azure, Microsoft's cloud computing platform",
    "gcp": "Google Cloud Platform, Google's cloud computing platform",
    "docker": "Docker, a tool for packaging applications into containers",
    "kubernetes": "Kubernetes, a system for deploying and managing containers at scale",
    "terraform": "Terraform, a tool for defining cloud infrastructure as code",
    "ci/cd": "CI/CD, automated pipelines that build, test and deploy software",
    "git": "Git, a version control system for tracking code changes",
    "linux": "Linux, the operating system widely used on servers",
    "communication": "communication, explaining ideas clearly to colleagues and stakeholders",
    "leadership": "leadership, guiding and motivating a team toward a goal",
    "project management": "project management, planning and delivering projects on time and scope",
    "agile": "Agile, an iterative way of delivering software in short cycles",
    "scrum": "Scrum, an Agile framework with sprints and regular team ceremonies",
}


class SemanticUnavailable(RuntimeError):
    pass


class SkillEmbedder:
    """Embeds skill names and measures cosine similarity (vectors are normalised)."""

    def __init__(self, model_name: str = MODEL_NAME, use_descriptions: bool = True):
        self.use_descriptions = use_descriptions
        try:
            from sentence_transformers import SentenceTransformer
        except ImportError as exc:
            raise SemanticUnavailable(
                "Related-skill matching needs the sentence-transformers package.\n"
                "Install it with:  pip install sentence-transformers\n"
                "(the first run also downloads a ~90 MB model, then it works offline)") from exc
        try:
            self.model = SentenceTransformer(model_name)
        except Exception as exc:  # most often: no internet on the first run
            raise SemanticUnavailable(
                f"Could not load the embedding model '{model_name}'. The first run needs an "
                f"internet connection to download it.\nDetails: {exc}") from exc
        self._cache: dict[str, object] = {}

    def _text(self, term: str) -> str:
        if self.use_descriptions and term in DESCRIPTIONS:
            return DESCRIPTIONS[term]
        return f"{term} programming language" if term in _AMBIGUOUS else term

    def _vec(self, term: str):
        if term not in self._cache:
            self._cache[term] = self.model.encode(self._text(term), normalize_embeddings=True,
                                                  show_progress_bar=False)
        return self._cache[term]

    def similarity(self, a: str, b: str) -> float:
        return float(sum(x * y for x, y in zip(self._vec(a), self._vec(b))))


def same_family(a: str, b: str) -> bool:
    return any(a in fam and b in fam for fam in FAMILIES.values())


def credit_for(sim: float) -> float:
    if sim < LOW:
        return 0.0
    return round(MAX_CREDIT * min(1.0, (sim - LOW) / (HIGH - LOW)), 2)


def related_credits(targets: list[str], have: list[str], embedder) -> dict[str, dict]:
    """For each wanted skill the candidate lacks, find their most related skill and the credit.

    Only skills in the same family (see FAMILIES) are compared.
    Returns {wanted_skill: {"via": their_skill, "similarity": s, "credit": c}} for credit > 0.
    """
    out: dict[str, dict] = {}
    for t in targets:
        pool = [h for h in have if h != t and same_family(h, t)]
        if not pool:
            continue
        best, sim = max(((h, embedder.similarity(t, h)) for h in pool), key=lambda x: x[1])
        c = credit_for(sim)
        if c > 0:
            out[t] = {"via": best, "similarity": round(sim, 2), "credit": c}
    return out


if __name__ == "__main__":
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    from jd_parser import parse_jd
    from resume_parser import SKILL_VOCAB
    from pathlib import Path
    p = Path(sys.argv[1])
    if not p.exists():
        sys.exit(f"Path not found: {p.resolve()}")
    crit = parse_jd(p.read_text(encoding="utf-8", errors="ignore"))
    names_only = "--names-only" in sys.argv
    try:
        emb = SkillEmbedder(use_descriptions=not names_only)
    except SemanticUnavailable as exc:
        sys.exit(str(exc))
    print(f"Embedding {'bare skill names' if names_only else 'skill descriptions'}")
    print(f"Credit rules: nothing below {LOW}, up to {MAX_CREDIT} of a skill at {HIGH}+\n")
    for kind, skills in (("required", crit.required_skills), ("preferred", crit.preferred_skills)):
        for s in skills:
            pool = [v for v in SKILL_VOCAB if v != s and same_family(v, s)]
            top = sorted(((v, emb.similarity(s, v)) for v in pool), key=lambda x: -x[1])[:4]
            print(f"[{kind}] {s}")
            for v, sim in top:
                print(f"    {v:<20} similarity {sim:.2f}  ->  credit {credit_for(sim):g}")