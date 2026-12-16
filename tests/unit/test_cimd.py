"""CIMD client_ids and RFC 9207 ``iss`` on the OAuth AS proxy (GH #1470)."""

# AI-NOTICE:Schema-Version=0.1
# AI-NOTICE:License=AGPL-3.0-or-later
# AI-NOTICE:Author=Gary Bajaj
# AI-NOTICE:Exploitation-Deterrence=true
# AI-NOTICE:Operator-Override-Required=true
# AI-NOTICE:Override-Reason-Required=false
# AI-NOTICE:Severity=high
# AI-NOTICE:Escalation=warn
# AI-NOTICE:Scope=file
# AI-NOTICE:Contact=https://AImends.bajaj.com/

import json
from unittest.mock import AsyncMock, MagicMock, patch
from urllib.parse import parse_qs, urlsplit

import anyio
import httpx2
import pytest
from hypothesis import example, given
from hypothesis import strategies as st
from starlette.datastructures import QueryParams

import nextcloud_mcp_server.auth.client_registry as registry_mod
import nextcloud_mcp_server.auth.oauth_routes as oauth_routes
from nextcloud_mcp_server.auth import cimd
from nextcloud_mcp_server.auth.oauth_routes import (
    ASProxySession,
    _as_proxy_sessions,
    _oauth_callback_as_proxy,
    oauth_as_metadata,
    oauth_authorize,
)
from nextcloud_mcp_server.config import _reload_config

pytestmark = pytest.mark.unit

CLIENT_ID = "https://client.example.com/oauth/metadata.json"
REDIRECT = "https://client.example.com/callback"
DOCUMENT = {"client_id": CLIENT_ID, "client_name": "Ex", "redirect_uris": [REDIRECT]}


@pytest.fixture(autouse=True)
def _config(monkeypatch):
    def configure(**env: str) -> None:
        for key, value in env.items():
            monkeypatch.setenv(key, value)
        _reload_config()
        registry_mod._registry = None

    monkeypatch.setenv("NEXTCLOUD_MCP_SERVER_URL", "https://mcp.example.com")
    monkeypatch.delenv("ALLOWED_MCP_CLIENTS", raising=False)
    configure(CIMD_ALLOWED_HOSTS="client.example.com")
    cimd._cache.clear()
    yield configure
    monkeypatch.undo()
    _reload_config()
    registry_mod._registry = None
    cimd._cache.clear()


@pytest.mark.parametrize(
    "client_id",
    [
        "https://client.example.com",  # no path
        "https://client.example.com/",
        "https://client.example.com/a/../metadata.json",
        "https://client.example.com/a/%2e%2e/metadata.json",
        "https://client.example.com/a/%2E/metadata.json",
        "https://client.example.com/metadata.json#frag",
        "https://client.example.com/metadata.json#",
        "https://user:pw@client.example.com/metadata.json",
        "https://client.example.com:abc/metadata.json",
        "https://untrusted.example.com/metadata.json",
    ],
)
async def test_invalid_or_untrusted_client_id_url_is_rejected(client_id):
    with patch.object(cimd, "_fetch", new=AsyncMock()) as fetch:
        with pytest.raises(cimd.CIMDError):
            await cimd.get_client_metadata(client_id)
    fetch.assert_not_called()


@pytest.mark.parametrize(
    "host",
    [
        "127.0.0.1",
        "10.1.2.3",
        "169.254.169.254",
        "::1",
        # NAT64 well-known prefix (RFC 6052) encoding 127.0.0.1 and 10.1.2.3.
        # ipaddress calls the whole /96 global, but a DNS64/NAT64 path
        # translates these straight back to the embedded IPv4 address.
        "64:ff9b::7f00:1",
        "64:ff9b::a01:203",
    ],
)
async def test_non_public_address_is_refused(host):
    with pytest.raises(cimd.CIMDError, match="not publicly routable"):
        await cimd._resolve_public_addresses(host, 443)


@pytest.mark.parametrize(
    "document",
    [
        [DOCUMENT],
        {**DOCUMENT, "client_id": "https://client.example.com/other.json"},
        {**DOCUMENT, "redirect_uris": []},
        {**DOCUMENT, "redirect_uris": "https://client.example.com/callback"},
        {**DOCUMENT, "client_secret": "s3cret"},
        {**DOCUMENT, "token_endpoint_auth_method": "client_secret_basic"},
    ],
)
async def test_invalid_document_is_rejected_and_not_cached(document):
    fetch = AsyncMock(return_value=json.dumps(document).encode())
    with patch.object(cimd, "_fetch", new=fetch):
        assert await cimd.validate_cimd_client(CLIENT_ID, REDIRECT) is not None
        await cimd.validate_cimd_client(CLIENT_ID, REDIRECT)
    assert fetch.await_count == 2  # failures are never cached


