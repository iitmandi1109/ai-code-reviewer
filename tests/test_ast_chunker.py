# ============================================================
# tests/test_ast_chunker.py
#
# Tests the AST chunker with a sample Python file.
# We don't need GitHub for this — just pass raw Python code.
# ============================================================
import sys
import os

# Add parent directory to path so we can import src
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from src.parser.ast_chunker import ASTChunker

# Sample Python code — pretend this is a file from a PR
sample_code = """
class UserService:
    \"\"\"Handles all user operations.\"\"\"

    def __init__(self, db):
        self.db = db

    def get_user(self, user_id: int):
        \"\"\"Fetch user by ID.\"\"\"
        return self.db.query(user_id)

    def delete_user(self, user_id: int):
        \"\"\"Delete a user.\"\"\"
        self.db.delete(user_id)


def calculate_total(items: list) -> float:
    \"\"\"Calculate total price of items.\"\"\"
    if not items:
        return 0.0
    return sum(item.price for item in items)
"""

# Pretend lines 5-7 were changed in the PR
changed_lines = {5, 6, 7}

# Run the chunker
chunker = ASTChunker()
chunks = chunker.chunk_file(
    source_code=sample_code,
    filename="src/services/user_service.py",
    changed_lines=changed_lines
)

# Print results
print(f"\nTotal chunks found: {len(chunks)}\n")
for chunk in chunks:
    print(f"{'='*50}")
    print(f"Name      : {chunk.name}")
    print(f"Type      : {chunk.chunk_type}")
    print(f"Lines     : {chunk.start_line} - {chunk.end_line}")
    print(f"Changed   : {chunk.is_changed}")
    print(f"Docstring : {chunk.docstring}")
    print(f"Content preview:")
    # Show first 3 lines of content
    preview = "\n".join(chunk.content.split("\n")[:3])
    print(f"{preview}")
    print()