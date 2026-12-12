# Carpula API. Built by docker-compose.yml at the project root.
FROM python:3.13-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY app ./app
EXPOSE 8000
# Hosts like Render set PORT; locally and in docker compose it is 8000.
# init-db only adds what is missing (tables, starter cars, fuel, tolls), so it is safe on every start.
# CARPULA_SEED_DEMO=true (the hosted demo on SQLite, wiped on every restart) reloads the demo accounts.
CMD ["sh", "-c", "python -m app.cli init-db && if [ \"$CARPULA_SEED_DEMO\" = true ]; then python -m app.cli seed-demo --if-empty; fi && uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8000}"]
