"""
Slack and Webhook notification services for alert delivery.
"""
import logging

import httpx

from backend.services.outbound_url import public_only_client

logger = logging.getLogger(__name__)

class SlackNotificationService:
    def __init__(self, webhook_url: str, public_only: bool = False):
        self.webhook_url = webhook_url
        self.public_only = public_only

    async def send(self, message: str, **kwargs):
        if not self.webhook_url:
            logger.warning("Slack webhook URL not configured.")
            return
        payload = {"text": message}
        try:
            async with (public_only_client() if self.public_only else httpx.AsyncClient()) as client:
                await client.post(self.webhook_url, json=payload)
        except httpx.HTTPError as e:
            logger.error(f"Slack notification failed: {e}")

class WebhookNotificationService:
    def __init__(self, webhook_url: str, public_only: bool = False):
        self.webhook_url = webhook_url
        self.public_only = public_only

    async def send(self, message: str, **kwargs):
        if not self.webhook_url:
            logger.warning("Generic webhook URL not configured.")
            return
        payload = {"message": message, **kwargs}
        try:
            async with (public_only_client() if self.public_only else httpx.AsyncClient()) as client:
                await client.post(self.webhook_url, json=payload)
        except httpx.HTTPError as e:
            logger.error(f"Webhook notification failed: {e}")
