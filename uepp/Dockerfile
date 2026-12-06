FROM python:3.13-slim
WORKDIR /app
RUN pip install --no-cache-dir uv
COPY pyproject.toml uv.lock README.md ./
COPY src ./src
COPY migrations ./migrations
COPY scripts ./scripts
RUN uv sync --frozen --no-dev --no-editable
ENV PATH="/app/.venv/bin:$PATH" UEPP_STORAGE_DIR=/app/var/storage
RUN useradd --create-home uepp && mkdir -p /app/var/storage && chown -R uepp /app/var
USER uepp
EXPOSE 8000
# The search app is the same image with: uvicorn uepp.main_search:app
CMD ["uvicorn", "uepp.main_ingestion:app", "--host", "0.0.0.0", "--port", "8000"]
