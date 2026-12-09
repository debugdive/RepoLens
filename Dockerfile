FROM ollama/ollama:latest

ENV DEBIAN_FRONTEND=noninteractive \
    PYTHONUNBUFFERED=1 \
    OLLAMA_MODEL=qwen3:1.7b \
    REPOLENS_HOST=0.0.0.0 \
    REPOLENS_PORT=8080

RUN apt-get update && apt-get install -y --no-install-recommends \
    python3 \
    python3-pip \
    python3-venv \
    git \
    curl \
    ca-certificates \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

RUN python3 -m venv /app/.venv && \
    /app/.venv/bin/pip install --no-cache-dir --upgrade pip && \
    /app/.venv/bin/pip install --no-cache-dir "mcp>=2.0.0" requests

COPY agent.py analyzer.py code_scanner.py github_oauth.py llm.py main.py server.py web_ui.py app.py requirements.txt README.md ./
COPY entrypoint.sh /app/entrypoint.sh
RUN chmod +x /app/entrypoint.sh

EXPOSE 8080 11434

ENTRYPOINT ["/app/entrypoint.sh"]
