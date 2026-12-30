# Pinned offline image, no package installs. The solve container carries
# only the candidate workspace (starting service code, seed fixtures and
# SQL migrations) and the task instruction; tests, solution patches,
# checkpoints and verification artifacts stay outside the image, and
# .dockerignore keeps them out of the build context as well.
FROM python:3.12.7-slim-bookworm
WORKDIR /app
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
COPY workspace/ ./workspace/
COPY instruction.md ./instruction.md
CMD ["python3", "workspace/run_demo.py"]
