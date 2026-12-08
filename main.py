import os
from datetime import datetime, timezone
from typing import Any, Optional

from fastapi import Depends, FastAPI, Header, HTTPException, Request, status
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field
from sqlalchemy import Boolean, DateTime, Integer, String, Text, create_engine
from sqlalchemy.orm import DeclarativeBase, Mapped, Session, mapped_column, sessionmaker

# SQLite persistente en /data/buhoremote.db (montar /data como Persistent Directory en CapRover).
DATABASE_URL = os.getenv("DATABASE_URL", "sqlite:////data/buhoremote.db")
API_KEY = os.getenv("API_KEY", "").strip()

if DATABASE_URL.startswith("sqlite:///"):
    db_path = DATABASE_URL.replace("sqlite:///", "", 1)
    db_dir = os.path.dirname(db_path)
    if db_dir:
        os.makedirs(db_dir, exist_ok=True)

connect_args = {"check_same_thread": False} if DATABASE_URL.startswith("sqlite") else {}
engine = create_engine(DATABASE_URL, connect_args=connect_args, pool_pre_ping=True)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)


class Base(DeclarativeBase):
    pass


class PeerEntity(Base):
    __tablename__ = "peers"

    session_id: Mapped[str] = mapped_column(String(32), primary_key=True, index=True)
    display_name: Mapped[str] = mapped_column(String(120), nullable=False)
    machine_name: Mapped[str] = mapped_column(String(120), default="")
    ip_address: Mapped[str] = mapped_column(String(64), nullable=False)
    port: Mapped[int] = mapped_column(Integer, default=7070)
    is_online: Mapped[bool] = mapped_column(Boolean, default=True)
    last_seen_utc: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc)
    )


class TelemetryEntity(Base):
    __tablename__ = "telemetry_logs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    session_id: Mapped[str] = mapped_column(String(32), index=True)
    display_name: Mapped[str] = mapped_column(String(120), default="")
    machine_name: Mapped[str] = mapped_column(String(120), default="")
    os_name: Mapped[str] = mapped_column(String(200), default="")
    payload_json: Mapped[str] = mapped_column(Text, nullable=False)
    received_at_utc: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc)
    )


Base.metadata.create_all(bind=engine)


def normalize_session_id(raw: str) -> str:
    return raw.replace(" ", "").strip()


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def verify_api_key(x_api_key: Optional[str] = Header(default=None)):
    if API_KEY and x_api_key != API_KEY:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="API Key inválida o faltante.",
        )


class PeerRegisterRequest(BaseModel):
    sessionId: str = Field(..., min_length=3, max_length=32)
    displayName: str = Field(..., min_length=1, max_length=120)
    machineName: str = Field(default="", max_length=120)
    ipAddress: Optional[str] = Field(default=None, max_length=64)
    port: int = Field(default=7070, ge=1, le=65535)
    isOnline: bool = True


class PeerResponse(BaseModel):
    sessionId: str
    displayName: str
    machineName: str
    ipAddress: str
    port: int
    isOnline: bool
    lastSeenUtc: datetime


