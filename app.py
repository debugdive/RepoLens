import asyncio
import os
import streamlit as st

from agent import (
    analyze_with_agent,
    audit_github_repo,
    audit_local_folder,
    format_audit_markdown,
    investigate_local_error,
)
from github_oauth import (
    get_authenticated_user,
    list_user_repos,
    poll_device_token,
    request_device_code,
)
from llm import MODEL as DEFAULT_MODEL, check_ollama_status


st.set_page_config(
    page_title="RepoLens",
    page_icon="🔎",
    layout="wide",
)


def _init_session_state() -> None:
    defaults = {
        "github_token": os.getenv("GITHUB_TOKEN", ""),
        "github_user": None,
        "github_repos": [],
        "oauth_device_flow": None,
        "activity_question": "Which areas of this repository should be investigated first?",
    }
    for key, value in defaults.items():
        if key not in st.session_state:
            st.session_state[key] = value


def _parse_repo_slug(slug: str) -> tuple[str, str] | None:
    parts = [p for p in slug.strip("/ ").split("/") if p]
    if len(parts) != 2:
        return None
    return parts[0], parts[1]


def _render_audit_results(audit_result: dict) -> None:
    scan = audit_result["scan"]
    summary = scan["summary"]
    by_cat = summary["by_category"]

    st.success(f"Read-only audit complete for `{audit_result['target']}` (no files modified).")

    m1, m2, m3, m4, m5 = st.columns(5)
    m1.metric("Files Scanned", scan["files_scanned"])
    m2.metric("Errors", by_cat.get("Error", 0))
    m3.metric("Missing Values", by_cat.get("Missing Value", 0))
    m4.metric("Ambiguity", by_cat.get("Ambiguity", 0))
    m5.metric("Security", by_cat.get("Security", 0))

    st.markdown("### 🧠 Local AI Priority Summary")
    st.markdown(audit_result["ai_summary"])

    st.download_button(
        "⬇️ Download Audit Checklist (.md)",
        data=format_audit_markdown(audit_result),
        file_name="repolens_audit_checklist.md",
        mime="text/markdown",
    )

    findings = scan["findings"]
    if not findings:
        st.info("No error, missing-value, ambiguity, or security checks flagged.")
        return

    st.markdown("### ✅ Suggested Checks")
    f_col1, f_col2 = st.columns(2)
    with f_col1:
        selected_cats = st.multiselect(
            "Filter by category",
            ["Error", "Missing Value", "Ambiguity", "Security"],
            default=["Error", "Missing Value", "Ambiguity", "Security"],
        )
    with f_col2:
        selected_sevs = st.multiselect(
            "Filter by severity",
            ["High", "Medium", "Low"],
            default=["High", "Medium", "Low"],
        )

    filtered = [
        item
        for item in findings
        if item["category"] in selected_cats and item["severity"] in selected_sevs
    ]

    st.caption(f"Showing {len(filtered)} of {len(findings)} suggested checks.")
    for item in filtered:
        badge = {"High": "🔴", "Medium": "🟠", "Low": "🟡"}.get(item["severity"], "⚪")
        with st.expander(
            f"{badge} [{item['severity']} · {item['category']}] {item['file']}:{item['line']} — {item['title']}"
        ):
            st.write("**Detail:**", item["detail"])
            st.write("**Suggested Check:**", item["suggested_check"])


_init_session_state()

# ============================================================
# SIDEBAR: LOCAL OLLAMA & GITHUB OAUTH
# ============================================================

