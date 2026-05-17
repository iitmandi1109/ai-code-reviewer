# ============================================================
# tests/test_webhook.py
#
# Simulates a GitHub webhook request with a valid signature.
# We use this during development to test without real GitHub.
#
# THEORY — Why generate signature manually here?
# In real life GitHub does this automatically using your secret.
# During dev we do it ourselves to simulate GitHub's behaviour.
# ============================================================

import hmac
import hashlib
import json
import requests  # sends HTTP requests from Python code

# ============================================================
# STEP 1 — Define the fake PR payload
# This is exactly what GitHub sends when a PR is opened.
# We're pretending to be GitHub here.
# ============================================================
payload = {
    "action": "opened",
    "pull_request": {
        "number": 42,
        "title": "Add login feature",
        "html_url": "https://github.com/test/repo/pull/42",
        "user": {"login": "testuser"}
    },
    "repository": {
        "full_name": "testuser/test-repo"
    }
}

# ============================================================
# STEP 2 — Convert payload to bytes
# We need raw bytes to compute HMAC — same as GitHub does.
# separators removes spaces so it matches exactly.
# ============================================================
payload_bytes = json.dumps(payload, separators=(",", ":")).encode("utf-8")

# ============================================================
# STEP 3 — Compute the HMAC signature
# Same formula GitHub uses:
# HMAC-SHA256(key=secret, message=payload_bytes)
# This is the signature our server will verify.
# ============================================================
secret = "my-secret-123"  # must match GITHUB_WEBHOOK_SECRET in .env

mac = hmac.new(
    secret.encode("utf-8"),  # key must be bytes
    payload_bytes,            # message must be bytes
    hashlib.sha256            # algorithm
)

signature = f"sha256={mac.hexdigest()}"
print(f"Generated signature: {signature}")

# ============================================================
# STEP 4 — Send the request with valid signature
# We attach the signature in the header exactly like GitHub does.
# ============================================================
headers = {
    "Content-Type": "application/json",
    "X-GitHub-Event": "pull_request",       # tells server what event type
    "X-Hub-Signature-256": signature,        # our valid HMAC signature
}

if __name__ == "__main__":
    response = requests.post(
        "http://localhost:8000/webhook",
        data=payload_bytes,   # raw bytes — not json= parameter
        headers=headers
    )

    # ============================================================
    # STEP 5 — Print results
    # ============================================================
    print(f"\nResponse status : {response.status_code}")
    print(f"Response body   : {response.json()}")