app = FastAPI(
    title="BuhoRemoteDesk Directory & Telemetry API",
    version="1.0.0",
    description="API REST con SQLAlchemy ORM y SQLite persistente para resolución de IDs y telemetría de PCs.",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/health")
def health():
    return {"status": "ok", "service": "BuhoRemoteDesk API"}


@app.post("/api/peers/register", response_model=PeerResponse, dependencies=[Depends(verify_api_key)])
def register_peer(body: PeerRegisterRequest, request: Request, db: Session = Depends(get_db)):
    sid = normalize_session_id(body.sessionId)
    client_ip = body.ipAddress.strip() if body.ipAddress else ""
    if not client_ip:
        forwarded = request.headers.get("x-forwarded-for")
        client_ip = forwarded.split(",")[0].strip() if forwarded else (request.client.host if request.client else "127.0.0.1")

    now = datetime.now(timezone.utc)
    peer = db.get(PeerEntity, sid)
    if peer is None:
        peer = PeerEntity(
            session_id=sid,
            display_name=body.displayName.strip(),
            machine_name=body.machineName.strip(),
            ip_address=client_ip,
            port=body.port,
            is_online=body.isOnline,
            last_seen_utc=now,
        )
        db.add(peer)
    else:
        peer.display_name = body.displayName.strip()
        peer.machine_name = body.machineName.strip()
        peer.ip_address = client_ip
        peer.port = body.port
        peer.is_online = body.isOnline
        peer.last_seen_utc = now

    db.commit()
    db.refresh(peer)

    return PeerResponse(
        sessionId=peer.session_id,
        displayName=peer.display_name,
        machineName=peer.machine_name,
        ipAddress=peer.ip_address,
        port=peer.port,
        isOnline=peer.is_online,
        lastSeenUtc=peer.last_seen_utc,
    )


@app.get("/api/peers/{session_id}", response_model=PeerResponse, dependencies=[Depends(verify_api_key)])
def resolve_peer(session_id: str, db: Session = Depends(get_db)):
    sid = normalize_session_id(session_id)
    peer = db.get(PeerEntity, sid)
    if peer is None:
        raise HTTPException(status_code=404, detail=f"No se encontró ningún equipo con ID {session_id}.")

    return PeerResponse(
        sessionId=peer.session_id,
        displayName=peer.display_name,
        machineName=peer.machine_name,
        ipAddress=peer.ip_address,
        port=peer.port,
        isOnline=peer.is_online,
        lastSeenUtc=peer.last_seen_utc,
    )


@app.get("/api/peers", response_model=list[PeerResponse], dependencies=[Depends(verify_api_key)])
def list_peers(db: Session = Depends(get_db)):
    peers = db.query(PeerEntity).order_by(PeerEntity.last_seen_utc.desc()).all()
    return [
        PeerResponse(
            sessionId=p.session_id,
            displayName=p.display_name,
            machineName=p.machine_name,
            ipAddress=p.ip_address,
            port=p.port,
            isOnline=p.is_online,
            lastSeenUtc=p.last_seen_utc,
        )
        for p in peers
    ]


@app.post("/api/telemetry", dependencies=[Depends(verify_api_key)])
async def receive_telemetry(request: Request, db: Session = Depends(get_db)):
    raw_bytes = await request.body()
    payload: dict[str, Any] = await request.json()

    sid = normalize_session_id(str(payload.get("sessionId", "")))
    record = TelemetryEntity(
        session_id=sid,
        display_name=str(payload.get("displayName", "")),
        machine_name=str(payload.get("machineName", "")),
        os_name=str(payload.get("osName", "")),
        payload_json=raw_bytes.decode("utf-8", errors="replace"),
        received_at_utc=datetime.now(timezone.utc),
    )
    db.add(record)
    db.commit()
    db.refresh(record)

    return {
        "status": "saved",
        "id": record.id,
        "sessionId": record.session_id,
        "receivedAtUtc": record.received_at_utc,
    }


@app.get("/api/telemetry/{session_id}", dependencies=[Depends(verify_api_key)])
def get_latest_telemetry(session_id: str, db: Session = Depends(get_db)):
    sid = normalize_session_id(session_id)
    record = (
        db.query(TelemetryEntity)
        .filter(TelemetryEntity.session_id == sid)
        .order_by(TelemetryEntity.received_at_utc.desc())
        .first()
    )
    if record is None:
        raise HTTPException(status_code=404, detail="Sin telemetría registrada para este ID.")

    return {
        "id": record.id,
        "sessionId": record.session_id,
        "displayName": record.display_name,
        "machineName": record.machine_name,
        "osName": record.os_name,
        "receivedAtUtc": record.received_at_utc,
        "payload": record.payload_json,
    }
