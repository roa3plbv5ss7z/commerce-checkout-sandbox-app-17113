FROM python:3.12.7-slim-bookworm
WORKDIR /app
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PYTHONPATH=/app/workspace
COPY requirements.lock ./requirements.lock
RUN pip install --no-cache-dir -r requirements.lock
COPY workspace/ ./workspace/
COPY db/init/ ./db/init/
COPY fixtures/ ./fixtures/
COPY instruction.md ./instruction.md
CMD ["python3", "-B", "workspace/run_server.py"]
