# ---------- Stage 1: Builder ----------
FROM python:3.13-slim AS builder

WORKDIR /build

RUN python -m venv /opt/venv
ENV PATH="/opt/venv/bin:$PATH"

COPY requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt


# ---------- Stage 2: Runtime (minimal, non-root) ----------
FROM python:3.13-slim AS runtime

# Create a non-root user with an explicit numeric UID (required by K8s runAsNonRoot)
RUN useradd --uid 10001 --no-create-home --shell /usr/sbin/nologin appuser

WORKDIR /app

COPY --from=builder /opt/venv /opt/venv
COPY main.py ./

ENV PATH="/opt/venv/bin:$PATH" \
    PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

USER 10001

EXPOSE 8000

ENTRYPOINT ["fastapi", "run"]
CMD ["main.py", "--host", "0.0.0.0", "--port", "8000"]
