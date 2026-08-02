import os
import asyncio
from pathlib import Path
from contextlib import asynccontextmanager
from dotenv import load_dotenv

load_dotenv()
from fastapi import FastAPI, UploadFile, File, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from database import init_db, save_subject, get_subject, save_knowledge_graph, get_knowledge_graph, save_study_plan, get_study_plan, get_all_subjects
from models.schemas import SubjectCreate, Subject, KnowledgeGraph, Dependency, StudyPlan, CheckinItem, CheckinResponse
from utils.file_parser import parse_file
from agents.extractor import extract_knowledge_points, generate_dependencies
from agents.planner import generate_study_plan
from agents.rebalancer import should_rebalance, rebalance

UPLOAD_DIR = "uploads"
MAX_UPLOAD_BYTES = 50 * 1024 * 1024  # 50 MB


def get_client_ip(request: Request) -> str:
    forwarded = request.headers.get("X-Forwarded-For")
    if forwarded:
        return forwarded.split(",")[0].strip()
    return request.client.host or "unknown"


@asynccontextmanager
async def lifespan(app: FastAPI):
    await init_db()
    os.makedirs(UPLOAD_DIR, exist_ok=True)
    yield


app = FastAPI(title="备考智能规划助手", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

# ── 科目管理 ──────────────────────────────────────────

@app.get("/subjects", response_model=list[Subject])
async def list_subjects(request: Request):
    return await get_all_subjects(get_client_ip(request))


@app.post("/subjects", response_model=Subject)
async def create_subject(data: SubjectCreate, request: Request):
    subject = Subject(**data.model_dump())
    return await save_subject(subject, get_client_ip(request))


@app.get("/subjects/{subject_id}", response_model=Subject)
async def get_subject_info(subject_id: str):
    subject = await get_subject(subject_id)
    if not subject:
        raise HTTPException(status_code=404, detail="科目不存在")
    return subject


# ── 材料上传 + 知识点提取 ──────────────────────────────

@app.post("/subjects/{subject_id}/upload", response_model=KnowledgeGraph)
async def upload_material(subject_id: str, file: UploadFile = File(...)):
    subject = await get_subject(subject_id)
    if not subject:
        raise HTTPException(status_code=404, detail="科目不存在")

    content = await file.read()
    if len(content) > MAX_UPLOAD_BYTES:
        raise HTTPException(status_code=413, detail="文件超过 50MB 限制")

    # Sanitize filename to prevent path traversal
    safe_name = Path(file.filename or "upload").name
    file_path = os.path.join(UPLOAD_DIR, f"{subject_id}_{safe_name}")

    try:
        with open(file_path, "wb") as f:
            f.write(content)

        try:
            text = parse_file(file_path)
        except ValueError as e:
            raise HTTPException(status_code=400, detail=str(e))

        # Run blocking Claude calls in a thread to avoid blocking the event loop
        knowledge_points = await asyncio.to_thread(
            extract_knowledge_points, text, subject.name, subject.subject_type
        )
        dependencies = await asyncio.to_thread(
            generate_dependencies, knowledge_points, subject.name
        )
    finally:
        if os.path.exists(file_path):
            os.remove(file_path)

    graph = KnowledgeGraph(
        subject_id=subject_id,
        knowledge_points=knowledge_points,
        dependencies=dependencies,
        confirmed=False,
    )
    await save_knowledge_graph(graph)
    return graph


# ── 知识图谱查看 + 用户编辑确认 ──────────────────────

@app.get("/subjects/{subject_id}/knowledge-graph", response_model=KnowledgeGraph)
async def get_graph(subject_id: str):
    graph = await get_knowledge_graph(subject_id)
    if not graph:
        raise HTTPException(status_code=404, detail="请先上传材料")
    return graph


@app.put("/subjects/{subject_id}/knowledge-graph/dependencies")
async def update_dependencies(subject_id: str, dependencies: list[Dependency]):
    graph = await get_knowledge_graph(subject_id)
    if not graph:
        raise HTTPException(status_code=404, detail="请先上传材料")
    graph.dependencies = dependencies
    await save_knowledge_graph(graph)
    return {"message": "依赖关系已更新"}


@app.post("/subjects/{subject_id}/knowledge-graph/confirm")
async def confirm_graph(subject_id: str):
    graph = await get_knowledge_graph(subject_id)
    if not graph:
        raise HTTPException(status_code=404, detail="请先上传材料")
    graph.confirmed = True
    await save_knowledge_graph(graph)
    return {"message": "知识图谱已确认，可以生成学习计划"}


# ── 学习计划生成 ──────────────────────────────────────

@app.post("/subjects/{subject_id}/study-plan", response_model=StudyPlan)
async def create_study_plan(subject_id: str):
    subject = await get_subject(subject_id)
    if not subject:
        raise HTTPException(status_code=404, detail="科目不存在")

    graph = await get_knowledge_graph(subject_id)
    if not graph or not graph.confirmed:
        raise HTTPException(status_code=400, detail="请先确认知识图谱")

    try:
        plan = generate_study_plan(
            subject_id=subject_id,
            knowledge_points=graph.knowledge_points,
            dependencies=graph.dependencies,
            exam_date=subject.exam_date,
            daily_study_hours=subject.daily_study_hours,
        )
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))

    await save_study_plan(plan)
    return plan


@app.get("/subjects/{subject_id}/study-plan", response_model=StudyPlan)
async def get_plan(subject_id: str):
    plan = await get_study_plan(subject_id)
    if not plan:
        raise HTTPException(status_code=404, detail="请先生成学习计划")
    return plan


@app.post("/subjects/{subject_id}/study-plan/checkin", response_model=CheckinResponse)
async def checkin(subject_id: str, items: list[CheckinItem]):
    subject = await get_subject(subject_id)
    if not subject:
        raise HTTPException(status_code=404, detail="科目不存在")

    plan = await get_study_plan(subject_id)
    if not plan:
        raise HTTPException(status_code=404, detail="请先生成学习计划")

    update_map = {(item.date, item.knowledge_point_id): item for item in items}
    for task in plan.daily_tasks:
        key = (task.date, task.knowledge_point_id)
        if key in update_map:
            upd = update_map[key]
            task.completed = upd.completed
            if upd.mastery_level is not None:
                task.mastery_level = upd.mastery_level

    needs_rebalance, reason = should_rebalance(plan, subject)

    if needs_rebalance:
        graph = await get_knowledge_graph(subject_id)
        try:
            plan = rebalance(plan, graph, subject)
        except ValueError:
            needs_rebalance = False
            reason = ""

    await save_study_plan(plan)
    return CheckinResponse(plan=plan, rebalanced=needs_rebalance, rebalance_reason=reason or None)


app.mount("/", StaticFiles(directory="static", html=True), name="static")
