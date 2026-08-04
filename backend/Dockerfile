FROM python:3.12-slim

WORKDIR /app

COPY requirements.lambda.txt .
RUN pip install --no-cache-dir -r requirements.lambda.txt

# Local vehicle-occupancy provider. Plate numbers are entered manually after
# the gate photo is captured.
COPY requirements.local-ai.txt .
RUN pip install --no-cache-dir \
    --index-url https://download.pytorch.org/whl/cpu \
    torch torchvision
RUN pip install --no-cache-dir -r requirements.local-ai.txt
RUN apt-get update \
    && apt-get install -y --no-install-recommends libgomp1 libgl1 libglib2.0-0 \
    && rm -rf /var/lib/apt/lists/*
RUN pip install --no-cache-dir setuptools==75.8.2

COPY app ./app
COPY migration ./migration
COPY alembic.ini ./alembic.ini
COPY scripts ./scripts
RUN mkdir -p ./static

EXPOSE 8000

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
