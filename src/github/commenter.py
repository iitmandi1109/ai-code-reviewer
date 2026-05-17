# ============================================================
# src/github/commenter.py
#
# Posts review comments back to GitHub PR.
#
# THEORY — GitHub PR Review API:
# GitHub has specific API for PR reviews:
#
# 1. Create a Review object (groups all comments together)
# 2. Add inline comments to the review
# 3. Submit the review with a verdict
#
# This is better than posting individual comments because:
# - All comments appear together as one review
# - Reviewer can APPROVE/REQUEST_CHANGES officially
# - GitHub tracks review status on the PR
#
# THEORY — Authenticated GitHub App:
# We use PyGithub with our token to authenticate.
# Our bot will appear as "AI Code Reviewer" not your username.
# ============================================================

from github import Github, GithubException
from src.config import settings
from src.github.formatter import StructuredReview, ReviewFormatter


class GitHubCommenter:
    """
    Posts structured review comments to GitHub Pull Requests.

    Handles two types of comments:
    1. Inline comments — on specific lines in the diff
    2. PR summary comment — overall review at PR level
    """

    def __init__(self):
        # Authenticate with GitHub using token
        self.github = Github(settings.github_token)

    def post_review(
        self,
        repo_name: str,
        pr_number: int,
        raw_review: str,
        filename: str,
        commit_sha: str = None
    ):
        """
        Format and post a complete review to GitHub.

        Flow:
        raw review text
              ↓
        format into StructuredReview
              ↓
        post summary as PR comment
              ↓
        post each issue as inline comment

        Args:
            repo_name: "username/repo-name"
            pr_number: PR number
            raw_review: text review from agent
            filename: file that was reviewed
            commit_sha: commit to attach inline comments to
        """
        try:
            # Format raw review into structured data
            formatter = ReviewFormatter()
            structured = formatter.format_review(raw_review, filename)

            # Get GitHub objects
            repo = self.github.get_repo(repo_name)
            pr   = repo.get_pull(pr_number)

            # Post PR-level summary comment
            self._post_summary_comment(pr, structured, formatter)

            # Post inline comments if we have commit SHA
            if commit_sha and structured.comments:
                self._post_inline_comments(
                    pr, structured, commit_sha
                )

            print(f"Posted review to PR #{pr_number}")
            return structured

        except GithubException as e:
            print(f"GitHub API error: {e.status} — {e.data}")
            raise
        except Exception as e:
            print(f"Error posting review: {e}")
            raise

    def _post_summary_comment(
        self,
        pr,
        review: StructuredReview,
        formatter: ReviewFormatter
    ):
        """
        Post the overall review summary as a PR comment.
        Appears at the bottom of the PR conversation.
        """
        markdown = formatter.to_github_markdown(review)

        # create_issue_comment posts to PR conversation
        pr.create_issue_comment(markdown)
        print(f"Posted summary comment")

    def _post_inline_comments(
        self,
        pr,
        review: StructuredReview,
        commit_sha: str
    ):
        """
        Post inline comments on specific lines.

        THEORY — GitHub inline comment requirements:
        To post an inline comment you need:
        - commit_id: which commit to attach to
        - path: file path relative to repo root
        - line: line number in the file
        - body: the comment text

        The line must be in the PR diff — you can't comment
        on unchanged lines. We handle this gracefully.
        """
        repo = pr.base.repo

        # Get the latest commit in the PR
        commit = repo.get_commit(commit_sha)

        posted = 0
        for comment in review.comments:

            # Format inline comment body
            body = f"""**[{comment.severity}] {comment.category}**

{comment.message}

💡 **Suggestion:** {comment.suggestion}

*Detected by AI Code Review Agent*"""

            try:
                # Post inline comment on specific line
                pr.create_review_comment(
                    body=body,
                    commit=commit,
                    path=comment.filename,
                    line=comment.line_number
                )
                posted += 1

            except GithubException as e:
                # Line might not be in diff — post as regular comment
                print(f"Could not post inline on line "
                      f"{comment.line_number}: {e.status}")
                # Fall back to PR-level comment for this issue
                fallback = (f"**Line {comment.line_number}** — "
                           f"[{comment.severity}] {comment.message}")
                pr.create_issue_comment(fallback)

        print(f"Posted {posted} inline comments")