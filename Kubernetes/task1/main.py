import os
from pathlib import Path
from fastapi import FastAPI, Response, status

app = FastAPI()

# Simulated readiness state. In a real app this would reflect
# whether dependencies (DB, Redis, RabbitMQ) are reachable.
state = {"ready": True}

SECRET_PATH = Path(os.getenv("API_KEY_FILE", "/etc/secrets/api-key"))


def read_api_key() -> str | None:
    """Read secret fresh from mounted file so Kubernetes secret rotation works without restart."""
    if SECRET_PATH.is_file():
        return SECRET_PATH.read_text().strip()
    return None


@app.get("/")
def read_root():
    return {
        "message": os.getenv("WELCOME_MSG", "Welcome to the Task1 Application!"),
        "env": os.getenv("APP_ENV", "local"),
    }


@app.get("/config")
def read_config():
    """Shows loaded config without ever leaking the secret value."""
    key = read_api_key()
    return {
        "app_env": os.getenv("APP_ENV", "local"),
        "welcome_msg": os.getenv("WELCOME_MSG", "default"),
        "api_key_loaded": bool(key),
        "api_key_length": len(key) if key else 0,
    }


@app.get("/items/{item_id}")
def read_item(item_id: int, q: str = None):
    return {"item_id": item_id, "query_param": q}


# ---------- Health endpoints ----------

@app.get("/healthz")
def liveness():
    """Liveness: is the process alive? Keep it dumb - never check dependencies here."""
    return {"status": "alive"}


@app.get("/readyz")
def readiness(response: Response):
    """Readiness: can this pod accept traffic right now?"""
    if not state["ready"]:
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
        return {"status": "not ready"}
    return {"status": "ready"}


@app.post("/toggle-ready")
def toggle_ready():
    """Lab-only helper to simulate a dependency outage. Never ship this to prod."""
    state["ready"] = not state["ready"]
    return {"ready": state["ready"]}
