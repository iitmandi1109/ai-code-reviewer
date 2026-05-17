import sys
import os
sys.path.insert(0, os.path.abspath(
    os.path.join(os.path.dirname(__file__), '..')
))

from src.evaluation.dataset import get_dataset
from src.evaluation.llm_judge import LLMJudge
from src.agent.graph import review_code

print("Loading evaluation dataset...")
samples = get_dataset(difficulty="easy")
print(f"Loaded {len(samples)} samples\n")

judge = LLMJudge()
results = []

for sample in samples:
    print(f"{'='*50}")
    print(f"Sample: {sample.sample_id}")
    print(f"Difficulty: {sample.difficulty}")

    # Run agent on this sample
    print("Running agent...")
    review = review_code(
        code=sample.code,
        filename=sample.filename,
        pr_context=sample.pr_context
    )

    # Judge the review
    print("Judging review quality...")
    score = judge.score(sample, review)
    final = judge.compute_final_score(score)

    results.append({
        "sample_id": sample.sample_id,
        "final_score": final,
        "scores": score
    })

    print(f"\nResults for {sample.sample_id}:")
    print(f"  Issue detection : {score.issue_detection_score:.2f}")
    print(f"  False positives : {score.false_positive_score:.2f}")
    print(f"  Suggestion quality: {score.suggestion_quality_score:.2f}")
    print(f"  Verdict correct : {score.verdict_correct}")
    print(f"  FINAL SCORE     : {final:.2f}")
    print(f"  Reasoning: {score.reasoning[:100]}...")

# Overall results
avg_score = sum(r["final_score"] for r in results) / len(results)
print(f"\n{'='*50}")
print(f"OVERALL EVALUATION RESULTS")
print(f"{'='*50}")
print(f"Samples evaluated : {len(results)}")
print(f"Average score     : {avg_score:.2f}")
print(f"{'='*50}")