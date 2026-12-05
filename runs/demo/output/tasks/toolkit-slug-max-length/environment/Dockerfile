FROM python:3.11-slim
RUN apt-get update && apt-get install -y --no-install-recommends git && rm -rf /var/lib/apt/lists/*
WORKDIR /app
RUN git init -q /app && cd /app && git remote add origin C:\Users\bitd\Downloads\coding-task-factory\runs\demo\fixture_repo \
    && git fetch --depth 1 origin be8b6ecfe580f024632f73bd3b94faee7a3440a1 && git checkout -q FETCH_HEAD \
    && git reflog expire --expire=now --all && git gc --prune=now -q
RUN pip install --no-cache-dir -e . pytest
ENV PYTHONDONTWRITEBYTECODE=1
