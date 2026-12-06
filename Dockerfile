# Web console, API and MCP-over-HTTP image. Offline replay by default, so it runs with no key.
FROM python:3.11-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY . .
ENV ONE_PROVIDER=offline ONE_DB=/data/one_state.db ONE_LOG=/data/one_audit.jsonl
VOLUME /data
EXPOSE 8000
# Override ONE_PROVIDER and pass GROQ_API_KEY or GEMINI_API_KEY for a live model.
CMD ["uvicorn", "one.web:app", "--host", "0.0.0.0", "--port", "8000"]
