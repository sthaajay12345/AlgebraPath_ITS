"""
build_ontology.py
-----------------
Builds the AlgebraPath domain ontology (OWL 2, RDF/XML) for the
"Solving Linear Equations" Intelligent Tutoring System.

The file it produces (ontology/algebrapath.owl) opens directly in Protégé
(File > Open) where the class hierarchy, properties and individuals can be
inspected and the HermiT reasoner run (Reasoner > HermiT > Start reasoner).

Design decisions are explained in Section 4b of the report. In short:
  * TBox  – concept hierarchy (Topic, Skill, Question, Misconception, Hint ...)
  * RBox  – object/data properties, including a TRANSITIVE hasPrerequisite
  * ABox  – 5 topics, 6 skills, 7 misconceptions, 30 questions, hints,
            and diagnostic distractors generated from a "bug library"
  * Defined (equivalent) classes let the reasoner classify questions and
    topics automatically (e.g. MultiSkillQuestion, AdvancedTopic).

Run:  python build_ontology.py
"""
from fractions import Fraction
from pathlib import Path

from owlready2 import (AllDifferent, AllDisjoint, DataProperty, FunctionalProperty,
                       ObjectProperty, Thing, TransitiveProperty, get_ontology, sync_reasoner)

from algebrapath.question_bank import QUESTIONS, TOPIC_ORDER, compute_distractors

IRI = "http://www.example.org/algebrapath/linear-equations.owl"
OUT = Path(__file__).parent / "ontology" / "algebrapath.owl"

onto = get_ontology(IRI)

