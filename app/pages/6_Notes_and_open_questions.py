import streamlit as st
from _shared import REPO, page, text

page("Notes and open questions", eyebrow="Documentation", intro=
     "Every decision taken so far, the questions still open for the team, and the written "
     "notes behind each set of results.")

docs = {
    "Project status and hand-over": "PROJECT_STATUS.md",
    "Open questions and decisions": "OPEN_QUESTIONS.md",
    "Results notes: Stage A, tariff and Stage B": "results/part1/RESULTS_NOTES.md",
    "Results notes: Stage C (synthetic days)": "results/part2/RESULTS_NOTES.md",
    "Results notes: full pipeline": "results/pipeline/RESULTS_NOTES.md",
}
for p in sorted((REPO / "results" / "part2" / "real").glob("*/RESULTS_NOTES.md")):
    docs[f"Results notes: Stage C on real days, {p.parent.name}"] = str(p.relative_to(REPO))
docs.update({"How to run everything": "README.md",
             "Stage D runner": "experiments/stage_d/README.md", "Part 1 guide": "README_part1.md",
             "Part 2 guide": "README_part2.md"})

name = st.selectbox("Document", list(docs))
body = text(docs[name])
st.caption(f"`{docs[name]}`")
st.markdown(body if body else "_This file is not there yet._")
