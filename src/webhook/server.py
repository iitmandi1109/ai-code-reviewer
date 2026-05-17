# ============================================================
# src/webhook/server.py
# 
# This is the ENTRY POINT of our entire system.
# GitHub will call this server every time someone opens a PR.
# 
# Flow:
# GitHub PR opened
#   → POST /webhook
#     → verify it's really GitHub (HMAC)
#       → extract PR info
#         → hand off to background task
#           → return 200 OK instantly
# ============================================================

import hmac          # Python built-in — used to verify GitHub's signature
import hashlib       # Python built-in — provides SHA256 hashing algorithm
import json          # Python built-in — parse JSON payload from GitHub

from fastapi import FastAPI, Request, HTTPException, BackgroundTasks
# FastAPI     — the web framework, creates our app
# Request     — represents the incoming HTTP request from GitHub
# HTTPException — lets us return error responses (401, 404 etc)
# BackgroundTasks — runs functions AFTER we reply to GitHub

from src.config import settings
# Our settings file reads from .env
# so API keys never appear in code


# ============================================================
# CREATE THE APP
# FastAPI() creates a web application instance
# title= shows up in auto-generated API docs at /docs
# ============================================================
app = FastAPI(title="AI Code Review Agent")


# ============================================================
# FUNCTION 1: verify_signature
#
# THEORY — HMAC (Hash-based Message Authentication Code):
# When GitHub sends a webhook, it signs the request body
# using your secret key + SHA256 algorithm.
# It puts the result in the header: X-Hub-Signature-256
#
# Your server does the SAME calculation independently.
# If both results match → request is genuinely from GitHub.
# If they don't match → someone is faking a webhook → reject.
#
# This prevents attackers from sending fake PR events
# to trigger your agent on malicious code.
# ============================================================
def verify_signature(payload: bytes, signature: str) -> bool:
    """
    Verify the webhook request is genuinely from GitHub.

    Args:
        payload: raw request body as bytes (the JSON from GitHub)
        signature: the signature GitHub put in the request header

    Returns:
        True if signature is valid, False if it's fake
    """
    # Step 1 — compute what the signature SHOULD be
    # hmac.new(key, message, algorithm)
    # key     = our webhook secret (must be bytes, so .encode())
    # message = the raw request body GitHub sent
    # algorithm = SHA256
    mac = hmac.new(
        settings.github_webhook_secret.encode(),  # our secret key as bytes
        payload,                                   # GitHub's message
        hashlib.sha256                             # hashing algorithm
    )

    # Step 2 — GitHub formats signature as "sha256=<hash>"
    # so we build ours in the same format
    expected_header = f"sha256={mac.hexdigest()}"

    # Step 3 — compare_digest does a safe comparison
    # WHY NOT just use == ?
    # Because == stops at the first different character (timing attack)
    # compare_digest always takes the same time → prevents hackers from
    # guessing your secret character by character based on response time
    return hmac.compare_digest(expected_header, signature)


# ============================================================
# FUNCTION 2: process_pr
#
# THEORY — Background Tasks:
# GitHub expects a response within 10 seconds.
# LLM API calls take 20-30 seconds.
# Solution: reply 200 OK immediately, process in background.
#
# This function will eventually:
# Phase 2 → parse the PR diff
# Phase 3 → retrieve similar code from ChromaDB
# Phase 4 → run the ReAct agent
# Phase 5 → post review comments back to GitHub
# ============================================================
async def process_pr(pr_data: dict):
    """
    Full pipeline — runs when a PR is opened.
    Connects all phases together.
    """
    print(f"\n{'='*50}")
    print(f"New PR received!")
    print(f"Repo  : {pr_data['repo']}")
    print(f"PR #  : {pr_data['number']}")
    print(f"Title : {pr_data['title']}")
    print(f"{'='*50}\n")

    try:
        # Phase 2 — Parse PR diff into AST chunks
        from src.parser.diff_parser import parse_pr_diff
        parsed_files = parse_pr_diff(
            repo_name=pr_data["repo"],
            pr_number=pr_data["number"]
        )

        # Phase 3 + 4 — For each changed file run agent
        from src.agent.graph import review_code
        from src.github.commenter import GitHubCommenter

        commenter = GitHubCommenter()

        for parsed_file in parsed_files:
            # Only review Python files
            if parsed_file.language != "python":
                continue

            # Only review files that have content
            if not parsed_file.full_content:
                continue

            print(f"Reviewing: {parsed_file.filename}")

            # Run ReAct agent on this file
            raw_review = review_code(
                code=parsed_file.full_content,
                filename=parsed_file.filename,
                pr_context=pr_data
            )

            # Phase 5 — Post structured review to GitHub
            commenter.post_review(
                repo_name=pr_data["repo"],
                pr_number=pr_data["number"],
                raw_review=raw_review,
                filename=parsed_file.filename,
                commit_sha=pr_data.get("commit_sha")
            )

        print(f"\nReview complete for PR #{pr_data['number']}")

    except Exception as e:
        print(f"Error reviewing PR: {e}")
        import traceback
        traceback.print_exc()


