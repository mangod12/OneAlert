"""User-supplied webhook destinations must not reach internal networks (SSRF)."""
import socket

import pytest

from backend.services import outbound_url
from backend.services.outbound_url import public_destination_or_none, validate_public_https_url

BLOCKED = [
    "https://127.0.0.1/hook",
    "https://localhost/hook",
    "https://LOCALHOST./hook",
    "https://10.0.0.5/hook",
    "https://172.16.4.1/hook",
    "https://192.168.1.10/hook",
    "https://169.254.169.254/latest/meta-data/",
    "https://100.64.0.1/hook",
    "https://[::1]/hook",
    "https://[fd00::1]/hook",
    "https://[::ffff:127.0.0.1]/hook",
    "https://0.0.0.0/hook",
    "https://metadata.google.internal/hook",
    "https://printer.local/hook",
    "https://intranet/hook",
    "https://user:pass@hooks.slack.com/services/x",
    "http://hooks.slack.com/services/x",
]


@pytest.mark.parametrize("url", BLOCKED)
def test_blocked_destinations_are_rejected(url):
    with pytest.raises(ValueError):
        validate_public_https_url(url)


@pytest.mark.parametrize("url", [
    "https://hooks.slack.com/services/T000/B000/XXXX",
    "https://example.com/hook?token=secret",
    "https://8.8.8.8/hook",
])
def test_public_destinations_pass_syntax_check(url):
    assert validate_public_https_url(url) == url


def _resolver(addresses):
    async def fake(self, host, port, **kwargs):
        if isinstance(addresses, Exception):
            raise addresses
        return [(socket.AF_INET, socket.SOCK_STREAM, 6, "", (address, port)) for address in addresses]
    return fake


@pytest.mark.asyncio
@pytest.mark.parametrize("addresses, expected", [
    (["93.184.216.34"], True),
    (["10.0.0.5"], False),
    (["93.184.216.34", "169.254.169.254"], False),
    (["127.0.0.1"], False),
    (OSError("no such host"), False),
    ([], False),
])
async def test_resolved_addresses_must_all_be_public(monkeypatch, addresses, expected):
    import asyncio
    loop = asyncio.get_running_loop()
    monkeypatch.setattr(type(loop), "getaddrinfo", _resolver(addresses), raising=False)
    url = "https://hooks.example.com/x"
    assert (await public_destination_or_none(url) == url) is expected


@pytest.mark.asyncio
async def test_empty_and_unsafe_urls_return_none():
    assert await public_destination_or_none(None) is None
    assert await public_destination_or_none("") is None
    assert await public_destination_or_none("https://127.0.0.1/hook") is None
    assert outbound_url.logger.name



@pytest.mark.asyncio
async def test_alert_delivery_never_posts_to_internal_user_webhook(monkeypatch):
    from types import SimpleNamespace
    from unittest.mock import AsyncMock, Mock

    from backend.services import alert_checker

    monkeypatch.setattr(alert_checker, "_default_slack_webhook", None)
    monkeypatch.setattr(alert_checker, "_default_generic_webhook", None)
    slack_cls, webhook_cls = Mock(), Mock()
    slack_cls.return_value.send = AsyncMock()
    webhook_cls.return_value.send = AsyncMock()
    monkeypatch.setattr(alert_checker, "SlackNotificationService", slack_cls)
    monkeypatch.setattr(alert_checker, "WebhookNotificationService", webhook_cls)
    user = SimpleNamespace(slack_webhook_url="https://169.254.169.254/x", webhook_url="https://127.0.0.1/y")
    await alert_checker._notify_all_services("hello", user=user)
    slack_cls.assert_not_called()
    webhook_cls.assert_not_called()


@pytest.mark.asyncio
async def test_pinned_client_blocks_rebinding_to_internal_address(monkeypatch):
    """The connection re-resolves; an internal answer at connect time is refused."""
    import httpcore

    async def fake_getaddrinfo(self, host, port, **kwargs):
        return [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("169.254.169.254", port))]

    monkeypatch.setattr("asyncio.BaseEventLoop.getaddrinfo", fake_getaddrinfo)
    backend = outbound_url._PublicOnlyBackend()
    with pytest.raises(httpcore.ConnectError):
        await backend.connect_tcp("hooks.example.com", 443)


@pytest.mark.asyncio
async def test_pinned_client_connects_to_the_checked_address(monkeypatch):
    seen = {}

    async def fake_getaddrinfo(self, host, port, **kwargs):
        return [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("93.184.216.34", port))]

    async def fake_connect(self, host, port, **kwargs):
        seen["host"] = host
        return object()

    monkeypatch.setattr("asyncio.BaseEventLoop.getaddrinfo", fake_getaddrinfo)
    monkeypatch.setattr("httpcore.AnyIOBackend.connect_tcp", fake_connect)
    await outbound_url._PublicOnlyBackend().connect_tcp("hooks.example.com", 443)
    assert seen["host"] == "93.184.216.34"
