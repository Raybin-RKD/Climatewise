"""ClimateWise learning API (v0.2.0).

Run from this directory with:
    uvicorn main:app --reload --host 0.0.0.0 --port 8000
"""
from __future__ import annotations

import json
import os
import sqlite3
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager, closing
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

BASE_DIR = Path(__file__).resolve().parent


def get_db_path() -> Path:
    """Resolve DB path dynamically so pytest can override it via env var."""
    return Path(os.getenv("CLIMATEWISE_DB_PATH", str(BASE_DIR / "climatewise.db")))


def parse_cors_origins() -> list[str]:
    """Comma-separated CORS_ORIGINS env var; defaults to '*' for local dev."""
    raw = os.getenv("CORS_ORIGINS", "*").strip()
    if not raw or raw == "*":
        return ["*"]
    return [origin.strip() for origin in raw.split(",") if origin.strip()]


def get_connection() -> sqlite3.Connection:
    connection = sqlite3.connect(get_db_path(), timeout=10.0)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys = ON")
    return connection


def now_utc() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


SEED_LESSONS: list[tuple[int, str, str, int, str, str, list[dict[str, str]], int]] = [
    (
        1,
        "What Is Climate Change?",
        "Start with the basics",
        6,
        "Basics",
        "Understand the difference between weather and climate, and what it means when the climate changes.",
        [
            {
                "heading": "Weather and climate are different",
                "body": "Weather describes conditions over a short time, such as today's rain or sunshine. Climate describes the usual patterns of weather in a place over many years.",
            },
            {
                "heading": "What is climate change?",
                "body": "Climate change means long-term changes in temperatures and weather patterns. Some changes happen naturally, but the rapid warming observed today is mainly driven by human activities.",
            },
            {
                "heading": "Why should we care?",
                "body": "Climate change can affect heat, rainfall, ecosystems, food and water systems, homes and communities. Its effects vary by place, and the level of future harm depends partly on how much warming occurs and how societies prepare.",
            },
        ],
        1,
    ),
    (
        2,
        "Greenhouse Gases",
        "Earth's heat-trapping gases",
        7,
        "Science",
        "Learn how greenhouse gases warm Earth and why adding more of them changes the balance.",
        [
            {
                "heading": "A natural process",
                "body": "Greenhouse gases absorb and re-emit some of the heat leaving Earth's surface. This natural greenhouse effect makes Earth warm enough for life as we know it.",
            },
            {
                "heading": "When the balance changes",
                "body": "Human activities add extra greenhouse gases, including carbon dioxide and methane. This strengthens the greenhouse effect and causes additional warming.",
            },
        ],
        2,
    ),
    (
        3,
        "Human Activities",
        "How our choices affect emissions",
        8,
        "Causes",
        "Explore how energy, transport, industry and land use contribute to greenhouse-gas emissions.",
        [
            {
                "heading": "Burning fossil fuels",
                "body": "Coal, oil and natural gas release carbon dioxide when burned. These fuels are used for electricity, heating, transport and industrial processes.",
            },
            {
                "heading": "Land and forests",
                "body": "Forests store carbon and absorb carbon dioxide as they grow. Clearing or damaging forests can release stored carbon and reduce future absorption.",
            },
        ],
        3,
    ),
    (
        4,
        "Global Impacts",
        "Climate change and everyday life",
        8,
        "Impacts",
        "Explore how a changing climate can affect people, wildlife, cities, food and water.",
        [
            {
                "heading": "Impacts are not the same everywhere",
                "body": "Climate change can increase risks from heat, heavy rainfall, drought and rising seas. Which risks matter most depends on local conditions and how prepared communities are.",
            },
            {
                "heading": "People and nature",
                "body": "Changing climate conditions can put pressure on ecosystems, health, agriculture, infrastructure and livelihoods. Adapting and reducing emissions both matter.",
            },
        ],
        4,
    ),
    (
        5,
        "Solutions and Hope",
        "Ways to make a difference",
        7,
        "Action",
        "Discover how communities, governments, businesses and individuals can contribute to climate solutions.",
        [
            {
                "heading": "Reduce emissions",
                "body": "Cleaner electricity, efficient buildings, low-emission transport, reduced waste and protecting nature can all contribute to lower emissions.",
            },
            {
                "heading": "Prepare for impacts",
                "body": "Communities can also adapt by preparing for heat, improving flood protection, protecting green spaces and making infrastructure more resilient.",
            },
            {
                "heading": "Action at different levels",
                "body": "Individual choices can help, but large-scale progress also depends on public policy, infrastructure, businesses and collective action.",
            },
        ],
        5,
    ),
]

