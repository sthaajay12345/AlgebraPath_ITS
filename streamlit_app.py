"""Streamlit interface for the original AlgebraPath ITS tutoring engine."""
import json
import re
from pathlib import Path

import pandas as pd
import streamlit as st

from algebrapath.learner_model import LearnerModel, MASTERY, UNLOCK
from algebrapath.ontology_service import OntologyService
from algebrapath.tutor import Tutor
from algebrapath.question_bank import fmt_num

st.set_page_config(page_title="AlgebraPath | Intelligent Tutoring System", page_icon="📐", layout="wide")


@st.cache_resource
def load_ontology():
    # Load and materialize the read-only ontology data before sharing across sessions.
    ontology = OntologyService()
    _ = ontology.topics, ontology.questions, ontology.skills, ontology.misconceptions
    return ontology


try:
    onto = load_ontology()
except Exception as exc:
    st.error("The ontology could not be loaded. Check the ontology folder and requirements.txt.")
    st.exception(exc)
    st.stop()

tutor = Tutor(onto)
s = st.session_state
if "ap_learner" not in s:
    s.ap_learner = None
    s.ap_q = None
    s.ap_reason = None
    s.ap_hints = 0
    s.ap_feedback = None
    s.ap_round = 0

st.title("AlgebraPath")
st.caption("Intelligent tutoring for linear equations • MSc Computer Science prototype")

if s.ap_learner is None:
    st.subheader("Start your learning journey")
    st.write("Practise linear equations with adaptive questions, helpful hints and a personalised mastery pathway.")
    with st.form("start_learning"):
        nickname = st.text_input("Choose a nickname", max_chars=30, placeholder="e.g. Learner01")
        start = st.form_submit_button("Start learning", type="primary")
    if start:
        nickname = nickname.strip()
        if not re.fullmatch(r"[A-Za-z0-9 _-]{1,30}", nickname):
            st.error("Use letters, numbers, spaces, underscores or hyphens only.")
        else:
            s.ap_learner = LearnerModel(nickname)
            st.rerun()
    st.caption("Use a made-up nickname. Progress is stored only in your current app session.")
    st.stop()

lm = s.ap_learner

with st.sidebar:
    st.header("Your learning")
    st.write(lm.name)
    mastered = sum(lm.is_mastered(t["id"]) for t in onto.topics)
    st.progress(mastered / len(onto.topics), text=f"{mastered} of {len(onto.topics)} topics mastered")
    st.metric("Questions answered", len(lm.history))
    section = st.radio("Navigate", ["Practice", "Progress dashboard", "Explore ontology", "Prototype testing"])
    st.divider()
    if st.button("Start a new session"):
        for key in list(s.keys()):
            if key.startswith("ap_"):
                del s[key]
        st.rerun()

if section == "Practice":
    if s.ap_q is None:
        s.ap_q, s.ap_reason = tutor.choose_next(lm)
    q, reason = s.ap_q, s.ap_reason
    if q is None:
        st.success("Congratulations! You have mastered every topic in this unit.")
        st.balloons()
        st.write("Select Progress dashboard to review your results.")
    else:
        topic = onto.topic(q["topic"])
        a, b = st.columns([2, 1])
        with a:
            st.subheader(topic["label"])
            st.caption(f"{q['id']}  •  Difficulty: {['Easy', 'Medium', 'Hard'][q['difficulty'] - 1]}")
            st.markdown("### " + q["text"])
            if s.ap_feedback is None:
                with st.form(f"answer_{s.ap_round}", clear_on_submit=False):
                    ans = st.text_input("Your answer", placeholder="e.g. 5 or x = 5", max_chars=80)
                    submitted = st.form_submit_button("Check answer", type="primary")
                if submitted:
                    result = tutor.assess(q, ans)
                    if not result["valid"]:
                        st.warning(result["message"])
                    else:
                        lm.record(q, result["correct"], ans, result["misconceptions"], hints=s.ap_hints)
                        lm.hints_used += s.ap_hints
                        s.ap_feedback = result
                        st.rerun()
                hints = onto.hints(q["topic"])
                if st.button("Get a hint", disabled=s.ap_hints >= len(hints)):
                    s.ap_hints += 1
                    st.rerun()
                for i, hint in enumerate(hints[:s.ap_hints], 1):
                    st.info(f"Hint {i}: {hint}")
            else:
                r = s.ap_feedback
                if r["correct"]:
                    st.success(r["message"])
                else:
                    st.warning(r["message"])
                    if r.get("diagnosis"):
                        st.write("**Likely misconception:** " + r["diagnosis"])
                    st.write("**Correct answer:** " + fmt_num(q["answer"]))
                attempt = lm.history[-1]
                st.metric("Topic mastery estimate", f"{attempt['p_after']:.1%}", f"{attempt['p_after'] - attempt['p_before']:+.1%}")
                if tutor.needs_worked_example(lm, r) or (not r["correct"] and s.ap_hints >= 2):
                    st.info("Worked example: " + topic["worked_example"])
                if st.button("Next question", type="primary"):
                    s.ap_q = s.ap_reason = s.ap_feedback = None
                    s.ap_hints = 0
                    s.ap_round += 1
                    st.rerun()
        with b:
            st.subheader("Why this question?")
            st.write(tutor.explain_choice(lm, q, reason))
            st.progress(lm.p_topic(q["topic"]), text=f"Mastery estimate: {lm.p_topic(q['topic']):.0%}")
            with st.expander("Review key concepts"):
                for c in topic["concepts"]:
                    st.markdown("**" + c["label"] + "**")
                    st.write(c["text"])

