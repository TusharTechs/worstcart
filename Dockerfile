# WorstCart web app + API + remote MCP endpoint
FROM python:3.12-slim
WORKDIR /app
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
COPY pyproject.toml ./
RUN pip install --no-cache-dir "httpx>=0.27" "fastapi>=0.110" "uvicorn[standard]>=0.29" "pydantic>=2.7" "anthropic>=0.40" "mcp>=1.2"
COPY worstcart ./worstcart
COPY results ./results
RUN useradd -m app && chown -R app /app
USER app
EXPOSE 8080
CMD ["uvicorn", "worstcart.app:app", "--host", "0.0.0.0", "--port", "8080", "--workers", "1"]