# Existing IDs 1-5 are preserved so prior quiz_attempts remain valid.
SEED_QUESTIONS: list[tuple[int, int, str, list[str], int, str, int]] = [
    (
        1, 1, "Which statement best describes climate?",
        ["The weather at one moment", "The usual pattern of weather over many years", "Tomorrow's forecast", "Only the temperature today"],
        1, "Climate describes typical weather patterns over a long period; weather describes short-term conditions.", 1,
    ),
    (
        2, 1, "What does climate change mean?",
        ["Only a cold day", "A change in the daily forecast", "Long-term changes in climate patterns", "Rain during one afternoon"],
        2, "Climate change refers to long-term changes in temperatures and weather patterns.", 2,
    ),
    (
        3, 1, "What is the main driver of the rapid global warming observed today?",
        ["Human activities that increase greenhouse gases", "The Moon's phases", "The changing seasons", "One storm by itself"],
        0, "Human activities, especially burning fossil fuels, increase greenhouse gases and are the main driver of current global warming.", 3,
    ),
    (
        4, 2, "What do greenhouse gases do in Earth's atmosphere?",
        ["They stop all sunlight", "They absorb and re-emit some heat", "They remove all clouds", "They make weather stop"],
        1, "Greenhouse gases absorb and re-emit some heat leaving Earth's surface, warming the lower atmosphere.", 1,
    ),
    (
        5, 5, "Which is one way communities can prepare for climate impacts?",
        ["Ignore local risks", "Remove all green spaces", "Plan for heat and flooding", "Stop collecting information"],
        2, "Planning for risks such as heat and flooding helps communities adapt to climate impacts.", 1,
    ),
    # Added in v0.2.0 to ensure every lesson has quiz coverage.
    (
        6, 2, "Which pair are major greenhouse gases added by human activities?",
        ["Oxygen and nitrogen", "Argon and helium", "Carbon dioxide and methane", "Neon and hydrogen"],
        2, "Human activities add extra carbon dioxide and methane, strengthening the natural greenhouse effect.", 2,
    ),
    (
        7, 3, "What happens when fossil fuels like coal, oil and natural gas are burned?",
        ["They release carbon dioxide", "They absorb carbon dioxide", "They cool the atmosphere", "They only produce water vapour"],
        0, "Burning coal, oil and natural gas releases carbon dioxide for electricity, heating, transport and industry.", 1,
    ),
    (
        8, 3, "Why does clearing forests worsen climate change?",
        ["It creates new coal deposits", "It releases stored carbon and cuts future CO₂ absorption", "It traps sunlight underground", "It increases oxygen levels to dangerous highs"],
        1, "Forests store carbon and absorb CO₂ as they grow; damaging them reverses both benefits.", 2,
    ),
    (
        9, 4, "Do climate change impacts affect every community in the exact same way?",
        ["Only islands experience any change", "Only winter temperatures change", "Every city has the exact same risk", "Risks depend on local conditions and community preparedness"],
        3, "Which climate risks matter most depends on local geography, exposure and how well prepared communities are.", 1,
    ),
    (
        10, 4, "Which action is an example of adapting to climate change?",
        ["Preparing homes, health and green spaces for climate risks", "Ignoring heat and flooding forecasts", "Removing coastal flood defences", "Stopping all climate data collection"],
        0, "Adaptation means preparing people, infrastructure and ecosystems to handle changing climate conditions.", 2,
    ),
    (
        11, 5, "What is true about individual choices versus wider collective action?",
        ["Only personal habits ever matter", "Both personal choices and wider policy, business and community action matter", "Neither individuals nor governments can cut emissions", "Only weather forecasts reduce emissions"],
        1, "Individual choices help, while large-scale progress also relies on policy, infrastructure, businesses and collective action.", 2,
    ),
]


