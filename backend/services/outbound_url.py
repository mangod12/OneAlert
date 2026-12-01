"""Destination checks for URLs a user supplies and OneAlert later calls from the server.

A user-saved webhook must not let the server reach loopback, private, link-local or
cloud-metadata addresses. Env-configured organization endpoints are operator-trusted
and do not use these checks.
"""
import asyncio
import ipaddress
import logging
import socket
from urllib.parse import urlsplit

logger = logging.getLogger(__name__)

_BLOCKED_SUFFIXES = (".localhost", ".local", ".internal", ".localdomain", ".home.arpa", ".lan", ".intranet")


def _is_public_ip(value: str) -> bool:
    try:
        address = ipaddress.ip_address(value.split("%", 1)[0])
    except ValueError:
        return False
    mapped = getattr(address, "ipv4_mapped", None)
    return (mapped or address).is_global


def validate_public_https_url(url: str) -> str:
    """Syntax-level check, no DNS. Raises ValueError with a user-safe message."""
    parts = urlsplit(url)
    if parts.scheme != "https":
        raise ValueError("Webhook URLs must use HTTPS")
    host = (parts.hostname or "").rstrip(".").lower()
    if not host:
        raise ValueError("Webhook URL needs a host name")
    if parts.username is not None or parts.password is not None:
        raise ValueError("Webhook URLs cannot contain a username or password")
    try:
        ipaddress.ip_address(host)
        is_ip = True
    except ValueError:
        is_ip = False
    if is_ip:
        if not _is_public_ip(host):
            raise ValueError("Webhook URL must point to a public internet address")
    elif "." not in host or host == "localhost" or host.endswith(_BLOCKED_SUFFIXES):
        raise ValueError("Webhook URL must use a public host name")
    return url


async def public_destination_or_none(url: str | None) -> str | None:
    """Return url only if it is safe to call now: syntax passes and every resolved address is public."""
    if not url:
        return None
    try:
        validate_public_https_url(url)
        parts = urlsplit(url)
        infos = await asyncio.get_running_loop().getaddrinfo(
            parts.hostname, parts.port or 443, type=socket.SOCK_STREAM
        )
        addresses = {info[4][0] for info in infos}
        if not addresses or not all(_is_public_ip(item) for item in addresses):
            raise ValueError("Webhook host resolves to a non-public address")
    except (ValueError, OSError) as exc:
        logger.warning("Skipping unsafe user webhook destination: %s", exc)
        return None
    return url
