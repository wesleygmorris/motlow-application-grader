from dataclasses import dataclass


@dataclass(frozen=True)
class Criterion:
    id: str
    section: str
    name: str
    scale: str
    max_points: int

    @property
    def key(self) -> str:
        return "c" + self.id.replace(".", "_")


SECTIONS: dict[str, int] = {
    "Eligibility Compliance": 15,
    "Workforce Alignment": 35,
    "Readiness & Commitment": 30,
    "Application Quality": 20,
}

CRITERIA: list[Criterion] = [
    Criterion("1.1", "Eligibility Compliance", "Residency verification",
              "0 = not verified; partial points for incomplete verification; full points for verified eligibility.", 8),
    Criterion("1.2", "Eligibility Compliance", "Enrollment requirement / status",
              "0 = requirement not met; partial points for incomplete evidence; full points when enrollment status and eligibility are confirmed.", 7),
    Criterion("2.1", "Workforce Alignment", "Target occupation / career field alignment",
              "0 = unclear/no alignment; 4-7 = general alignment; 8-11 = strong alignment; 12-13 = clear alignment to workforce demand.", 13),
    Criterion("2.2", "Workforce Alignment", "Clarity of career pathway",
              "0 = no pathway; 3-6 = developing; 7-9 = clear; 10-11 = specific, realistic pathway after training.", 11),
    Criterion("2.3", "Workforce Alignment", "Course/program relevance to workforce needs",
              "0 = not demonstrated; 3-6 = general relevance; 7-9 = strong connection; 10-11 = direct, well-explained preparation for target field.", 11),
    Criterion("3.1", "Readiness & Commitment", "Career goal and training purpose",
              "0 = missing; 2-5 = general; 6-8 = clear; 9 = compelling and specific connection between goal and training.", 9),
    Criterion("3.2", "Readiness & Commitment", "Scholarship impact / barriers",
              "0 = not addressed; 2-4 = limited explanation; 5-6 = clear need/impact; 7 = strong explanation of how scholarship supports completion.", 7),
    Criterion("3.3", "Readiness & Commitment", "Evidence of follow-through",
              "0 = no example; 2-5 = general example; 6-8 = specific example showing reliability, discipline, or perseverance; 9 = strong example with actions and outcome.", 9),
    Criterion("3.4", "Readiness & Commitment", "Overall readiness to complete",
              "0 = little evidence; 1-2 = some evidence; 3-4 = good readiness; 5 = strong readiness and commitment to fully engage and complete.", 5),
    Criterion("4.1", "Application Quality", "Completeness of required application information",
              "0 = substantial omissions; 2-4 = some missing/incomplete items; 5-7 = nearly complete; 8 = complete.", 8),
    Criterion("4.2", "Application Quality", "Written responses are clear, specific, and responsive",
              "0 = unclear/nonresponsive; 2-4 = partially clear; 5-6 = clear and relevant; 7 = concise, specific, well-organized responses.", 7),
    Criterion("4.3", "Application Quality", "Required acknowledgments accepted",
              "0 = one or more required acknowledgments not accepted; 5 = all acknowledgments accepted.", 5),
]

# 4.3 is a yes/no fact in the export, so it is computed rather than judged.
ACKNOWLEDGMENT_CRITERION = "4.3"

SCORE_BANDS: list[tuple[int, str]] = [
    (85, "Highly Recommended"),
    (70, "Recommended"),
    (55, "Borderline"),
    (0, "Not Recommended"),
]


def score_band(total: int) -> str:
    return next(label for floor, label in SCORE_BANDS if total >= floor)


assert all(
    sum(c.max_points for c in CRITERIA if c.section == s) == m for s, m in SECTIONS.items()
), "criterion max points must sum to each section max"
assert sum(SECTIONS.values()) == 100
