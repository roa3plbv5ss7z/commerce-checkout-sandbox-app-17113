# Pinned offline image. The solve container carries only the candidate
# workspace and the task instruction; tests, solution patches, checkpoints
# and verification artifacts stay outside the image.
FROM python:3.12.7-slim-bookworm
WORKDIR /app
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
COPY workspace/ ./workspace/
COPY instruction.md ./instruction.md
CMD ["python3", "workspace/run_demo.py"]
