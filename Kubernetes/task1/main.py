from fastapi import FastAPI, Response, status

app = FastAPI()

# Simulated readiness state. In a real app this would reflect
# whether dependencies (DB, Redis, RabbitMQ) are reachable.
state = {"ready": True}


@app.get("/")
def read_root():
    return {"message": "Welcome to the Task1 Application!"}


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
