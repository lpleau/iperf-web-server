FROM python:3.12-slim

WORKDIR /app

RUN pip install flask docker

COPY app.py /app/app.py

EXPOSE 8080

CMD ["python", "app.py"]