# ============================================================
# ENDPOINT: POST /webhook
#
# This is the URL GitHub calls when a PR event happens.
# @app.post("/webhook") tells FastAPI:
# "when a POST request comes to /webhook, run this function"
#
# THEORY — HTTP Methods:
# GET  → fetch data (reading)
# POST → send data (GitHub sending us PR info)
# PUT  → update data
# DELETE → remove data
#
# async def — makes this function non-blocking
# GitHub can call this many times simultaneously
# and our server handles all of them without freezing
# ============================================================
@app.post("/webhook")
async def webhook(request: Request, background_tasks: BackgroundTasks):
    """
    Main endpoint — GitHub calls this on every PR event.

    Steps:
    1. Read raw body + signature from request
    2. Verify signature (is this really GitHub?)
    3. Parse the JSON payload
    4. Check if it's a PR 'opened' event
    5. Hand off to background task
    6. Return 200 OK instantly
    """

    # STEP 1 — Read the raw request body
    # We need raw bytes (not parsed JSON) for signature verification
    # because even one extra space changes the hash
    payload = await request.body()

    # STEP 2 — Get GitHub's signature from request headers
    # Headers are metadata GitHub attaches to the request
    # X-Hub-Signature-256 contains GitHub's HMAC signature
    # default "" means if header is missing, verification will fail safely
    signature = request.headers.get("X-Hub-Signature-256", "")

    # STEP 3 — Verify the signature
    # If this fails, someone is sending fake requests to our server
    if not verify_signature(payload, signature):
        # 401 = Unauthorized
        raise HTTPException(status_code=401, detail="Invalid signature — request not from GitHub")

    # STEP 4 — Parse JSON body into a Python dictionary
    # GitHub sends PR data as JSON, we convert it to dict
    data = json.loads(payload)

    # STEP 5 — Check what type of GitHub event this is
    # X-GitHub-Event header tells us: "pull_request", "push", "issues" etc
    event_type = request.headers.get("X-GitHub-Event")

    # STEP 6 — Only process "pull_request" events where action = "opened"
    # action can be: opened, closed, reopened, synchronize, edited...
    # We only want NEW pull requests for now
    if event_type == "pull_request" and data.get("action") == "opened":

        # Extract just the fields we need from the giant GitHub payload
        # The full payload has 300+ fields — we take only what matters
        pr_data = {
            "number": data["pull_request"]["number"],   # PR #42
            "title":  data["pull_request"]["title"],    # "Add login feature"
            "repo":   data["repository"]["full_name"],  # "username/repo-name"
            "author": data["pull_request"]["user"]["login"],  # who opened it
            "url":    data["pull_request"]["html_url"], # link to the PR
        }

        # STEP 7 — Add to background tasks
        # This schedules process_pr() to run AFTER we return the response
        # GitHub gets its 200 OK in milliseconds
        # process_pr() runs independently after that
        background_tasks.add_task(process_pr, pr_data)

        return {"status": "processing", "pr": pr_data["number"]}

    # For all other events (push, issues etc) — acknowledge but ignore
    return {"status": "ignored", "event": event_type}


# ============================================================
# ENDPOINT: GET /health
#
# A health check endpoint — standard in every production API.
# Monitoring tools ping /health every 30 seconds.
# If it returns 200 → server is alive.
# If it fails → alert the on-call engineer.
#
# Interview question: "What is a health check endpoint?"
# Answer: A simple endpoint that confirms the service is
# running. Used by load balancers, Kubernetes, monitoring
# tools like Datadog to detect when a service goes down.
# ============================================================
@app.get("/health")
async def health():
    """Simple health check — confirms server is running."""
    return {"status": "ok", "service": "ai-code-review-agent"}