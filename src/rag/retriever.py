# ============================================================
# src/rag/retriever.py
#
# High-level RAG interface used by the agent.
#
# THEORY — RAG (Retrieval Augmented Generation):
# Instead of relying only on what the LLM learned during
# training, we RETRIEVE relevant context at query time
# and AUGMENT the prompt with it.
#
# Without RAG:
# LLM only knows general Python best practices
#
# With RAG:
# LLM knows general practices + YOUR specific codebase
# patterns + YOUR team's coding standards
#
# This is the difference between a generic code reviewer
# and one that understands YOUR project specifically.
#
# Flow:
# Changed chunk from PR
#       ↓
# Embed the chunk
#       ↓
# Search ChromaDB for similar existing code
#       ↓
# Search ChromaDB for relevant standards
#       ↓
# Build context string for LLM prompt
# ============================================================

from src.rag.embedder import embed_text
from src.rag.vector_store import VectorStore
from src.parser.ast_chunker import CodeChunk


class RAGRetriever:
    """
    Retrieves relevant context for code review.

    Given a changed code chunk from a PR, finds:
    1. Similar existing code in the codebase
    2. Relevant coding standards
    3. Builds a context string ready for LLM prompt
    """

    def __init__(self):
        """Initialize with a VectorStore instance."""
        self.vector_store = VectorStore()

    def retrieve_context(
        self,
        chunk: CodeChunk,
        top_k_code: int = 3,
        top_k_standards: int = 2
    ) -> dict:
        """
        Retrieve all relevant context for reviewing a chunk.

        Args:
            chunk: the changed CodeChunk to review
            top_k_code: similar code chunks to retrieve
            top_k_standards: relevant standards to retrieve

        Returns:
            dict with similar_code, standards, context_string
        """

        # STEP 1 — Embed the query chunk
        # We embed name + docstring + content together
        # for richest semantic representation
        query_text = f"{chunk.name} {chunk.docstring} {chunk.content}"
        query_embedding = embed_text(query_text)

        # STEP 2 — Find similar existing code
        similar_code = self.vector_store.search_similar_code(
            query_embedding=query_embedding,
            top_k=top_k_code
        )

        # STEP 3 — Find relevant coding standards
        standards = self.vector_store.search_standards(
            query_embedding=query_embedding,
            top_k=top_k_standards
        )

        # STEP 4 — Build context string for LLM prompt
        # This is what gets injected into the prompt
        context_string = self._build_context_string(
            chunk=chunk,
            similar_code=similar_code,
            standards=standards
        )

        return {
            "similar_code":     similar_code,
            "standards":        standards,
            "context_string":   context_string,
            "chunks_retrieved": len(similar_code) + len(standards)
        }

    def _build_context_string(
        self,
        chunk: CodeChunk,
        similar_code: list,
        standards: list
    ) -> str:
        """
        Build a formatted context string for the LLM prompt.

        THEORY — Context window management:
        LLMs have a maximum token limit per request.
        We must fit: system prompt + context + changed code
        + response format all within that limit.
        We truncate retrieved chunks to avoid overflow.

        Args:
            chunk: the chunk being reviewed
            similar_code: list of similar existing chunks
            standards: list of relevant coding standards

        Returns:
            formatted string ready to inject into LLM prompt
        """
        parts = []

        # ── Section 1: The code being reviewed ────────────
        parts.append(f"""
## Code Being Reviewed
File: {chunk.filename}
Function/Class: {chunk.name}
Lines: {chunk.start_line} - {chunk.end_line}

```python
{chunk.content}
```
""")

        # ── Section 2: Similar existing code ──────────────
        if similar_code:
            parts.append("## Similar Code in Codebase")
            for i, code in enumerate(similar_code, 1):
                meta = code["metadata"]
                sim  = code["similarity"]
                # Truncate long chunks to save tokens
                content_preview = code["content"][:500]
                parts.append(f"""
### Similar Code {i} (similarity: {sim})
File: {meta.get('filename', 'unknown')}
Function: {meta.get('name', 'unknown')}
{content_preview}
""")

        # ── Section 3: Relevant standards ─────────────────
        if standards:
            parts.append("## Relevant Coding Standards")
            for standard in standards:
                parts.append(standard["content"][:300])

        return "\n".join(parts)

    def index_codebase(self, chunks: list):
        """
        Index a list of CodeChunks into ChromaDB.
        Called once when setting up the project,
        then incrementally as new code is merged.

        Args:
            chunks: list of CodeChunk objects to index
        """
        from src.rag.embedder import embed_chunks

        if not chunks:
            print("No chunks to index")
            return

        # Embed all chunks
        embedded = embed_chunks(chunks)

        # Store in ChromaDB
        self.vector_store.add_code_chunks(embedded)

        print(f"Indexed {len(chunks)} chunks into codebase")