# 备考智能规划助手

AI-powered exam study planner that transforms course materials into a dependency-aware, dynamically rebalancing study schedule.

> Built as part of a Tencent AI PM internship project, grounded in qualitative user research (7 semi-structured interviews across 5 disciplines).

---

## What It Does

Most students misallocate exam prep time — not from lack of effort, but because they lack objective content analysis and any mechanism to adjust plans mid-cycle. This tool addresses that gap:

1. **Upload course materials** (PDF / PPTX) → AI extracts and weights knowledge points via RAG
2. **Review the knowledge graph** → edit dependency relationships between concepts
3. **Generate a study plan** → topological sort produces a dependency-aware, weight-prioritized schedule
4. **Daily check-in** → mark tasks complete and rate your mastery; the system auto-rebalances when you fall behind

---

## Tech Stack

| Layer | Technology |
|-------|-----------|
| Backend | FastAPI + aiosqlite |
| AI / LLM | Claude API (claude-opus-4-7) |
| RAG Pipeline | LangChain + FAISS + HuggingFace sentence-transformers |
| Scheduling | Kahn's topological sort with weight-prioritized queuing |
| Rebalancing | Greedy knapsack algorithm (trims low-weight content to protect high-frequency exam topics) |
| Frontend | Vanilla JS single-page app |

---

## Setup

**Prerequisites**: Python 3.11+, an Anthropic API key

```bash
# 1. Clone and install dependencies
git clone <repo-url>
cd study_agent
pip install -r requirements.txt

# 2. Set your API key
cp .env.example .env
# Edit .env and add: ANTHROPIC_API_KEY=sk-...

# 3. Run
uvicorn main:app --reload
```

Open `http://localhost:8000` in your browser.

> **First run**: the HuggingFace embedding model (~90MB) downloads automatically and caches locally.

---

## User Flow

```
Step 1  Create subject   →  name, exam date, daily study hours, subject type
Step 2  Upload materials →  PDF or PPTX (lecture slides, past exams)
Step 3  Knowledge graph  →  review AI-extracted concepts, edit dependency edges
Step 4  Study plan       →  auto-generated schedule with countdown and stats
Step 5  Daily check-in   →  mark mastery level; plan auto-rebalances if needed
```

---

## Rebalancing Logic

The system triggers a plan rebalance when any of the following occur:

| Trigger | Condition |
|---------|-----------|
| Overload | Today's incomplete hours + tomorrow's planned hours > daily capacity × 1.2 |
| Behind schedule | Remaining hours exceed remaining capacity before exam |
| Struggling | User marks a topic as "don't understand" |

On rebalance, struggling topics get 1.5× their estimated time. If total needed exceeds available capacity, topics are sorted by weight (exam frequency) and trimmed from the bottom — ensuring high-frequency content is always covered first.

---

## Project Structure

```
study_agent/
├── main.py              # FastAPI routes
├── database.py          # aiosqlite CRUD
├── models/
│   └── schemas.py       # Pydantic models
├── agents/
│   ├── extractor.py     # RAG-based knowledge point extraction
│   ├── planner.py       # Topological sort + schedule generation
│   ├── rebalancer.py    # Dynamic rebalancing algorithm
│   └── rag_store.py     # FAISS vector store
├── utils/
│   └── file_parser.py   # PDF / PPTX text extraction
├── static/
│   └── index.html       # Single-page frontend
└── requirements.txt
```
