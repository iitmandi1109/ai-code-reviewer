import sys
import os
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

from src.agent.graph import review_code

# Sample code with intentional issues for agent to find
test_code = """
def get_user(user_id):
    import os
    password = "hardcoded_secret_123"
    query = f"SELECT * FROM users WHERE id = {user_id}"
    result = eval(query)
    return result
"""

pr_context = {
    "number": 42,
    "title": "Add user lookup feature",
    "repo":  "testuser/my-project",
    "author": "testdev"
}

print("Starting agent review...")
review = review_code(
    code=test_code,
    filename="src/services/user_service.py",
    pr_context=pr_context
)

print("\n" + "="*60)
print("FINAL REVIEW:")
print("="*60)
print(review)