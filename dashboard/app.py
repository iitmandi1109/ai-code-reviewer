# ============================================================
# dashboard/app.py
#
# Streamlit dashboard for AI Code Review Agent.
# Shows evaluation results, live reviews, score trends.
#
# Run with: streamlit run dashboard/app.py
# ============================================================

import sys
import os
sys.path.insert(0, os.path.abspath(
    os.path.join(os.path.dirname(__file__), '..')
))

import streamlit as st
import plotly.graph_objects as go
import plotly.express as px

# ── Page config ───────────────────────────────────────────
st.set_page_config(
    page_title="AI Code Review Agent",
    page_icon="🤖",
    layout="wide"
)

# ── Header ────────────────────────────────────────────────
st.title("🤖 AI Code Review Agent")
st.markdown("*Automated PR reviews using RAG + ReAct agents*")
st.divider()

# ── Sidebar ───────────────────────────────────────────────
st.sidebar.title("Navigation")
page = st.sidebar.radio(
    "Go to",
    ["📊 Dashboard", "🔍 Live Review", "📈 Evaluation", "🏗️ Architecture"]
)

# ══════════════════════════════════════════════════════════
# PAGE 1 — DASHBOARD
# ══════════════════════════════════════════════════════════
if page == "📊 Dashboard":
    st.header("📊 System Overview")

    # Metrics row
    col1, col2, col3, col4 = st.columns(4)

    with col1:
        st.metric(
            label="Baseline Score",
            value="0.45",
            delta=None
        )
    with col2:
        st.metric(
            label="After Prompt Fix",
            value="0.61",
            delta="+0.16 ↑"
        )
    with col3:
        st.metric(
            label="PRs Reviewed",
            value="5",
            delta=None
        )
    with col4:
        st.metric(
            label="Avg Response Time",
            value="~25s",
            delta=None
        )

    st.divider()

    # Score improvement chart
    st.subheader("Score Improvement Over Iterations")

    fig = go.Figure()
    fig.add_trace(go.Scatter(
        x=["Baseline", "Prompt Fix v1", "Prompt Fix v2", "Target"],
        y=[0.45, 0.61, 0.61, 0.75],
        mode="lines+markers",
        name="Overall Score",
        line=dict(color="#0068C9", width=3),
        marker=dict(size=10)
    ))
    fig.add_hline(
        y=0.70,
        line_dash="dash",
        line_color="green",
        annotation_text="Target: 0.70"
    )
    fig.update_layout(
        yaxis=dict(range=[0, 1], title="Score"),
        xaxis=dict(title="Iteration"),
        height=300
    )
    st.plotly_chart(fig, use_container_width=True)

    # Dimension scores
    st.subheader("Score by Dimension")

    col1, col2 = st.columns(2)

    with col1:
        dimensions = [
            "Issue Detection",
            "False Positives",
            "Suggestion Quality",
            "Verdict Accuracy"
        ]
        before = [0.55, 0.30, 0.70, 0.25]
        after  = [0.65, 0.55, 0.80, 0.45]

        fig2 = go.Figure()
        fig2.add_trace(go.Bar(
            name="Before Fix",
            x=dimensions,
            y=before,
            marker_color="#FF6B6B"
        ))
        fig2.add_trace(go.Bar(
            name="After Fix",
            x=dimensions,
            y=after,
            marker_color="#0068C9"
        ))
        fig2.update_layout(
            barmode="group",
            yaxis=dict(range=[0, 1]),
            height=300,
            title="Before vs After Prompt Fix"
        )
        st.plotly_chart(fig2, use_container_width=True)

    with col2:
        # Radar chart
        categories = [
            "Issue Detection",
            "False Positives",
            "Suggestion Quality",
            "Verdict Accuracy",
            "Issue Detection"
        ]
        values_after = [0.65, 0.55, 0.80, 0.45, 0.65]

        fig3 = go.Figure(go.Scatterpolar(
            r=values_after,
            theta=categories,
            fill="toself",
            name="Current",
            line_color="#0068C9"
        ))
        fig3.update_layout(
            polar=dict(radialaxis=dict(visible=True, range=[0, 1])),
            height=300,
            title="Agent Capability Radar"
        )
        st.plotly_chart(fig3, use_container_width=True)

# ══════════════════════════════════════════════════════════
# PAGE 2 — LIVE REVIEW
# ══════════════════════════════════════════════════════════
elif page == "🔍 Live Review":
    st.header("🔍 Live Code Review")
    st.markdown("Paste any Python code and get an AI review instantly.")

    col1, col2 = st.columns(2)

    with col1:
        st.subheader("Input Code")
        code_input = st.text_area(
            "Paste Python code here",
            height=300,
            value='''def get_user(user_id):
    query = f"SELECT * FROM users WHERE id = {user_id}"
    result = db.execute(query)
    return result'''
        )

        filename = st.text_input(
            "Filename",
            value="src/services/user_service.py"
        )

        run_review = st.button(
            "🚀 Run AI Review",
            type="primary",
            use_container_width=True
        )

    with col2:
        st.subheader("AI Review")

        if run_review and code_input:
            with st.spinner("Agent thinking... calling tools..."):
                try:
                    from src.agent.graph import review_code

                    review = review_code(
                        code=code_input,
                        filename=filename,
                        pr_context={
                            "number": 99,
                            "title": "Live Review",
                            "repo": "demo/repo"
                        }
                    )
                    st.markdown(review)

                    # Show verdict badge
                    if "APPROVE" in review and "REQUEST" not in review:
                        st.success("✅ Verdict: APPROVE")
                    elif "REQUEST_CHANGES" in review:
                        st.error("❌ Verdict: REQUEST CHANGES")
                    else:
                        st.warning("💬 Verdict: NEEDS DISCUSSION")

                except Exception as e:
                    st.error(f"Error: {e}")
        else:
            st.info("Paste code and click 'Run AI Review' to start")

