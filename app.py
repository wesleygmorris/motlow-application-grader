import hashlib
import hmac
import os
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import date
from pathlib import Path

import pandas as pd
import streamlit as st
from dotenv import load_dotenv

from grader import MODEL, OUTPUT_COLUMNS, SECTION_COLUMNS, make_client, parse_applicants, score_applicant
from rubric import CRITERIA, SECTIONS

MAX_PARALLEL_REQUESTS = 8
ASSETS = Path(__file__).parent / "assets"
LOGO = str(ASSETS / "motlow-logo.png")
SHIELD = str(ASSETS / "motlow-shield.png")
TOTAL_COLUMN = "Total Score (max 100)"

st.set_page_config(page_title="Motlow Scholarship Grader", page_icon=SHIELD, layout="wide")
st.logo(LOGO, size="large", icon_image=SHIELD)
st.html(
    """<style>
    .block-container {padding-top: 2.5rem;}
    .gold-rule {height: 4px; width: 72px; background: #FFDD00; border-radius: 2px; margin: -0.4rem 0 1.2rem;}
    </style>"""
)
load_dotenv()


def get_secret(name: str) -> str | None:
    try:
        if name in st.secrets:
            return st.secrets[name]
    except FileNotFoundError:
        pass
    return os.environ.get(name)


def header(subtitle: str) -> None:
    st.title("SMI Scholarship Grader")
    st.html('<div class="gold-rule"></div>')
    st.caption(subtitle)


def password_gate() -> bool:
    if st.session_state.get("authenticated"):
        return True
    expected = get_secret("APP_PASSWORD")
    _, center, _ = st.columns([1, 1.2, 1])
    with center:
        st.image(LOGO, width="stretch")
        st.subheader("Scholarship Application Grader")
        if not expected:
            st.error("APP_PASSWORD is not configured on the server.")
            return False
        with st.form("login", border=True):
            password = st.text_input("Password", type="password", placeholder="Enter the review committee password")
            submitted = st.form_submit_button("Sign in", type="primary", width="stretch")
        if submitted:
            if hmac.compare_digest(password.encode(), expected.encode()):
                st.session_state.authenticated = True
                st.rerun()
            st.error("Incorrect password.")
    return False


@st.cache_resource
def get_client():
    return make_client(get_secret("OPENROUTER_API_KEY"))


def grade(applicants) -> pd.DataFrame:
    client = get_client()
    today = date.today()
    progress = st.progress(0.0, text=f"Scoring 0 of {len(applicants)} applications...")
    rows, failures = [], []
    with ThreadPoolExecutor(max_workers=MAX_PARALLEL_REQUESTS) as pool:
        futures = {pool.submit(score_applicant, client, a, today): a for a in applicants}
        for done, future in enumerate(as_completed(futures), start=1):
            applicant = futures[future]
            try:
                rows.append(future.result())
            except Exception as exc:
                failures.append(f"{applicant.name} ({applicant.applicant_id}): {exc}")
            progress.progress(done / len(applicants), text=f"Scoring {done} of {len(applicants)} applications...")
    progress.empty()
    st.session_state.failures = failures
    return (
        pd.DataFrame(rows, columns=OUTPUT_COLUMNS)
        .sort_values(TOTAL_COLUMN, ascending=False, kind="stable")
        .reset_index(drop=True)
    )


def sidebar() -> None:
    with st.sidebar:
        st.subheader("Rubric sections")
        st.dataframe(
            pd.DataFrame({"Section": list(SECTIONS), "Max": list(SECTIONS.values())}),
            hide_index=True,
            width="stretch",
        )
        st.caption(
            f"Each application is scored by `{MODEL}` on all {len(CRITERIA)} rubric criteria. "
            "Criterion 4.3 (acknowledgments) is scored directly from the form's Yes/No answers. "
            "Criteria with no evidence in the application score 0 and are listed in the last column."
        )
        if st.button("Sign out", icon=":material/logout:", width="stretch"):
            st.session_state.clear()
            st.rerun()


def show_results(results: pd.DataFrame) -> None:
    totals = results[TOTAL_COLUMN]
    with st.container(horizontal=True):
        st.metric("Applications scored", len(results), border=True)
        st.metric("Top score", int(totals.max()) if len(totals) else 0, border=True)
        st.metric("Median score", int(totals.median()) if len(totals) else 0, border=True)

    ranked = results.copy()
    ranked.insert(0, "Rank", range(1, len(ranked) + 1))
    st.dataframe(
        ranked,
        hide_index=True,
        width="stretch",
        column_order=[
            "Rank",
            "Applicant Name",
            TOTAL_COLUMN,
            "Score Band",
            *SECTION_COLUMNS.values(),
            "Notes / Comments",
            "No Evidence For (scored 0)",
            *(c for c in OUTPUT_COLUMNS[:4] if c != "Applicant Name"),
            "Percentage",
        ],
        column_config={
            "Rank": st.column_config.NumberColumn(width="small", pinned=True),
            "Applicant Name": st.column_config.TextColumn(pinned=True),
            TOTAL_COLUMN: st.column_config.ProgressColumn(
                "Total (of 100)", min_value=0, max_value=100, format="%d"
            ),
            **{
                col: st.column_config.NumberColumn(col.replace(f" (max {SECTIONS[s]})", ""), help=col, format="%d")
                for s, col in SECTION_COLUMNS.items()
            },
            "Notes / Comments": st.column_config.TextColumn(width="large"),
        },
    )
    st.download_button(
        "Download results as CSV",
        data=results.to_csv(index=False).encode("utf-8"),
        file_name=f"scholarship_scores_{date.today().isoformat()}.csv",
        mime="text/csv",
        type="primary",
        icon=":material/download:",
    )


if not password_gate():
    st.stop()

sidebar()
header("Upload the SMI Quick Query export to score and rank every application against the Scoring Rubric.")

if not get_secret("OPENROUTER_API_KEY"):
    st.error("OPENROUTER_API_KEY is not configured on the server.")
    st.stop()

with st.container(border=True):
    st.markdown("**1. Upload applications**")
    uploaded = st.file_uploader("SMI Quick Query CSV", type="csv", label_visibility="collapsed")
if uploaded is None:
    st.stop()

file_hash = hashlib.sha256(uploaded.getvalue()).hexdigest()
try:
    applicants = parse_applicants(pd.read_csv(uploaded, encoding="utf-8-sig", dtype=str))
except ValueError as exc:
    st.error(str(exc))
    st.stop()

with st.container(border=True):
    st.markdown("**2. Score**")
    st.write(f"Found **{len(applicants)}** application(s) in `{uploaded.name}`.")
    if st.session_state.get("results_hash") != file_hash:
        if not st.button("Score applications", type="primary", icon=":material/grading:"):
            st.stop()
        st.session_state.results = grade(applicants)
        st.session_state.results_hash = file_hash
    else:
        st.success("Scoring complete.", icon=":material/check_circle:")

for failure in st.session_state.get("failures", []):
    st.warning(f"Could not score {failure}")

st.subheader("Ranked results")
show_results(st.session_state.results)
