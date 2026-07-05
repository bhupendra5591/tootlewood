FROM python:3.12-slim

WORKDIR /app

COPY services/orchestrator/requirements.txt services/orchestrator/requirements.txt
RUN pip install --no-cache-dir -r services/orchestrator/requirements.txt

COPY packages/ packages/
COPY agents/ agents/
COPY services/video-adapter/ services/video-adapter/
COPY services/orchestrator/ services/orchestrator/

WORKDIR /app/services/orchestrator
CMD ["celery", "-A", "celery_app.celery_app", "worker", "--loglevel=INFO"]
