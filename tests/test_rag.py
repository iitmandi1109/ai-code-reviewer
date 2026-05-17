import sys
import os
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

print("Step 1 - imports starting...")

from src.parser.ast_chunker import ASTChunker
from src.rag.retriever import RAGRetriever

print("Step 2 - imports done")

# ── Step 1: Create some fake codebase chunks ──────────────
sample_codebase = """
def get_user_by_id(user_id: int):
    \"\"\"Fetch a user from database by their ID.\"\"\"
    return db.query(User).filter(User.id == user_id).first()

def get_user_by_email(email: str):
    \"\"\"Fetch a user from database by their email.\"\"\"
    return db.query(User).filter(User.email == email).first()

def delete_user(user_id: int):
    \"\"\"Delete a user from the database.\"\"\"
    user = get_user_by_id(user_id)
    db.delete(user)
    db.commit()
"""

print("Step 3 - chunking codebase...")
chunker = ASTChunker()
codebase_chunks = chunker.chunk_file(
    source_code=sample_codebase,
    filename="src/services/user_service.py"
)
print(f"Step 4 - got {len(codebase_chunks)} chunks")

print("Step 5 - initializing retriever...")
retriever = RAGRetriever()
print("Step 6 - retriever ready")

print("Step 7 - indexing codebase...")
retriever.index_codebase(codebase_chunks)
print("Step 8 - indexing done")

# ── Step 4: Simulate a PR chunk ───────────────────────────
pr_code = """
def find_user(uid: int):
    \"\"\"Find user by their unique identifier.\"\"\"
    return database.find(uid)
"""

print("Step 9 - chunking PR code...")
pr_chunks = chunker.chunk_file(
    source_code=pr_code,
    filename="src/services/search_service.py",
    changed_lines={2, 3, 4}
)
print(f"Step 10 - got {len(pr_chunks)} PR chunks")

if pr_chunks:
    print("Step 11 - retrieving context...")
    context = retriever.retrieve_context(pr_chunks[0])
    print(f"Step 12 - context retrieved!")
    print(f"\nChunks retrieved : {context['chunks_retrieved']}")
    print(f"Similar code found: {len(context['similar_code'])}")
    print(f"\n{'='*50}")
    print("CONTEXT STRING PREVIEW:")
    print(context['context_string'][:500])
else:
    print("ERROR - no PR chunks found!")