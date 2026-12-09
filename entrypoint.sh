#!/usr/bin/env bash
set -euo pipefail

export OLLAMA_HOST="${OLLAMA_HOST:-0.0.0.0:11434}"
export OLLAMA_MODEL="${OLLAMA_MODEL:-qwen3:1.7b}"
export AUTO_PULL_MODEL="${AUTO_PULL_MODEL:-true}"
export REPOLENS_HOST="${REPOLENS_HOST:-0.0.0.0}"
export REPOLENS_PORT="${REPOLENS_PORT:-8080}"

if [ -d "/workspace" ] && [ -z "${REPOLENS_DEFAULT_FOLDER:-}" ]; then
  export REPOLENS_DEFAULT_FOLDER="/workspace"
fi

echo "[RepoLens] Starting Ollama daemon..."
ollama serve >/tmp/ollama.log 2>&1 &
OLLAMA_PID=$!

cleanup() {
  echo "[RepoLens] Shutting down..."
  kill "${OLLAMA_PID}" >/dev/null 2>&1 || true
}
trap cleanup EXIT INT TERM

echo "[RepoLens] Waiting for Ollama API on http://127.0.0.1:11434 ..."
for _ in $(seq 1 30); do
  if curl -sf http://127.0.0.1:11434/api/tags >/dev/null 2>&1; then
    break
  fi
  sleep 1
done

if curl -sf http://127.0.0.1:11434/api/tags >/dev/null 2>&1; then
  if [ "${AUTO_PULL_MODEL}" = "true" ]; then
    if ! ollama list 2>/dev/null | grep -q "${OLLAMA_MODEL}"; then
      echo "[RepoLens] Pulling local model: ${OLLAMA_MODEL} ..."
      ollama pull "${OLLAMA_MODEL}" || echo "[RepoLens] Warning: could not pull ${OLLAMA_MODEL}; deterministic checks still active."
    else
      echo "[RepoLens] Model ${OLLAMA_MODEL} already cached."
    fi
  fi
else
  echo "[RepoLens] Warning: Ollama API did not respond in time; starting Web UI with deterministic fallbacks."
fi

echo "[RepoLens] Starting Web UI on http://${REPOLENS_HOST}:${REPOLENS_PORT} ..."
exec /app/.venv/bin/python /app/web_ui.py