with st.sidebar:
    st.header("⚙️ Local AI (Ollama)")
    ollama_status = check_ollama_status()
    if ollama_status["running"]:
        st.success("Ollama running locally")
    else:
        st.warning("Ollama not detected on localhost:11434 (deterministic fallbacks active)")

    available_models = ollama_status["models"] or [DEFAULT_MODEL]
    if DEFAULT_MODEL not in available_models:
        available_models = [DEFAULT_MODEL] + available_models

    selected_model = st.selectbox("Ollama model", available_models)
    custom_model = st.text_input("Or custom model tag", value="", placeholder="e.g. qwen2.5-coder:3b")
    active_model = custom_model.strip() or selected_model

    st.divider()
    st.header("🔐 GitHub OAuth")

    if st.session_state["github_token"]:
        user = st.session_state["github_user"]
        if user and user.get("login"):
            st.success(f"Connected as @{user['login']}")
        else:
            st.success("GitHub token active")

        if st.button("Refresh My Repos"):
            try:
                st.session_state["github_repos"] = list_user_repos(st.session_state["github_token"])
            except Exception as err:
                st.error(str(err))

        if st.button("Disconnect GitHub"):
            st.session_state["github_token"] = ""
            st.session_state["github_user"] = None
            st.session_state["github_repos"] = []
            st.session_state["oauth_device_flow"] = None
            st.rerun()
    else:
        client_id = st.text_input(
            "GitHub OAuth App Client ID",
            value=os.getenv("GITHUB_OAUTH_CLIENT_ID", ""),
            placeholder="Ov23li...",
            help="Register a GitHub OAuth App with Device Flow enabled.",
        )

        if st.button("Connect with GitHub OAuth"):
            try:
                flow = request_device_code(client_id)
                st.session_state["oauth_device_flow"] = {
                    "client_id": client_id.strip(),
                    **flow,
                }
            except Exception as err:
                st.error(str(err))

        flow_state = st.session_state.get("oauth_device_flow")
        if flow_state:
            st.info(
                f"1. Open: {flow_state.get('verification_uri')}\n\n"
                f"2. Enter code: **`{flow_state.get('user_code')}`**"
            )
            if st.button("Verify OAuth Login"):
                poll = poll_device_token(flow_state["client_id"], flow_state["device_code"])
                if poll["status"] == "authorized":
                    token = poll["access_token"]
                    st.session_state["github_token"] = token
                    st.session_state["oauth_device_flow"] = None
                    try:
                        st.session_state["github_user"] = get_authenticated_user(token)
                        st.session_state["github_repos"] = list_user_repos(token)
                    except Exception as err:
                        st.warning(f"Connected, but could not load GitHub profile: {err}")
                    st.rerun()
                elif poll["status"] in {"authorization_pending", "slow_down"}:
                    st.warning("Still waiting for authorization in browser—finish login and click Verify again.")
                else:
                    st.error(poll.get("message", "OAuth authorization failed."))

        with st.expander("Or paste Personal Access Token"):
            pat = st.text_input("GitHub Token (read-only)", type="password")
            if st.button("Use Token") and pat.strip():
                st.session_state["github_token"] = pat.strip()
                try:
                    st.session_state["github_user"] = get_authenticated_user(pat.strip())
                    st.session_state["github_repos"] = list_user_repos(pat.strip())
                except Exception as err:
                    st.warning(f"Token saved, could not fetch profile: {err}")
                st.rerun()


# ============================================================
# HEADER
# ============================================================

st.title("🔎 RepoLens")
st.subheader("Read-Only Local Error Advisor, Code & Security Auditor, and GitHub Investigator")
st.caption(
    "Runs strictly locally with Ollama + Python static checks. "
    "RepoLens inspects code and suggests checks—it never modifies your files."
)

tab_local, tab_audit, tab_activity = st.tabs(
    [
        "💻 Local Error Check Helper",
        "🛡️ Code & Security Audit",
        "📊 GitHub Activity (MCP)",
    ]
)


# ============================================================
# TAB 1: LOCAL FOLDER ERROR CHECK HELPER
# ============================================================

