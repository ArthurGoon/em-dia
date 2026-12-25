# API com a base montada por volume:
#   docker build -t motor .
#   docker run -p 8000:8000 -v "$PWD/dados:/app/dados:ro" -e ANTHROPIC_API_KEY motor
FROM python:3.12-slim
WORKDIR /app
COPY pyproject.toml ./
COPY src ./src
COPY base ./base
RUN pip install --no-cache-dir -e ".[api]" && useradd --no-create-home motor
USER motor
ENV MOTOR_MODELO=api:claude-haiku-5-5
EXPOSE 8000
CMD ["uvicorn", "--factory", "motor.api:criar_app", "--host", "0.0.0.0", "--port", "8000"]
