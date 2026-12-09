# 🔎 RepoLens

### Read-Only Error Advisor, Code & Security Auditor, and GitHub Investigator

## How It Works (50 Words)

Point RepoLens at a local project folder or connect a GitHub repository via OAuth. Static Python analyzers detect errors, missing values, code ambiguity, and security risks, while MCP fetches repository activity metrics. A local Ollama model then reviews that evidence and suggests read-only verification checks without editing your code.

---

## Features

- **💻 Local Error Check Helper (`code_scanner.py` + Ollama):**
  Give RepoLens your local project folder path and paste an error or traceback. It locates the relevant files and lines, runs static checks on them, and suggests what to verify—without modifying any file.
- **🛡️ Full Code & Security Audit (Local Folder or GitHub OAuth):**
  Scan an entire local folder or a shallow-cloned GitHub repository (public or private via GitHub OAuth Device Flow / PAT) across four categories:
  - **Errors:** Syntax errors, bare `except:`, swallowed exceptions, mutable default arguments, unreachable statements, duplicate dict keys.
  - **Missing Values:** Direct `os.environ[...]` lookups, env vars missing defaults or absent from `.env.example`, inconsistent `None` returns, `requests.*` calls without timeouts.
  - **Ambiguity:** Deeply nested functions, missing public docstrings, built-in shadowing, `== None` / `==` checks, unresolved `TODO`/`FIXME` markers.
  - **Security:** Hardcoded tokens/secrets/private keys, `eval`/`exec`, `shell=True`, unsafe `pickle`/`yaml.load`, SQL string formatting, disabled TLS verification, exposed `.env` files.
- **📊 GitHub Activity Investigator (`server.py` + `analyzer.py` via MCP):**
  Uses MCP tools and a local Ollama model to inspect repository stats, stale issues, PR backlog, commit cadence, and contributor concentration.
- **🖥️ Web UI, Streamlit UI, Docker & CLI:**
  Includes a built-in zero-dependency Web UI (`web_ui.py`), an optional Streamlit UI (`app.py`), a CLI (`main.py`), and an all-in-one Docker container that runs both Ollama (`qwen3:1.7b`) and RepoLens together.

---

## Architecture

```text
Web UI (web_ui.py) / Streamlit UI (app.py) / CLI (main.py)
        │
        ├── Local Folder Error Helper ──▶ Traceback & Symbol Locator ──▶ Local Ollama (Suggest Checks)
        │
        ├── Full Code & Security Audit ──▶ GitHub OAuth / Shallow Clone ──▶ Static Scanner ──▶ Local Ollama
        │
        └── GitHub Activity (MCP) ──▶ Ollama Tool Planner ──▶ MCP Server (server.py) ──▶ Analyzer ──▶ Ollama
```

---

## Requirements

- **Python:** 3.10+
- **Git:** Required when auditing remote GitHub repositories via shallow clone
- **Ollama:** Running locally at `http://localhost:11434` (default model: `qwen3:1.7b`, CPU-friendly; ≥4 GB RAM minimum, 8 GB recommended)
- **Python packages:** `requests` for the built-in Web UI; `mcp` and `streamlit` in [requirements.txt](requirements.txt) for MCP stdio & Streamlit

---

## Quick Start: All-in-One Docker Container (Runs Everything)

The Docker container bundles **Ollama + `qwen3:1.7b` + MCP + RepoLens Web UI** together so everything starts with one command:

```bash
docker-compose up --build
```
*(Or with plain Docker:)*
```bash
docker build -t repolens .
docker run --rm -p 8080:8080 -p 11434:11434 -v ollama_data:/root/.ollama -v "$PWD:/workspace:ro" repolens
```
Then open **http://localhost:8080** in your browser.
*(If your Linux user is not in the `docker` group, prefix the commands above with `sudo`.)*

---

## Local Setup & Usage (Without Docker)

1. **Run the built-in Web UI immediately (no extra installs needed if `requests` is installed):**
   ```bash
   python3 web_ui.py
   ```
   Open **http://127.0.0.1:8080**.

2. **Optional: Install all packages (including MCP stdio & Streamlit):**
   ```bash
   python3 -m venv .venv
   source .venv/bin/activate
   pip install -r requirements.txt
   streamlit run app.py
   ```

3. **Start Ollama locally for AI explanations:**
   ```bash
   ollama pull qwen3:1.7b
   ollama serve
   ```
   *(Optional: override the default model with `export OLLAMA_MODEL=qwen2.5-coder:3b` or choose a model in the sidebar.)*

4. **Or run the CLI:**
   ```bash
   python3 main.py
   ```

### Optional: GitHub OAuth Setup (for Private Repos & Higher Rate Limits)
1. Create a GitHub OAuth App in **GitHub Settings → Developer settings → OAuth Apps** and enable **Device Flow**.
2. Set `export GITHUB_OAUTH_CLIENT_ID="your_client_id"` (or enter the Client ID directly in the sidebar) and click **Connect GitHub OAuth**.
3. Alternatively, paste a read-only GitHub Personal Access Token in the sidebar or set `GITHUB_TOKEN`.
