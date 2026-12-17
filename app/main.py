"""Servicio interno de leads: recibe, valida y registra solicitudes de contacto."""

import json
import hmac
import logging
import os
import re
import threading
import uuid
from datetime import datetime, timezone

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

# --- Logging estructurado (una línea JSON por evento) -----------------------
logger = logging.getLogger("leads")
logger.setLevel(logging.INFO)
if not logger.handlers:
    _handler = logging.StreamHandler()
    _handler.setFormatter(logging.Formatter("%(message)s"))
    logger.addHandler(_handler)


def log_event(event: str, **fields) -> None:
    logger.info(json.dumps({"ts": _now(), "event": event, **fields}, ensure_ascii=False))


def _now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


# --- Almacenamiento en memoria ------------------------------------------------
# Se pierde al reiniciar; suficiente para la prueba (ver README).
LEADS: list[dict] = []
_lock = threading.Lock()

# --- Validación ---------------------------------------------------------------
EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]{2,}$")
MAX_LEN = {"name": 100, "email": 254, "company": 100, "message": 2000}


class ValidationError(Exception):
    def __init__(self, message: str, field: str | None = None):
        self.message = message
        self.field = field


def validate_lead(data) -> dict:
    """Devuelve el lead limpio o lanza ValidationError con un mensaje claro."""
    if not isinstance(data, dict):
        raise ValidationError("El cuerpo debe ser un objeto JSON")

    clean: dict = {}
    for field in ("name", "email", "company", "message"):
        value = data.get(field)
        if value is None:
            clean[field] = None
            continue
        if not isinstance(value, str):
            raise ValidationError(f"El campo '{field}' debe ser texto", field)
        value = value.strip()
        if len(value) > MAX_LEN[field]:
            raise ValidationError(
                f"El campo '{field}' excede {MAX_LEN[field]} caracteres", field
            )
        clean[field] = value or None

    if not clean["name"]:
        raise ValidationError("El campo 'name' es obligatorio", "name")
    if not clean["email"]:
        raise ValidationError("El campo 'email' es obligatorio", "email")
    if not EMAIL_RE.match(clean["email"]):
        raise ValidationError("Email inválido", "email")
    if not clean["message"]:
        raise ValidationError("El campo 'message' es obligatorio", "message")
    return clean


# --- App ----------------------------------------------------------------------
app = FastAPI(title="Leads Service", version="1.0.0")


def error(status: int, message: str, field: str | None = None) -> JSONResponse:
    body = {"error": message}
    if field:
        body["field"] = field
    return JSONResponse(status_code=status, content=body)


@app.get("/", include_in_schema=False)
def index():
    return {
        "service": "Leads Service",
        "status": "ok",
        "endpoints": {
            "POST /leads": "Registra un lead (name, email, message; company opcional)",
            "GET /leads": "Lista los leads (requiere llave)",
            "GET /health": "Comprobación de vida",
            "GET /docs": "Documentación interactiva",
        },
        "repo": "https://github.com/unauditedsmile/leads-service",
    }


@app.get("/health")
def health():
    return {"status": "ok"}


@app.post("/leads", status_code=201)
async def create_lead(request: Request):
    try:
        data = await request.json()
    except ValueError:
        log_event("lead_rejected", reason="invalid_json")
        return error(400, "El cuerpo no es un JSON válido")

    try:
        clean = validate_lead(data)
    except ValidationError as exc:
        log_event("lead_rejected", reason=exc.message, field=exc.field)
        return error(422, exc.message, exc.field)

    lead = {"id": str(uuid.uuid4()), "receivedAt": _now(), **clean}
    with _lock:
        LEADS.append(lead)
    log_event("lead_received", lead=lead)
    return {"status": "ok", "id": lead["id"], "receivedAt": lead["receivedAt"]}


@app.get("/leads")
def list_leads(request: Request):
    # Lectura protegida: requiere la llave LEADS_READ_KEY (header X-API-Key o ?key=).
    # Si la variable no está definida, el listado queda deshabilitado.
    expected = os.environ.get("LEADS_READ_KEY", "")
    provided = request.headers.get("x-api-key") or request.query_params.get("key", "")
    if not expected or not hmac.compare_digest(provided.encode(), expected.encode()):
        return error(401, "No autorizado: falta o es incorrecta la llave de acceso")
    with _lock:
        return {"count": len(LEADS), "leads": list(LEADS)}
