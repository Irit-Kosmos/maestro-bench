# MAESTRO-bench: run and trace experiments with pipelines of LLM agents.
# Copyright (C) 2025-2026 Université de Toulouse, CNRS (https://www.irit.fr/)
# Copyright (C) 2025-2026 Kosmos (https://www.kosmos-education.com/)
#
# This program is free software: you can redistribute it and/or modify
# it under the terms of the GNU Affero General Public License as published
# by the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version.
#
# This program is distributed in the hope that it will be useful,
# but WITHOUT ANY WARRANTY; without even the implied warranty of
# MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
# GNU Affero General Public License for more details.
#
# You should have received a copy of the GNU Affero General Public License
# along with this program.  If not, see <https://www.gnu.org/licenses/>.
#
# SPDX-License-Identifier: AGPL-3.0-or-later

"""Signing in with GitHub, from the callback to the session, against a fake GitHub API."""

import httpx
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlmodel import Session, select
from starlette.middleware.sessions import SessionMiddleware

import config
from api import auth as auth_api
from auth import providers
from auth.deps import get_engine
from tables import Identity, User


class FakeGitHub:
    def __init__(self):
        self.orgs = ["Hackathon-SID"]
        self.down = False
        self.asked = []

    async def authorize_access_token(self, request):
        return {"access_token": "gho_test"}

    async def get(self, path, token):
        self.asked.append(path)
        request = httpx.Request("GET", f"https://api.github.com/{path}")
        if self.down:
            return httpx.Response(503, request=request)
        answers = {
            "user": {"id": 42, "login": "remi", "name": "Rémi", "avatar_url": None},
            "user/emails": [{"email": "r@example.com", "primary": True, "verified": True}],
            "user/memberships/orgs": [{"organization": {"login": o}} for o in self.orgs],
        }
        return httpx.Response(200, json=answers[path.split("?")[0]], request=request)


@pytest.fixture
def github(monkeypatch):
    fake = FakeGitHub()
    monkeypatch.setattr(config, "AUTH_ALLOWED_EMAIL_DOMAINS", [])
    monkeypatch.setattr(config, "AUTH_GITHUB_ALLOWED_ORGS", ["hackathon-sid"])
    monkeypatch.setattr(providers, "_registered", {"github"})
    monkeypatch.setattr(providers, "get_client", lambda name: fake)
    return fake


@pytest.fixture
def client(engine, github):
    app = FastAPI()
    app.add_middleware(SessionMiddleware, secret_key=config.SECRET_KEY)
    app.include_router(auth_api.router)
    app.dependency_overrides[get_engine] = lambda: engine
    return TestClient(app, follow_redirects=False)


def test_a_member_of_the_organization_gets_a_session(client, engine):
    response = client.get("/auth/github/callback")

    assert response.headers["location"] == f"{config.FRONTEND_URL}/"
    assert client.get("/auth/me").json()["user"]["display_name"] == "Rémi"
    with Session(engine) as db:
        identity = db.exec(select(Identity)).one()
    assert (identity.provider, identity.subject) == ("github", "42")


def test_someone_outside_the_organization_is_refused(client, github, engine):
    github.orgs = ["another-org"]

    response = client.get("/auth/github/callback")

    assert response.headers["location"].endswith("/login?error=not_allowed")
    with Session(engine) as db:
        assert db.exec(select(User)).all() == []


def test_a_github_outage_sends_back_to_the_login_page(client, github):
    github.down = True

    response = client.get("/auth/github/callback")

    assert response.headers["location"].endswith("/login?error=login_failed")


def test_organizations_are_only_read_when_they_matter(client, github, monkeypatch):
    monkeypatch.setattr(config, "AUTH_GITHUB_ALLOWED_ORGS", [])
    monkeypatch.setattr(config, "AUTH_ALLOW_ANY_USER", True)

    client.get("/auth/github/callback")

    assert github.asked == ["user", "user/emails"]
