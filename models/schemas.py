from pydantic import BaseModel
from typing import Optional
from enum import Enum


class SubjectType(str, Enum):
    problem_based = "problem_based"
    knowledge_based = "knowledge_based"


class MasteryLevel(str, Enum):
    mastered = "mastered"
    needs_review = "needs_review"
    dont_understand = "dont_understand"


class KnowledgePoint(BaseModel):
    id: str
    name: str
    description: str
    weight: float = 1.0  # 重要性权重，真题频率决定
    estimated_hours: float = 1.0  # 预估掌握所需时长
    source: str = ""  # 来自哪份材料


class Dependency(BaseModel):
    from_id: str  # 前置知识点
    to_id: str    # 后置知识点（需要先掌握 from 才能学 to）


class Subject(BaseModel):
    id: Optional[str] = None
    name: str
    credits: float
    exam_date: str  # ISO format: "2026-12-20"
    subject_type: SubjectType
    daily_study_hours: float = 2.0


class SubjectCreate(BaseModel):
    name: str
    credits: float
    exam_date: str
    subject_type: SubjectType
    daily_study_hours: float = 2.0


class KnowledgeGraph(BaseModel):
    subject_id: str
    knowledge_points: list[KnowledgePoint]
    dependencies: list[Dependency]
    confirmed: bool = False  # 用户是否已确认图谱


class DailyTask(BaseModel):
    date: str
    knowledge_point_id: str
    knowledge_point_name: str
    estimated_hours: float
    completed: bool = False
    mastery_level: Optional[MasteryLevel] = None


class StudyPlan(BaseModel):
    subject_id: str
    total_days: int
    daily_tasks: list[DailyTask]
    created_at: str


class RebalanceTrigger(BaseModel):
    subject_id: str
    date: str
    reason: str  # "overload" | "behind_schedule" | "user_flagged"


class CheckinItem(BaseModel):
    knowledge_point_id: str
    date: str
    completed: bool
    mastery_level: Optional[MasteryLevel] = None


class CheckinResponse(BaseModel):
    plan: StudyPlan
    rebalanced: bool
    rebalance_reason: Optional[str] = None
