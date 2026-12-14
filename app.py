"""
AlgebraPath – web interface (Flask) for the linear-equations ITS.

Run:
    pip install -r requirements.txt
    python build_ontology.py        # (re)generate ontology/algebrapath.owl
    python app.py                   # open http://127.0.0.1:5000

Learner progress is stored pseudonymously (nickname only) in data/learners.json.
"""
import json
import os
import threading
import secrets
from pathlib import Path

from flask import Flask, jsonify, redirect, render_template, request, session, url_for

from algebrapath.learner_model import MASTERY, LearnerModel
from algebrapath.llm_hints import SocraticHintGenerator
from algebrapath.ontology_service import OntologyService
from algebrapath.question_bank import fmt_num
from algebrapath.tutor import Tutor

BASE = Path(__file__).parent
DATA = Path(os.getenv("ALGEBRAPATH_DATA", BASE / "data" / "learners.json"))

app = Flask(__name__)
app.secret_key = os.getenv("ALGEBRAPATH_SECRET") or secrets.token_hex(32)
onto = OntologyService()
tutor = Tutor(onto)
llm = SocraticHintGenerator()
_lock = threading.Lock()


# ------------------------------------------------------------- persistence
def _load_all() -> dict:
    if DATA.exists():
        return json.loads(DATA.read_text())
    return {}


def load_learner(name: str) -> LearnerModel:
    d = _load_all().get(name)
    return LearnerModel.from_dict(d) if d else LearnerModel(name=name)


def save_learner(lm: LearnerModel):
    with _lock:
        allp = _load_all()
        allp[lm.name] = lm.to_dict()
        DATA.parent.mkdir(parents=True, exist_ok=True)
        DATA.write_text(json.dumps(allp, indent=1))


def current_learner() -> LearnerModel | None:
    name = session.get("name")
    return load_learner(name) if name else None


def streak(lm: LearnerModel) -> int:
    n = 0
    for h in reversed(lm.history):
        if not h["correct"]:
            break
        n += 1
    return n


def badges(lm: LearnerModel) -> list[str]:
    b = []
    if any(h["correct"] for h in lm.history):
        b.append("First correct answer")
    if streak(lm) >= 5:
        b.append("Streak of 5")
    for t in onto.topics:
        if lm.is_mastered(t["id"]):
            b.append(f"Mastered: {t['label']}")
    if lm.misconception_counts and lm.history and all(h["correct"] for h in lm.history[-3:]):
        b.append("Bounced back after a misconception")
    return b


@app.context_processor
def inject():
    return dict(fmt_num=fmt_num, mastery=MASTERY, llm_enabled=llm.enabled)


# ------------------------------------------------------------------ routes
@app.route("/", methods=["GET", "POST"])
def index():
    if request.method == "POST":
        name = request.form.get("name", "").strip()[:20]
        if not name or not name.replace(" ", "").replace("_", "").isalnum():
            return render_template("index.html", error="Please use a nickname with letters and numbers only.")
        session.clear()
        session["name"] = name
        return redirect(url_for("dashboard"))
    return render_template("index.html")


@app.route("/dashboard")
def dashboard():
    lm = current_learner()
    if not lm:
        return redirect(url_for("index"))
    path = tutor.pathway(lm)
    skills = [dict(id=s, label=onto.skills[s]["label"], p=round(lm.p_skill(s), 2)) for s in onto.skills]
    misc = sorted(((onto.misconceptions[m]["label"], c) for m, c in lm.misconception_counts.items()),
                  key=lambda x: -x[1])
    attempts = len(lm.history)
    acc = round(100 * sum(h["correct"] for h in lm.history) / attempts) if attempts else 0
    return render_template("dashboard.html", lm=lm, path=path, skills=skills, misc=misc,
                           attempts=attempts, acc=acc, streak=streak(lm), badges=badges(lm),
                           current=tutor.current_topic(lm), history=list(reversed(lm.history[-8:])))


@app.route("/practice", methods=["GET", "POST"])
def practice():
    lm = current_learner()
    if not lm:
        return redirect(url_for("index"))

    if request.method == "POST":
        qid = session.get("qid")
        if not qid:
            return redirect(url_for("practice"))
        q = onto.questions[qid]
        ans = request.form.get("answer", "")
        result = tutor.assess(q, ans)
        if not result["valid"]:
            return render_template("practice.html", q=q, why=session.get("why"), error=result["message"],
                                   topic=onto.topic(q["topic"]), lm=lm, streak=streak(lm), last=ans)
        hints = session.get("hint_level", 0)
        before = lm.p_topic(q["topic"])
        lm.record(q, result["correct"], ans, result["misconceptions"], hints=hints)
        lm.hints_used += hints
        save_learner(lm)
        session.pop("qid", None)
        session["hint_level"] = 0
        topic = onto.topic(q["topic"])
        return render_template("feedback.html", q=q, result=result, topic=topic, lm=lm,
                               before=before, after=lm.p_topic(q["topic"]),
                               worked=tutor.needs_worked_example(lm, result) or (not result["correct"] and hints >= 2),
                               streak=streak(lm), mastered_now=before < MASTERY <= lm.p_topic(q["topic"]))

    # GET – keep the same question until it is answered
    qid = session.get("qid")
    if qid:
        q, why = onto.questions[qid], session.get("why")
    else:
        q, reason = tutor.choose_next(lm)
        if q is None:
            return render_template("complete.html", lm=lm)
        why = tutor.explain_choice(lm, q, reason)
        session["qid"], session["why"], session["hint_level"] = q["id"], why, 0
    return render_template("practice.html", q=q, why=why, topic=onto.topic(q["topic"]), lm=lm,
                           streak=streak(lm), hint_level=session.get("hint_level", 0))


@app.route("/hint", methods=["POST"])
def hint():
    lm = current_learner()
    qid = session.get("qid")
    if not lm or not qid:
        return jsonify(error="no active question"), 400
    q = onto.questions[qid]
    hints = onto.hints(q["topic"])
    level = min(session.get("hint_level", 0) + 1, len(hints))
    session["hint_level"] = level
    fallback = hints[level - 1]
    recent_m = next((h["misconceptions"][0] for h in reversed(lm.history) if h["misconceptions"]), None)
    text, source = fallback, "ontology"
    if level == 1 and llm.enabled:   # LLM only for the first, most open hint
        text, source = llm.hint(q, onto.topic(q["topic"]),
                                onto.misconceptions.get(recent_m) if recent_m else None, fallback)
    return jsonify(level=level, max_level=len(hints), hint=text, source=source)


@app.route("/explore")
def explore():
    lm = current_learner()
    topics = [dict(**t, all_prereqs=onto.all_prerequisites(t["id"]),
                   n_questions=len(onto.questions_for(t["id"]))) for t in onto.topics]
    concepts, seen = [], set()
    for t in onto.topics:
        for c in t["concepts"]:
            if c["label"] not in seen:
                seen.add(c["label"]); concepts.append(c)
    return render_template("explore.html", topics=topics, misconceptions=onto.misconceptions, concepts=concepts,
                           skills=onto.skills, stats=onto.stats(), lm=lm, onto=onto)


@app.route("/reset", methods=["POST"])
def reset():
    lm = current_learner()
    if lm:
        save_learner(LearnerModel(name=lm.name))
        session.pop("qid", None)
    return redirect(url_for("dashboard"))


@app.route("/logout")
def logout():
    session.clear()
    return redirect(url_for("index"))


if __name__ == "__main__":
    app.run(debug=False, port=int(os.getenv("PORT", 5000)))