with onto:
    # ------------------------------------------------------------------ TBox
    class DomainEntity(Thing): pass

    class Concept(DomainEntity): pass                 # mathematical vocabulary
    class Variable(Concept): pass
    class Coefficient(Concept): pass
    class Constant(Concept): pass
    class Term(Concept): pass
    class Expression(Concept): pass
    class Equation(Concept): pass
    class LinearEquation(Equation): pass
    class InverseOperation(Concept): pass

    class Topic(DomainEntity): pass                   # curriculum units the tutor sequences
    class OneStepTopic(Topic): pass
    class MultiStepTopic(Topic): pass

    class Skill(DomainEntity): pass                   # procedural knowledge components
    class Question(DomainEntity): pass
    class Distractor(DomainEntity): pass              # a predicted wrong answer
    class Misconception(DomainEntity): pass
    class ProceduralMisconception(Misconception): pass
    class ConceptualMisconception(Misconception): pass
    class Hint(DomainEntity): pass
    class DifficultyLevel(DomainEntity): pass
    class Learner(DomainEntity): pass                 # learner data is kept outside the ontology (privacy)

    AllDisjoint([Concept, Topic, Skill, Question, Distractor, Misconception, Hint,
                 DifficultyLevel, Learner])
    AllDisjoint([ProceduralMisconception, ConceptualMisconception])
    AllDisjoint([OneStepTopic, MultiStepTopic])

    # ------------------------------------------------------------------ RBox
    class hasPrerequisite(ObjectProperty, TransitiveProperty):
        domain = [Topic]; range = [Topic]
    class isPrerequisiteOf(ObjectProperty):
        inverse_property = hasPrerequisite
    class belongsToTopic(ObjectProperty, FunctionalProperty):
        domain = [Question]; range = [Topic]
    class hasQuestion(ObjectProperty):
        inverse_property = belongsToTopic
    class requiresSkill(ObjectProperty):
        domain = [Question]; range = [Skill]
    class developsSkill(ObjectProperty):
        domain = [Topic]; range = [Skill]
    class usesConcept(ObjectProperty):
        domain = [Topic]; range = [Concept]
    class hasDifficulty(ObjectProperty, FunctionalProperty):
        domain = [Question]; range = [DifficultyLevel]
    class hasDistractor(ObjectProperty):
        domain = [Question]; range = [Distractor]
    class indicatesMisconception(ObjectProperty):
        domain = [Distractor]; range = [Misconception]
    class affectsSkill(ObjectProperty):
        domain = [Misconception]; range = [Skill]
    class hasHint(ObjectProperty):
        domain = [Topic]; range = [Hint]

    class questionText(DataProperty, FunctionalProperty):
        domain = [Question]; range = [str]
    class correctAnswer(DataProperty, FunctionalProperty):
        domain = [Question]; range = [str]           # stored as exact fraction string, e.g. "7/2"
    class distractorValue(DataProperty, FunctionalProperty):
        domain = [Distractor]; range = [str]
    class difficultyRank(DataProperty, FunctionalProperty):
        domain = [DifficultyLevel]; range = [int]
    class sequenceOrder(DataProperty, FunctionalProperty):
        domain = [Topic]; range = [int]
    class label_en(DataProperty, FunctionalProperty):
        range = [str]
    class explanationText(DataProperty, FunctionalProperty):
        range = [str]
    class workedExample(DataProperty, FunctionalProperty):
        domain = [Topic]; range = [str]
    class hintLevel(DataProperty, FunctionalProperty):
        domain = [Hint]; range = [int]
    class hintText(DataProperty, FunctionalProperty):
        domain = [Hint]; range = [str]
    class feedbackText(DataProperty, FunctionalProperty):
        domain = [Misconception]; range = [str]

    # --------------------------------------------- ABox: difficulty levels
    Easy = DifficultyLevel("Easy", difficultyRank=1)
    Medium = DifficultyLevel("Medium", difficultyRank=2)
    Hard = DifficultyLevel("Hard", difficultyRank=3)
    AllDifferent([Easy, Medium, Hard])

    # ----------------------------------------------------- ABox: concepts
    c_var = Variable("Concept_Variable", label_en="Variable (unknown)",
                     explanationText="A letter such as x that stands for a number we do not know yet.")
    c_coef = Coefficient("Concept_Coefficient", label_en="Coefficient",
                         explanationText="The number multiplying the variable. In 3x, the coefficient is 3.")
    c_const = Constant("Concept_Constant", label_en="Constant",
                       explanationText="A term with no variable, e.g. the 5 in 3x + 5.")
    c_term = Term("Concept_LikeTerms", label_en="Like terms",
                  explanationText="Terms with the same variable part (3x and -x) that can be combined.")
    c_bal = InverseOperation("Concept_BalanceMethod", label_en="Balance method",
                             explanationText="Whatever you do to one side of an equation you must do to the other, "
                                             "so the two sides stay equal.")
    c_eq = LinearEquation("Concept_LinearEquation", label_en="Linear equation",
                          explanationText="An equation where the variable has power 1, e.g. 2x + 3 = 11.")

    # -------------------------------------------------------- ABox: skills
    S = {}
    for sid, lab, expl in [
        ("AddSubtractBothSides", "Add or subtract on both sides", "Remove a constant by doing the inverse operation to both sides."),
        ("MultiplyDivideBothSides", "Multiply or divide both sides", "Remove a coefficient by dividing (or multiplying) both sides."),
        ("ExpandBrackets", "Expand brackets", "Multiply every term inside the bracket by the number outside."),
        ("CollectLikeTerms", "Collect like terms", "Move variable terms to one side and combine them."),
        ("CheckSolution", "Check by substitution", "Put your answer back into the original equation to confirm both sides match."),
        ("HandleNegatives", "Work with negative numbers", "Apply sign rules correctly when adding, subtracting or dividing."),
    ]:
        S[sid] = Skill(f"Skill_{sid}", label_en=lab, explanationText=expl)
    AllDifferent(list(S.values()))

    # -------------------------------------------------- ABox: misconceptions
    M = {}
    for mid, cls, lab, skills, fb in [
        ("SignChangeOmitted", ProceduralMisconception, "Moved a term without changing its sign",
         ["AddSubtractBothSides", "HandleNegatives"],
         "It looks like a number crossed the equals sign without its operation being reversed. "
         "Instead of 'moving' numbers, try subtracting (or adding) the same amount from BOTH sides."),
        ("SubtractedCoefficient", ProceduralMisconception, "Subtracted the coefficient instead of dividing",
         ["MultiplyDivideBothSides"],
         "3x means 3 multiplied by x, so the inverse is to DIVIDE by 3, not subtract 3."),
        ("DivisionInverted", ProceduralMisconception, "Divided the wrong way round",
         ["MultiplyDivideBothSides"],
         "You divided the coefficient by the total. If 4x = 20, we need 20 ÷ 4, not 4 ÷ 20."),
        ("PartialExpansion", ProceduralMisconception, "Only multiplied the first term in the bracket",
         ["ExpandBrackets"],
         "The number outside the bracket multiplies EVERY term inside it: 3(x + 2) = 3x + 6, not 3x + 2."),
        ("CollectedWithWrongSign", ProceduralMisconception, "Added variable terms that should be subtracted",
         ["CollectLikeTerms", "HandleNegatives"],
         "To get all the x terms on one side you subtract the smaller x term from both sides, "
         "so 5x and 2x combine to 3x, not 7x."),
        ("MultipliedInsteadOfDivided", ProceduralMisconception, "Used the same operation instead of the inverse",
         ["MultiplyDivideBothSides"],
         "x ÷ 4 = 3 is undone by MULTIPLYING by 4. Undo an operation with its opposite."),
        ("EqualsAsAnswerSign", ConceptualMisconception, "Treated '=' as 'write the answer here'",
         ["AddSubtractBothSides"],
         "The equals sign means both sides are balanced, not 'the answer comes next'. "
         "Keep the scales level by doing the same thing to both sides."),
    ]:
        m = cls(f"Misconception_{mid}", label_en=lab, feedbackText=fb)
        m.affectsSkill = [S[s] for s in skills]
        M[mid] = m

    # -------------------------------------------------------- ABox: topics
    T = {}
    topic_defs = {
        "OneStepAddSub": (OneStepTopic, "One-step equations (+ and −)", [], ["AddSubtractBothSides", "CheckSolution"],
                          [c_var, c_const, c_bal],
                          "x + 7 = 12  →  subtract 7 from both sides  →  x = 5.  Check: 5 + 7 = 12 ✓",
                          ["What is being done to x? Which operation undoes it?",
                           "Subtract (or add) the same number on BOTH sides to leave x on its own.",
                           "For x + b = c, the answer is c − b. For x − b = c, the answer is c + b."]),
        "OneStepMulDiv": (OneStepTopic, "One-step equations (× and ÷)", [], ["MultiplyDivideBothSides", "CheckSolution"],
                          [c_var, c_coef, c_bal],
                          "4x = 28  →  divide both sides by 4  →  x = 7.  Check: 4 × 7 = 28 ✓",
                          ["Is x being multiplied or divided? The inverse undoes it.",
                           "If x is multiplied by a number, divide both sides by that number (and vice versa).",
                           "For ax = c, x = c ÷ a. For x ÷ a = c, x = c × a."]),
        "TwoStep": (MultiStepTopic, "Two-step equations", ["OneStepAddSub", "OneStepMulDiv"],
                    ["AddSubtractBothSides", "MultiplyDivideBothSides", "CheckSolution"],
                    [c_var, c_coef, c_const, c_bal],
                    "3x + 5 = 20  →  −5 both sides: 3x = 15  →  ÷3 both sides: x = 5",
                    ["Undo the operations in reverse order: deal with the constant first, then the coefficient.",
                     "Add or subtract to get the x-term on its own, then divide by the coefficient.",
                     "For ax + b = c: first ax = c − b, then x = (c − b) ÷ a."]),
        "Brackets": (MultiStepTopic, "Equations with brackets", ["TwoStep"],
                     ["ExpandBrackets", "AddSubtractBothSides", "MultiplyDivideBothSides"],
                     [c_var, c_coef, c_term, c_bal],
                     "2(x + 3) = 14  →  2x + 6 = 14  →  2x = 8  →  x = 4",
                     ["Start by expanding the bracket, multiplying every term inside.",
                      "a(x + b) becomes ax + ab. Now it is a two-step equation.",
                      "You could also divide both sides by a first: x + b = c ÷ a."]),
        "BothSides": (MultiStepTopic, "Unknowns on both sides", ["TwoStep"],
                      ["CollectLikeTerms", "AddSubtractBothSides", "MultiplyDivideBothSides", "HandleNegatives"],
                      [c_var, c_coef, c_term, c_bal],
                      "5x + 2 = 2x + 14  →  −2x: 3x + 2 = 14  →  −2: 3x = 12  →  x = 4",
                      ["Get all the x terms on one side first. Subtract the smaller x-term from both sides.",
                       "After collecting x terms you are left with a two-step equation.",
                       "For ax + b = cx + d: (a − c)x = d − b, so x = (d − b) ÷ (a − c)."]),
    }
    for i, tid in enumerate(TOPIC_ORDER, start=1):
        cls, lab, _, skills, concepts, worked, hints = topic_defs[tid]
        t = cls(f"Topic_{tid}", label_en=lab, sequenceOrder=i, workedExample=worked)
        t.developsSkill = [S[s] for s in skills]
        t.usesConcept = concepts
        for lvl, txt in enumerate(hints, start=1):
            h = Hint(f"Hint_{tid}_L{lvl}", hintLevel=lvl, hintText=txt)
            t.hasHint.append(h)
        T[tid] = t
    for tid, (_, _, prereqs, *_rest) in topic_defs.items():
        T[tid].hasPrerequisite = [T[p] for p in prereqs]
    AllDifferent(list(T.values()))

    # ----------------------------------------------------- ABox: questions
    diff_map = {1: Easy, 2: Medium, 3: Hard}
    for q in QUESTIONS:
        qi = Question(q["id"], questionText=q["text"], correctAnswer=str(q["answer"]))
        qi.belongsToTopic = T[q["topic"]]
        qi.hasDifficulty = diff_map[q["difficulty"]]
        qi.requiresSkill = [S[s] for s in q["skills"]]
        for k, (mid, val) in enumerate(compute_distractors(q).items(), start=1):
            d = Distractor(f"{q['id']}_D{k}", distractorValue=str(val))
            d.indicatesMisconception = [M[mid]]
            qi.hasDistractor.append(d)

    # ------------------------------------------ Defined classes (reasoning)
    class MultiSkillQuestion(Question):
        equivalent_to = [Question & requiresSkill.min(3, Skill)]
    class ChallengeQuestion(Question):
        equivalent_to = [Question & hasDifficulty.value(Hard)]
    class DiagnosticQuestion(Question):
        equivalent_to = [Question & hasDistractor.some(Distractor)]
    class BracketQuestion(Question):
        equivalent_to = [Question & requiresSkill.value(S["ExpandBrackets"])]
    class EntryTopic(Topic):
        comment = ["Topics with no prerequisite are asserted directly; OWL's open world cannot infer 'no prerequisite'."]
    class AdvancedTopic(Topic):
        equivalent_to = [Topic & hasPrerequisite.some(Topic & hasPrerequisite.some(Topic))]
    class SignRelatedMisconception(Misconception):
        equivalent_to = [Misconception & affectsSkill.value(S["HandleNegatives"])]

    for tid in ("OneStepAddSub", "OneStepMulDiv"):
        T[tid].is_a.append(EntryTopic)


