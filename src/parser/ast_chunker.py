# ============================================================
# src/parser/ast_chunker.py
#
# Breaks Python code into meaningful chunks using AST.
#
# THEORY — Why AST over simple line splitting?
#
# Simple split (BAD):
#   chunk 1 → lines 1-10   (half a function)
#   chunk 2 → lines 11-20  (other half + start of class)
#   Result → broken context, poor RAG retrieval
#
# AST split (GOOD):
#   chunk 1 → complete function get_user()
#   chunk 2 → complete class UserService
#   Result → meaningful units, great RAG retrieval
#
# THEORY — What is a Token in LLMs?
# LLMs don't read characters — they read tokens.
# Token ≈ 4 characters on average.
# "Hello world" = 2 tokens
# Each LLM has a max token limit per request.
# We track token count per chunk to stay within limits.
# ============================================================
import sys
import os
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

import ast
# Python built-in — parses Python source code into a tree
# ast.parse()     → converts code string to AST
# ast.walk()      → traverses all nodes in the tree
# ast.FunctionDef → represents a function
# ast.ClassDef    → represents a class

import textwrap
# Python built-in — handles text indentation
# textwrap.dedent() removes common leading whitespace

from dataclasses import dataclass, field
from typing import Optional


# ============================================================
# DATA CLASS — CodeChunk
#
# One chunk = one meaningful unit of code
# (a function, a class, or a module-level block)
# This is what gets embedded and stored in ChromaDB in Phase 3
# ============================================================
@dataclass
class CodeChunk:
    """
    Represents one meaningful unit of code extracted by AST.

    This is the fundamental unit that flows through our entire
    pipeline:
    Phase 2 → creates chunks
    Phase 3 → embeds chunks into ChromaDB
    Phase 4 → agent retrieves relevant chunks
    Phase 5 → agent reviews chunks and posts comments
    """
    chunk_id: str          # unique id e.g. "login.py::get_user"
    filename: str          # which file e.g. "src/auth/login.py"
    chunk_type: str        # "function", "class", "module"
    name: str              # function/class name e.g. "get_user"
    content: str           # the actual source code
    start_line: int        # where it starts in the file
    end_line: int          # where it ends in the file
    is_changed: bool       # is this chunk part of the PR diff?
    docstring: str = ""    # existing docstring if any
    decorators: list = field(default_factory=list)  # @decorators


# ============================================================
# HELPER — extract source lines from file
#
# ast gives us line numbers but not the actual source text.
# We need to slice the original source lines ourselves.
# ============================================================
def extract_source(source_lines: list, start: int, end: int) -> str:
    """
    Extract source code lines from a file.

    Args:
        source_lines: all lines of the file as a list
        start: start line number (1-indexed from AST)
        end: end line number (1-indexed from AST)

    Returns:
        source code as a clean string
    """
    # AST uses 1-indexed line numbers
    # Python lists use 0-indexed — so subtract 1
    lines = source_lines[start - 1:end]
    raw = "\n".join(lines)

    # dedent removes unnecessary leading whitespace
    # so indented class methods look clean when extracted
    return textwrap.dedent(raw)


# ============================================================
# HELPER — get decorators as strings
#
# Decorators like @property, @staticmethod, @app.route
# are important context for understanding a function.
# We extract them as strings to include in the chunk.
# ============================================================
def get_decorators(node, source_lines: list) -> list:
    """
    Extract decorator names from a function or class node.

    Args:
        node: AST node (FunctionDef or ClassDef)
        source_lines: all lines of source file

    Returns:
        list of decorator strings e.g. ["@property", "@staticmethod"]
    """
    decorators = []
    for decorator in node.decorator_list:
        # Get the line containing the decorator
        line = source_lines[decorator.lineno - 1].strip()
        decorators.append(line)
    return decorators


# ============================================================
# HELPER — check if a line number falls in changed hunks
#
# Not all code in a file was changed by the PR.
# We only want to flag chunks that actually changed.
# This checks if a given line is inside a changed hunk.
# ============================================================
def is_line_changed(line_number: int, changed_lines: set) -> bool:
    """
    Check if a specific line was changed in the PR diff.

    Args:
        line_number: line to check
        changed_lines: set of all changed line numbers

    Returns:
        True if this line was part of the PR changes
    """
    return line_number in changed_lines


