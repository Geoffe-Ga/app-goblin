# The MCP server only. The plugin is installed from the repo, not from here.
FROM python:3.15-slim@sha256:0f67aa500f18586fe4e9bb124c4431661e28e5254fddab76027fc8b8fc751b8a

WORKDIR /srv
COPY requirements.txt .
RUN pip install --no-cache-dir --requirement requirements.txt
COPY app_goblin ./app_goblin

RUN useradd --no-create-home goblin
USER goblin

# The access log is off, because it would hold each caller's address.
# One process, because the limit on calls is counted in its memory.
CMD ["sh", "-c", "exec uvicorn --factory app_goblin.server:create_app --host 0.0.0.0 --port ${PORT:-8000} --no-access-log --limit-concurrency 200"]
