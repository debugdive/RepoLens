import os
import requests

try:
    from mcp.server import MCPServer
except ImportError:  # Fallback when running without the optional mcp SDK installed
    class MCPServer:
        def __init__(self, name: str):
            self.name = name

        def tool(self):
            def decorator(fn):
                return fn
            return decorator

        def run(self):
            raise RuntimeError("Install the 'mcp' package to run the MCP stdio server.")

from code_scanner import (
    read_snippet,
    resolve_safe_path,
    scan_codebase,
    search_codebase,
)
from github_oauth import build_github_headers

mcp = MCPServer("RepoLens")

BASE_URL = "https://api.github.com"
REQUEST_TIMEOUT = 15


def _auth_headers(token: str = "") -> dict[str, str]:
    """Use explicit token or GITHUB_TOKEN environment variable if set."""
    resolved = token.strip() if token else os.getenv("GITHUB_TOKEN", "").strip()
    return build_github_headers(resolved)


@mcp.tool()
def get_repository(owner: str, repo: str, token: str = "") -> dict:
    """Get basic information about a GitHub repository."""
    response = requests.get(
        f"{BASE_URL}/repos/{owner}/{repo}",
        headers=_auth_headers(token),
        timeout=REQUEST_TIMEOUT,
    )

    if response.status_code != 200:
        return {"error": f"GitHub API returned {response.status_code}"}

    data = response.json()

    return {
        "name": data.get("full_name"),
        "description": data.get("description"),
        "stars": data.get("stargazers_count", 0),
        "forks": data.get("forks_count", 0),
        "open_issues": data.get("open_issues_count", 0),
        "language": data.get("language"),
        "updated_at": data.get("updated_at"),
    }


@mcp.tool()
def get_issues(owner: str, repo: str, state: str = "open", token: str = "") -> list:
    """Get issues from a GitHub repository."""
    response = requests.get(
        f"{BASE_URL}/repos/{owner}/{repo}/issues",
        headers=_auth_headers(token),
        params={
            "state": state,
            "per_page": 30,
        },
        timeout=REQUEST_TIMEOUT,
    )

    if response.status_code != 200:
        return [{"error": f"GitHub API returned {response.status_code}"}]

    issues = []

    for item in response.json():
        # GitHub's issues endpoint also returns pull requests.
        if "pull_request" in item:
            continue

        issues.append(
            {
                "number": item.get("number"),
                "title": item.get("title"),
                "state": item.get("state"),
                "created_at": item.get("created_at"),
                "updated_at": item.get("updated_at"),
                "comments": item.get("comments", 0),
            }
        )

    return issues


@mcp.tool()
def get_pull_requests(
    owner: str,
    repo: str,
    state: str = "open",
    token: str = "",
) -> list:
    """Get pull requests from a GitHub repository."""
    response = requests.get(
        f"{BASE_URL}/repos/{owner}/{repo}/pulls",
        headers=_auth_headers(token),
        params={
            "state": state,
            "per_page": 30,
        },
        timeout=REQUEST_TIMEOUT,
    )

    if response.status_code != 200:
        return [{"error": f"GitHub API returned {response.status_code}"}]

    pull_requests = []

    for pr in response.json():
        user = pr.get("user") or {}
        pull_requests.append(
            {
                "number": pr.get("number"),
                "title": pr.get("title"),
                "state": pr.get("state"),
                "created_at": pr.get("created_at"),
                "updated_at": pr.get("updated_at"),
                "user": user.get("login", "unknown"),
            }
        )

    return pull_requests


@mcp.tool()
def get_commits(owner: str, repo: str, token: str = "") -> list:
    """Get recent commits from a GitHub repository."""
    response = requests.get(
        f"{BASE_URL}/repos/{owner}/{repo}/commits",
        headers=_auth_headers(token),
        params={
            "per_page": 30,
        },
        timeout=REQUEST_TIMEOUT,
    )

    if response.status_code != 200:
        return [{"error": f"GitHub API returned {response.status_code}"}]

    commits = []

    for commit in response.json():
        gh_author = commit.get("author") or {}
        git_commit = commit.get("commit") or {}
        git_author = git_commit.get("author") or {}
        message = (git_commit.get("message") or "").split("\n")[0]

        commits.append(
            {
                "sha": (commit.get("sha") or "")[:7],
                "message": message,
                "author": gh_author.get("login") or git_author.get("name", "unknown"),
                "date": git_author.get("date"),
            }
        )

    return commits


@mcp.tool()
def scan_local_directory(folder_path: str) -> dict:
    """Run read-only error, missing-value, ambiguity, and security checks on a local folder."""
    return scan_codebase(folder_path)


@mcp.tool()
def read_local_file(
    folder_path: str,
    relative_path: str,
    center_line: int = 1,
    radius: int = 30,
) -> dict:
    """Safely read numbered lines from a file inside folder_path without modifying it."""
    target = resolve_safe_path(folder_path, relative_path)
    if not target.is_file():
        return {"error": f"File not found: {relative_path}"}
    return {
        "file": relative_path,
        "snippet": read_snippet(target, center_line=center_line, radius=radius),
    }


@mcp.tool()
def search_local_code(folder_path: str, query: str) -> list:
    """Search for matching lines across a local project folder."""
    return search_codebase(folder_path, query)


if __name__ == "__main__":
    mcp.run()
