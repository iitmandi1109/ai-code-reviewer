# ============================================================
# src/agent/tools.py
#
# Tools available to the ReAct agent.
#
# THEORY — What is a Tool?
# A tool is a function the LLM can choose to call.
# The LLM sees the tool name + description + parameters.
# It decides WHEN and WHETHER to call each tool.
# We define 4 tools:
#
# 1. search_similar_code  → RAG search in ChromaDB
# 2. run_linter           → static code analysis
# 3. check_security       → security vulnerability scan
# 4. get_file_context     → fetch surrounding code context
#
# THEORY — Function Calling / Tool Use:
# Modern LLMs (GPT-4, Claude) support structured tool use.
# You define tools as JSON schemas.
# LLM returns: {"tool": "run_linter", "args": {"code": "..."}}
# Your code executes the tool and returns the result.
# LLM sees the result and decides next action.
# ============================================================

import subprocess
# subprocess — runs terminal commands from Python
# We use it to run flake8 linter and bandit security scanner

import tempfile
# tempfile — creates temporary files
# We write code to temp files so linters can analyse them

import os
from langchain.tools import tool
# @tool decorator — converts a Python function into
# a LangChain tool the agent can call
# It uses the docstring as the tool description
# LLM reads the description to know when to use each tool

from src.rag.retriever import RAGRetriever
from src.rag.embedder import embed_text


# Initialize RAG retriever once at module level
# Singleton pattern — expensive to create, reuse everywhere
retriever = RAGRetriever()


# ============================================================
# TOOL 1 — search_similar_code
#
# Uses our RAG pipeline to find similar existing code.
# This grounds the review in YOUR codebase patterns.
# ============================================================
@tool
def search_similar_code(code: str) -> str:
    """
    Search the codebase for functions similar to the provided code.
    Use this tool to find existing patterns, conventions, and
    similar implementations in the codebase before reviewing.
    Returns similar code snippets with similarity scores.
    """
    try:
        # Embed the query code
        query_embedding = embed_text(code)

        # Search ChromaDB for similar chunks
        similar = retriever.vector_store.search_similar_code(
            query_embedding=query_embedding,
            top_k=3
        )

        if not similar:
            return "No similar code found in codebase."

        # Format results for LLM to read
        result = "Similar code found in codebase:\n\n"
        for i, chunk in enumerate(similar, 1):
            meta = chunk["metadata"]
            result += f"""
--- Similar Code {i} (similarity: {chunk['similarity']}) ---
File: {meta.get('filename', 'unknown')}
Function: {meta.get('name', 'unknown')}
Lines: {meta.get('start_line')} - {meta.get('end_line')}
{chunk['content'][:400]}
"""
        return result

    except Exception as e:
        return f"Error searching codebase: {str(e)}"


# ============================================================
# TOOL 2 — run_linter
#
# Runs flake8 static analysis on the code.
# Catches style issues, unused imports, undefined variables.
#
# THEORY — Static Analysis:
# Analyses code WITHOUT running it.
# Catches bugs, style violations, complexity issues.
# Flake8 = pyflakes (logic errors) + pycodestyle (PEP8)
# ============================================================
@tool
def run_linter(code: str) -> str:
    """
    Run flake8 linter on the provided Python code.
    Use this tool to check for syntax errors, style violations,
    unused imports, undefined variables, and PEP8 compliance.
    Returns a list of linting issues with line numbers.
    """
    try:
        # Write code to a temporary file
        # Linters need a file path, not raw string
        with tempfile.NamedTemporaryFile(
            mode='w',
            suffix='.py',
            delete=False
        ) as f:
            f.write(code)
            temp_path = f.name

        # Run flake8 as a subprocess
        # --max-line-length=100 allows slightly longer lines
        # capture_output=True captures stdout and stderr
        result = subprocess.run(
            ["flake8", "--max-line-length=100", temp_path],
            capture_output=True,
            text=True
        )

        # Clean up temp file
        os.unlink(temp_path)

        if result.stdout:
            # Replace temp file path with "code" for readability
            output = result.stdout.replace(temp_path, "code")
            return f"Linting issues found:\n{output}"
        else:
            return "No linting issues found. Code passes flake8 checks."

    except FileNotFoundError:
        return "flake8 not installed. Install with: pip install flake8"
    except Exception as e:
        return f"Error running linter: {str(e)}"


# ============================================================
# TOOL 3 — check_security
#
# Runs bandit security scanner on the code.
# Catches common security vulnerabilities.
#
# THEORY — SAST (Static Application Security Testing):
# Analyses source code for security vulnerabilities
# without executing it. Bandit checks for:
# - SQL injection risks
# - Hardcoded passwords
# - Insecure random number generation
# - Shell injection vulnerabilities
# - Use of dangerous functions (eval, exec)
# ============================================================
@tool
def check_security(code: str) -> str:
    """
    Run bandit security scanner on the provided Python code.
    Use this tool to check for security vulnerabilities like
    SQL injection, hardcoded secrets, insecure functions,
    shell injection, and other common security issues.
    Returns severity-rated security findings.
    """
    try:
        # Write to temp file
        with tempfile.NamedTemporaryFile(
            mode='w',
            suffix='.py',
            delete=False
        ) as f:
            f.write(code)
            temp_path = f.name

        # Run bandit
        # -ll = only show medium and high severity
        # -i  = show issue confidence
        result = subprocess.run(
            ["bandit", "-ll", "-i", temp_path],
            capture_output=True,
            text=True
        )

        os.unlink(temp_path)

        output = result.stdout.replace(temp_path, "code")

        if "No issues identified" in output:
            return "No security issues found."
        elif output.strip():
            return f"Security issues found:\n{output}"
        else:
            return "Security scan complete. No critical issues."

    except FileNotFoundError:
        return "bandit not installed. Install with: pip install bandit"
    except Exception as e:
        return f"Error running security scan: {str(e)}"


# ============================================================
# TOOL 4 — get_file_context
#
# Returns metadata about what file the code belongs to.
# Helps agent understand the broader context.
# ============================================================
@tool
def get_file_context(filename: str) -> str:
    """
    Get context information about a file being reviewed.
    Use this tool to understand what module/package a file
    belongs to, its purpose, and how it fits in the project.
    Returns file path analysis and module context.
    """
    try:
        parts = filename.split("/")

        context = f"""
File Analysis:
- Full path: {filename}
- Module: {'.'.join(parts[:-1]) if len(parts) > 1 else 'root'}
- File name: {parts[-1]}
- Type: {'test file' if 'test' in filename else 'source file'}
- Layer: {_detect_layer(filename)}
"""
        return context

    except Exception as e:
        return f"Error getting file context: {str(e)}"


def _detect_layer(filename: str) -> str:
    """Detect architectural layer from filename."""
    filename_lower = filename.lower()
    if any(x in filename_lower for x in ["api", "webhook", "route", "endpoint"]):
        return "API/Controller layer"
    elif any(x in filename_lower for x in ["service", "business", "logic"]):
        return "Service/Business logic layer"
    elif any(x in filename_lower for x in ["model", "schema", "entity"]):
        return "Data model layer"
    elif any(x in filename_lower for x in ["repo", "database", "db", "store"]):
        return "Data access layer"
    elif any(x in filename_lower for x in ["util", "helper", "common"]):
        return "Utility layer"
    else:
        return "Unknown layer"


# Export all tools as a list for the agent
TOOLS = [
    search_similar_code,
    run_linter,
    check_security,
    get_file_context
]