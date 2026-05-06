import os
import json
import random
from flask import Flask, render_template, redirect, url_for, request, session
from dotenv import load_dotenv

load_dotenv()

app = Flask(__name__)
app.secret_key = os.getenv("SECRET_KEY", "study-app-dev-secret-key")

STUDY_GUIDE_JSON = "generated/studyGuide.json"
QUIZ_QUESTIONS_JSON = "generated/quizQuestions.json"


def loadStudyGuide():
    if not os.path.exists(STUDY_GUIDE_JSON):
        return None
    with open(STUDY_GUIDE_JSON, "r", encoding="utf-8") as f:
        return json.load(f)


def loadQuizQuestions():
    if not os.path.exists(QUIZ_QUESTIONS_JSON):
        return None
    with open(QUIZ_QUESTIONS_JSON, "r", encoding="utf-8") as f:
        return json.load(f)


@app.route("/")
def index():
    guide = loadStudyGuide()
    return render_template("index.html", guide=guide)


@app.route("/quiz")
def quizSetup():
    data = loadQuizQuestions()

    if not data:
        return render_template(
            "quizSetup.html",
            questionCount=0,
            error="Quiz data not found. Run create.py first to generate it.",
        )

    questionCount = len(data.get("questions", []))
    return render_template("quizSetup.html", questionCount=questionCount, error=None)


@app.route("/quiz/start", methods=["POST"])
def quizStart():
    data = loadQuizQuestions()

    if not data:
        return redirect(url_for("quizSetup"))

    allQuestions = data.get("questions", [])
    totalAvailable = len(allQuestions)

    if totalAvailable == 0:
        return redirect(url_for("quizSetup"))

    try:
        requested = int(request.form.get("numQuestions", 10))
    except (ValueError, TypeError):
        requested = 10

    requested = max(1, min(requested, totalAvailable))

    selected = random.sample(allQuestions, requested)
    session["quiz_questions"] = selected
    session["quiz_results"] = None

    return redirect(url_for("quizTake"))


@app.route("/quiz/take")
def quizTake():
    questions = session.get("quiz_questions")

    if not questions:
        return redirect(url_for("quizSetup"))

    return render_template("quiz.html", questions=questions)


@app.route("/quiz/submit", methods=["POST"])
def quizSubmit():
    questions = session.get("quiz_questions")

    if not questions:
        return redirect(url_for("quizSetup"))

    score = 0
    details = []

    for i, q in enumerate(questions):
        userAnswer = request.form.get(f"q_{i}", "")
        correctAnswer = q.get("correctAnswer", "")
        isCorrect = userAnswer.strip() == correctAnswer.strip()

        if isCorrect:
            score += 1

        details.append({
            "question": q.get("question", ""),
            "choices": q.get("choices", []),
            "userAnswer": userAnswer,
            "correctAnswer": correctAnswer,
            "isCorrect": isCorrect,
            "explanation": q.get("explanation", ""),
            "sourceTopic": q.get("sourceTopic", ""),
        })

    total = len(questions)
    percentage = round((score / total) * 100) if total > 0 else 0

    session["quiz_results"] = {
        "score": score,
        "total": total,
        "percentage": percentage,
        "details": details,
    }

    return redirect(url_for("quizResults"))


@app.route("/quiz/results")
def quizResults():
    results = session.get("quiz_results")

    if not results:
        return redirect(url_for("quizSetup"))

    return render_template("results.html", results=results)


if __name__ == "__main__":
    app.run(debug=True)
