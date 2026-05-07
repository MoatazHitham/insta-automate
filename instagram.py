import httpx
import asyncio
import logging
import os
from typing import Optional

logger = logging.getLogger(__name__)

GRAPH_API_BASE = "https://graph.facebook.com/v19.0"


def _get_token(token_override: Optional[str] = None) -> str:
    return token_override or os.getenv("INSTAGRAM_ACCESS_TOKEN", "")


async def _request_with_backoff(method: str, url: str, max_retries: int = 3, **kwargs) -> dict:
    """Make an HTTP request with exponential backoff on rate limit errors."""
    for attempt in range(max_retries):
        async with httpx.AsyncClient(timeout=30) as client:
            response = await client.request(method, url, **kwargs)
            data = response.json()

            logger.info(f"[Instagram API] {method} {url} → {response.status_code}")
            if response.status_code != 200:
                logger.warning(f"[Instagram API] Response body: {data}")

            # Handle rate limiting
            if response.status_code == 429 or (
                isinstance(data.get("error"), dict)
                and data["error"].get("code") in (4, 17, 32, 613)
            ):
                wait = 2 ** attempt * 5
                logger.warning(f"[Instagram API] Rate limited. Retrying in {wait}s...")
                await asyncio.sleep(wait)
                continue

            return data

    raise Exception("Max retries exceeded due to rate limiting.")


async def reply_to_comment(comment_id: str, message: str, access_token: Optional[str] = None) -> dict:
    """Post a public reply to an Instagram comment."""
    token = _get_token(access_token)
    url = f"{GRAPH_API_BASE}/{comment_id}/replies"
    data = await _request_with_backoff(
        "POST", url,
        params={"access_token": token},
        json={"message": message},
    )
    logger.info(f"[reply_to_comment] comment_id={comment_id} result={data}")
    return data


async def send_dm(instagram_user_id: str, message: str, instagram_account_id: str, access_token: Optional[str] = None) -> dict:
    """Send a private DM to an Instagram user via the Conversations API."""
    token = _get_token(access_token)
    url = f"{GRAPH_API_BASE}/{instagram_account_id}/messages"
    payload = {
        "recipient": {"id": instagram_user_id},
        "message": {"text": message},
    }
    data = await _request_with_backoff(
        "POST", url,
        params={"access_token": token},
        json=payload,
    )
    logger.info(f"[send_dm] user_id={instagram_user_id} result={data}")
    return data


async def get_post_details(post_id: str, access_token: Optional[str] = None) -> dict:
    """Fetch post thumbnail URL and caption from the Graph API."""
    token = _get_token(access_token)
    url = f"{GRAPH_API_BASE}/{post_id}"
    data = await _request_with_backoff(
        "GET", url,
        params={
            "fields": "id,caption,media_url,thumbnail_url,media_type,timestamp",
            "access_token": token,
        },
    )
    logger.info(f"[get_post_details] post_id={post_id} result={data}")
    return data


async def get_comment_user_id(comment_id: str, access_token: Optional[str] = None) -> Optional[str]:
    """Retrieve the Instagram user ID of a comment's author."""
    token = _get_token(access_token)
    url = f"{GRAPH_API_BASE}/{comment_id}"
    data = await _request_with_backoff(
        "GET", url,
        params={
            "fields": "id,from,text",
            "access_token": token,
        },
    )
    from_data = data.get("from", {})
    return from_data.get("id")
