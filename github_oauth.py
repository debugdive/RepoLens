import base64
import os
import re
import subprocess
import tempfile
from contextlib import contextmanager
from typing import Iterator

import requests


GITHUB_DEVICE_CODE_URL = "https://github.com/login/device/code"
GITHUB_ACCESS_TOKEN_URL = "https://github.com/login/oauth/access_token"
GITHUB_API_BASE = "https://api.github.com"
REPO_NAME_RE = re.compile(r"^[A-Za-z0-9._-]+$")


def build_github_headers(token: str | None = None) -> dict[str, str]:
    """Build standard GitHub API headers with optional OAuth/PAT bearer token."""
    headers = {
        "Accept": "application/vnd.github+json",
        "User-Agent": "RepoLens",
    }
    if token and token.strip():
        headers["Authorization"] = f"Bearer {token.strip()}"
    return headers


def validate_repo_parts(owner: str, repo: str) -> tuple[str, str]:
    """Validate GitHub owner and repository names."""
    owner_clean = owner.strip()
    repo_clean = repo.strip()
    if not owner_clean or not repo_clean:
        raise ValueError("Both GitHub owner and repository name are required.")
    if not REPO_NAME_RE.match(owner_clean) or not REPO_NAME_RE.match(repo_clean):
        raise ValueError("Invalid GitHub repository owner or name.")
    return owner_clean, repo_clean


def request_device_code(client_id: str, scope: str = "repo read:user") -> dict:
    """Start GitHub OAuth Device Flow and return verification URL and user code."""
    client_id = client_id.strip()
    if not client_id:
        raise ValueError("GitHub OAuth Client ID is required.")

    response = requests.post(
        GITHUB_DEVICE_CODE_URL,
        headers={"Accept": "application/json"},
        data={"client_id": client_id, "scope": scope},
        timeout=15,
    )
    if response.status_code != 200:
        raise RuntimeError(f"GitHub Device Flow request failed ({response.status_code}).")

    data = response.json()
    if "error" in data:
        raise RuntimeError(data.get("error_description") or data["error"])
    return data


def poll_device_token(client_id: str, device_code: str) -> dict:
    """
    Poll GitHub once for an OAuth access token.
    Returns {'status': 'authorized', 'access_token': ...} or {'status': 'pending'|'slow_down'|'error', ...}.
    """
    response = requests.post(
        GITHUB_ACCESS_TOKEN_URL,
        headers={"Accept": "application/json"},
        data={
            "client_id": client_id.strip(),
            "device_code": device_code.strip(),
            "grant_type": "urn:ietf:params:oauth:grant-type:device_code",
        },
        timeout=15,
    )
    if response.status_code != 200:
        return {"status": "error", "message": f"GitHub returned HTTP {response.status_code}."}

    data = response.json()
    if "access_token" in data:
        return {
            "status": "authorized",
            "access_token": data["access_token"],
            "token_type": data.get("token_type", "bearer"),
            "scope": data.get("scope", ""),
        }

    err = data.get("error", "unknown_error")
    if err in {"authorization_pending", "slow_down"}:
        return {"status": err, "message": data.get("error_description", "Waiting for GitHub authorization.")}

    return {"status": "error", "message": data.get("error_description") or err}


def get_authenticated_user(token: str) -> dict:
    """Fetch the authenticated GitHub user profile."""
    response = requests.get(
        f"{GITHUB_API_BASE}/user",
        headers=build_github_headers(token),
        timeout=15,
    )
    if response.status_code != 200:
        raise RuntimeError(f"GitHub authentication check failed (HTTP {response.status_code}).")
    data = response.json()
    return {
        "login": data.get("login"),
        "name": data.get("name"),
        "avatar_url": data.get("avatar_url"),
    }


def list_user_repos(token: str, per_page: int = 50) -> list[dict]:
    """List repositories accessible to the authenticated GitHub user."""
    response = requests.get(
        f"{GITHUB_API_BASE}/user/repos",
        headers=build_github_headers(token),
        params={"sort": "updated", "per_page": per_page},
        timeout=15,
    )
    if response.status_code != 200:
        raise RuntimeError(f"Failed to list repositories (HTTP {response.status_code}).")

    repos = []
    for item in response.json():
        repos.append(
            {
                "full_name": item.get("full_name"),
                "private": item.get("private", False),
                "language": item.get("language") or "Unknown",
                "updated_at": item.get("updated_at"),
            }
        )
    return repos


@contextmanager
def cloned_github_repo(owner: str, repo: str, token: str | None = None) -> Iterator[str]:
    """
    Shallow-clone a GitHub repository (read-only audit target) into a temporary directory
    and delete it automatically when done.
    """
    owner_clean, repo_clean = validate_repo_parts(owner, repo)
    repo_url = f"https://github.com/{owner_clean}/{repo_clean}.git"

    with tempfile.TemporaryDirectory(prefix="repolens_") as tmp_dir:
        cmd = ["git", "clone", "--depth", "1", "--quiet"]
        secret_b64 = ""
        if token and token.strip():
            raw_creds = f"x-access-token:{token.strip()}".encode("utf-8")
            secret_b64 = base64.b64encode(raw_creds).decode("ascii")
            cmd.extend(
                [
                    "-c",
                    f"http.https://github.com/.extraheader=AUTHORIZATION: basic {secret_b64}",
                ]
            )
        cmd.extend([repo_url, tmp_dir])

        env = os.environ.copy()
        env["GIT_TERMINAL_PROMPT"] = "0"

        proc = subprocess.run(
            cmd,
            env=env,
            capture_output=True,
            text=True,
            timeout=90,
            check=False,
        )
        if proc.returncode != 0:
            err_msg = (proc.stderr or proc.stdout or "git clone failed").strip()
            if token and token.strip():
                err_msg = err_msg.replace(token.strip(), "[REDACTED]")
            if secret_b64:
                err_msg = err_msg.replace(secret_b64, "[REDACTED]")
            raise RuntimeError(f"Could not clone {owner_clean}/{repo_clean}: {err_msg}")

        yield tmp_dir
