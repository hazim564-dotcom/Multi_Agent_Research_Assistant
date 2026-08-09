# backend/Dockerfile
# Build context is the repo root (see docker-compose.yml) because the
# backend imports graph.py/agents.py/tools.py/prompts.py from there.

FROM python:3.12-slim

WORKDIR /app

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY agents.py tools.py prompts.py graph.py ./
COPY backend/ ./backend/

EXPOSE 8000

CMD ["uvicorn", "backend.main:app", "--host", "0.0.0.0", "--port", "8000"]
