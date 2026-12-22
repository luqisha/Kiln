from collections.abc import AsyncIterator
from datetime import UTC, datetime, timedelta

import httpx
import pytest
import time_machine

from fakes.litellm import FakeLiteLLM, create_app

MASTER = {"Authorization": "Bearer sk-fake-master"}


pytestmark = pytest.mark.anyio


@pytest.fixture
def fake() -> FakeLiteLLM:
    return FakeLiteLLM()


@pytest.fixture
async def client(fake: FakeLiteLLM) -> AsyncIterator[httpx.AsyncClient]:
    transport = httpx.ASGITransport(app=create_app(fake))
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        yield client


async def generate_key(client: httpx.AsyncClient, **body: object) -> str:
    response = await client.post("/key/generate", headers=MASTER, json=body)
    assert response.status_code == 200
    key: str = response.json()["key"]
    return key


async def test_liveliness_needs_no_auth(client: httpx.AsyncClient) -> None:
    response = await client.get("/health/liveliness")

    assert response.status_code == 200


async def test_key_endpoints_require_master_key(client: httpx.AsyncClient) -> None:
    response = await client.post(
        "/key/generate", headers={"Authorization": "Bearer sk-fake-1"}, json={}
    )

    assert response.status_code == 401


@time_machine.travel(datetime(2026, 12, 1, tzinfo=UTC), tick=False)
async def test_generated_key_has_budget_and_expiry(
    client: httpx.AsyncClient, fake: FakeLiteLLM
) -> None:
    key = await generate_key(client, max_budget=5.0, duration="900s", metadata={"job_id": "j1"})

    stored = fake.keys[key]
    assert stored.max_budget == 5.0
    assert stored.expires == datetime(2026, 12, 1, tzinfo=UTC) + timedelta(seconds=900)
    assert stored.metadata == {"job_id": "j1"}


async def test_bad_duration_is_rejected(client: httpx.AsyncClient) -> None:
    response = await client.post("/key/generate", headers=MASTER, json={"duration": "15 minutes"})

    assert response.status_code == 400


async def test_deleted_key_is_gone(client: httpx.AsyncClient, fake: FakeLiteLLM) -> None:
    key = await generate_key(client)

    response = await client.post("/key/delete", headers=MASTER, json={"keys": [key]})

    assert response.json() == {"deleted_keys": [key]}
    assert key not in fake.keys
    assert fake.deleted_keys == [key]


async def test_deleting_unknown_key_fails_and_deletes_nothing(
    client: httpx.AsyncClient, fake: FakeLiteLLM
) -> None:
    key = await generate_key(client)

    response = await client.post("/key/delete", headers=MASTER, json={"keys": [key, "sk-unknown"]})

    assert response.status_code == 404
    assert key in fake.keys


async def test_new_key_never_reuses_deleted_key_name(client: httpx.AsyncClient) -> None:
    first = await generate_key(client)
    await client.post("/key/delete", headers=MASTER, json={"keys": [first]})

    assert await generate_key(client) != first


async def test_key_info_reports_spend(client: httpx.AsyncClient, fake: FakeLiteLLM) -> None:
    key = await generate_key(client, max_budget=5.0)
    fake.keys[key].spend = 1.25

    response = await client.get("/key/info", headers=MASTER, params={"key": key})

    assert response.json()["info"]["spend"] == 1.25
    assert response.json()["info"]["max_budget"] == 5.0


async def test_key_info_for_unknown_key_is_not_found(client: httpx.AsyncClient) -> None:
    response = await client.get("/key/info", headers=MASTER, params={"key": "sk-unknown"})

    assert response.status_code == 404