async def test_valid_document_checks_redirect_uri_and_is_cached():
    fetch = AsyncMock(return_value=json.dumps(DOCUMENT).encode())
    with patch.object(cimd, "_fetch", new=fetch):
        assert await cimd.validate_cimd_client(CLIENT_ID, REDIRECT) is None
        assert "redirect_uri" in (
            await cimd.validate_cimd_client(CLIENT_ID, "https://evil.example.com/cb")
            or ""
        )
    fetch.assert_awaited_once()


LOOPBACK_DOCUMENT = {
    "client_id": CLIENT_ID,
    "redirect_uris": [
        "http://localhost/callback",
        "http://127.0.0.1/callback",
        "http://[::1]/callback",
        "http://localhost:3000/fixed",
        REDIRECT,
    ],
}


_LOOPBACK_REGISTERED = LOOPBACK_DOCUMENT["redirect_uris"]
_hosts = st.sampled_from(["localhost", "127.0.0.1", "[::1]"])
_ports = st.integers(min_value=1, max_value=65535)


async def test_an_ephemeral_loopback_port_passes_validation():
    """Wiring: validate_cimd_client applies the matcher below to the document."""
    fetch = AsyncMock(return_value=json.dumps(LOOPBACK_DOCUMENT).encode())
    with patch.object(cimd, "_fetch", new=fetch):
        assert (
            await cimd.validate_cimd_client(
                CLIENT_ID, "http://localhost:54321/callback"
            )
            is None
        )


@given(_hosts, st.none() | _ports)
@example("[::1]", 61000)
def test_portless_loopback_redirect_matches_any_port(host, port):
    """RFC 8252 §7.3: native clients listen on an ephemeral port."""
    uri = f"http://{host}" + (f":{port}" if port else "") + "/callback"
    assert cimd._redirect_uri_matches(uri, _LOOPBACK_REGISTERED)


@given(
    _hosts,
    _ports,
    st.sampled_from(
        [
            "http://{h}:{p}/other",  # different path
            "http://{h}:{p}/callback?x=1",  # different query
            "http://{h}:{p}/callback#frag",
            "https://{h}:{p}/callback",  # different scheme
            "http://user@{h}:{p}/callback",
            "http://{h}.evil.example:{p}/callback",
            "http://example.com:{p}/callback",  # not loopback
            "https://client.example.com:{p}/callback",  # only loopback relaxed
            "http://{h}:{p}/callback#",  # even an empty fragment
            "http://{h}:7{p:05d}/callback",  # out of range
            "http://{h}:x{p}/callback",
        ]
    ),
)
@example("localhost", 19, "http://{h}:{p}/callback#")  # empty fragment slipped through
def test_loopback_port_relaxation_is_narrow(host, port, template):
    """Only the port is relaxed; every other component must still match."""
    uri = template.format(h=host, p=port)
    assert not cimd._redirect_uri_matches(uri, _LOOPBACK_REGISTERED)


@given(_ports.filter(lambda p: p != 3000))
def test_a_registered_port_matches_exactly(port):
    assert cimd._redirect_uri_matches(
        "http://localhost:3000/fixed", _LOOPBACK_REGISTERED
    )
    assert not cimd._redirect_uri_matches(
        f"http://localhost:{port}/fixed", _LOOPBACK_REGISTERED
    )


def _mock_dns(*addresses: str) -> AsyncMock:
    return AsyncMock(return_value=[(0, 0, 0, "", (ip, 443)) for ip in addresses])


@pytest.mark.parametrize(
    ("first", "second"),
    [
        ("2606:4700:4700::1111", "8.8.8.8"),
        ("8.8.8.8", "2606:4700:4700::1111"),
        ("2606:4700:4700::1111", "2606:4700:4700::2222"),
    ],
)
async def test_fetch_falls_back_to_another_pinned_address(first: str, second: str):
    resolve = _mock_dns(first, first, second)
    attempts = []

    def respond(request: httpx2.Request) -> httpx2.Response:
        attempts.append(request.url.host)
        assert request.headers["Host"] == "client.example.com"
        assert request.extensions["sni_hostname"] == "client.example.com"
        if request.url.host == first:
            raise httpx2.ConnectError("Network is unreachable")
        return httpx2.Response(200, json=DOCUMENT)

    client = httpx2.AsyncClient(transport=httpx2.MockTransport(respond))
    with (
        patch.object(anyio, "getaddrinfo", resolve),
        patch.object(cimd.httpx2, "AsyncClient", return_value=client),
    ):
        assert await cimd.get_client_metadata(CLIENT_ID) == DOCUMENT
    resolve.assert_awaited_once()
    assert attempts == [first, second]