with tab_local:
    st.markdown("### Ask About an Error in Your Local Project")
    folder_path = st.text_input(
        "Local project folder path",
        value=os.getcwd(),
        key="local_error_folder",
    )
    error_text = st.text_area(
        "Paste error message or traceback",
        placeholder="e.g. KeyError: 'user' in server.py line 97",
        height=130,
    )
    error_question = st.text_input(
        "What would you like to check?",
        placeholder="How can I solve this error safely?",
    )

    if st.button("🔍 Suggest Checks (Read-Only)", type="primary", use_container_width=True):
        if not folder_path.strip():
            st.error("Please enter a local folder path.")
        elif not error_text.strip() and not error_question.strip():
            st.error("Please paste an error message or enter a question.")
        else:
            with st.spinner("Inspecting relevant local files (read-only)..."):
                try:
                    res = investigate_local_error(
                        folder_path=folder_path.strip(),
                        error_text=error_text.strip(),
                        question=error_question.strip(),
                        model=active_model,
                    )
                except Exception as err:
                    st.error(f"Could not inspect folder: {err}")
                    st.stop()

            st.markdown("### 🧠 Suggested Checks")
            st.markdown(res["advice"])

            if res["snippets"]:
                st.markdown("### 📄 Relevant Code Context")
                for snip in res["snippets"]:
                    loc = f" (around line {snip['line']})" if snip.get("line") else ""
                    with st.expander(f"{snip['file']}{loc}"):
                        st.code(snip["code"] or "(empty file)")

            if res["static_findings"]:
                st.markdown("### ⚠️ Related Static Checks in Inspected Files")
                for item in res["static_findings"]:
                    st.write(
                        f"- **[{item['severity']} · {item['category']}] `{item['file']}:{item['line']}`** — "
                        f"{item['title']}: {item['suggested_check']}"
                    )


# ============================================================
# TAB 2: FULL CODE & SECURITY AUDIT (LOCAL OR GITHUB OAUTH)
# ============================================================

with tab_audit:
    st.markdown("### Scan Full Codebase for Errors, Missing Values, Ambiguity & Security")
    audit_source = st.radio(
        "Target source",
        ["Local Folder", "GitHub Repository (OAuth / Public)"],
        horizontal=True,
    )

    audit_folder = ""
    audit_repo_slug = ""
    if audit_source == "Local Folder":
        audit_folder = st.text_input(
            "Folder path to audit",
            value=os.getcwd(),
            key="audit_local_folder",
        )
    else:
        oauth_repos = [r["full_name"] for r in st.session_state.get("github_repos", []) if r.get("full_name")]
        if oauth_repos:
            selected_oauth_repo = st.selectbox("Pick from your GitHub repositories", ["(Enter manually)"] + oauth_repos)
            default_slug = "" if selected_oauth_repo == "(Enter manually)" else selected_oauth_repo
        else:
            default_slug = ""
        audit_repo_slug = st.text_input(
            "GitHub repository (owner/repository)",
            value=default_slug,
            placeholder="microsoft/vscode",
            key="audit_github_slug",
        )

    audit_focus = st.text_input(
        "Optional focus area",
        placeholder="e.g. Prioritize security and missing environment variable checks",
    )

    if st.button("🛡️ Run Full Read-Only Audit", type="primary", use_container_width=True):
        if audit_source == "Local Folder":
            if not audit_folder.strip():
                st.error("Please enter a local folder path.")
            else:
                with st.spinner("Scanning local codebase (read-only)..."):
                    try:
                        audit_res = audit_local_folder(
                            folder_path=audit_folder.strip(),
                            focus_question=audit_focus.strip(),
                            model=active_model,
                        )
                    except Exception as err:
                        st.error(f"Audit failed: {err}")
                        st.stop()
                _render_audit_results(audit_res)
        else:
            parsed = _parse_repo_slug(audit_repo_slug)
            if not parsed:
                st.error("Use the format: owner/repository")
            else:
                owner, repo = parsed
                with st.spinner(f"Cloning & auditing {owner}/{repo} (read-only)..."):
                    try:
                        audit_res = audit_github_repo(
                            owner=owner,
                            repo=repo,
                            token=st.session_state.get("github_token", ""),
                            focus_question=audit_focus.strip(),
                            model=active_model,
                        )
                    except Exception as err:
                        st.error(f"GitHub audit failed: {err}")
                        st.stop()
                _render_audit_results(audit_res)


# ============================================================
# TAB 3: GITHUB ACTIVITY INVESTIGATOR (MCP)
# ============================================================

