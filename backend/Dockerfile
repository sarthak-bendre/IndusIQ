# The API. The same image also sets up the database and makes the backups.
FROM python:3.13.18-slim-trixie

ENV PYTHONUNBUFFERED=1
RUN useradd --uid 1000 --no-create-home indusiq

# The same folders as in the project, because the scripts look for files next to them.
WORKDIR /indusiq/backend
COPY constraints.txt requirements-app.txt ./
RUN pip install --no-cache-dir --root-user-action=ignore -r requirements-app.txt
COPY . .
RUN python -m compileall -q app migrations scripts

USER indusiq
# Nginx is the only one that can reach this port, and it says from which address a request really came.
# WEB_CONCURRENCY is the number of processes.
CMD ["uvicorn", "app.main:create_app", "--factory", "--host", "0.0.0.0", "--port", "8000", \
     "--proxy-headers", "--forwarded-allow-ips", "*"]
