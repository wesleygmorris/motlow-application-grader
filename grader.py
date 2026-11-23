import json
from dataclasses import dataclass
from datetime import date

import pandas as pd
from openai import OpenAI

from rubric import CRITERIA, SECTIONS

MODEL = "openai/gpt-5-mini"
OPENROUTER_BASE_URL = "https://openrouter.ai/api/v1"

NAME_COLUMNS = ("First", "Last")
ID_COLUMN = "Registration Number"

# Only what a reviewer should judge. Contact details, IPs, and system fields stay out
# of the prompt so they cannot bias the score.
APPLICATION_COLUMNS = [
    "State",
    "Address",
    "Employer",
    "List course name or code",
    "Registration Status",
    "Anticipated Start Date",
    "Current enrollment/status",
    "Highest Level of Educational Attainment",
    "What is your target occupation/career field?",
    "Describe the career pathway you plan to pursue a",
    "How does this course/program prepare you for wor",
    "In 250 words or less, explain your career goal, ",
    "Form Submission Date",
    "I understand this scholarship is for one course ",
    "I commit to completing the program I select",
    "I agree to participate in follow-up career track",
    "Once successful, I agree to provide a testimonia",
    "I understand that failure to complete the course",
    "Where did you hear about this?",
]
REQUIRED_COLUMNS = [*NAME_COLUMNS, ID_COLUMN, *APPLICATION_COLUMNS]

SECTION_COLUMNS = {s: f"{s} (max {m})" for s, m in SECTIONS.items()}
OUTPUT_COLUMNS = [
    "Applicant Name",
    "Applicant ID",
    "Reviewer Name",
    "Review Date",
    *SECTION_COLUMNS.values(),
    "Total Score (max 100)",
    "Score Band",
    "Recommendation Priority",
    "Notes / Comments",
    "No Evidence For (scored 0)",
]

_rubric_lines = "\n".join(
    f"- {c.key} | {c.id} {c.name} ({c.section}). Score 0-{c.scale_max}. Scale: {c.scale}"
    for c in CRITERIA
)

SYSTEM_PROMPT = f"""You are a member of the Motlow State Community College (Tennessee) Workforce Development Scholarship review committee. You score one application against a fixed rubric.

RUBRIC
{_rubric_lines}

SCORING RULES
1. Score only from evidence in the application. Do not assume facts the applicant did not state.
2. If the application contains no evidence for a criterion, score it 0 and add the criterion id (e.g. "2.1") to missing_evidence. Self-reported statements count as evidence but not as documentation; score them at the "claimed / partial" level of the scale.
3. For each criterion, write the evidence first (a short quote or paraphrase, or "none"), then choose the integer score that best matches the scale descriptions.
4. Criterion 3.1: judge against Tennessee high-demand occupations (TN Dept. of Labor and Workforce Development / THEC lists). Use your knowledge of those lists; do not claim shortage data the application does not provide.
5. Criterion 6.1: this form export contains no attachments or document checklist, so score 0 and mark missing unless the application itself lists submitted documents.
   Criterion 6.3: no deadline is provided, so score 0 and mark missing unless the application itself states a deadline.
6. Criteria 2.1-2.3: a tier requires concrete figures (income amount, household size, number of dependents, aid amounts). A vague statement such as "I have limited income" does not establish a tier: score 0, mark missing, and mention the claim in notes.
7. Be consistent: two applications with the same evidence must receive the same scores.
8. notes: one plain sentence under 20 words naming the applicant's field, main strength, and main gap. No names.
"""

RESPONSE_SCHEMA = {
    "type": "json_schema",
    "json_schema": {
        "name": "rubric_scores",
        "strict": True,
        "schema": {
            "type": "object",
            "additionalProperties": False,
            "required": [*(c.key for c in CRITERIA), "missing_evidence", "notes"],
            "properties": {
                **{
                    c.key: {
                        "type": "object",
                        "additionalProperties": False,
                        "required": ["evidence", "score"],
                        "properties": {
                            "evidence": {"type": "string"},
                            "score": {"type": "integer"},
                        },
                    }
                    for c in CRITERIA
                },
                "missing_evidence": {"type": "array", "items": {"type": "string"}},
                "notes": {"type": "string"},
            },
        },
    },
}


@dataclass(frozen=True)
class Applicant:
    name: str
    applicant_id: str
    application: dict[str, str]


def parse_applicants(df: pd.DataFrame) -> list[Applicant]:
    missing = [c for c in REQUIRED_COLUMNS if c not in df.columns]
    if missing:
        raise ValueError(f"CSV is missing expected columns: {', '.join(missing)}")
    df = df.fillna("").astype(str)
    return [
        Applicant(
            name=f"{row['First']} {row['Last']}".strip(),
            applicant_id=row[ID_COLUMN],
            application={c: row[c].strip() for c in APPLICATION_COLUMNS},
        )
        for _, row in df.iterrows()
    ]


def make_client(api_key: str) -> OpenAI:
    return OpenAI(base_url=OPENROUTER_BASE_URL, api_key=api_key, max_retries=3, timeout=180)


def _request_scores(client: OpenAI, applicant: Applicant) -> dict:
    application = "\n".join(f"{k}: {v or '(blank)'}" for k, v in applicant.application.items())
    response = client.chat.completions.create(
        model=MODEL,
        messages=[
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": f"APPLICATION\n{application}"},
        ],
        response_format=RESPONSE_SCHEMA,
        extra_body={"reasoning": {"effort": "medium"}},
    )
    return json.loads(response.choices[0].message.content)


def _criterion_points(raw: dict, criterion) -> int:
    score = min(max(int(raw[criterion.key]["score"]), 0), criterion.scale_max)
    return round(score * criterion.max_points / criterion.scale_max)


def _clip_words(text: str, limit: int = 19) -> str:
    words = text.split()
    return " ".join(words[:limit]) + ("..." if len(words) > limit else "")


def score_applicant(client: OpenAI, applicant: Applicant, review_date: date) -> dict:
    try:
        raw = _request_scores(client, applicant)
    except (json.JSONDecodeError, KeyError, TypeError, ValueError):
        raw = _request_scores(client, applicant)

    sections = {s: 0 for s in SECTIONS}
    for c in CRITERIA:
        sections[c.section] += _criterion_points(raw, c)

    ids = {c.id for c in CRITERIA}
    missing = sorted({m.strip().lstrip("c").replace("_", ".") for m in raw["missing_evidence"]} & ids)

    return {
        "Applicant Name": applicant.name,
        "Applicant ID": applicant.applicant_id,
        "Reviewer Name": MODEL,
        "Review Date": review_date.isoformat(),
        **{SECTION_COLUMNS[s]: v for s, v in sections.items()},
        "Total Score (max 100)": sum(sections.values()),
        "Score Band": "",
        "Recommendation Priority": "",
        "Notes / Comments": _clip_words(raw["notes"]),
        "No Evidence For (scored 0)": ", ".join(missing),
    }