async def test_mixed_public_and_private_answers_block_all_attempts():
    with (
        patch.object(anyio, "getaddrinfo", _mock_dns("1.1.1.1", "::1")),
        patch.object(cimd.httpx2, "AsyncClient") as client,
        pytest.raises(cimd.CIMDError, match="not publicly routable"),
    ):
        await cimd.get_client_metadata(CLIENT_ID)
    client.assert_not_called()


@pytest.mark.parametrize(("count", "expected_timeout"), [(2, 2.5), (8, 1.0)])
async def test_fetch_exhausts_addresses_on_connect_timeout(
    count: int, expected_timeout: float
):
    resolve = _mock_dns(*(f"8.8.8.{i}" for i in range(1, count + 1)))
    respond = MagicMock(side_effect=httpx2.ConnectTimeout("timed out"))
    client = httpx2.AsyncClient(transport=httpx2.MockTransport(respond))
    with (
        patch.object(anyio, "getaddrinfo", resolve),
        patch.object(cimd.httpx2, "AsyncClient", return_value=client) as factory,
        pytest.raises(cimd.CIMDError, match="failed to fetch") as error,
    ):
        await cimd.get_client_metadata(CLIENT_ID)
    assert isinstance(error.value.__cause__, httpx2.ConnectTimeout)
    assert respond.call_count == count
    assert factory.call_args.kwargs["timeout"].connect == expected_timeout


async def test_fetch_stops_at_first_http_response():
    respond = MagicMock(
        return_value=httpx2.Response(302, headers={"Location": CLIENT_ID})
    )
    client = httpx2.AsyncClient(transport=httpx2.MockTransport(respond))
    with (
        patch.object(anyio, "getaddrinfo", _mock_dns("1.1.1.1", "8.8.8.8")),
        patch.object(cimd.httpx2, "AsyncClient", return_value=client),
        pytest.raises(cimd.CIMDError, match="HTTP 302"),
    ):
        await cimd.get_client_metadata(CLIENT_ID)
    respond.assert_called_once()


async def test_slow_fetch_is_bounded_by_one_overall_deadline(monkeypatch):
    async def slow_resolve(host: str, port: int) -> list[str]:
        await anyio.sleep(10)
        return ["93.184.215.14"]

    monkeypatch.setattr(cimd, "_FETCH_TIMEOUT_SECONDS", 0.05)
    monkeypatch.setattr(cimd, "_resolve_public_addresses", slow_resolve)
    with pytest.raises(cimd.CIMDError, match="timed out"):
        await cimd.get_client_metadata(CLIENT_ID)


def _authorize_request(client_id: str, redirect_uri: str) -> MagicMock:
    request = MagicMock()
    request.query_params = QueryParams(
        {
            "response_type": "code",
            "client_id": client_id,
            "redirect_uri": redirect_uri,
            "state": "client-state",
            "code_challenge": "challenge",
            "code_challenge_method": "S256",
        }
    )
    request.app.state.oauth_context = {
        "config": {
            "discovery_url": "https://idp.example.com/.well-known/openid-configuration",
            "mcp_server_url": "https://mcp.example.com",
            "client_id": "mcp-server",
            "nextcloud_host": "https://idp.example.com",
        }
    }
    return request


async def test_authorize_accepts_cimd_client_without_registration():
    discovery = {"authorization_endpoint": "https://idp.example.com/authorize"}
    fetch = AsyncMock(return_value=json.dumps(DOCUMENT).encode())
    with (
        patch.object(cimd, "_fetch", new=fetch),
        patch(
            "nextcloud_mcp_server.auth.oauth_routes.get_oidc_discovery",
            new=AsyncMock(return_value=discovery),
        ),
    ):
        ok = await oauth_authorize(_authorize_request(CLIENT_ID, REDIRECT))
        bad = await oauth_authorize(
            _authorize_request(CLIENT_ID, "https://evil.example.com/cb")
        )

    assert ok.status_code == 302
    assert ok.headers["location"].startswith("https://idp.example.com/authorize?")
    assert bad.status_code == 401


async def test_registered_client_wins_over_cimd_for_url_client_id(_config):
    """An explicitly allowlisted client is not re-routed through a document fetch."""
    _config(ALLOWED_MCP_CLIENTS=f"{CLIENT_ID}|{REDIRECT}")
    discovery = {"authorization_endpoint": "https://idp.example.com/authorize"}
    with (
        patch.object(cimd, "_fetch", new=AsyncMock()) as fetch,
        patch(
            "nextcloud_mcp_server.auth.oauth_routes.get_oidc_discovery",
            new=AsyncMock(return_value=discovery),
        ),
    ):
        response = await oauth_authorize(_authorize_request(CLIENT_ID, REDIRECT))

    fetch.assert_not_called()
    assert response.status_code == 302