# ══════════════════════════════════════════════════════════
# PAGE 3 — EVALUATION
# ══════════════════════════════════════════════════════════
elif page == "📈 Evaluation":
    st.header("📈 Evaluation Results")

    # Eval dataset samples
    st.subheader("Evaluation Dataset")

    eval_data = [
        {
            "Sample ID": "sec_001",
            "Difficulty": "Easy",
            "Expected Verdict": "REQUEST_CHANGES",
            "Issues": "SQL injection, plaintext password",
            "Score": "0.72"
        },
        {
            "Sample ID": "good_001",
            "Difficulty": "Easy",
            "Expected Verdict": "APPROVE",
            "Issues": "None — clean code",
            "Score": "0.61"
        },
        {
            "Sample ID": "perf_001",
            "Difficulty": "Medium",
            "Expected Verdict": "REQUEST_CHANGES",
            "Issues": "O(n³) complexity",
            "Score": "0.58"
        },
        {
            "Sample ID": "err_001",
            "Difficulty": "Medium",
            "Expected Verdict": "REQUEST_CHANGES",
            "Issues": "Missing error handling",
            "Score": "0.55"
        },
        {
            "Sample ID": "bug_001",
            "Difficulty": "Hard",
            "Expected Verdict": "REQUEST_CHANGES",
            "Issues": "Subtle mutation bug",
            "Score": "0.48"
        },
    ]

    st.dataframe(eval_data, use_container_width=True)

    # Score by difficulty
    st.subheader("Score by Difficulty")
    fig4 = px.bar(
        x=["Easy", "Medium", "Hard"],
        y=[0.665, 0.565, 0.480],
        color=["Easy", "Medium", "Hard"],
        color_discrete_map={
            "Easy":   "#0068C9",
            "Medium": "#FF8C00",
            "Hard":   "#FF6B6B"
        },
        labels={"x": "Difficulty", "y": "Score"}
    )
    fig4.add_hline(y=0.70, line_dash="dash", annotation_text="Target")
    fig4.update_layout(height=300, showlegend=False)
    st.plotly_chart(fig4, use_container_width=True)

    st.subheader("Key Findings")
    st.markdown("""
    **What evaluation revealed:**
    - Agent too aggressive on clean code → low precision
    - Strong at detecting security issues (SQL injection, eval)
    - Weak at detecting subtle bugs (mutation, off-by-one)
    - Suggestion quality consistently high (0.80)

    **Fixes applied:**
    - Updated system prompt with explicit APPROVE criteria
    - Added severity calibration guidance
    - Score improved from **0.45 → 0.61** (+36%)

    **Next steps:**
    - Fine-tune on labeled dataset → target 0.75+
    - Add more hard samples to dataset
    - Implement human feedback loop
    """)

# ══════════════════════════════════════════════════════════
# PAGE 4 — ARCHITECTURE
# ══════════════════════════════════════════════════════════
elif page == "🏗️ Architecture":
    st.header("🏗️ System Architecture")

    st.markdown("""
    ## How It Works
                GitHub PR opened
      ↓
POST /webhook  (FastAPI)
      ↓
Verify HMAC signature
      ↓
Background task triggered
      ↓
Parse PR diff → AST chunks  (Phase 2)
      ↓
RAG retrieval from ChromaDB  (Phase 3)
      ↓
ReAct Agent with 4 tools     (Phase 4)
├── search_similar_code
├── run_linter (flake8)
├── check_security (bandit)
└── get_file_context
      ↓
Structured output (Pydantic)  (Phase 5)
      ↓
Post inline PR comments       (GitHub API)
                ## Tech Stack
    """)

    col1, col2, col3 = st.columns(3)

    with col1:
        st.markdown("""
        **Backend**
        - FastAPI (webhook server)
        - Python 3.11
        - uvicorn (ASGI server)
        - ngrok (local tunnel)
        """)

    with col2:
        st.markdown("""
        **AI / ML**
        - LangGraph (agent)
        - ChromaDB (vector DB)
        - sentence-transformers
        - OpenAI GPT-4o-mini
        """)

    with col3:
        st.markdown("""
        **Evaluation**
        - LLM-as-judge (GPT-4o)
        - RAGAS-inspired metrics
        - Custom eval dataset
        - Plotly visualizations
        """)

    st.divider()
    st.subheader("GenAI Concepts Covered")

    concepts = [
        ["RAG", "Retrieval Augmented Generation with ChromaDB"],
        ["Embeddings", "sentence-transformers all-MiniLM-L6-v2"],
        ["Vector DB", "ChromaDB with cosine similarity + HNSW index"],
        ["ReAct Agent", "Reason + Act loop with LangGraph state machine"],
        ["Tool Use", "Function calling with 4 specialized tools"],
        ["AST Parsing", "Code-aware chunking vs naive line splitting"],
        ["Structured Output", "Pydantic schema enforcement on LLM output"],
        ["LLM Evaluation", "LLM-as-judge with 4 scoring dimensions"],
        ["Prompt Engineering", "Iterative improvement measured by eval scores"],
        ["HMAC Security", "Webhook signature verification"],
    ]

    for concept, description in concepts:
        st.markdown(f"**{concept}** — {description}")