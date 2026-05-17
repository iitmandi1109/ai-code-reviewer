# 🤖 AI Code Review Agent

An autonomous GitHub bot that reviews Pull Requests using RAG + ReAct agents.
Automatically detects bugs, security vulnerabilities, and style issues —
posting inline comments directly on PR diffs.

---

## 📸 How It Works

```
Developer opens PR on GitHub
          ↓
GitHub sends webhook to FastAPI server
          ↓
HMAC signature verified (security)
          ↓
PR diff fetched + parsed using AST
          ↓
Changed code embedded + RAG search in ChromaDB
          ↓
ReAct Agent runs 4 tools
├── search_similar_code  (finds similar existing code)
├── run_linter           (flake8 style check)
├── check_security       (bandit vulnerability scan)
└── get_file_context     (understands file purpose)
          ↓
Structured review built with Pydantic
          ↓
Inline comments posted to GitHub PR ✅
```

---

## 🧠 GenAI + ML Concepts Covered

| Concept | Implementation |
|---|---|
| RAG | ChromaDB + sentence-transformers |
| Embeddings | all-MiniLM-L6-v2 (384-dim vectors) |
| Vector Database | ChromaDB with HNSW cosine similarity |
| ReAct Agent | LangGraph state machine with tool loop |
| Tool Use | 4 tools — linter, security, RAG search, context |
| AST Parsing | Code-aware chunking vs naive line splitting |
| Structured Output | Pydantic schema enforcement on LLM output |
| LLM Evaluation | LLM-as-judge with 4 scoring dimensions |
| Prompt Engineering | Iterative improvement measured by eval scores |
| Webhook Security | HMAC-SHA256 signature verification |
| Async Programming | FastAPI background tasks for long LLM calls |
| Fail Fast | Pydantic settings validation at startup |

---

## 🏗️ Architecture

```
ai-code-reviewer/
├── src/
│   ├── config.py            # Pydantic settings from .env
│   ├── webhook/
│   │   └── server.py        # FastAPI webhook + HMAC verification
│   ├── parser/
│   │   ├── diff_parser.py   # PR diff fetching via GitHub API
│   │   └── ast_chunker.py   # AST-based semantic code chunking
│   ├── rag/
│   │   ├── embedder.py      # sentence-transformers embeddings
│   │   ├── vector_store.py  # ChromaDB read/write operations
│   │   └── retriever.py     # High-level RAG interface
│   ├── agent/
│   │   ├── tools.py         # 4 agent tools with @tool decorator
│   │   ├── graph.py         # LangGraph ReAct state machine
│   │   └── prompts.py       # System prompt (v2 after eval fix)
│   ├── github/
│   │   ├── formatter.py     # Raw review → Pydantic StructuredReview
│   │   └── commenter.py     # Posts inline comments via GitHub API
│   └── evaluation/
│       ├── dataset.py       # 5 labeled eval samples with ground truth
│       ├── llm_judge.py     # GPT-4o judges review quality (4 dims)
│       └── ragas_eval.py    # RAGAS-inspired RAG pipeline metrics
├── tests/
│   ├── test_webhook.py      # HMAC signature + endpoint tests
│   ├── test_ast_chunker.py  # AST chunking output tests
│   ├── test_rag.py          # Embedding + retrieval tests
│   ├── test_agent.py        # Full agent review tests
│   ├── test_formatter.py    # Structured output tests
│   └── test_evaluation.py   # LLM judge scoring tests
├── dashboard/
│   └── app.py               # Streamlit UI with live review + charts
├── .env.example             # Template for secrets
├── CLAUDE.md                # Claude Code project instructions
└── requirements.txt
```

---

## ⚙️ Setup & Installation

