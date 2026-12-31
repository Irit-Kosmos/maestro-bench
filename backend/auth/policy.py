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

"""The instance's doorman: decides which accounts of an identity provider may sign in."""

import logging
from dataclasses import dataclass

import config

logger = logging.getLogger(__name__)

MIN_SECRET_KEY_LENGTH = 32


class AuthConfigError(RuntimeError):
    """The authentication settings cannot be used to start the app."""


@dataclass(frozen=True)
class Profile:
    """What an identity provider tells us about an account, in the app's terms."""

    provider: str
    subject: str
    display_name: str
    email: str | None  # only when the provider vouches for it
    avatar_url: str | None = None
    groups: tuple[str, ...] = ()


def has_restriction() -> bool:
    return bool(
        config.AUTH_ALLOWED_EMAIL_DOMAINS
        or config.AUTH_GITLAB_ALLOWED_GROUPS
        or config.AUTH_GITHUB_ALLOWED_ORGS
    )


def _allowed_groups(provider: str) -> list[str]:
    """The groups (GitLab) or organizations (GitHub) whose members may sign in."""
    return {
        "gitlab": config.AUTH_GITLAB_ALLOWED_GROUPS,
        "github": config.AUTH_GITHUB_ALLOWED_ORGS,
    }.get(provider, [])


def _is_restricted(provider: str) -> bool:
    """Whether an allowlist applies to the accounts of this provider."""
    return bool(config.AUTH_ALLOWED_EMAIL_DOMAINS or _allowed_groups(provider))


def validate_config(providers: list[str]) -> None:
    """Refuse to start with settings that would leave the app open or unusable."""
    problems = []
    if len(config.SECRET_KEY) < MIN_SECRET_KEY_LENGTH:
        problems.append(
            f"SECRET_KEY must be set to at least {MIN_SECRET_KEY_LENGTH} characters"
        )
    if not config.FRONTEND_URL:
        problems.append("FRONTEND_URL (or CORS_ORIGINS) must be set")
    if not providers:
        problems.append(
            "no identity provider is configured: set AUTH_GITLAB_BASE_URL, "
            "AUTH_GITLAB_CLIENT_ID and AUTH_GITLAB_CLIENT_SECRET, or "
            "AUTH_GITHUB_CLIENT_ID and AUTH_GITHUB_CLIENT_SECRET"
        )
    if not has_restriction() and not config.AUTH_ALLOW_ANY_USER:
        problems.append(
            "nobody is allowed to sign in: set AUTH_ALLOWED_EMAIL_DOMAINS, "
            "AUTH_GITLAB_ALLOWED_GROUPS or AUTH_GITHUB_ALLOWED_ORGS, or "
            "AUTH_ALLOW_ANY_USER=true to accept any account"
        )
    if has_restriction():
        problems.extend(
            f"nobody is allowed to sign in with {provider}: the allowlists that are "
            "set do not apply to it"
            for provider in providers
            if not _is_restricted(provider)
        )
    if problems:
        raise AuthConfigError("Invalid authentication settings: " + "; ".join(problems))
    if has_restriction() and config.AUTH_ALLOW_ANY_USER:
        logger.warning("AUTH_ALLOW_ANY_USER is ignored: an allowlist is set")


def _email_domain_allowed(profile: Profile) -> bool:
    if not profile.email or "@" not in profile.email:
        return False
    return profile.email.rsplit("@", 1)[1].lower() in config.AUTH_ALLOWED_EMAIL_DOMAINS


def _group_allowed(profile: Profile) -> bool:
    # A member of a subgroup belongs to the groups above it
    for group in (g.strip("/").lower() for g in profile.groups):
        for allowed in _allowed_groups(profile.provider):
            if group == allowed or group.startswith(f"{allowed}/"):
                return True
    return False


def is_allowed(profile: Profile) -> bool:
    """Every restriction that is configured must be satisfied."""
    if not has_restriction():
        return config.AUTH_ALLOW_ANY_USER
    # An allowlist meant for one provider never opens the door to the accounts of another
    if not _is_restricted(profile.provider):
        return False
    if config.AUTH_ALLOWED_EMAIL_DOMAINS and not _email_domain_allowed(profile):
        return False
    return not (_allowed_groups(profile.provider) and not _group_allowed(profile))


def is_instance_admin(email: str | None) -> bool:
    return bool(email) and email.lower() in config.INSTANCE_ADMINS
