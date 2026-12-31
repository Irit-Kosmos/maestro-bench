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

"""Identity providers: one entry of configuration and one profile adapter each."""

from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from typing import Any

from authlib.integrations.starlette_client import OAuth, StarletteOAuth2App

import config
from auth.policy import Profile, has_restriction

oauth = OAuth()


@dataclass(frozen=True)
class Provider:
    name: str
    label: str
    is_configured: Callable[[], bool]
    register: Callable[[], None]
    # What the provider says about the account, once it has given a token
    fetch_claims: Callable[[StarletteOAuth2App, dict[str, Any]], Awaitable[dict[str, Any]]]
    to_profile: Callable[[dict[str, Any]], Profile]


def _is_true(value: Any) -> bool:
    return value is True or str(value).lower() == "true"


def gitlab_profile(claims: dict[str, Any]) -> Profile:
    """GitLab's OIDC claims; `groups_direct` lists the paths of the groups joined directly."""
    email = claims.get("email")
    vouched = email if email and _is_true(claims.get("email_verified")) else None
    return Profile(
        provider="gitlab",
        subject=str(claims["sub"]),
        display_name=(
            claims.get("name")
            or claims.get("nickname")
            or claims.get("preferred_username")
            or vouched
            or str(claims["sub"])
        ),
        email=vouched.lower() if vouched else None,
        avatar_url=claims.get("picture"),
        groups=tuple(claims.get("groups_direct") or ()),
    )


async def _gitlab_claims(
    client: StarletteOAuth2App, token: dict[str, Any]
) -> dict[str, Any]:
    claims = dict(token.get("userinfo") or {})
    if has_restriction() and "groups_direct" not in claims:
        claims.update(await client.userinfo(token=token))
    return claims


def _register_gitlab() -> None:
    oauth.register(
        name="gitlab",
        client_id=config.AUTH_GITLAB_CLIENT_ID,
        client_secret=config.AUTH_GITLAB_CLIENT_SECRET,
        server_metadata_url=(
            f"{config.AUTH_GITLAB_BASE_URL}/.well-known/openid-configuration"
        ),
        client_kwargs={"scope": "openid profile email"},
    )


def github_profile(claims: dict[str, Any]) -> Profile:
    """GitHub's `/user`, plus the `emails` and `orgs` that `_github_claims` adds."""
    primary = next(
        (
            entry["email"]
            for entry in claims.get("emails") or ()
            if entry.get("primary") and _is_true(entry.get("verified"))
        ),
        None,
    )
    return Profile(
        provider="github",
        # The numeric id: a login can be renamed, then taken by someone else
        subject=str(claims["id"]),
        display_name=claims.get("name") or claims["login"],
        email=primary.lower() if primary else None,
        avatar_url=claims.get("avatar_url"),
        groups=tuple(claims.get("orgs") or ()),
    )


async def _github_claims(
    client: StarletteOAuth2App, token: dict[str, Any]
) -> dict[str, Any]:
    """GitHub has no OpenID Connect for users: its API says who the account is."""

    async def get(path: str) -> Any:
        response = await client.get(path, token=token)
        response.raise_for_status()
        return response.json()

    claims = dict(await get("user"))
    claims["emails"] = await get("user/emails")
    if config.AUTH_GITHUB_ALLOWED_ORGS:
        # Active only: an invitation that was not accepted yet does not count
        memberships = await get("user/memberships/orgs?state=active&per_page=100")
        claims["orgs"] = [m["organization"]["login"] for m in memberships]
    return claims


def _register_github() -> None:
    scopes = ["read:user", "user:email"]
    if config.AUTH_GITHUB_ALLOWED_ORGS:
        scopes.append("read:org")
    oauth.register(
        name="github",
        client_id=config.AUTH_GITHUB_CLIENT_ID,
        client_secret=config.AUTH_GITHUB_CLIENT_SECRET,
        authorize_url="https://github.com/login/oauth/authorize",
        access_token_url="https://github.com/login/oauth/access_token",
        api_base_url="https://api.github.com/",
        client_kwargs={"scope": " ".join(scopes)},
    )


PROVIDERS: dict[str, Provider] = {
    "gitlab": Provider(
        name="gitlab",
        label="GitLab",
        is_configured=lambda: bool(
            config.AUTH_GITLAB_BASE_URL
            and config.AUTH_GITLAB_CLIENT_ID
            and config.AUTH_GITLAB_CLIENT_SECRET
        ),
        register=_register_gitlab,
        fetch_claims=_gitlab_claims,
        to_profile=gitlab_profile,
    ),
    "github": Provider(
        name="github",
        label="GitHub",
        is_configured=lambda: bool(
            config.AUTH_GITHUB_CLIENT_ID and config.AUTH_GITHUB_CLIENT_SECRET
        ),
        register=_register_github,
        fetch_claims=_github_claims,
        to_profile=github_profile,
    ),
}

_registered: set[str] = set()


def setup_providers() -> list[Provider]:
    """Register the providers that are configured; safe to call more than once."""
    enabled = [p for p in PROVIDERS.values() if p.is_configured()]
    for provider in enabled:
        if provider.name not in _registered:
            provider.register()
            _registered.add(provider.name)
    return enabled


def enabled_providers() -> list[Provider]:
    return [p for p in PROVIDERS.values() if p.name in _registered]


def get_client(name: str) -> StarletteOAuth2App | None:
    if name not in _registered:
        return None
    return oauth.create_client(name)
