from pydantic import BaseModel, Field
from langchain_openai import ChatOpenAI
from src.config import settings
from src.evaluation.dataset import EvalSample


class JudgeScore(BaseModel):
    issue_detection_score: float = Field(ge=0, le=1)
    false_positive_score: float = Field(ge=0, le=1)
    suggestion_quality_score: float = Field(ge=0, le=1)
    verdict_correct: bool
    reasoning: str


class LLMJudge:
    """Uses GPT-4 to evaluate code review quality."""

    def __init__(self):
        self.llm = ChatOpenAI(
            model="gpt-4o",
            temperature=0,
            api_key=settings.openai_api_key
        )
        self.structured_llm = self.llm.with_structured_output(JudgeScore)

    def score(self, sample: EvalSample, agent_review: str) -> JudgeScore:
        """Score agent review against ground truth."""

        prompt = f"""You are an expert code review evaluator.
Score this AI-generated code review against the expected issues.

## Code Being Reviewed
```python
{sample.code}
```

## Expected Issues (Ground Truth)
{chr(10).join(f'- {issue}' for issue in sample.expected_issues)}

## Expected Verdict
{sample.expected_verdict}

## Agent's Actual Review
{agent_review}

## Scoring Instructions

issue_detection_score (0-1):
What fraction of expected issues did the agent find?
1.0 = found all expected issues
0.0 = found none

false_positive_score (0-1):
Did the agent hallucinate non-existent issues?
1.0 = no false positives
0.0 = many hallucinated issues

suggestion_quality_score (0-1):
Are suggestions specific and actionable?
1.0 = excellent concrete suggestions
0.0 = useless or wrong suggestions

verdict_correct:
Did agent correctly APPROVE or REQUEST_CHANGES?

Be strict but fair.
"""
        return self.structured_llm.invoke(prompt)

    def compute_final_score(self, judge_score: JudgeScore) -> float:
        """Compute weighted final score from dimensions."""
        weights = {
            "issue_detection":    0.40,
            "false_positives":    0.25,
            "suggestion_quality": 0.20,
            "verdict":            0.15
        }
        verdict_score = 1.0 if judge_score.verdict_correct else 0.0
        final = (
            judge_score.issue_detection_score    * weights["issue_detection"] +
            judge_score.false_positive_score     * weights["false_positives"] +
            judge_score.suggestion_quality_score * weights["suggestion_quality"] +
            verdict_score                        * weights["verdict"]
        )
        return round(final, 3)