if __name__ == "__main__":
    OUT.parent.mkdir(exist_ok=True)
    onto.save(file=str(OUT), format="rdfxml")
    print(f"Saved asserted ontology -> {OUT}")
    n_ind = len(list(onto.individuals()))
    print(f"Classes: {len(list(onto.classes()))}  ObjectProps: {len(list(onto.object_properties()))}  "
          f"DataProps: {len(list(onto.data_properties()))}  Individuals: {n_ind}")

    # Run HermiT to check consistency and show inferred knowledge
    with onto:
        sync_reasoner(infer_property_values=True, debug=0)
    print("HermiT: ontology is consistent")
    print("Inferred AdvancedTopic:", sorted(t.name for t in onto.AdvancedTopic.instances()))
    print("Inferred BracketQuestion:", len(list(onto.BracketQuestion.instances())))
    print("Inferred ChallengeQuestion:", len(list(onto.ChallengeQuestion.instances())))
    print("Inferred MultiSkillQuestion:", len(list(onto.MultiSkillQuestion.instances())))
    print("Inferred DiagnosticQuestion:", len(list(onto.DiagnosticQuestion.instances())))
    print("Inferred SignRelatedMisconception:", sorted(m.name for m in onto.SignRelatedMisconception.instances()))
    print("Inferred prerequisites of BothSides (transitive):",
          sorted(p.name for p in onto.Topic_BothSides.hasPrerequisite))
    inferred = OUT.with_name("algebrapath_inferred.owl")
    onto.save(file=str(inferred), format="rdfxml")
    print(f"Saved ontology with inferences -> {inferred}")
