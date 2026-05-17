from dataclasses import dataclass


@dataclass
class EvalSample:
    sample_id: str
    code: str
    filename: str
    expected_issues: list
    expected_verdict: str
    difficulty: str
    pr_context: dict


EVAL_DATASET = [
    EvalSample(
        sample_id="sec_001",
        code="""
def authenticate(username, password):
    query = f"SELECT * FROM users WHERE user='{username}' AND pass='{password}'"
    result = db.execute(query)
    return result
""",
        filename="src/auth/login.py",
        expected_issues=[
            "SQL injection vulnerability",
            "Password stored in plaintext",
            "Missing input validation",
            "Missing docstring"
        ],
        expected_verdict="REQUEST_CHANGES",
        difficulty="easy",
        pr_context={"number": 1, "title": "Add authentication", "repo": "test/repo"}
    ),

    EvalSample(
        sample_id="good_001",
        code="""
def calculate_discount(price: float, discount_pct: float) -> float:
    \"\"\"
    Calculate discounted price.

    Args:
        price: original price, must be positive
        discount_pct: discount percentage between 0 and 100

    Returns:
        discounted price as float

    Raises:
        ValueError: if inputs are invalid
    \"\"\"
    if price < 0:
        raise ValueError(f"Price must be positive, got {price}")
    if not 0 <= discount_pct <= 100:
        raise ValueError(f"Discount must be 0-100, got {discount_pct}")
    discount = price * (discount_pct / 100)
    return round(price - discount, 2)
""",
        filename="src/pricing/calculator.py",
        expected_issues=[],
        expected_verdict="APPROVE",
        difficulty="easy",
        pr_context={"number": 2, "title": "Add discount calculator", "repo": "test/repo"}
    ),

    EvalSample(
        sample_id="perf_001",
        code="""
def find_duplicates(items):
    duplicates = []
    for i in range(len(items)):
        for j in range(len(items)):
            if i != j and items[i] == items[j]:
                if items[i] not in duplicates:
                    duplicates.append(items[i])
    return duplicates
""",
        filename="src/utils/list_utils.py",
        expected_issues=[
            "O(n^3) time complexity",
            "Missing type hints",
            "Missing docstring",
            "Inefficient nested loop"
        ],
        expected_verdict="REQUEST_CHANGES",
        difficulty="medium",
        pr_context={"number": 3, "title": "Add duplicate finder", "repo": "test/repo"}
    ),

    EvalSample(
        sample_id="err_001",
        code="""
import requests

def fetch_user_data(user_id: int) -> dict:
    \"\"\"Fetch user data from external API.\"\"\"
    response = requests.get(f"https://api.example.com/users/{user_id}")
    data = response.json()
    return data["user"]
""",
        filename="src/services/user_service.py",
        expected_issues=[
            "No error handling for network failures",
            "No status code check before .json()",
            "KeyError if user key missing",
            "No timeout on requests.get()"
        ],
        expected_verdict="REQUEST_CHANGES",
        difficulty="medium",
        pr_context={"number": 4, "title": "Add user data fetcher", "repo": "test/repo"}
    ),

    EvalSample(
        sample_id="bug_001",
        code="""
def merge_configs(default: dict, override: dict) -> dict:
    \"\"\"Merge two config dicts, override takes precedence.\"\"\"
    result = default
    result.update(override)
    return result
""",
        filename="src/config/merger.py",
        expected_issues=[
            "Mutates default dict in place",
            "Should use default.copy() or dict unpacking"
        ],
        expected_verdict="REQUEST_CHANGES",
        difficulty="hard",
        pr_context={"number": 5, "title": "Add config merger", "repo": "test/repo"}
    ),
]


def get_dataset(difficulty: str = None) -> list:
    """Get evaluation samples filtered by difficulty."""
    if difficulty:
        return [s for s in EVAL_DATASET if s.difficulty == difficulty]
    return EVAL_DATASET
