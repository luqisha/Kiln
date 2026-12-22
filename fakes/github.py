"""Fake GitHub REST API: only the endpoints Kiln calls (PLAN.md §6.2, §7).

Run it on its own: ``uv run uvicorn --factory fakes.github:create_app --port 4010``.
"""

from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from typing import Annotated, Any

from fastapi import Depends, FastAPI, Header, HTTPException, Request, status
from pydantic import BaseModel, ConfigDict

# GitHub installation tokens expire after one hour.
TOKEN_LIFETIME = timedelta(hours=1)


@dataclass
class FakeGitHub:
    """State a test sets up and reads back. Use one instance per test."""

    base_url: str = "http://fake-github"
    # Collaborator login -> admin | maintain | write | triage | read | none.
    permissions: dict[str, str] = field(default_factory=dict)
    issued_tokens: list[str] = field(default_factory=list)
    pulls: list[dict[str, Any]] = field(default_factory=list)
    comments: list[dict[str, Any]] = field(default_factory=list)


class PullRequestCreate(BaseModel):
    # Forbid unknown fields so a typo in Kiln's request fails the test instead of being ignored.
    model_config = ConfigDict(extra="forbid")

    title: str
    head: str
    base: str
    body: str = ""


class IssueCommentCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    body: str


def _fake(request: Request) -> FakeGitHub:
    fake: FakeGitHub = request.app.state.fake
    return fake


Fake = Annotated[FakeGitHub, Depends(_fake)]


def _bad_credentials() -> HTTPException:
    return HTTPException(status.HTTP_401_UNAUTHORIZED, detail="Bad credentials")


def _require_app_jwt(authorization: Annotated[str, Header()] = "") -> None:
    # The fake does not check the JWT signature. It checks that one is sent.
    scheme, _, credential = authorization.partition(" ")
    if scheme != "Bearer" or not credential:
        raise _bad_credentials()


def _require_installation_token(fake: Fake, authorization: Annotated[str, Header()] = "") -> None:
    scheme, _, credential = authorization.partition(" ")
    if scheme not in {"Bearer", "token"} or credential not in fake.issued_tokens:
        raise _bad_credentials()


AppJwt = Depends(_require_app_jwt)
InstallationToken = Depends(_require_installation_token)


def create_app(fake: FakeGitHub | None = None) -> FastAPI:
    """Build the fake. Pass ``fake`` to set up and inspect its state from a test."""
    app = FastAPI(title="Fake GitHub")
    app.state.fake = fake or FakeGitHub()

    @app.post(
        "/app/installations/{installation_id}/access_tokens",
        status_code=status.HTTP_201_CREATED,
        dependencies=[AppJwt],
    )
    def create_installation_token(installation_id: int, fake: Fake) -> dict[str, str]:
        token = f"ghs_fake_{installation_id}_{len(fake.issued_tokens) + 1}"
        fake.issued_tokens.append(token)
        expires_at = datetime.now(UTC) + TOKEN_LIFETIME
        return {"token": token, "expires_at": expires_at.isoformat()}

    @app.get(
        "/repos/{owner}/{repo}/collaborators/{username}/permission",
        dependencies=[InstallationToken],
    )
    def get_collaborator_permission(
        owner: str, repo: str, username: str, fake: Fake
    ) -> dict[str, Any]:
        return {"permission": fake.permissions.get(username, "none"), "user": {"login": username}}

    @app.post(
        "/repos/{owner}/{repo}/pulls",
        status_code=status.HTTP_201_CREATED,
        dependencies=[InstallationToken],
    )
    def create_pull(owner: str, repo: str, pull: PullRequestCreate, fake: Fake) -> dict[str, Any]:
        number = len(fake.pulls) + 1
        html_url = f"{fake.base_url}/{owner}/{repo}/pull/{number}"
        fake.pulls.append({"repo": f"{owner}/{repo}", "number": number, **pull.model_dump()})
        return {"number": number, "html_url": html_url}

    @app.post(
        "/repos/{owner}/{repo}/issues/{issue_number}/comments",
        status_code=status.HTTP_201_CREATED,
        dependencies=[InstallationToken],
    )
    def create_issue_comment(
        owner: str, repo: str, issue_number: int, comment: IssueCommentCreate, fake: Fake
    ) -> dict[str, Any]:
        comment_id = len(fake.comments) + 1
        fake.comments.append(
            {"repo": f"{owner}/{repo}", "issue_number": issue_number, "body": comment.body}
        )
        html_url = f"{fake.base_url}/{owner}/{repo}/issues/{issue_number}#issuecomment-{comment_id}"
        return {"id": comment_id, "html_url": html_url}

    return app