with tab_activity:
    st.markdown("### Repository Activity & Maintenance Investigation (via MCP)")

    oauth_repos = [r["full_name"] for r in st.session_state.get("github_repos", []) if r.get("full_name")]
    if oauth_repos:
        picked = st.selectbox("Quick-pick connected GitHub repo", ["(Enter manually)"] + oauth_repos, key="mcp_repo_pick")
        default_mcp_repo = "" if picked == "(Enter manually)" else picked
    else:
        default_mcp_repo = ""

    repository = st.text_input(
        "GitHub repository",
        value=default_mcp_repo,
        placeholder="microsoft/vscode",
        key="mcp_repo_input",
    )

    example = st.selectbox(
        "Example questions",
        [
            "Which areas of this repository should be investigated first?",
            "How many stale issues are currently present?",
            "How active is recent development?",
            "Is contributor activity concentrated?",
            "What potential engineering concerns should be investigated?",
        ],
    )
    if st.button("Use Example"):
        st.session_state["activity_question"] = example
        st.rerun()

    question = st.text_area(
        "What should RepoLens investigate?",
        key="activity_question",
        height=90,
    )

    if st.button("🔍 Investigate Activity", type="primary", use_container_width=True):
        parsed = _parse_repo_slug(repository)
        if not parsed:
            st.error("Use the format: owner/repository")
        elif not question.strip():
            st.error("Please enter an investigation question.")
        else:
            owner, repo = parsed
            with st.spinner("RepoLens is investigating via MCP..."):
                try:
                    result = asyncio.run(
                        analyze_with_agent(
                            owner,
                            repo,
                            question.strip(),
                            token=st.session_state.get("github_token", ""),
                            model=active_model,
                        )
                    )
                except Exception as error:
                    st.error(f"RepoLens encountered an error: {error}")
                    st.stop()

            selected_tools = result["selected_tools"]
            analysis = result["analysis"]
            answer = result["answer"]

            st.divider()
            st.markdown("## 🤖 Agent Decision")
            st.write("Selected MCP tools:", ", ".join(f"`{t}`" for t in selected_tools))

            st.markdown("## 📦 Repository Overview")
            ov1, ov2 = st.columns(2)
            ov1.write("**Repository:**", analysis.get("repository", "Not retrieved"))
            ov1.write("**Language:**", analysis.get("language", "Not retrieved"))
            ov2.write("**Stars:**", analysis.get("stars", 0))
            ov2.write("**Forks:**", analysis.get("forks", 0))

            st.markdown("## 📊 Engineering Metrics")
            metrics = analysis.get("metrics", {})
            c1, c2, c3, c4 = st.columns(4)
            c1.metric("Issues Retrieved", metrics.get("open_issues_retrieved", 0))
            c2.metric("PRs Retrieved", metrics.get("open_pull_requests_retrieved", 0))
            c3.metric("Recent Commits", metrics.get("recent_commits_retrieved", 0))
            c4.metric("Stale Issues", metrics.get("stale_issues", 0))

            st.markdown("## 🚦 Engineering Signals")
            signals = analysis.get("signals", {})
            s1, s2 = st.columns(2)
            s1.write("**Development Activity:**", signals.get("development_activity", "Unknown"))
            s1.write("**Issue Backlog:**", signals.get("issue_backlog", "Unknown"))
            s1.write("**Pull Request Activity:**", signals.get("pull_request_activity", "Unknown"))
            s2.write("**Contributor Concentration:**", signals.get("contributor_concentration", "Unknown"))
            s2.write("**Stale Issue Level:**", signals.get("stale_issue_level", "Unknown"))

            if analysis.get("commit_activity"):
                st.markdown("### 📈 Commit Activity (Retrieved Sample)")
                st.bar_chart(analysis["commit_activity"])

            if analysis.get("contributor_activity"):
                st.markdown("### 👥 Contributor Activity (Retrieved Sample)")
                st.bar_chart(analysis["contributor_activity"])

            if analysis.get("stale_issue_details"):
                st.markdown("### 🕰️ Oldest Retrieved Issues (>30 days)")
                st.dataframe(analysis["stale_issue_details"], use_container_width=True)

            st.divider()
            st.markdown("## 🧠 RepoLens Investigation")
            st.markdown(answer)
            st.caption(
                "Activity metrics reflect the retrieved GitHub sample (up to 30 recent items per endpoint)."
            )
