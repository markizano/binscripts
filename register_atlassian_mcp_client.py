#!/usr/bin/env python3
"""
Register an OAuth client with the Atlassian MCP v2 authorization server via DCR (RFC 7591).

Discovery chain:
  1. Protected resource metadata (RFC 9728) for the MCP endpoint -> authorization_servers[0]
  2. Authorization server metadata (RFC 8414) for that issuer -> registration_endpoint
  3. POST the client metadata to registration_endpoint -> registered client JSON on stdout

Logs go to stderr so stdout stays pipeable into jq.
"""

import argparse
import json
import logging
import sys
from typing import Any
from urllib.parse import urlsplit, urlunsplit

import requests

LOG: logging.Logger = logging.getLogger("register_atlassian_mcp_client")

DEFAULT_RESOURCE_METADATA_URL: str = (
    "https://mcp.atlassian.com/.well-known/oauth-protected-resource/v2/mcp"
)
CALLBACK_PATH: str = "/api/oauth/callback"
HTTP_TIMEOUT_SECONDS: float = 30.0


class RegistrationError(Exception):
    """Raised when any step of discovery or registration fails."""


def build_callback_uri(callback_url: str) -> str:
    # Strip trailing slashes so "https://host/" and "https://host" both yield one slash before the
    # Bifrost callback path.
    return callback_url.rstrip("/") + CALLBACK_PATH


def build_as_metadata_url(issuer: str) -> str:
    # RFC 8414 section 3.1: when the issuer has a path, the well-known segment goes BETWEEN the host
    # and the path, not appended to the end. Atlassian's v2 issuer is path-tenanted
    # (https://auth.atlassian.com/<id>), and appending instead returns a 404 HTML page.
    parts = urlsplit(issuer)
    path: str = parts.path.rstrip("/")
    well_known_path: str = "/.well-known/oauth-authorization-server" + path
    return urlunsplit((parts.scheme, parts.netloc, well_known_path, "", ""))


def get_json(session: requests.Session, url: str) -> dict[str, Any]:
    LOG.info("GET %s", url)
    response: requests.Response = session.get(url, timeout=HTTP_TIMEOUT_SECONDS)
    return parse_json_response(response)


def parse_json_response(response: requests.Response) -> dict[str, Any]:
    if not response.ok:
        LOG.error(
            "%s %s returned HTTP %d: %s",
            response.request.method,
            response.url,
            response.status_code,
            response.text[:2000],
        )
        raise RegistrationError(f"HTTP {response.status_code} from {response.url}")
    try:
        body: dict[str, Any] = response.json()
    except ValueError as exc:
        LOG.error("Non-JSON response from %s: %s", response.url, response.text[:2000])
        raise RegistrationError(f"Non-JSON response from {response.url}") from exc
    return body


def require_field(document: dict[str, Any], field: str, source: str) -> Any:
    value: Any = document.get(field)
    if not value:
        LOG.error("%s has no %r. Document: %s", source, field, json.dumps(document))
        raise RegistrationError(f"{source} is missing {field!r}")
    return value


def discover_registration_endpoint(session: requests.Session, resource_metadata_url: str) -> str:
    resource_metadata: dict[str, Any] = get_json(session, resource_metadata_url)
    authorization_servers: list[str] = require_field(
        resource_metadata, "authorization_servers", "Protected resource metadata"
    )
    issuer: str = authorization_servers[0]
    LOG.info("Authorization server: %s", issuer)

    as_metadata: dict[str, Any] = get_json(session, build_as_metadata_url(issuer))
    registration_endpoint: str = require_field(
        as_metadata, "registration_endpoint", "Authorization server metadata"
    )
    LOG.info("Registration endpoint: %s", registration_endpoint)
    return registration_endpoint


def register_client(
    session: requests.Session, registration_endpoint: str, client_name: str, redirect_uri: str
) -> dict[str, Any]:
    # Public PKCE client: Bifrost holds no secret, so token_endpoint_auth_method is "none".
    payload: dict[str, Any] = {
        "client_name": client_name,
        "redirect_uris": [redirect_uri],
        "grant_types": ["authorization_code", "refresh_token"],
        "response_types": ["code"],
        "token_endpoint_auth_method": "none",
    }
    LOG.info("POST %s with redirect_uri %s", registration_endpoint, redirect_uri)
    response: requests.Response = session.post(
        registration_endpoint, json=payload, timeout=HTTP_TIMEOUT_SECONDS
    )
    return parse_json_response(response)


def parse_args(argv: list[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Register an OAuth client for Bifrost with the Atlassian MCP v2 auth server."
    )
    parser.add_argument("--client-name", required=True, help="Name of the client app to register.")
    parser.add_argument(
        "--callback-url",
        required=True,
        help=f"Scheme, host and path prefix of Bifrost; {CALLBACK_PATH} is appended.",
    )
    parser.add_argument(
        "--resource-metadata-url",
        default=DEFAULT_RESOURCE_METADATA_URL,
        help="Protected resource metadata URL of the MCP server (default: %(default)s).",
    )
    parser.add_argument("-v", "--verbose", action="store_true", help="Log each request to stderr.")
    return parser.parse_args(argv)


def main(argv: list[str]) -> int:
    args: argparse.Namespace = parse_args(argv)
    logging.basicConfig(
        level=logging.INFO if args.verbose else logging.WARNING,
        format="%(levelname)s %(name)s: %(message)s",
        stream=sys.stderr,
    )

    try:
        with requests.Session() as session:
            registration_endpoint: str = discover_registration_endpoint(
                session, args.resource_metadata_url
            )
            client: dict[str, Any] = register_client(
                session,
                registration_endpoint,
                args.client_name,
                build_callback_uri(args.callback_url),
            )
    except requests.RequestException as exc:
        LOG.error("Network error: %s", exc)
        return 1
    except RegistrationError as exc:
        LOG.error("Registration failed: %s", exc)
        return 1

    json.dump(client, sys.stdout, indent=2)
    sys.stdout.write("\n")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
