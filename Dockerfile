FROM python:3.11-slim
RUN apt-get update && apt-get install -y --no-install-recommends ffmpeg curl tzdata && rm -rf /var/lib/apt/lists/*
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY ketaself.py rich_extras.py .
ENV DATA_DIR=/data PYTHONUNBUFFERED=1 NO_PROXY=1
CMD ["python", "ketaself.py"]
