FROM python:3.12-slim

WORKDIR /app

# Install dependencies first so this layer is cached when only code changes
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY app ./app

# Run as an unprivileged user: a compromised app gets no root inside the container.
RUN useradd --create-home appuser
USER appuser

EXPOSE 8000
# Create tables and load demo data once (only if empty), then replace the shell with
# gunicorn (exec) so it receives stop signals.
CMD ["sh", "-c", "flask --app app init-db && flask --app app seed --if-empty && exec gunicorn --bind 0.0.0.0:8000 --workers 2 'app:create_app()'"]
