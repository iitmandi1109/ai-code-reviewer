from pydantic import BaseModel, Field
from langchain_openai import ChatOpenAI
from src.config import settings


class RAGASScores(BaseModel):
    context_precision: float = Field(ge=0, le=1)
    context_recall: float = Field(ge=0, le=1)
    answer_relevancy: float = Field(ge=0, le=1)
    faithfulness: float = Field(ge=0, le=1)
    ragas_score: float = Field(ge=0, le=1)


class RAGASEvaluator:
    """Evaluates RAG pipeline quality using RAGAS-inspired metrics."""

    def __init__(self):
        self.llm = ChatOpenAI(
            model="gpt-4o",
            temperature=0,
            api_key=settings.openai_api_key
        )
        self.structured_llm = self.llm.with_structured_output(RAGASScores)

    def evaluate(
        self,
        query: str,
        retrieved_contexts: list,
        generated_answer: str
    ) -> RAGASScores:
        """Evaluate one RAG query-answer pair."""

        contexts_text = "\n\n---\n\n".join(retrieved_contexts)

        prompt = f"""Evaluate this RAG system output across 4 metrics.
Score each from 0.0 to 1.0.

## Query (Code being reviewed)
{query}

## Retrieved Contexts (from ChromaDB)
{contexts_text[:2000]}

## Generated Answer (Agent review)
{generated_answer[:1000]}

## Scoring

context_precision (0-1):
Are retrieved contexts relevant to the code being reviewed?
1.0 = all chunks highly relevant, 0.0 = completely irrelevant

context_recall (0-1):
Do contexts contain info needed for a good review?
1.0 = all necessary background present, 0.0 = missing critical info

answer_relevancy (0-1):
Does review specifically address the submitted code?
1.0 = every point directly relates, 0.0 = generic not specific

faithfulness (0-1):
Are review claims grounded in retrieved contexts?
1.0 = all claims supported, 0.0 = hallucinated issues

ragas_score: harmonic mean of all four scores
"""
        return self.structured_llm.invoke(prompt)

    def evaluate_pipeline(self, test_cases: list) -> dict:
        """Evaluate multiple RAG queries and compute averages."""
        all_scores = []

        for i, case in enumerate(test_cases):
            print(f"Evaluating case {i+1}/{len(test_cases)}...")
            scores = self.evaluate(
                query=case["query"],
                retrieved_contexts=case["contexts"],
                generated_answer=case["answer"]
            )
            all_scores.append(scores)

        return {
            "context_precision": round(sum(
                s.context_precision for s in all_scores) / len(all_scores), 3),
            "context_recall": round(sum(
                s.context_recall for s in all_scores) / len(all_scores), 3),
            "answer_relevancy": round(sum(
                s.answer_relevancy for s in all_scores) / len(all_scores), 3),
            "faithfulness": round(sum(
                s.faithfulness for s in all_scores) / len(all_scores), 3),
            "ragas_score": round(sum(
                s.ragas_score for s in all_scores) / len(all_scores), 3),
            "num_samples": len(all_scores)
        }
