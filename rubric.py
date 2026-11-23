from dataclasses import dataclass


@dataclass(frozen=True)
class Criterion:
    id: str
    section: str
    name: str
    scale: str
    max_points: int
    # Some rubric scales top out below max_points (e.g. 1.1 is scored 0-3 but worth 7).
    # GPT scores on the written scale; the app rescales to max_points.
    scale_max: int

    @property
    def key(self) -> str:
        return "c" + self.id.replace(".", "_")


SECTIONS: dict[str, int] = {
    "Eligibility Compliance": 10,
    "Financial Need": 25,
    "Workforce Alignment": 25,
    "Readiness & Commitment": 7,
    "Equity & Barrier Factors": 10,
    "Application Quality": 23,
}

CRITERIA: list[Criterion] = [
    Criterion("1.1", "Eligibility Compliance", "Residency verification",
              "0 = Not verified; 1 = Partial documentation; 2 = Verified but incomplete; 3 = Fully verified with supporting documents.", 7, 3),
    Criterion("1.2", "Eligibility Compliance", "Age / enrollment requirement met",
              "0 = Does not meet requirement; 1-2 = Partial evidence; 3 = Fully meets age and enrollment criteria as documented.", 3, 3),
    Criterion("2.1", "Financial Need", "Household income relative to federal poverty level",
              "0 = Income > 300% FPL; 4 = 200-300% FPL; 7 = 100-200% FPL; 10 = At or below 100% FPL.", 10, 10),
    Criterion("2.2", "Financial Need", "Number of dependents / financial obligations",
              "0 = No dependents; 2-4 = 1-2 dependents; 5-7 = 3-4 dependents; 8 = 5+ dependents or significant obligations.", 8, 8),
    Criterion("2.3", "Financial Need", "Other financial aid received (inversely weighted)",
              "7 = No other aid received; 4-6 = Minimal aid; 1-3 = Moderate aid; 0 = Full coverage from other sources.", 7, 7),
    Criterion("3.1", "Workforce Alignment", "Target field is on state high-demand occupations list",
              "0 = Field not listed; 4-6 = Adjacent/related field; 7-9 = Listed field; 10 = Listed field with documented shortage data.", 10, 10),
    Criterion("3.2", "Workforce Alignment", "Clarity of career pathway and employer connection",
              "0 = No pathway described; 2-4 = Vague; 5-7 = Clear pathway; 8 = Specific employer or apprenticeship referenced.", 8, 8),
    Criterion("3.3", "Workforce Alignment", "Relevance of coursework to workforce gap",
              "0 = No relevance demonstrated; 2-3 = General relevance; 4-6 = Strong alignment; 7 = Direct and documented curriculum match.", 7, 7),
    Criterion("4.1", "Readiness & Commitment", "Personal statement quality and goal clarity",
              "0 = Missing or minimal; 1-3 = Vague/generic; 4-5 = Clear goals; 6-7 = Compelling, specific, and well-written narrative.", 7, 7),
    Criterion("5.1", "Equity & Barrier Factors", "First-generation college student",
              "0 = Not first-generation; 2 = First-gen status claimed, partial documentation; 4 = Verified first-generation college student.", 4, 4),
    Criterion("5.2", "Equity & Barrier Factors", "Member of underrepresented or marginalized group",
              "0 = No disclosure; 1 = General disclosure; 2 = Documented; 3 = Documented with demonstrated impact on access/opportunity.", 3, 3),
    Criterion("5.3", "Equity & Barrier Factors", "Experienced job displacement or re-entry",
              "0 = No displacement; 1 = Minor gap; 2 = Documented displacement; 3 = Significant displacement with re-entry plan provided.", 3, 3),
    Criterion("6.1", "Application Quality", "All required documents submitted",
              "0 = Major items missing; 1-2 = Some missing; 3 = One minor item missing; 4 = All required documents present and complete.", 15, 4),
    Criterion("6.2", "Application Quality", "Written materials are clear and well-organized",
              "0 = Unclear/disorganized; 1 = Partially organized; 2 = Mostly clear; 3 = Clear, well-organized, professional tone throughout.", 5, 3),
    Criterion("6.3", "Application Quality", "Timeliness (submitted before deadline)",
              "0 = Submitted after deadline; 1 = Submitted on deadline date; 2 = 1-3 days early; 3 = Submitted 4+ days before deadline.", 3, 3),
]

assert all(
    sum(c.max_points for c in CRITERIA if c.section == s) == m for s, m in SECTIONS.items()
), "criterion max points must sum to each section max"
assert sum(SECTIONS.values()) == 100
