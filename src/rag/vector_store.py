# ============================================================
# src/rag/vector_store.py
#
# Stores and retrieves code embeddings using ChromaDB.
#
# THEORY — ChromaDB:
# ChromaDB is a vector database that runs locally.
# It stores vectors + metadata + original text together.
# When you query it, it finds the most similar vectors
# using cosine similarity and returns the originals.
#
# Two collections we maintain:
# 1. "codebase"  → all functions/classes from your repo
# 2. "standards" → your coding rules and style guides
#
# THEORY — Collection:
# Like a table in SQL but for vectors.
# Each collection has its own vector space.
# We separate codebase from standards so we can
# search them independently or together.
# ============================================================

import chromadb
# chromadb — local vector database
# PersistentClient → saves to disk (survives restarts)
# EphemeralClient → in-memory only (lost on restart)

from chromadb.config import Settings as ChromaSettings
from src.config import settings


# ============================================================
# VECTOR STORE CLASS
#
# Wraps ChromaDB with our specific logic.
# Two responsibilities:
# 1. WRITE — store embedded chunks
# 2. READ  — find similar chunks by query
# ============================================================
class VectorStore:
    """
    Manages storage and retrieval of code embeddings.

    Uses ChromaDB as the underlying vector database.
    Maintains two separate collections:
    - codebase: all functions and classes from the repo
    - standards: coding rules and style guidelines
    """

    def __init__(self):
        """
        Initialize ChromaDB client and collections.

        PersistentClient saves data to disk at chroma_db_path.
        Data survives server restarts — we don't re-embed
        the entire codebase every time the server starts.
        """
        # Create ChromaDB client that persists to disk
        self.client = chromadb.PersistentClient(
            path=settings.chroma_db_path,
        )

        # ── COLLECTION 1: codebase ─────────────────────────
        # Stores all functions and classes from your repo.
        # At review time we search this to find similar
        # existing code patterns.
        #
        # get_or_create_collection:
        # - If collection exists → return it
        # - If not → create it
        # This is idempotent — safe to call multiple times
        self.codebase_collection = self.client.get_or_create_collection(
            name="codebase",
            metadata={
                # cosine distance for similarity search
                # alternatives: "l2" (euclidean), "ip" (dot product)
                "hnsw:space": "cosine"
            }
        )

        # ── COLLECTION 2: standards ────────────────────────
        # Stores coding rules, style guides, best practices.
        # Retrieved alongside similar code to give LLM
        # context about YOUR team's specific standards.
        self.standards_collection = self.client.get_or_create_collection(
            name="standards",
            metadata={"hnsw:space": "cosine"}
        )

        print(f"VectorStore initialized")
        print(f"Codebase chunks: {self.codebase_collection.count()}")
        print(f"Standards chunks: {self.standards_collection.count()}")

    # ──────────────────────────────────────────────────────
    # WRITE OPERATIONS
    # ──────────────────────────────────────────────────────

    def add_code_chunks(self, embedded_chunks: list):
        """
        Store embedded code chunks in the codebase collection.

        THEORY — Upsert vs Insert:
        upsert = update if exists, insert if not.
        We use upsert so re-indexing the codebase doesn't
        create duplicate entries — it just updates them.

        Args:
            embedded_chunks: list of dicts from embedder.py
        """
        if not embedded_chunks:
            return

        # ChromaDB expects parallel lists not list of dicts
        ids        = [c["id"]        for c in embedded_chunks]
        embeddings = [c["embedding"] for c in embedded_chunks]
        documents  = [c["content"]   for c in embedded_chunks]
        metadatas  = [c["metadata"]  for c in embedded_chunks]

        # upsert adds new + updates existing
        self.codebase_collection.upsert(
            ids=ids,
            embeddings=embeddings,
            documents=documents,
            metadatas=metadatas
        )

        print(f"Stored {len(embedded_chunks)} chunks in codebase collection")

    def add_standards(self, embedded_chunks: list):
        """
        Store coding standards in the standards collection.

        Args:
            embedded_chunks: list of embedded standard rules
        """
        if not embedded_chunks:
            return

        ids        = [c["id"]        for c in embedded_chunks]
        embeddings = [c["embedding"] for c in embedded_chunks]
        documents  = [c["content"]   for c in embedded_chunks]
        metadatas  = [c["metadata"]  for c in embedded_chunks]

        self.standards_collection.upsert(
            ids=ids,
            embeddings=embeddings,
            documents=documents,
            metadatas=metadatas
        )

        print(f"Stored {len(embedded_chunks)} standards")

    # ──────────────────────────────────────────────────────
    # READ OPERATIONS
    # ──────────────────────────────────────────────────────

    def search_similar_code(
        self,
        query_embedding: list,
        top_k: int = 5,
        filter_changed: bool = False
    ) -> list:
        """
        Find the most similar code chunks to a query.

        THEORY — How ChromaDB searches:
        1. Takes your query vector
        2. Computes cosine similarity with ALL stored vectors
        3. Returns top_k most similar ones
        4. Uses HNSW index for fast approximate search
           (exact search would be too slow at scale)

        THEORY — HNSW (Hierarchical Navigable Small World):
        A graph-based index structure for fast approximate
        nearest neighbour search. Trades tiny accuracy loss
        for massive speed gain. Standard in vector databases.

        Args:
            query_embedding: vector of the code we're reviewing
            top_k: how many similar chunks to return
            filter_changed: only return chunks marked as changed

        Returns:
            list of similar chunk dicts with content + metadata
        """

        # Optional filter — only search changed chunks
        where_filter = None
        if filter_changed:
            where_filter = {"is_changed": "true"}

        results = self.codebase_collection.query(
            query_embeddings=[query_embedding],  # list of lists
            n_results=min(top_k, self.codebase_collection.count() or 1),
            where=where_filter,
            include=["documents", "metadatas", "distances"]
        )

        # Format results into clean list of dicts
        similar_chunks = []
        if (
            results
            and results.get("documents")
            and results.get("metadatas")
            and results.get("distances")
            and results["documents"][0]
            and results["metadatas"][0]
            and results["distances"][0]
        ):
            docs      = results["documents"][0]
            metadatas = results["metadatas"][0]
            distances = results["distances"][0]

            for doc, meta, dist in zip(docs, metadatas, distances):
                # ChromaDB returns distance not similarity
                # similarity = 1 - distance for cosine
                similarity = round(1 - dist, 4)

                similar_chunks.append({
                    "content":    doc,
                    "metadata":   meta,
                    "similarity": similarity
                })

        return similar_chunks

    def search_standards(
        self,
        query_embedding: list,
        top_k: int = 3
    ) -> list:
        """
        Find relevant coding standards for a query.

        Args:
            query_embedding: vector of the code being reviewed
            top_k: number of standards to retrieve

        Returns:
            list of relevant standard rule dicts
        """
        if self.standards_collection.count() == 0:
            return []

        results = self.standards_collection.query(
            query_embeddings=[query_embedding],
            n_results=min(top_k, self.standards_collection.count()),
            include=["documents", "metadatas", "distances"]
        )

        standards = []
        if (
            results
            and results["documents"]
            and results["metadatas"]
            and results["distances"]
        ):
            for doc, meta, dist in zip(
                results["documents"][0],
                results["metadatas"][0],
                results["distances"][0]
            ):
                standards.append({
                    "content":    doc,
                    "metadata":   meta,
                    "similarity": round(1 - dist, 4)
                })

        return standards

    def get_stats(self) -> dict:
        """
        Return collection statistics.
        Useful for debugging and monitoring.
        """
        return {
            "codebase_count":  self.codebase_collection.count(),
            "standards_count": self.standards_collection.count(),
        }