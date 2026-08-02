import aiosqlite
import json
import uuid
from models.schemas import Subject, KnowledgeGraph

DB_PATH = "data/study_agent.db"


async def init_db():
    import os
    os.makedirs("data", exist_ok=True)
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute("""
            CREATE TABLE IF NOT EXISTS subjects (
                id TEXT PRIMARY KEY,
                name TEXT NOT NULL,
                credits REAL,
                exam_date TEXT,
                subject_type TEXT,
                daily_study_hours REAL,
                user_id TEXT DEFAULT ''
            )
        """)
        await db.execute("""
            CREATE TABLE IF NOT EXISTS knowledge_graphs (
                subject_id TEXT PRIMARY KEY,
                data TEXT NOT NULL,
                confirmed INTEGER DEFAULT 0
            )
        """)
        await db.execute("""
            CREATE TABLE IF NOT EXISTS study_plans (
                subject_id TEXT PRIMARY KEY,
                data TEXT NOT NULL,
                created_at TEXT
            )
        """)
        await db.commit()


async def save_subject(subject: Subject, user_id: str = "") -> Subject:
    if not subject.id:
        subject.id = str(uuid.uuid4())[:8]
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute(
            "INSERT OR REPLACE INTO subjects VALUES (?,?,?,?,?,?,?)",
            (subject.id, subject.name, subject.credits,
             subject.exam_date, subject.subject_type, subject.daily_study_hours, user_id)
        )
        await db.commit()
    return subject


async def get_subject(subject_id: str) -> Subject | None:
    async with aiosqlite.connect(DB_PATH) as db:
        async with db.execute("SELECT * FROM subjects WHERE id=?", (subject_id,)) as cur:
            row = await cur.fetchone()
    if not row:
        return None
    return Subject(id=row[0], name=row[1], credits=row[2],
                   exam_date=row[3], subject_type=row[4], daily_study_hours=row[5])


async def save_knowledge_graph(graph: KnowledgeGraph):
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute(
            "INSERT OR REPLACE INTO knowledge_graphs VALUES (?,?,?)",
            (graph.subject_id, graph.model_dump_json(), int(graph.confirmed))
        )
        await db.commit()


async def get_knowledge_graph(subject_id: str) -> KnowledgeGraph | None:
    async with aiosqlite.connect(DB_PATH) as db:
        async with db.execute(
            "SELECT data FROM knowledge_graphs WHERE subject_id=?", (subject_id,)
        ) as cur:
            row = await cur.fetchone()
    if not row:
        return None
    return KnowledgeGraph.model_validate_json(row[0])


async def save_study_plan(plan):
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute(
            "INSERT OR REPLACE INTO study_plans VALUES (?,?,?)",
            (plan.subject_id, plan.model_dump_json(), plan.created_at)
        )
        await db.commit()


async def get_study_plan(subject_id: str):
    async with aiosqlite.connect(DB_PATH) as db:
        async with db.execute(
            "SELECT data FROM study_plans WHERE subject_id=?", (subject_id,)
        ) as cur:
            row = await cur.fetchone()
    if not row:
        return None
    from models.schemas import StudyPlan
    return StudyPlan.model_validate_json(row[0])


async def get_all_subjects(user_id: str = "") -> list:
    async with aiosqlite.connect(DB_PATH) as db:
        async with db.execute("SELECT * FROM subjects WHERE user_id=?", (user_id,)) as cur:
            rows = await cur.fetchall()
    return [Subject(id=r[0], name=r[1], credits=r[2],
                    exam_date=r[3], subject_type=r[4], daily_study_hours=r[5])
            for r in rows]
