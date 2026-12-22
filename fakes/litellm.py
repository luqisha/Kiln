"""Fake LiteLLM proxy: health and the virtual key endpoints Kiln calls (PLAN.md §6.2, §7).

Run it on its own: ``uv run uvicorn --factory fakes.litellm:create_app --port 4011``.
"""

import re
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from typing import Annotated, Any

from fastapi import Depends, FastAPI, Header, HTTPException, Request, status
from fastapi.responses import PlainTextResponse
from pydantic import BaseModel, ConfigDict

# LiteLLM durations look like "30s", "15m", "1h" or "2d".
DURATION_PATTERN = re.compile(r"^(?P<amount>\d+)(?P<unit>[smhd])$")
DURATION_UNITS = {"s": "seconds", "m": "minutes", "h": "hours", "d": "days"}


@dataclass
class VirtualKey:
    max_budget: float | None
    expires: datetime | None
    metadata: dict[str, Any]
    spend: float = 0.0


@dataclass
class FakeLiteLLM:
    """State a test sets up and reads back. Use one instance per test."""

    master_key: str = "sk-fake-master"
    keys: dict[str, VirtualKey] = field(default_factory=dict)
    deleted_keys: list[str] = field(default_factory=list)


class KeyGenerate(BaseModel):
    # Forbid unknown fields so a typo in Kiln's request fails the test instead of being ignored.
    model_config = ConfigDict(extra="forbid")

    max_budget: float | None = None
    duration: str | None = None
    metadata: dict[str, Any] = {}


class KeyDelete(BaseModel):
    model_config = ConfigDict(extra="forbid")

    keys: list[str]


def _fake(request: Request) -> FakeLiteLLM:
    fake: FakeLiteLLM = request.app.state.fake
    return fake


Fake = Annotated[FakeLiteLLM, Depends(_fake)]


def _require_master_key(fake: Fake, authorization: Annotated[str, Header()] = "") -> None:
    if authorization != f"Bearer {fake.master_key}":
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, detail="Invalid master key")


MasterKey = Depends(_require_master_key)


def _expiry(duration: str | None) -> datetime | None:
    if duration is None:
        return None
    match = DURATION_PATTERN.match(duration)
    if match is None:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, detail=f"Bad duration: {duration}")
    unit = DURATION_UNITS[match["unit"]]
    return datetime.now(UTC) + timedelta(**{unit: int(match["amount"])})


def _key_not_found(key: str) -> HTTPException:
    return HTTPException(status.HTTP_404_NOT_FOUND, detail=f"Key not found: {key}")


def create_app(fake: FakeLiteLLM | None = None) -> FastAPI:
    """Build the fake. Pass ``fake`` to set up and inspect its state from a test."""
    app = FastAPI(title="Fake LiteLLM")
    app.state.fake = fake or FakeLiteLLM()

    @app.get("/health/liveliness", response_class=PlainTextResponse)
    def liveliness() -> str:
        return "I'm alive!"

    @app.post("/key/generate", dependencies=[MasterKey])
    def generate_key(request: KeyGenerate, fake: Fake) -> dict[str, Any]:
        key = f"sk-fake-{len(fake.keys) + len(fake.deleted_keys) + 1}"
        expires = _expiry(request.duration)
        fake.keys[key] = VirtualKey(request.max_budget, expires, request.metadata)
        return {
            "key": key,
            "max_budget": request.max_budget,
            "expires": expires.isoformat() if expires else None,
        }

    @app.post("/key/delete", dependencies=[MasterKey])
    def delete_keys(request: KeyDelete, fake: Fake) -> dict[str, list[str]]:
        unknown_keys = [key for key in request.keys if key not in fake.keys]
        if unknown_keys:
            raise _key_not_found(unknown_keys[0])
        for key in request.keys:
            del fake.keys[key]
            fake.deleted_keys.append(key)
        return {"deleted_keys": request.keys}

    @app.get("/key/info", dependencies=[MasterKey])
    def key_info(key: str, fake: Fake) -> dict[str, Any]:
        virtual_key = fake.keys.get(key)
        if virtual_key is None:
            raise _key_not_found(key)
        expires = virtual_key.expires
        return {
            "key": key,
            "info": {
                "spend": virtual_key.spend,
                "max_budget": virtual_key.max_budget,
                "expires": expires.isoformat() if expires else None,
                "metadata": virtual_key.metadata,
            },
        }

    return app