def init_db() -> None:
    """Create tables/indexes and idempotently seed starter lessons and questions."""
    db_path = get_db_path()
    db_path.parent.mkdir(parents=True, exist_ok=True)
    with closing(get_connection()) as connection:
        connection.execute("PRAGMA journal_mode = WAL")
        connection.executescript(
            """
            CREATE TABLE IF NOT EXISTS lessons (
                id INTEGER PRIMARY KEY,
                title TEXT NOT NULL,
                subtitle TEXT NOT NULL,
                estimated_minutes INTEGER NOT NULL,
                category TEXT NOT NULL,
                summary TEXT NOT NULL,
                sections_json TEXT NOT NULL,
                sort_order INTEGER NOT NULL
            );

            CREATE TABLE IF NOT EXISTS quiz_questions (
                id INTEGER PRIMARY KEY,
                lesson_id INTEGER NOT NULL REFERENCES lessons(id),
                prompt TEXT NOT NULL,
                options_json TEXT NOT NULL,
                correct_index INTEGER NOT NULL,
                explanation TEXT NOT NULL,
                sort_order INTEGER NOT NULL
            );

            CREATE TABLE IF NOT EXISTS quiz_attempts (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                learner_id TEXT NOT NULL,
                question_id INTEGER NOT NULL REFERENCES quiz_questions(id),
                selected_index INTEGER NOT NULL,
                is_correct INTEGER NOT NULL,
                created_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS lesson_completions (
                learner_id TEXT NOT NULL,
                lesson_id INTEGER NOT NULL REFERENCES lessons(id),
                completed_at TEXT NOT NULL,
                PRIMARY KEY (learner_id, lesson_id)
            );

            CREATE INDEX IF NOT EXISTS idx_quiz_questions_lesson_id
                ON quiz_questions(lesson_id);

            CREATE INDEX IF NOT EXISTS idx_quiz_attempts_learner_question
                ON quiz_attempts(learner_id, question_id);
            """
        )

        # INSERT OR IGNORE preserves existing learner records while filling missing seed rows.
        for lesson_id, title, subtitle, minutes, category, summary, sections, order in SEED_LESSONS:
            connection.execute(
                """INSERT OR IGNORE INTO lessons
                (id, title, subtitle, estimated_minutes, category, summary, sections_json, sort_order)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
                (lesson_id, title, subtitle, minutes, category, summary, json.dumps(sections), order),
            )

        for qid, lesson_id, prompt, options, correct, explanation, order in SEED_QUESTIONS:
            connection.execute(
                """INSERT OR IGNORE INTO quiz_questions
                (id, lesson_id, prompt, options_json, correct_index, explanation, sort_order)
                VALUES (?, ?, ?, ?, ?, ?, ?)""",
                (qid, lesson_id, prompt, json.dumps(options), correct, explanation, order),
            )

        connection.commit()


@asynccontextmanager
async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
    init_db()
    yield


app = FastAPI(
    title="ClimateWise API",
    description="Backend for the ClimateWise climate education mobile app.",
    version="0.2.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=parse_cors_origins(),
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)


# ---- Request & Response Models ----

class LessonSection(BaseModel):
    heading: str
    body: str


class LessonSummary(BaseModel):
    id: int
    title: str
    subtitle: str
    estimated_minutes: int
    category: str
    summary: str
    question_count: int


class LessonDetail(LessonSummary):
    sections: list[LessonSection]


class LessonCompletion(BaseModel):
    learner_id: str = Field(default="demo-learner", min_length=1, max_length=80)


class LessonCompletionOut(BaseModel):
    success: bool
    lesson_id: int
    completed_at: str
    message: str


class QuizQuestionOut(BaseModel):
    id: int
    lesson_id: int
    prompt: str
    options: list[str]


class QuizSubmission(BaseModel):
    question_id: int
    selected_option: int = Field(ge=0, le=9)
    learner_id: str = Field(default="demo-learner", min_length=1, max_length=80)


class LearnerQuizStats(BaseModel):
    attempted: int
    correct: int
    accuracy_percent: int
    unique_questions_answered: int
    first_attempt_accuracy_percent: int


class QuizSubmissionOut(BaseModel):
    question_id: int
    is_correct: bool
    is_first_attempt: bool
    correct_option: int
    correct_answer: str
    explanation: str
    learner_stats: LearnerQuizStats


class LessonProgressItem(BaseModel):
    lesson_id: int
    title: str
    completed: bool
    completed_at: str | None
    total_questions: int
    answered_questions: int
    first_attempt_correct: int


class ProgressOut(BaseModel):
    learner_id: str
    lessons_completed: int
    total_lessons: int
    lesson_completion_percent: int
    completed_lesson_ids: list[int]
    quiz_attempts: int
    correct_answers: int
    quiz_accuracy_percent: int
    unique_questions_answered: int
    total_questions: int
    first_attempt_accuracy_percent: int
    per_lesson_progress: list[LessonProgressItem]


# ---- Helpers ----

def _pct(part: int, total: int) -> int:
    return round((part / total) * 100) if total else 0


def _first_attempt_stats(connection: sqlite3.Connection, learner_id: str) -> tuple[int, int]:
    row = connection.execute(
        """SELECT
               COUNT(*) AS unique_questions,
               COALESCE(SUM(is_correct), 0) AS first_correct
           FROM quiz_attempts
           WHERE id IN (
               SELECT MIN(id)
               FROM quiz_attempts
               WHERE learner_id = ?
               GROUP BY question_id
           )""",
        (learner_id,),
    ).fetchone()
    return int(row["unique_questions"]), int(row["first_correct"])


def lesson_from_row(row: sqlite3.Row, include_sections: bool = False) -> dict[str, Any]:
    result: dict[str, Any] = {
        "id": row["id"],
        "title": row["title"],
        "subtitle": row["subtitle"],
        "estimated_minutes": row["estimated_minutes"],
        "category": row["category"],
        "summary": row["summary"],
        "question_count": row["question_count"],
    }
    if include_sections:
        result["sections"] = json.loads(row["sections_json"])
    return result


# ---- Endpoints ----

@app.get("/")
def root() -> dict[str, str]:
    return {"app": "ClimateWise API", "version": "0.2.0", "status": "running", "docs": "/docs"}


@app.get("/api/health")
def health() -> dict[str, str]:
    try:
        with closing(get_connection()) as connection:
            connection.execute("SELECT 1").fetchone()
    except sqlite3.Error as exc:
        raise HTTPException(status_code=503, detail="Database unavailable") from exc
    return {"status": "ok", "service": "climatewise-api", "database": "ok"}


@app.get("/api/lessons", response_model=list[LessonSummary])
def list_lessons() -> list[dict[str, Any]]:
    with closing(get_connection()) as connection:
        rows = connection.execute(
            """SELECT l.*, COUNT(q.id) AS question_count
               FROM lessons l
               LEFT JOIN quiz_questions q ON q.lesson_id = l.id
               GROUP BY l.id
               ORDER BY l.sort_order"""
        ).fetchall()
    return [lesson_from_row(row) for row in rows]


@app.get("/api/lessons/{lesson_id}", response_model=LessonDetail)
def get_lesson(lesson_id: int) -> dict[str, Any]:
    with closing(get_connection()) as connection:
        row = connection.execute(
            """SELECT l.*, COUNT(q.id) AS question_count
               FROM lessons l
               LEFT JOIN quiz_questions q ON q.lesson_id = l.id
               WHERE l.id = ?
               GROUP BY l.id""",
            (lesson_id,),
        ).fetchone()
    if row is None:
        raise HTTPException(status_code=404, detail="Lesson not found")
    return lesson_from_row(row, include_sections=True)


@app.post("/api/lessons/{lesson_id}/complete", response_model=LessonCompletionOut)
def complete_lesson(lesson_id: int, payload: LessonCompletion) -> dict[str, Any]:
    timestamp = now_utc()
    with closing(get_connection()) as connection:
        exists = connection.execute("SELECT id FROM lessons WHERE id = ?", (lesson_id,)).fetchone()
        if exists is None:
            raise HTTPException(status_code=404, detail="Lesson not found")
        connection.execute(
            """INSERT INTO lesson_completions (learner_id, lesson_id, completed_at)
               VALUES (?, ?, ?)
               ON CONFLICT(learner_id, lesson_id) DO UPDATE SET completed_at = excluded.completed_at""",
            (payload.learner_id, lesson_id, timestamp),
        )
        connection.commit()
    return {
        "success": True,
        "lesson_id": lesson_id,
        "completed_at": timestamp,
        "message": "Lesson marked complete",
    }


@app.get("/api/quiz/questions", response_model=list[QuizQuestionOut])
def list_quiz_questions(lesson_id: int | None = None) -> list[dict[str, Any]]:
    with closing(get_connection()) as connection:
        if lesson_id is None:
            rows = connection.execute("SELECT * FROM quiz_questions ORDER BY lesson_id, sort_order").fetchall()
        else:
            rows = connection.execute(
                "SELECT * FROM quiz_questions WHERE lesson_id = ? ORDER BY sort_order",
                (lesson_id,),
            ).fetchall()
    # Response model QuizQuestionOut also ensures correct_index can never be exposed.
    return [
        {
            "id": row["id"],
            "lesson_id": row["lesson_id"],
            "prompt": row["prompt"],
            "options": json.loads(row["options_json"]),
        }
        for row in rows
    ]


@app.post("/api/quiz/submit", response_model=QuizSubmissionOut)
def submit_quiz_answer(payload: QuizSubmission) -> dict[str, Any]:
    with closing(get_connection()) as connection:
        row = connection.execute("SELECT * FROM quiz_questions WHERE id = ?", (payload.question_id,)).fetchone()
        if row is None:
            raise HTTPException(status_code=404, detail="Question not found")
        options = json.loads(row["options_json"])
        if payload.selected_option >= len(options):
            raise HTTPException(status_code=422, detail="Selected option is out of range")

        prior_count = connection.execute(
            "SELECT COUNT(*) AS n FROM quiz_attempts WHERE learner_id = ? AND question_id = ?",
            (payload.learner_id, payload.question_id),
        ).fetchone()["n"]
        is_first_attempt = prior_count == 0

        is_correct = payload.selected_option == row["correct_index"]
        connection.execute(
            """INSERT INTO quiz_attempts
               (learner_id, question_id, selected_index, is_correct, created_at)
               VALUES (?, ?, ?, ?, ?)""",
            (payload.learner_id, payload.question_id, payload.selected_option, int(is_correct), now_utc()),
        )
        connection.commit()

        stats = connection.execute(
            """SELECT COUNT(*) AS attempted, COALESCE(SUM(is_correct), 0) AS correct
               FROM quiz_attempts WHERE learner_id = ?""",
            (payload.learner_id,),
        ).fetchone()
        unique_q, first_correct = _first_attempt_stats(connection, payload.learner_id)

    attempted = int(stats["attempted"])
    correct = int(stats["correct"])
    return {
        "question_id": payload.question_id,
        "is_correct": is_correct,
        "is_first_attempt": is_first_attempt,
        "correct_option": row["correct_index"],
        "correct_answer": options[row["correct_index"]],
        "explanation": row["explanation"],
        "learner_stats": {
            "attempted": attempted,
            "correct": correct,
            "accuracy_percent": _pct(correct, attempted),
            "unique_questions_answered": unique_q,
            "first_attempt_accuracy_percent": _pct(first_correct, unique_q),
        },
    }


@app.get("/api/progress/{learner_id}", response_model=ProgressOut)
def get_progress(learner_id: str) -> dict[str, Any]:
    with closing(get_connection()) as connection:
        lessons = connection.execute("SELECT id, title FROM lessons ORDER BY sort_order").fetchall()
        total_lessons = len(lessons)
        total_questions = int(connection.execute("SELECT COUNT(*) AS n FROM quiz_questions").fetchone()["n"])

        completion_rows = connection.execute(
            "SELECT lesson_id, completed_at FROM lesson_completions WHERE learner_id = ?",
            (learner_id,),
        ).fetchall()
        completed_map = {int(r["lesson_id"]): r["completed_at"] for r in completion_rows}

        quiz_stats = connection.execute(
            """SELECT COUNT(*) AS attempted, COALESCE(SUM(is_correct), 0) AS correct
               FROM quiz_attempts WHERE learner_id = ?""",
            (learner_id,),
        ).fetchone()
        attempted = int(quiz_stats["attempted"])
        correct = int(quiz_stats["correct"])
        unique_q, first_correct = _first_attempt_stats(connection, learner_id)

        lesson_q_rows = connection.execute(
            """SELECT
                   l.id AS lesson_id,
                   COUNT(DISTINCT q.id) AS total_questions,
                   COUNT(DISTINCT fa.question_id) AS answered_questions,
                   COALESCE(SUM(CASE WHEN fa.is_correct = 1 THEN 1 ELSE 0 END), 0) AS first_attempt_correct
               FROM lessons l
               LEFT JOIN quiz_questions q ON q.lesson_id = l.id
               LEFT JOIN (
                   SELECT qa.question_id, qa.is_correct
                   FROM quiz_attempts qa
                   WHERE qa.id IN (
                       SELECT MIN(id)
                       FROM quiz_attempts
                       WHERE learner_id = ?
                       GROUP BY question_id
                   )
               ) fa ON fa.question_id = q.id
               GROUP BY l.id
               ORDER BY l.sort_order""",
            (learner_id,),
        ).fetchall()
        q_map = {int(r["lesson_id"]): r for r in lesson_q_rows}

    per_lesson_progress = [
        {
            "lesson_id": int(lesson["id"]),
            "title": lesson["title"],
            "completed": int(lesson["id"]) in completed_map,
            "completed_at": completed_map.get(int(lesson["id"])),
            "total_questions": int(q_map[int(lesson["id"])]["total_questions"]),
            "answered_questions": int(q_map[int(lesson["id"])]["answered_questions"]),
            "first_attempt_correct": int(q_map[int(lesson["id"])]["first_attempt_correct"]),
        }
        for lesson in lessons
    ]
    completed_ids = sorted(completed_map.keys())
    return {
        "learner_id": learner_id,
        "lessons_completed": len(completed_ids),
        "total_lessons": total_lessons,
        "lesson_completion_percent": _pct(len(completed_ids), total_lessons),
        "completed_lesson_ids": completed_ids,
        "quiz_attempts": attempted,
        "correct_answers": correct,
        "quiz_accuracy_percent": _pct(correct, attempted),
        "unique_questions_answered": unique_q,
        "total_questions": total_questions,
        "first_attempt_accuracy_percent": _pct(first_correct, unique_q),
        "per_lesson_progress": per_lesson_progress,
    }