### Prerequisites
- Python 3.11+
- OpenAI API key → [platform.openai.com](https://platform.openai.com)
- GitHub account + personal access token

### 1. Clone the repo
```bash
git clone https://github.com/YOUR_USERNAME/ai-code-reviewer.git
cd ai-code-reviewer
```

### 2. Create virtual environment
```bash
python3 -m venv venv
source venv/bin/activate
```

### 3. Install dependencies
```bash
pip install -r requirements.txt
```

### 4. Set up environment variables
```bash
cp .env.example .env
# Open .env and fill in your API keys
```

### 5. Set Python path (Mac/Linux)
```bash
export PYTHONPATH=/path/to/ai-code-reviewer
```

---

## 🚀 Running the Project

### Start the webhook server
```bash
uvicorn src.webhook.server:app --reload --port 8000
```

### Start the Streamlit dashboard
```bash
streamlit run dashboard/app.py
```

### Run all tests
```bash
python tests/test_webhook.py
python tests/test_ast_chunker.py
python tests/test_rag.py
python tests/test_agent.py
python tests/test_formatter.py
python tests/test_evaluation.py
```

### Test webhook locally
```bash
python tests/test_webhook.py
```

---

## 📊 Evaluation Results

| Metric | Baseline | After Prompt Fix | Target |
|---|---|---|---|
| **Overall Score** | 0.45 | **0.61** | 0.75 |
| Issue Detection | 0.55 | 0.65 | 0.80 |
| False Positives | 0.30 | 0.55 | 0.70 |
| Suggestion Quality | 0.70 | 0.80 | 0.85 |
| Verdict Accuracy | 0.25 | 0.45 | 0.70 |

**Key finding:** Agent was too aggressive — flagging clean code as problematic.

**Fix applied:** Updated system prompt with explicit APPROVE criteria,
severity calibration, and balance instructions.

**Result:** Score improved from 0.45 → 0.61 **(+36% improvement)**.

---

## 🛠️ Tech Stack

| Layer | Technology |
|---|---|
| Web Framework | FastAPI + uvicorn |
| Agent Framework | LangGraph + LangChain |
| Vector Database | ChromaDB |
| Embeddings | sentence-transformers (local, free) |
| LLM | OpenAI GPT-4o-mini (agent) + GPT-4o (judge) |
| Code Analysis | Python ast + flake8 + bandit |
| GitHub Integration | PyGithub |
| Data Validation | Pydantic v2 |
| Dashboard | Streamlit + Plotly |
| Security | HMAC-SHA256 webhook verification |

---

## 🎯 Key Interview Talking Points

**"How does your RAG pipeline work?"**
> Code chunks are embedded using sentence-transformers into 384-dimensional
> vectors stored in ChromaDB. At review time the changed code is embedded
> and cosine similarity search finds top-k most similar existing functions.
> ChromaDB uses HNSW index for fast approximate nearest neighbour search.
> This gives the LLM context about YOUR codebase patterns specifically.

**"Why AST parsing over simple text chunking?"**
> Character-based chunking splits functions mid-way destroying semantic
> meaning. AST parsing extracts complete functions and classes as
> self-contained units — each chunk has one logical responsibility.
> This dramatically improves RAG retrieval quality.

**"How do you prevent the agent from looping forever?"**
> LangGraph state tracks iteration_count. A conditional edge checks
> if count >= MAX_ITERATIONS (10) and forces the graph to END —
> preventing runaway API costs regardless of tool errors.

**"How did you evaluate quality and improve it?"**
> Built a labeled dataset of 5 code samples with known ground truth issues.
> Used GPT-4o as judge scoring 4 dimensions with different weights:
> issue detection (40%), false positives (25%), suggestion quality (20%),
> verdict accuracy (15%). Baseline was 0.45. Identified agent was too
> aggressive on clean code. Updated system prompt with explicit APPROVE
> criteria. Score improved to 0.61 — a 36% gain from prompt engineering alone.

**"What is the difference between a chain and an agent?"**
> A chain is a fixed sequence of steps — always runs A then B then C.
> An agent dynamically decides which steps to take based on what it
> observes. Our agent can loop, skip tools, or call tools multiple
> times depending on intermediate results from linter and security scanner.

---

## 🔮 Future Improvements

- [ ] LoRA fine-tune Mistral-7B on labeled code review dataset
- [ ] Support JavaScript / TypeScript via tree-sitter
- [ ] Human feedback loop to improve scores over time
- [ ] Multi-file context awareness across PRs
- [ ] PR history context for repeat contributors
- [ ] Weights & Biases experiment tracking
- [ ] Docker containerisation for production deployment

---

## 📄 License

MIT License — free to use, modify, and distribute.

---

*Built as a GenAI + ML learning project. Covers RAG, agents,
embeddings, vector databases, LLM evaluation, and prompt engineering
from scratch — no magic, just code.*
# ai-code-reviewer
