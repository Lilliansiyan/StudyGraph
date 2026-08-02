import json
from datetime import date, timedelta
from models.schemas import KnowledgePoint, Dependency, StudyPlan, DailyTask


def topological_sort(knowledge_points: list[KnowledgePoint], dependencies: list[Dependency]) -> list[KnowledgePoint]:
    from collections import defaultdict, deque

    in_degree = {kp.id: 0 for kp in knowledge_points}
    adj = defaultdict(list)

    for dep in dependencies:
        adj[dep.from_id].append(dep.to_id)
        in_degree[dep.to_id] += 1

    # 按 weight 降序初始化队列（高权重先学）
    queue = deque(sorted(
        [kp for kp in knowledge_points if in_degree[kp.id] == 0],
        key=lambda x: -x.weight
    ))

    result = []
    kp_map = {kp.id: kp for kp in knowledge_points}

    while queue:
        node = queue.popleft()
        result.append(node)
        for neighbor_id in sorted(adj[node.id], key=lambda x: -kp_map[x].weight):
            in_degree[neighbor_id] -= 1
            if in_degree[neighbor_id] == 0:
                queue.append(kp_map[neighbor_id])

    # Cyclic nodes never reach in_degree 0 — append them at the end rather than silently drop
    if len(result) < len(knowledge_points):
        seen = {kp.id for kp in result}
        result += [kp for kp in knowledge_points if kp.id not in seen]

    return result


def generate_study_plan(
    subject_id: str,
    knowledge_points: list[KnowledgePoint],
    dependencies: list[Dependency],
    exam_date: str,
    daily_study_hours: float = 2.0
) -> StudyPlan:
    ordered_points = topological_sort(knowledge_points, dependencies)

    today = date.today()
    exam = date.fromisoformat(exam_date)
    days_remaining = (exam - today).days

    if days_remaining <= 0:
        raise ValueError("考试日期已过或就是今天，无法生成计划")

    daily_tasks: list[DailyTask] = []
    current_date = today
    hours_used_today = 0.0

    for kp in ordered_points:
        hours_needed = kp.estimated_hours
        while hours_needed > 0:
            if current_date >= exam:
                break
            available = daily_study_hours - hours_used_today
            if available <= 0:
                current_date += timedelta(days=1)
                hours_used_today = 0.0
                available = daily_study_hours

            chunk = min(hours_needed, available)
            daily_tasks.append(DailyTask(
                date=current_date.isoformat(),
                knowledge_point_id=kp.id,
                knowledge_point_name=kp.name,
                estimated_hours=chunk,
            ))
            hours_used_today += chunk
            hours_needed -= chunk

    return StudyPlan(
        subject_id=subject_id,
        total_days=days_remaining,
        daily_tasks=daily_tasks,
        created_at=today.isoformat(),
    )
