FROM python:3.12-slim

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# копируем только код; data/ подключается через volume, .env не копируется
COPY src/ src/

CMD ["python", "src/clean.py"]
