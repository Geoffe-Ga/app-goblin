# The MCP server only. The plugin is installed from the repo, not from here.
FROM python:3.13-slim@sha256:8ecf205d1da0963036b80808e1d91b2a92c6eb305ecf9e663b5b4934e33d0f1f

WORKDIR /srv
COPY requirements.txt .
RUN pip install --no-cache-dir --requirement requirements.txt
COPY app_goblin ./app_goblin

RUN useradd --no-create-home goblin
USER goblin

# The access log is off, because it would hold each caller's address.
# One process, because the limit on calls is counted in its memory.
CMD ["sh", "-c", "exec uvicorn --factory app_goblin.server:create_app --host 0.0.0.0 --port ${PORT:-8000} --no-access-log --limit-concurrency 200"]
