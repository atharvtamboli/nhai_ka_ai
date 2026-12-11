# Not yet built or run by the project. See DEPLOY.md before relying on it.
FROM python:3.11-slim

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /srv/margdrishti

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY app ./app
# The width audit on the home page reads these two synthetic PDFs at startup.
COPY tests/fixtures ./tests/fixtures

RUN useradd --system --no-create-home dpr && mkdir data && chown dpr data
USER dpr
VOLUME /srv/margdrishti/data
EXPOSE 8000

# One worker: sign-in throttling and the SQLite stores assume a single process.
CMD ["python", "-m", "uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--proxy-headers"]
