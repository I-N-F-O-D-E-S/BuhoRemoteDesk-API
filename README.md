# BuhoRemoteDesk API

API REST en **Python (FastAPI + SQLAlchemy ORM + SQLite)** para el directorio de resolución por ID y recepción de telemetría de **BuhoRemoteDesk**.

## Despliegue en CapRover

1. Este repositorio incluye `Dockerfile` y `captain-definition` listos para CapRover.
2. La base de datos SQLite se guarda en `/data/buhoremote.db`.
3. En CapRover, ve a **App Configs → Persistent Directories** y agrega:
   - **Path in App:** `/data`
   - **Label:** `buho-data`
4. *(Opcional)* Define la variable de entorno `API_KEY` en CapRover para proteger los endpoints con el header `X-Api-Key`.

## Endpoints

- `GET /health` — Estado del servicio
- `POST /api/peers/register` — Registra o actualiza un equipo (`sessionId`, `displayName`, `ipAddress`, `port`, `isOnline`)
- `GET /api/peers/{session_id}` — Resuelve un ID de sesión a su IP y puerto
- `GET /api/peers` — Lista todos los equipos registrados
- `POST /api/telemetry` — Guarda el inventario completo (`PcSystemInfo`) enviado por la app
- `GET /api/telemetry/{session_id}` — Obtiene la última telemetría registrada de un equipo
- `POST /api/sessions/events` — Webhook de eventos de conexión/desconexión entre clientes
- `GET /api/sessions/events/{session_id}` — Historial de eventos de sesión
- `POST /api/chat` — Persiste mensajes de chat de una sesión
- `GET /api/chat/{session_id}` — Historial de chat de una sesión

## Ejecución local

```bash
pip install -r requirements.txt
DATABASE_URL="sqlite:///./buhoremote.db" uvicorn main:app --reload --port 8000
```
