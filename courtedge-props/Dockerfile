FROM python:3.12-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY . .
ENV DATA_DIR=/data PROPS_ENABLED=false PORT=8080
CMD ["sh", "-c", "python -c 'from data_source import download; download(\"/data\")' && uvicorn app:app --host 0.0.0.0 --port ${PORT}"]