elif section == "Progress dashboard":
    st.header("Your progress")
    total = len(lm.history)
    correct = sum(h["correct"] for h in lm.history)
    c1, c2, c3 = st.columns(3)
    c1.metric("Accuracy", f"{correct / total:.0%}" if total else "—")
    c2.metric("Hints used", lm.hints_used)
    c3.metric("Topics mastered", f"{mastered}/{len(onto.topics)}")
    st.subheader("Adaptive learning pathway")
    st.caption(f"Prerequisite unlock: {UNLOCK:.0%} • Topic mastery: {MASTERY:.0%}")
    for t in tutor.pathway(lm):
        st.write(f"**{t['order']}. {t['label']}** — {t['status'].title()}")
        st.progress(lm.p_topic(t["id"]), text=f"{lm.p_topic(t['id']):.0%}")
    st.subheader("Skill estimates")
    st.bar_chart(pd.DataFrame([{"Skill": v["label"], "Estimated mastery": lm.p_skill(k) * 100} for k,v in onto.skills.items()]).set_index("Skill"))
    st.subheader("Misconception history")
    if lm.misconception_counts:
        st.dataframe([{"Misconception": onto.misconceptions[k]["label"], "Times": count} for k, count in lm.misconception_counts.items()], hide_index=True, use_container_width=True)
    else:
        st.write("No diagnosed misconceptions recorded yet.")
    if total:
        st.subheader("Attempt history")
        st.dataframe(lm.history, hide_index=True, use_container_width=True)
    st.download_button("Export session progress", json.dumps(lm.to_dict(), indent=2), "learner_progress.json", mime="application/json")

elif section == "Explore ontology":
    st.header("Knowledge model")
    counts = onto.stats()
    cols = st.columns(4)
    for col, (key, label) in zip(cols, [("classes", "Classes"), ("object_properties", "Object properties"), ("data_properties", "Data properties"), ("individuals", "Individuals")]):
        col.metric(label, counts[key])
    st.caption(f"Ontology source: ontology/algebrapath.owl • Backend: {onto.backend}")
    for t in onto.topics:
        with st.expander(f"{t['order']}. {t['label']}"):
            pre = [onto.topic(p)["label"] for p in t["prerequisites"]]
            closure = [onto.topic(p)["label"] for p in onto.all_prerequisites(t["id"])]
            st.write("**Direct prerequisites:** " + (", ".join(pre) or "None"))
            st.write("**All prerequisites (graph traversal):** " + (", ".join(closure) or "None"))
            st.write("**Worked example:** " + t["worked_example"])
            for c in t["concepts"]:
                st.write(f"**{c['label']}:** {c['text']}")
    st.subheader("Misconceptions")
    st.dataframe([{"Misconception": m["label"], "Feedback": m["feedback"]} for m in onto.misconceptions.values()], hide_index=True, use_container_width=True)
    st.caption("This view displays the ontology's asserted knowledge and prerequisite graph. For OWL consistency and classification, run the original HermiT test in a Java-enabled environment.")

else:
    st.header("Prototype testing")
    st.write("Test the diagnostic engine independently of your learning progress.")
    q = onto.questions["Q13"]
    st.markdown("### " + q["text"])
    with st.form("diagnostic_test"):
        sample = st.text_input("Test answer", placeholder="Try 5, 12, 25/3, or 99")
        clicked = st.form_submit_button("Run diagnosis")
    if clicked:
        r = tutor.assess(q, sample)
        st.write(r["message"])
        if r.get("diagnosis"):
            st.write("**Diagnosis:** " + r["diagnosis"])
        st.json(r)
    st.subheader("Original simulated-learner evaluation")
    st.caption("Historical results supplied with the original project, not live student data or a new test run.")
    path = Path(__file__).resolve().parent / "evaluation" / "simulation_results.json"
    results = json.loads(path.read_text(encoding="utf-8"))
    rows = [{"Policy": name, **results[name]} for name in ("ADAPTIVE", "FIXED", "RANDOM")]
    st.bar_chart(pd.DataFrame(rows).set_index("Policy")["pct_all_topics_learned"], y_label="Learners mastering all topics (%)")
    st.dataframe(rows, hide_index=True, use_container_width=True)
    st.caption("500 simulated learners per policy; up to 40 questions. See evaluation/simulate.py for assumptions.")
