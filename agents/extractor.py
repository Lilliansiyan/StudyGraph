import json
import re
import anthropic
from models.schemas import KnowledgePoint, Dependency, SubjectType
from agents.rag_store import build_vectorstore, retrieve_chunks


client = anthropic.Anthropic()


def _call_and_parse(prompt: str, max_tokens: int, max_retries: int = 3) -> list:
    last_err = None
    for attempt in range(max_retries):
        message = client.messages.create(
            model="claude-opus-4-7",
            max_tokens=max_tokens,
            messages=[{"role": "user", "content": prompt}]
        )
        raw = next(b.text for b in message.content if hasattr(b, "text")).strip()
        start, end = raw.find("["), raw.rfind("]")
        if start == -1 or end == -1:
            last_err = ValueError(f"未找到JSON数组 (attempt {attempt+1}): {raw[:100]}")
            continue
        json_str = raw[start:end + 1]
        json_str = re.sub(r",\s*([}\]])", r"\1", json_str)
        try:
            return json.loads(json_str)
        except json.JSONDecodeError as e:
            last_err = e
            continue
    raise last_err


def extract_knowledge_points(text: str, subject_name: str, subject_type: SubjectType) -> list[KnowledgePoint]:
    # 构建向量检索库，检索最相关内容块
    store = build_vectorstore(text)
    query = f"{subject_name} 重要知识点 核心概念 考试重点"
    context = retrieve_chunks(store, query, k=8)

    prompt = f"""你是一个课程分析专家。请从以下课程材料中提取知识点。

科目：{subject_name}
科目类型：{"做题依赖型（重点刷题）" if subject_type == SubjectType.problem_based else "知识掌握型（重点理解概念）"}

材料内容（RAG检索最相关片段）：
{context}

请提取所有重要知识点，以JSON数组格式返回，每个知识点包含：
- id: 知识点唯一ID（snake_case，如 "limit_definition"）
- name: 知识点名称（中文，简洁）
- description: 一句话描述该知识点的核心内容
- weight: 重要性权重 1.0-3.0（3.0为最高频考点）
- estimated_hours: 预估掌握所需时长（小时，0.5-4.0）
- source: 该知识点在材料中来自的章节标题或所在主题区域（如"第三章 成本理论"），若无明确章节则填""

只返回JSON数组，不要其他文字。"""

    data = _call_and_parse(prompt, max_tokens=4096)
    return [KnowledgePoint(**item) for item in data]


def generate_dependencies(knowledge_points: list[KnowledgePoint], subject_name: str) -> list[Dependency]:
    points_text = "\n".join([f"- {kp.id}: {kp.name}（{kp.description}）" for kp in knowledge_points])

    prompt = f"""你是一个{subject_name}课程专家。以下是该课程的知识点列表：

{points_text}

请分析这些知识点之间的学习依赖关系：如果必须先掌握A才能学B，则A→B是一条依赖。

以JSON数组格式返回依赖关系，每条包含：
- from_id: 前置知识点ID
- to_id: 后置知识点ID

注意：
1. 只写直接依赖，不写传递依赖
2. 不要产生循环依赖
3. 没有依赖关系的知识点不需要列出

只返回JSON数组，不要其他文字。"""

    data = _call_and_parse(prompt, max_tokens=2048)

    valid_ids = {kp.id for kp in knowledge_points}
    return [
        Dependency(**item) for item in data
        if item["from_id"] in valid_ids and item["to_id"] in valid_ids
    ]
