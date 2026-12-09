from llm import generate_insight


analysis = {
    "repository": "microsoft/vscode",
    "retrieved_tools": ["repository", "issues", "pull_requests", "commits"],
    "metrics": {
        "open_issues_retrieved": 30,
        "open_pull_requests_retrieved": 30,
        "recent_commits_retrieved": 30,
        "active_contributors": 31,
        "stale_issues": 0,
        "stale_issue_ratio_percent": 0,
    },
    "signals": {
        "development_activity": "Moderate",
        "issue_backlog": "High",
        "pull_request_activity": "High",
        "contributor_concentration": "Distributed",
        "stale_issue_level": "Low",
    },
    "investigation_signals": [
        "No major investigation signal detected from the retrieved sample."
    ],
}

question = "Is this repository actively maintained?"
answer = generate_insight(analysis, question)

print("\n========== REPOLENS AI ==========\n")
print(answer)
