"""Webhook notifications for job failures and data quality alerts.

Sends Discord embed messages via webhook URL. Degrades gracefully
if no webhook URL is configured (logs and skips).

Usage:
    from trading.scheduler.notifications import notify_job_failure
    notify_job_failure("refresh_prices", "ConnectionTimeout after 3 retries")
"""

import httpx
import structlog

from trading.config import get_settings

logger = structlog.get_logger()

# Discord embed color codes
_COLOR_RED = 0xFF0000     # Errors / failures
_COLOR_ORANGE = 0xFFA500  # Warnings / data quality


def send_discord_notification(title: str, message: str, color: int = _COLOR_RED):
    """Send a rich embed notification to Discord via webhook.

    Args:
        title:   Embed title (shown in bold).
        message: Embed body (supports Discord markdown).
        color:   Embed sidebar color as hex int.

    No-ops silently if DISCORD_WEBHOOK_URL is not configured.
    """
    settings = get_settings()
    if not settings.discord_webhook_url:
        logger.debug("discord_notification_skipped", reason="no webhook URL configured")
        return

    payload = {
        "embeds": [{
            "title": title,
            "description": message,
            "color": color,
        }]
    }

    try:
        resp = httpx.post(settings.discord_webhook_url, json=payload, timeout=10)
        resp.raise_for_status()
        logger.info("discord_notification_sent", title=title)
    except Exception as e:
        # Notification failure should never crash a pipeline
        logger.error("discord_notification_failed", error=str(e))


def notify_job_failure(job_name: str, error: str):
    """Alert that a scheduled job has failed.

    Args:
        job_name: Human-readable job identifier.
        error:    Error message / traceback (truncated to 1500 chars).
    """
    send_discord_notification(
        title=f"Job Failed: {job_name}",
        message=f"```\n{error[:1500]}\n```",
        color=_COLOR_RED,
    )


def notify_data_quality(symbol: str, issue: str):
    """Alert about a data quality problem (gaps, stale feed, etc).

    Args:
        symbol: Affected ticker symbol.
        issue:  Description of the quality problem.
    """
    send_discord_notification(
        title=f"Data Quality Alert: {symbol}",
        message=issue,
        color=_COLOR_ORANGE,
    )
