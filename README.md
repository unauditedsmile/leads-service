# Leads Service

Servicio HTTP mínimo que recibe leads de contacto, los valida y los registra.

**URL pública (Render):** https://leads-service-3fuy.onrender.com

- `POST https://leads-service-3fuy.onrender.com/leads`
- `GET https://leads-service-3fuy.onrender.com/health`
- Documentación interactiva: https://leads-service-3fuy.onrender.com/docs

> Nota: el plan gratuito de Render apaga el servicio tras un rato sin tráfico; la primera petición puede tardar ~50 s en responder.

## Stack

- Python 3.13 + **FastAPI** (servidor ASGI: Uvicorn)
- Almacenamiento: lista en memoria + logs JSON estructurados por stdout
- Tests: pytest
- Despliegue: `Dockerfile` incluido (funciona en Render, Railway, Fly.io o Cloud Run)

## Endpoints

| Método | Ruta      | Descripción                                   |
|--------|-----------|-----------------------------------------------|
| POST   | `/leads`  | Valida y registra un lead                     |
| GET    | `/leads`  | Lista los leads guardados (protegido con llave: header `X-API-Key` o `?key=`) |
| GET    | `/health` | Comprobación de vida                          |
| GET    | `/docs`   | Documentación interactiva (Swagger, automática) |

### Cuerpo de `POST /leads`

| Campo     | Tipo   | Requisito  | Límite |
|-----------|--------|------------|--------|
| `name`    | string | obligatorio | 100    |
| `email`   | string | obligatorio, formato válido | 254 |
| `company` | string | opcional   | 100    |
| `message` | string | obligatorio | 2000   |

### Respuestas

- `201 Created` → `{"status":"ok","id":"<uuid>","receivedAt":"2026-03-06T18:00:00Z"}`
- `400 Bad Request` → el cuerpo no es JSON válido: `{"error":"El cuerpo no es un JSON válido"}`
- `422 Unprocessable Content` → falla de validación: `{"error":"Email inválido","field":"email"}`

## Ejecutar en local

Requiere Python 3.11+. Variables de entorno opcionales: `LEADS_READ_KEY` (llave para leer `GET /leads`; si no se define, el listado queda deshabilitado) y `PORT` (Docker).

```powershell
python -m venv .venv
.venv\Scripts\activate          # Linux/macOS: source .venv/bin/activate
pip install -r requirements-dev.txt
uvicorn app.main:app --reload --port 8000
```

Tests:

```powershell
pytest -q
```

Con Docker:

```powershell
docker build -t leads-service .
docker run -p 8000:8000 leads-service
```

## Petición de prueba

```bash
curl -i -X POST http://localhost:8000/leads \
  -H "Content-Type: application/json" \
  -d '{"name":"Ana Pérez","email":"ana@empresa.com","company":"Empresa SA","message":"Quiero una cotización"}'
```

Respuesta:

```json
{"status":"ok","id":"86579f06-993c-4ff8-959f-729f0e4439bb","receivedAt":"2026-12-17T18:19:08Z"}
```

Caso de error (email inválido):

```bash
curl -i -X POST http://localhost:8000/leads \
  -H "Content-Type: application/json" \
  -d '{"name":"Ana","email":"no-es-email","message":"Hola"}'
# 422 → {"error":"Email inválido","field":"email"}
```

## Despliegue (Render, ejemplo)

1. Subir este repo a GitHub.
2. En Render: *New → Web Service* → seleccionar el repo → *Runtime: Docker*.
3. Plan gratuito; Render inyecta `PORT` y el Dockerfile ya lo respeta.
4. Verificar con `GET https://<tu-app>.onrender.com/health`.

## Decisiones de diseño

**Stack.** Elegí Python con FastAPI porque permite un endpoint claro con muy poco código, genera documentación interactiva (`/docs`) sin esfuerzo y se despliega con un Dockerfile de cinco líneas en cualquier proveedor. Para el registro usé memoria más logs JSON: es la opción más simple que cumple el enunciado y los logs estructurados ya quedan listos para ser recogidos por cualquier agregador.

**Manejo de errores.** Toda respuesta de error tiene la forma `{"error": "...", "field": "..."}` con mensajes en español. Distingo JSON malformado (`400`) de datos que no cumplen las reglas (`422`). Valido en una función pura (`validate_lead`) que recorta espacios, comprueba tipos, obligatorios, longitudes máximas y formato de email con una expresión regular sencilla. Cada lead aceptado o rechazado deja una línea de log JSON con su motivo.

**Simplificaciones por tiempo.** Los leads viven en memoria: se pierden al reiniciar y no se comparten entre múltiples instancias (en producción iría una base de datos o cola). La validación del email es de formato, no verifica que el dominio exista. No hay autenticación, rate limiting ni deduplicación de leads, y la protección de `GET /leads` es una llave compartida simple (no hay usuarios ni roles). El log incluye el lead completo (datos personales); en producción se enmascararía.
