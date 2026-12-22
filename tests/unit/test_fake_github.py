from collections.abc import AsyncIterator

import httpx
import pytest

from fakes.github import FakeGitHub, create_app

pytestmark = pytest.mark.anyio


@pytest.fixture
def fake() -> FakeGitHub:
    return FakeGitHub(permissions={"alice": "write"})


@pytest.fixture
async def client(fake: FakeGitHub) -> AsyncIterator[httpx.AsyncClient]:
    transport = httpx.ASGITransport(app=create_app(fake))
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        yield client


async def mint_token(client: httpx.AsyncClient) -> str:
    response = await client.post(
        "/app/installations/42/access_tokens", headers={"Authorization": "Bearer app.jwt"}
    )
    assert response.status_code == 201
    token: str = response.json()["token"]
    return token


async def test_installation_token_requires_app_jwt(client: httpx.AsyncClient) -> None:
    response = await client.post("/app/installations/42/access_tokens")

    assert response.status_code == 401


async def test_minted_token_is_recorded(client: httpx.AsyncClient, fake: FakeGitHub) -> None:
    token = await mint_token(client)

    assert fake.issued_tokens == [token]


async def test_repo_endpoint_rejects_unknown_token(client: httpx.AsyncClient) -> None:
    response = await client.get(
        "/repos/acme/app/collaborators/alice/permission",
        headers={"Authorization": "Bearer ghs_not_issued"},
    )

    assert response.status_code == 401


@pytest.mark.parametrize(("username", "permission"), [("alice", "write"), ("mallory", "none")])
async def test_collaborator_permission_comes_from_fake_state(
    client: httpx.AsyncClient, username: str, permission: str
) -> None:
    token = await mint_token(client)

    response = await client.get(
        f"/repos/acme/app/collaborators/{username}/permission",
        headers={"Authorization": f"token {token}"},
    )

    assert response.json()["permission"] == permission


async def test_created_pull_request_is_recorded(
    client: httpx.AsyncClient, fake: FakeGitHub
) -> None:
    token = await mint_token(client)

    response = await client.post(
        "/repos/acme/app/pulls",
        headers={"Authorization": f"Bearer {token}"},
        json={"title": "Fix", "head": "factory/issue-7", "base": "main", "body": "Closes #7"},
    )

    assert response.status_code == 201
    assert response.json()["html_url"] == "http://fake-github/acme/app/pull/1"
    assert fake.pulls[0]["head"] == "factory/issue-7"


async def test_pull_request_with_unknown_field_is_rejected(client: httpx.AsyncClient) -> None:
    token = await mint_token(client)

    response = await client.post(
        "/repos/acme/app/pulls",
        headers={"Authorization": f"Bearer {token}"},
        json={"title": "Fix", "head": "h", "base": "main", "bodyy": "typo"},
    )

    assert response.status_code == 422


async def test_issue_comment_is_recorded(client: httpx.AsyncClient, fake: FakeGitHub) -> None:
    token = await mint_token(client)

    response = await client.post(
        "/repos/acme/app/issues/7/comments",
        headers={"Authorization": f"Bearer {token}"},
        json={"body": "Job failed: VERIFY_FAILED"},
    )

    assert response.status_code == 201
    assert fake.comments == [
        {"repo": "acme/app", "issue_number": 7, "body": "Job failed: VERIFY_FAILED"}
    ]
