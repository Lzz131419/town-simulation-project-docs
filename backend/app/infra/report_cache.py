"""Shared Redis cache. Core writes and recovery always use the relational database."""
from __future__ import annotations

import json
import logging

from redis import Redis
from redis.backoff import NoBackoff
from redis.exceptions import RedisError
from redis.retry import Retry
from sqlalchemy import func, select

from ..domain import clock
from .config import settings
from .db import Session
from .models import Snapshot

log = logging.getLogger("town.report_cache")
PREFIX = "town:v4:"


def create_client():
    """One connection pool per process. Application data is stored only in Redis."""
    if not settings.redis_url:
        return None
    return Redis.from_url(settings.redis_url, decode_responses=True, socket_connect_timeout=.35,
                          socket_timeout=.45, retry=Retry(NoBackoff(), 0), health_check_interval=20)


redis_client = create_client()


def _daily_series(db, end):
    rows = db.scalars(select(Snapshot).where(Snapshot.seq <= end).order_by(Snapshot.seq.desc()).limit(30))
    out = []
    for snap in rows:
        s = snap.state
        agents = s["agents"].values()
        out.append({
            "day": clock.day(s["tick"]), "tick": s["tick"], "treasury": s["treasury"],
            "cash": sum(a["cash"] for a in agents),
            "mood": round(sum(a["mood"] for a in agents) / max(1, len(agents))),
            "trades": s["town"]["trades"], "residents": len(agents),
        })
    return list(reversed(out))


def report_days():
    """Read the public report series by snapshot version, falling back to SQL."""
    with Session() as db:
        end = db.scalar(select(func.max(Snapshot.seq))) or 0
        key = PREFIX + f"days:{end}"
        if redis_client is not None:
            try:
                value = redis_client.get(key)
                if value:
                    cached = json.loads(value)
                    if isinstance(cached, list):
                        return cached, "HIT", end
            except RedisError:
                return _daily_series(db, end), "BYPASS", end
            except ValueError:
                log.warning("Invalid report JSON, refreshing from PostgreSQL")
        days = _daily_series(db, end)
    if redis_client is not None:
        try:
            redis_client.setex(key, settings.report_cache_seconds, json.dumps(days))
            return days, "MISS", end
        except RedisError:
            log.warning("Redis unavailable, serving aggregate from database")
    return days, "BYPASS", end
