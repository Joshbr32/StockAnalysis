"""Webhook notifications for job failures and alerts."""

import httpx
import structlog

from trading.config import get_settings

logger = structlog.get_logger()


def send_discord_notification(title: str, message: str, color: int = 0xFF0000):
    """Send a notification to Discord via webhook."""
    settings = get_settings()
    if not settings.discord_webhook_url:
        logger.debug("discord_notification_skipped", reason="no webhook URL configured")
        return

    payload = {
        "embeds": [
            {
                "title": title,
                "description": message,
                "color": color,
            }
        ]
    }

    try:
        resp = httpx.post(settings.discord_webhook_url, json=payload, timeout=10)
        resp.raise_for_status()
        logger.info("discord_notification_sent", title=title)
    except Exception as e:
        logger.error("discord_notification_failed", error=str(e))


def notify_job_failure(job_name: str, error: str):
    send_discord_notification(
        title=f"Job Failed: {job_name}",
        message=f"```\n{error[:1500]}\n```",
        color=0xFF0000,  # Red
    )


def notify_data_quality(symbol: str, issue: str):
    send_discord_notification(
        title=f"Data Quality Alert: {symbol}",
        message=issue,
        color=0xFFA500,  # Orange
    )
