FROM python:3.12-slim-bookworm
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir --only-binary=:all: -r requirements.txt \
    && install -d -m 0700 -o 10001 -g 10001 /data /gateway \
    && install -m 0600 -o 10001 -g 10001 /dev/null /data/.volume-ready \
    && install -m 0600 -o 10001 -g 10001 /dev/null /gateway/.volume-ready
COPY backend/ ./backend/
COPY src/ ./src/
COPY examples/ ./examples/
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 FEEDBACK_DB=/data/feedback.sqlite3 FEEDBACK_PORT=8000
USER 10001:10001
EXPOSE 8000
CMD ["python","-u","backend/server.py"]
