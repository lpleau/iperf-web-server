FROM python:3.12-slim

WORKDIR /app

COPY hub/collector/requirements.txt ./requirements.txt
RUN pip install --no-cache-dir -r requirements.txt

COPY hub/collector/ ./
COPY frontend/ /frontend/

ENV FRONTEND_DIR=/frontend \
    DATA_FILE=/data/collector.db \
    PORT=8090

EXPOSE 8090

CMD ["python", "app.py"]