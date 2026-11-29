FROM python:3.11-slim

WORKDIR /app

# Install Python dependencies (using lightweight CPU PyTorch wheel)
COPY requirements.txt .
RUN pip install --no-cache-dir --extra-index-url https://download.pytorch.org/whl/cpu -r requirements.txt

# Copy backend source, RL modules, and pre-trained artifacts
COPY main.py .
COPY cloud_storage.py .
COPY rl/ ./rl/
COPY scripts/ ./scripts/
COPY data/ ./data/
COPY models/ ./models/
COPY results/ ./results/

EXPOSE 8000

CMD ["uvicorn", "main:app", "--host", "0.0.0.0", "--port", "8000"]