# ============================================================
# MAIN CLASS — ASTChunker
#
# Takes a complete Python file and returns a list of CodeChunks
# One chunk per function, one chunk per class.
# ============================================================
class ASTChunker:
    """
    Parses Python source code into meaningful CodeChunk objects
    using Python's built-in AST module.

    Usage:
        chunker = ASTChunker()
        chunks = chunker.chunk_file(
            source_code="def foo(): ...",
            filename="app.py",
            changed_lines={10, 11, 12}
        )
    """

    def __init__(self, max_chunk_lines: int = 50):
        """
        Args:
            max_chunk_lines: maximum lines per chunk.
            If a function is longer than this, we split it.
            Default 50 lines keeps chunks within LLM context.
        """
        self.max_chunk_lines = max_chunk_lines

    def chunk_file(
        self,
        source_code: str,
        filename: str,
        changed_lines: Optional[set[int]] = None
    ) -> list:
        """
        Main method — parse a Python file into CodeChunks.

        Args:
            source_code: complete Python file as string
            filename: file path for metadata
            changed_lines: set of line numbers changed in PR

        Returns:
            list of CodeChunk objects
        """
        if not source_code.strip():
            return []

        changed_lines = changed_lines or set()
        chunks = []

        # STEP 1 — Parse source code into AST
        # ast.parse() converts the string into a tree
        # If code has syntax errors this raises SyntaxError
        try:
            tree = ast.parse(source_code)
        except SyntaxError as e:
            print(f"Syntax error in {filename}: {e}")
            return []

        # STEP 2 — Split source into individual lines
        # We need this to extract actual source text
        source_lines = source_code.split("\n")

        # STEP 3 — Walk the AST tree
        # ast.walk() visits every node in the tree
        # We look for FunctionDef and ClassDef nodes
        for node in ast.walk(tree):

            # ── FUNCTIONS ──────────────────────────────────
            # ast.FunctionDef → regular functions
            # ast.AsyncFunctionDef → async functions
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):

                chunk = self._process_function(
                    node=node,
                    source_lines=source_lines,
                    filename=filename,
                    changed_lines=changed_lines
                )
                if chunk:
                    chunks.append(chunk)

            # ── CLASSES ────────────────────────────────────
            # ast.ClassDef → class definitions
            # We extract the class signature + docstring
            # (individual methods are extracted as functions above)
            elif isinstance(node, ast.ClassDef):

                chunk = self._process_class(
                    node=node,
                    source_lines=source_lines,
                    filename=filename,
                    changed_lines=changed_lines
                )
                if chunk:
                    chunks.append(chunk)

        print(f"Extracted {len(chunks)} chunks from {filename}")
        return chunks

    def _process_function(
        self,
        node,
        source_lines: list,
        filename: str,
        changed_lines: set
    ) -> Optional[CodeChunk]:
        """
        Process a FunctionDef AST node into a CodeChunk.
        """
        start_line = node.lineno
        end_line = node.end_lineno

        # Extract the actual source code for this function
        content = extract_source(source_lines, start_line, end_line)

        # Extract existing docstring if any
        docstring = ast.get_docstring(node) or ""

        # Get decorators e.g. @staticmethod @property
        decorators = get_decorators(node, source_lines)

        # Check if any line of this function was changed in PR
        function_lines = set(range(start_line, end_line + 1))
        is_changed = bool(function_lines & changed_lines)
        # & = set intersection — lines in BOTH sets

        # Build unique chunk ID
        chunk_id = f"{filename}::{node.name}"

        return CodeChunk(
            chunk_id=chunk_id,
            filename=filename,
            chunk_type="function",
            name=node.name,
            content=content,
            start_line=start_line,
            end_line=end_line,
            is_changed=is_changed,
            docstring=docstring,
            decorators=decorators
        )

    def _process_class(
        self,
        node,
        source_lines: list,
        filename: str,
        changed_lines: set
    ) -> Optional[CodeChunk]:
        """
        Process a ClassDef AST node into a CodeChunk.
        We extract just the class header + docstring,
        not the full class body (methods are separate chunks).
        """
        start_line = node.lineno

        # Find end of class header — just until first method
        # This avoids duplicating method code in class chunk
        if node.body:
            # End at the first method/attribute definition
            header_end = node.body[0].lineno - 1
        else:
            header_end = node.end_lineno

        content = extract_source(source_lines, start_line, header_end)
        docstring = ast.get_docstring(node) or ""
        decorators = get_decorators(node, source_lines)

        class_lines = set(range(start_line, node.end_lineno + 1))
        is_changed = bool(class_lines & changed_lines)

        chunk_id = f"{filename}::class::{node.name}"

        return CodeChunk(
            chunk_id=chunk_id,
            filename=filename,
            chunk_type="class",
            name=node.name,
            content=content,
            start_line=start_line,
            end_line=node.end_lineno,
            is_changed=is_changed,
            docstring=docstring,
            decorators=decorators
        )