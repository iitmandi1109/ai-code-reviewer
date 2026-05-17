import sys
import os
sys.path.insert(0, os.path.abspath(
    os.path.join(os.path.dirname(__file__), '..')
))

from src.github.formatter import ReviewFormatter

# Sample raw review from our agent
raw_review = """
### Summary
The code has critical security vulnerabilities that must be fixed
before merging. SQL injection and use of eval() make this code
extremely dangerous.

### Issues Found

**[CRITICAL] [SECURITY]** — Line 4
SQL injection vulnerability. User input is directly interpolated
into SQL query string without sanitization.
Suggestion: Use parameterized queries instead.

**[CRITICAL] [SECURITY]** — Line 5
Use of eval() on user-controlled data is extremely dangerous.
Attackers can execute arbitrary code.
Suggestion: Remove eval() completely, use safe alternatives.

**[HIGH] [MISSING]** — Line 1
Function missing docstring and type hints.
Suggestion: Add proper documentation and type annotations.

### Positive Observations
The function name get_user is clear and descriptive.

### Verdict
REQUEST_CHANGES
"""

formatter = ReviewFormatter()

print("Formatting review...")
structured = formatter.format_review(
    raw_review=raw_review,
    filename="src/services/user_service.py"
)

print(f"\nVerdict     : {structured.summary.verdict}")
print(f"Total issues: {structured.summary.total_issues}")
print(f"Critical    : {structured.summary.critical_count}")
print(f"Comments    : {len(structured.comments)}")

print("\n--- Individual Comments ---")
for c in structured.comments:
    print(f"Line {c.line_number} | {c.severity} | "
          f"{c.category} | {c.message[:50]}...")

print("\n--- GitHub Markdown Preview ---")
markdown = formatter.to_github_markdown(structured)
print(markdown[:800])