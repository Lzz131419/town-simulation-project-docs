"""PostgreSQL business records, event log and snapshots."""

from __future__ import annotations

import time

from sqlalchemy import JSON, BigInteger, Float, ForeignKey, Index, Integer, String, Text
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


class Base(DeclarativeBase):
    pass


def now() -> float:
    return time.time()


class User(Base):
    __tablename__ = "users"
    id: Mapped[str] = mapped_column(String(40), primary_key=True)
    name: Mapped[str] = mapped_column(String(40))
    password_hash: Mapped[str] = mapped_column(String(255))
    bio: Mapped[str] = mapped_column(Text, default="")
    goal: Mapped[str] = mapped_column(Text, default="")
    created: Mapped[float] = mapped_column(Float, default=now)


class LoginSession(Base):
    __tablename__ = "sessions"
    id: Mapped[str] = mapped_column(String(64), primary_key=True)  # sha256 of the cookie token
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id"), index=True)
    expires: Mapped[float] = mapped_column(Float)


class EventRow(Base):
    __tablename__ = "events"
    seq: Mapped[int] = mapped_column(BigInteger().with_variant(Integer, "sqlite"), primary_key=True)
    tick: Mapped[int] = mapped_column(Integer, index=True)
    type: Mapped[str] = mapped_column(String(40), index=True)
    actor: Mapped[str | None] = mapped_column(String(40), index=True, nullable=True)
    text: Mapped[str] = mapped_column(Text, default="")
    data: Mapped[dict] = mapped_column(JSON, default=dict)
    ops: Mapped[list] = mapped_column(JSON, default=list)
    command_id: Mapped[int | None] = mapped_column(Integer, nullable=True)


class Snapshot(Base):
    __tablename__ = "snapshots"
    seq: Mapped[int] = mapped_column(BigInteger().with_variant(Integer, "sqlite"), primary_key=True)
    tick: Mapped[int] = mapped_column(Integer, index=True)
    state: Mapped[dict] = mapped_column(JSON)
    created: Mapped[float] = mapped_column(Float, default=now)


class Delivery:
    """A durable outbox record travels with its domain row."""
    request_key: Mapped[str | None] = mapped_column(String(100), nullable=True)
    published: Mapped[float | None] = mapped_column(Float, nullable=True)
    next_publish: Mapped[float] = mapped_column(Float, server_default="0", default=0.0)
    deliveries: Mapped[int] = mapped_column(Integer, server_default="0", default=0)
    duplicates: Mapped[int] = mapped_column(Integer, server_default="0", default=0)
    finished: Mapped[float | None] = mapped_column(Float, nullable=True)


class Command(Delivery, Base):
    __tablename__ = "command_inbox"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    created: Mapped[float] = mapped_column(Float, default=now)
    user_id: Mapped[str | None] = mapped_column(String(40), nullable=True)
    status: Mapped[str] = mapped_column(String(12), default="pending", index=True)  # pending|applied|rejected
    payload: Mapped[dict] = mapped_column(JSON)
    result: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    error: Mapped[str | None] = mapped_column(Text, nullable=True)
    seq: Mapped[int | None] = mapped_column(BigInteger().with_variant(Integer, "sqlite"), nullable=True)


class Job(Delivery, Base):
    __tablename__ = "jobs"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    created: Mapped[float] = mapped_column(Float, default=now)
    user_id: Mapped[str | None] = mapped_column(String(40), nullable=True)
    kind: Mapped[str] = mapped_column(String(28))
    status: Mapped[str] = mapped_column(String(12), default="pending")
    payload: Mapped[dict] = mapped_column(JSON)
    result: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    error: Mapped[str | None] = mapped_column(Text, nullable=True)
    attempts: Mapped[int] = mapped_column(Integer, default=0)
    token: Mapped[str | None] = mapped_column(String(40), nullable=True)
    lease_until: Mapped[float] = mapped_column(Float, default=0.0)


for table in (Command, Job):
    Index(f"uq_{table.__tablename__}_request", table.user_id, table.request_key, unique=True)
    Index(f"ix_{table.__tablename__}_dispatch", table.status, table.next_publish, table.id)


class WorkerLease(Base):
    """Single-writer lease. Retain the original SQL table name for existing installations."""

    __tablename__ = "sim_lease"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    owner: Mapped[str] = mapped_column(String(64))
    remaining: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    days: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    expires: Mapped[float] = mapped_column(Float)


class Message(Base):
    __tablename__ = "messages"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    sender_id: Mapped[str] = mapped_column(ForeignKey("users.id"), index=True)
    recipient_id: Mapped[str] = mapped_column(ForeignKey("users.id"), index=True)
    text: Mapped[str] = mapped_column(Text)
    tick: Mapped[int] = mapped_column(Integer, default=0)
    created: Mapped[float] = mapped_column(Float, default=now)
    read: Mapped[bool] = mapped_column(default=False)


class ModelConfig(Base):
    __tablename__ = "model_configs"
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id"), primary_key=True)
    base_url: Mapped[str] = mapped_column(String(300))
    model: Mapped[str] = mapped_column(String(120))
    key_encrypted: Mapped[str] = mapped_column(Text)
    updated: Mapped[float] = mapped_column(Float, default=now)


class ModelCall(Base):
    __tablename__ = "model_calls"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[str | None] = mapped_column(String(40), index=True, nullable=True)  # None = town model
    purpose: Mapped[str] = mapped_column(String(30))
    status: Mapped[str] = mapped_column(String(16), default="pending")
    started: Mapped[float] = mapped_column(Float, default=now, index=True)
    finished: Mapped[float | None] = mapped_column(Float, nullable=True)
    prompt_tokens: Mapped[int] = mapped_column(Integer, default=0)
    completion_tokens: Mapped[int] = mapped_column(Integer, default=0)
    error: Mapped[str | None] = mapped_column(Text, nullable=True)


class Newspaper(Base):
    __tablename__ = "newspapers"
    day: Mapped[int] = mapped_column(Integer, primary_key=True)
    tick: Mapped[int] = mapped_column(Integer)
    source: Mapped[str] = mapped_column(String(12))  # template | model
    payload: Mapped[dict] = mapped_column(JSON)
    created: Mapped[float] = mapped_column(Float, default=now)


class Archive(Base):
    __tablename__ = "archives"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id"), index=True)
    name: Mapped[str] = mapped_column(String(60))
    tick: Mapped[int] = mapped_column(Integer)
    payload: Mapped[dict] = mapped_column(JSON)
    created: Mapped[float] = mapped_column(Float, default=now)


Index("ix_events_actor_seq", EventRow.actor, EventRow.seq)
Index("ix_messages_pair", Message.recipient_id, Message.id)
