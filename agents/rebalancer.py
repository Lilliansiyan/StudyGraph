from datetime import date, timedelta
from models.schemas import StudyPlan, KnowledgeGraph, Subject


def _mastered_ids(plan: StudyPlan) -> set[str]:
    return {t.knowledge_point_id for t in plan.daily_tasks if t.mastery_level == "mastered"}


def _struggling_ids(plan: StudyPlan) -> set[str]:
    return {t.knowledge_point_id for t in plan.daily_tasks if t.mastery_level == "dont_understand"}


def should_rebalance(plan: StudyPlan, subject: Subject) -> tuple[bool, str]:
    today = date.today().isoformat()
    tomorrow = (date.today() + timedelta(days=1)).isoformat()

    today_incomplete = sum(
        t.estimated_hours for t in plan.daily_tasks
        if t.date == today and not t.completed
    )
    tomorrow_hours = sum(t.estimated_hours for t in plan.daily_tasks if t.date == tomorrow)
    if today_incomplete + tomorrow_hours > subject.daily_study_hours * 1.2:
        return True, "overload"

    mastered = _mastered_ids(plan)
    exam = date.fromisoformat(subject.exam_date)
    days_left = max((exam - date.today()).days, 0)
    remaining_hours = sum(
        t.estimated_hours for t in plan.daily_tasks
        if t.date >= today and t.knowledge_point_id not in mastered and not t.completed
    )
    if days_left > 0 and remaining_hours > days_left * subject.daily_study_hours:
        return True, "behind_schedule"

    if _struggling_ids(plan):
        return True, "user_flagged"

    return False, ""


def rebalance(plan: StudyPlan, graph: KnowledgeGraph, subject: Subject) -> StudyPlan:
    from agents.planner import generate_study_plan

    mastered = _mastered_ids(plan)
    struggling = _struggling_ids(plan)

    remaining_kps = [kp for kp in graph.knowledge_points if kp.id not in mastered]

    # Boost struggling KPs
    adjusted_kps = []
    for kp in remaining_kps:
        if kp.id in struggling:
            adjusted_kps.append(kp.model_copy(update={"estimated_hours": kp.estimated_hours * 1.5}))
        else:
            adjusted_kps.append(kp)

    # Trim to fit available capacity: drop lowest-weight KPs when time runs short
    today = date.today()
    exam = date.fromisoformat(subject.exam_date)
    days_left = max((exam - today).days, 0)
    available_hours = days_left * subject.daily_study_hours
    total_needed = sum(kp.estimated_hours for kp in adjusted_kps)

    if days_left > 0 and total_needed > available_hours:
        sorted_kps = sorted(adjusted_kps, key=lambda kp: -kp.weight)
        trimmed: list = []
        used = 0.0
        for kp in sorted_kps:
            if used >= available_hours:
                break
            remaining_cap = available_hours - used
            if kp.estimated_hours <= remaining_cap:
                trimmed.append(kp)
                used += kp.estimated_hours
            elif remaining_cap >= 0.5:
                trimmed.append(kp.model_copy(update={"estimated_hours": remaining_cap}))
                used = available_hours
        adjusted_kps = trimmed

    remaining_ids = {kp.id for kp in adjusted_kps}
    remaining_deps = [
        d for d in graph.dependencies
        if d.from_id in remaining_ids and d.to_id in remaining_ids
    ]

    return generate_study_plan(
        subject_id=plan.subject_id,
        knowledge_points=adjusted_kps,
        dependencies=remaining_deps,
        exam_date=subject.exam_date,
        daily_study_hours=subject.daily_study_hours,
    )