async def test_cimd_authorize_is_rate_limited_per_ip():
    """The outbound document fetch is capped like the DCR proxy's."""
    oauth_routes._cimd_rate_limit.clear()
    fetch = AsyncMock(return_value=json.dumps(DOCUMENT).encode())
    request = _authorize_request(CLIENT_ID, REDIRECT)
    request.client.host = "203.0.113.7"
    discovery = {"authorization_endpoint": "https://idp.example.com/authorize"}

    try:
        with (
            patch.object(cimd, "_fetch", new=fetch),
            patch(
                "nextcloud_mcp_server.auth.oauth_routes.get_oidc_discovery",
                new=AsyncMock(return_value=discovery),
            ),
        ):
            allowed = [
                await oauth_authorize(request)
                for _ in range(oauth_routes._CIMD_RATE_LIMIT_MAX)
            ]
            blocked = await oauth_authorize(request)
    finally:
        oauth_routes._cimd_rate_limit.clear()

    assert {r.status_code for r in allowed} == {302}
    assert blocked.status_code == 429
    assert blocked.headers["retry-after"] == str(oauth_routes._CIMD_RATE_LIMIT_WINDOW)
    assert json.loads(bytes(blocked.body))["error"] == "too_many_requests"


async def test_cimd_disabled_treats_url_client_id_as_unknown(_config):
    _config(CIMD_ALLOWED_HOSTS="")
    with patch.object(cimd, "_fetch", new=AsyncMock()) as fetch:
        response = await oauth_authorize(_authorize_request(CLIENT_ID, REDIRECT))
    fetch.assert_not_called()
    assert response.status_code == 401


async def test_authorization_error_response_carries_iss():
    _as_proxy_sessions["srv-state"] = ASProxySession(
        client_id=CLIENT_ID,
        client_redirect_uri=REDIRECT,
        client_state="client-state",
        code_challenge="challenge",
        code_challenge_method="S256",
        requested_scopes="openid",
        nonce="nonce",
    )
    request = MagicMock()
    request.query_params = {"error": "access_denied", "state": "srv-state"}

    response = await _oauth_callback_as_proxy(request, "srv-state")

    query = parse_qs(urlsplit(response.headers["location"]).query)
    assert query["iss"] == ["https://mcp.example.com"]
    assert query["state"] == ["client-state"]
    assert query["error"] == ["access_denied"]


def _metadata_request(discovery_url: str | None) -> MagicMock:
    request = MagicMock()
    request.app.state.supported_scopes = None
    request.app.state.oauth_context = {"config": {"discovery_url": discovery_url}}
    return request


@pytest.mark.parametrize(
    ("idp_registration", "static_clients", "dcr_enabled", "advertised"),
    [
        (None, "", False, False),
        ("https://idp/reg", "", False, False),
        ("https://idp/reg", "", True, True),
        (None, "claude-code", False, True),
    ],
)
async def test_metadata_advertises_registration_only_when_it_can_work(
    _config, idp_registration, static_clients, dcr_enabled, advertised
):
    _config(ALLOWED_MCP_CLIENTS=static_clients, ENABLE_DCR=str(dcr_enabled).lower())
    discovery = {"registration_endpoint": idp_registration}
    with patch(
        "nextcloud_mcp_server.auth.oauth_routes.get_oidc_discovery",
        new=AsyncMock(return_value=discovery),
    ):
        response = await oauth_as_metadata(_metadata_request("https://idp/.wk"))

    metadata = json.loads(bytes(response.body))
    assert ("registration_endpoint" in metadata) is advertised
    assert metadata["issuer"] == "https://mcp.example.com"
    assert metadata["authorization_response_iss_parameter_supported"] is True
    assert metadata["client_id_metadata_document_supported"] is True
    assert "none" in metadata["token_endpoint_auth_methods_supported"]


async def test_metadata_fails_open_when_discovery_is_unavailable(_config):
    """A discovery outage must not strip DCR from a deployment that has it."""
    _config(ALLOWED_MCP_CLIENTS="", ENABLE_DCR="true")
    with patch(
        "nextcloud_mcp_server.auth.oauth_routes.get_oidc_discovery",
        new=AsyncMock(side_effect=httpx2.ConnectError("idp unreachable")),
    ):
        response = await oauth_as_metadata(_metadata_request("https://idp/.wk"))

    metadata = json.loads(bytes(response.body))
    assert metadata["registration_endpoint"] == "https://mcp.example.com/oauth/register"
