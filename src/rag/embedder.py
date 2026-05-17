# ============================================================
# src/rag/embedder.py
#
# Converts code chunks into vector embeddings.
#
# THEORY — Embedding Models:
# We use sentence-transformers library which runs LOCALLY
# No API calls, no cost, no internet needed after download.
#
# Model: "all-MiniLM-L6-v2"
# - 384 dimensional vectors
# - Fast and lightweight
# - Great for semantic similarity tasks
# - Downloads automatically on first run (~90MB)
#
# Alternative: OpenAI "text-embedding-3-small"
# - 1536 dimensions
# - Higher quality but costs money per API call
# - Needs internet connection
#
# For code specifically we could use "microsoft/codebert-base"
# but MiniLM works well enough for our use case.
# ============================================================

from sentence_transformers import SentenceTransformer
# SentenceTransformer — loads embedding models locally
# .encode() converts text to vectors

from src.parser.ast_chunker import CodeChunk


# ============================================================
# EMBEDDING MODEL
#
# We load the model once at module level — not inside functions.
# WHY? Loading a model takes 2-3 seconds.
# If we loaded it inside a function, every single chunk
# embedding would pay that cost.
# Module-level loading = pay cost once, reuse forever.
#
# THEORY — Singleton pattern:
# One shared instance used everywhere in the app.
# Common pattern for expensive resources like ML models,
# database connections, API clients.
# ============================================================
print("Loading embedding model...")
embedding_model = SentenceTransformer("all-MiniLM-L6-v2")
print("Embedding model loaded!")


def embed_text(text: str) -> list:
    """
    Convert a single text string into a vector embedding.

    THEORY — What happens inside .encode():
    1. Tokenize text into subword tokens
    2. Pass through transformer neural network
    3. Pool the output into a single vector
    4. Normalize to unit length (important for cosine similarity)

    Args:
        text: any text string to embed

    Returns:
        list of 384 floats representing the text meaning
    """
    # encode() returns a numpy array
    # .tolist() converts to regular Python list
    # ChromaDB expects Python lists not numpy arrays
    vector = embedding_model.encode(text)
    return vector.tolist()


def embed_chunk(chunk: CodeChunk) -> dict:
    """
    Embed a CodeChunk and return everything ChromaDB needs.

    We combine multiple fields into one text for embedding
    because we want the vector to capture:
    - What the function is called (name)
    - What it does (docstring)
    - How it does it (content)

    Args:
        chunk: CodeChunk object from ast_chunker

    Returns:
        dict with embedding, metadata, content, id
    """

    # Build rich text for embedding
    # More context → better quality embedding
    text_to_embed = f"""
    File: {chunk.filename}
    Type: {chunk.chunk_type}
    Name: {chunk.name}
    Docstring: {chunk.docstring}
    Code:
    {chunk.content}
    """.strip()

    # Generate the vector
    vector = embed_text(text_to_embed)

    # Metadata stored alongside vector in ChromaDB
    # Used for filtering and displaying results
    metadata = {
        "filename":   chunk.filename,
        "chunk_type": chunk.chunk_type,
        "name":       chunk.name,
        "start_line": chunk.start_line,
        "end_line":   chunk.end_line,
        "is_changed": str(chunk.is_changed),  # ChromaDB needs strings
        "docstring":  chunk.docstring[:200],  # limit length
    }

    return {
        "id":        chunk.chunk_id,      # unique identifier
        "embedding": vector,               # 384-dim vector
        "content":   text_to_embed,        # text that was embedded
        "metadata":  metadata              # extra info for filtering
    }


def embed_chunks(chunks: list) -> list:
    """
    Embed a list of CodeChunks in batch.

    THEORY — Batch embedding:
    Embedding one by one is slow because the model
    processes each text sequentially.
    Batch processing sends multiple texts at once
    through the neural network — much faster.

    Args:
        chunks: list of CodeChunk objects

    Returns:
        list of embedded chunk dicts
    """
    if not chunks:
        return []

    print(f"Embedding {len(chunks)} chunks...")

    # Build all texts first
    texts = []
    for chunk in chunks:
        text = f"""
        File: {chunk.filename}
        Type: {chunk.chunk_type}
        Name: {chunk.name}
        Docstring: {chunk.docstring}
        Code:
        {chunk.content}
        """.strip()
        texts.append(text)

    # Batch encode all texts at once
    # batch_size=32 means process 32 texts at a time
    # show_progress_bar shows a progress indicator
    vectors = embedding_model.encode(
        texts,
        batch_size=32,
        show_progress_bar=True
    )

    # Build result list
    embedded = []
    for chunk, vector, text in zip(chunks, vectors, texts):
        metadata = {
            "filename":   chunk.filename,
            "chunk_type": chunk.chunk_type,
            "name":       chunk.name,
            "start_line": chunk.start_line,
            "end_line":   chunk.end_line,
            "is_changed": str(chunk.is_changed),
            "docstring":  chunk.docstring[:200],
        }

        embedded.append({
            "id":        chunk.chunk_id,
            "embedding": vector.tolist(),
            "content":   text,
            "metadata":  metadata
        })

    print(f"Successfully embedded {len(embedded)} chunks")
    return embedded