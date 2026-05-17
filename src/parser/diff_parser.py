# ============================================================
# src/parser/diff_parser.py
#
# Fetches and parses the diff from a GitHub Pull Request.
#
# THEORY — GitHub API:
# When we receive a webhook, it tells us a PR was opened.
# But it doesn't include the actual code changes.
# We use PyGithub library to fetch the full diff.
#
# PyGithub is a Python wrapper around GitHub's REST API.
# Instead of writing raw HTTP requests, we use Python objects.
#
# Flow:
# PR number + repo name
#       ↓
# Connect to GitHub API
#       ↓
# Fetch list of changed files
#       ↓
# For each file — extract added lines + metadata
#       ↓
# Return list of ParsedFile objects
# ============================================================

from dataclasses import dataclass
# dataclass — automatically generates __init__, __repr__ etc
# for simple data container classes. Less boilerplate.

from github import Github
# PyGithub — Python library for GitHub API
# Lets us interact with GitHub using Python objects
# instead of raw HTTP requests

from src.config import settings


# ============================================================
# DATA CLASSES
# These are simple containers that hold structured data.
# Think of them as typed dictionaries.
#
# THEORY — dataclass vs dict:
# dict  → {"filename": "app.py", "content": "..."}  no type safety
# dataclass → ParsedFile(filename="app.py", ...)     type safe, cleaner
# ============================================================

@dataclass
class ParsedHunk:
    """
    A hunk is one block of changes in a diff.
    A single file can have multiple hunks if changes
    are in different parts of the file.

    Example hunk:
    @@ -10,6 +10,12 @@
    - old line
    + new line
    """
    start_line: int      # line number where changes start
    added_lines: list    # list of newly added lines
    removed_lines: list  # list of deleted lines
    context_lines: list  # unchanged lines around the change


@dataclass
class ParsedFile:
    """
    Represents one changed file in the PR.
    Contains all the hunks (change blocks) in that file.
    """
    filename: str        # e.g. "src/auth/login.py"
    language: str        # e.g. "python", "javascript"
    status: str          # "added", "modified", "deleted"
    hunks: list          # list of ParsedHunk objects
    full_content: str    # entire new file content (for AST parsing)


# ============================================================
# HELPER FUNCTION — detect language from filename
# We need to know the language to parse it correctly.
# Python files → use ast module
# JavaScript → use different parser (future)
# ============================================================
def detect_language(filename: str) -> str:
    """
    Detect programming language from file extension.

    Args:
        filename: file path like "src/auth/login.py"

    Returns:
        language string like "python", "javascript", "unknown"
    """
    # Split filename on "." and take the last part
    extension = filename.split(".")[-1].lower()

    language_map = {
        "py":   "python",
        "js":   "javascript",
        "ts":   "typescript",
        "java": "java",
        "go":   "go",
        "rb":   "ruby",
        "md":   "markdown",
        "json": "json",
        "yml":  "yaml",
        "yaml": "yaml",
    }

    # .get() returns "unknown" if extension not in map
    return language_map.get(extension, "unknown")


# ============================================================
# HELPER FUNCTION — parse a raw diff patch string
#
# THEORY — Diff patch format:
# GitHub gives us the diff as a raw string like:
# "@@ -1,4 +1,6 @@\n-old line\n+new line\n context\n"
#
# We need to parse this into structured data.
# Each line starts with:
#   "+"  → added
#   "-"  → removed
#   " "  → context (unchanged)
#   "@@" → hunk header with line numbers
# ============================================================
def parse_patch(patch: str, start_line: int = 1) -> list:
    """
    Parse a raw git diff patch string into ParsedHunk objects.

    Args:
        patch: raw diff string from GitHub API
        start_line: line number where this patch starts

    Returns:
        list of ParsedHunk objects
    """
    if not patch:
        return []

    hunks = []
    current_hunk = None
    current_line = start_line

    for line in patch.split("\n"):

        # Hunk header — starts a new block of changes
        # Format: @@ -old_start,old_count +new_start,new_count @@
        if line.startswith("@@"):
            # Save previous hunk if exists
            if current_hunk:
                hunks.append(current_hunk)

            # Parse the new line number from header
            # Example: "@@ -10,6 +15,8 @@"
            # We want the +15 part (new file line number)
            try:
                new_part = line.split("+")[1].split(",")[0]
                current_line = int(new_part)
            except (IndexError, ValueError):
                current_line = 1

            # Start a new hunk
            current_hunk = ParsedHunk(
                start_line=current_line,
                added_lines=[],
                removed_lines=[],
                context_lines=[]
            )

        elif current_hunk is not None:

            # Added line — new code
            if line.startswith("+"):
                current_hunk.added_lines.append({
                    "line_number": current_line,
                    "content": line[1:]  # remove the "+" prefix
                })
                current_line += 1

            # Removed line — deleted code
            elif line.startswith("-"):
                current_hunk.removed_lines.append({
                    "line_number": current_line,
                    "content": line[1:]  # remove the "-" prefix
                })
                # Don't increment line_number — removed lines
                # don't exist in the new file

            # Context line — unchanged surrounding code
            elif line.startswith(" "):
                current_hunk.context_lines.append({
                    "line_number": current_line,
                    "content": line[1:]  # remove the " " prefix
                })
                current_line += 1

    # Don't forget the last hunk
    if current_hunk:
        hunks.append(current_hunk)

    return hunks


# ============================================================
# MAIN FUNCTION — fetch and parse PR diff
#
# This is what gets called from process_pr() in server.py
# ============================================================
def parse_pr_diff(repo_name: str, pr_number: int) -> list:
    """
    Fetch a PR from GitHub and parse all changed files.

    Args:
        repo_name: "username/repo-name"
        pr_number: PR number like 42

    Returns:
        list of ParsedFile objects — one per changed file
    """

    # Connect to GitHub API using our token
    # Github() creates an authenticated client
    github_client = Github(settings.github_token)
    # NOTE: We'll add proper GitHub token to .env in next step

    # Get the repository object
    repo = github_client.get_repo(repo_name)

    # Get the pull request object
    pr = repo.get_pull(pr_number)

    parsed_files = []

    # Loop through every file changed in this PR
    for file in pr.get_files():

        # Skip files we can't meaningfully parse
        if file.status == "deleted":
            continue

        # Detect the programming language
        language = detect_language(file.filename)

        # Parse the diff patch into structured hunks
        hunks = parse_patch(
            patch=file.patch or "",
            start_line=1
        )

        # Get the full file content for AST parsing
        # We need the complete file not just changed lines
        try:
            file_content = repo.get_contents(
                file.filename,
                ref=pr.head.sha  # get version from PR branch
            ).decoded_content.decode("utf-8")
        except Exception:
            file_content = ""

        # Build ParsedFile object
        parsed_file = ParsedFile(
            filename=file.filename,
            language=language,
            status=file.status,
            hunks=hunks,
            full_content=file_content
        )

        parsed_files.append(parsed_file)

    print(f"Parsed {len(parsed_files)} changed files from PR #{pr_number}")
    return parsed_files