import json
from dataclasses import dataclass
from datetime import date

import pandas as pd
from openai import OpenAI

from rubric import ACKNOWLEDGMENT_CRITERION, CRITERIA, SECTIONS, score_band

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
    "Where did you hear about this?",
]
ACKNOWLEDGMENT_COLUMNS = [
    "I understand this scholarship is for one course ",
    "I commit to completing the program I select",
    "I agree to participate in follow-up career track",
    "Once successful, I agree to provide a testimonia",
    "I understand that failure to complete the course",
]
REQUIRED_COLUMNS = [*NAME_COLUMNS, ID_COLUMN, *APPLICATION_COLUMNS, *ACKNOWLEDGMENT_COLUMNS]

JUDGED_CRITERIA = [c for c in CRITERIA if c.id != ACKNOWLEDGMENT_CRITERION]
ACKNOWLEDGMENT_POINTS = next(c.max_points for c in CRITERIA if c.id == ACKNOWLEDGMENT_CRITERION)

SECTION_COLUMNS = {s: f"{s} (max {m})" for s, m in SECTIONS.items()}
OUTPUT_COLUMNS = [
    "Applicant Name",
    "Applicant ID",
    "Reviewer Name",
    "Review Date",
    *SECTION_COLUMNS.values(),
    "Total Score (max 100)",
    "Percentage",
    "Score Band",
    "Notes / Comments",
    "No Evidence For (scored 0)",
]

_rubric_lines = "\n".join(
    f"- {c.key} | {c.id} {c.name} ({c.section}). Score 0-{c.max_points}. Scale: {c.scale}"
    for c in JUDGED_CRITERIA
)

SYSTEM_PROMPT = f"""You are a member of the Motlow State Community College (Tennessee) SMI Scholarship review committee. You score one application against a fixed rubric.

RUBRIC
{_rubric_lines}

SCORING RULES
1. Score only from evidence in the application. Do not assume facts the applicant did not state.
2. If the application contains no evidence for a criterion, score it 0 and add the criterion id (e.g. "3.3") to missing_evidence.
3. For each criterion, write the evidence first (a short quote or paraphrase, or "none"), then choose the integer score that best matches the scale descriptions. Scores between the listed bands are allowed when the evidence falls between them.
4. Criterion 1.1: Motlow serves Tennessee. A Tennessee state and a Tennessee ZIP code count as verified residency; a state alone, or a ZIP alone, is partial.
5. Criterion 1.2: judge from Registration Status, Current enrollment/status, course, and Anticipated Start Date.
6. Criterion 2.1: "workforce demand" means Tennessee high-demand occupations (TN Dept. of Labor and Workforce Development / THEC lists). Use your knowledge of those lists.
7. Criterion 4.1: judge how many application fields are blank, placeholder, or too short to answer the question.
8. Be consistent: two applications with the same evidence must receive the same scores.
9. notes: one plain sentence under 20 words naming the applicant's field, main strength, and main gap. No names.
"""

RESPONSE_SCHEMA = {
    "type": "json_schema",
    "json_schema": {
        "name": "rubric_scores",
        "strict": True,
        "schema": {
            "type": "object",
            "additionalProperties": False,
            "required": [*(c.key for c in JUDGED_CRITERIA), "missing_evidence", "notes"],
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
                    for c in JUDGED_CRITERIA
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
    acknowledgments_accepted: bool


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
            acknowledgments_accepted=all(row[c].strip().lower() == "yes" for c in ACKNOWLEDGMENT_COLUMNS),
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
    return min(max(int(raw[criterion.key]["score"]), 0), criterion.max_points)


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
        if c.id == ACKNOWLEDGMENT_CRITERION:
            sections[c.section] += ACKNOWLEDGMENT_POINTS if applicant.acknowledgments_accepted else 0
        else:
            sections[c.section] += _criterion_points(raw, c)
    total = sum(sections.values())

    ids = {c.id for c in JUDGED_CRITERIA}
    missing = sorted({m.strip().lstrip("c").replace("_", ".") for m in raw["missing_evidence"]} & ids)

    return {
        "Applicant Name": applicant.name,
        "Applicant ID": applicant.applicant_id,
        "Reviewer Name": MODEL,
        "Review Date": review_date.isoformat(),
        **{SECTION_COLUMNS[s]: v for s, v in sections.items()},
        "Total Score (max 100)": total,
        "Percentage": f"{total}%",
        "Score Band": score_band(total),
        "Notes / Comments": _clip_words(raw["notes"]),
        "No Evidence For (scored 0)": ", ".join(missing),
    }
