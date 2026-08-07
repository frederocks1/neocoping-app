FROM python:3.11-slim
WORKDIR /app
COPY python/requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt
COPY python/ ./python/
COPY frontend/ ./frontend/
COPY data/posterior_lookup.json ./data/
ENV PYTHONPATH=/app
EXPOSE 8000
CMD ["uvicorn", "python.api:app", "--host", "0.0.0.0", "--port", "8000"]
