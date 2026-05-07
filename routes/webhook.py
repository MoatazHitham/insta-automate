import hashlib
import hmac
import json
import logging
import os
from fastapi import APIRouter, Request, Response, HTTPException, Depends
from sqlalchemy.orm import Session
from database import get_db
from models import Campaign, ProcessedComment, Config
import instagram

logger = logging.getLogger(__name__)
router = APIRouter()

WEBHOOK_VERIFY_TOKEN = os.getenv("WEBHOOK_VERIFY_TOKEN", "")
APP_SECRET = os.getenv("FACEBOOK_APP_SECRET", "")


def verify_signature(payload: bytes, signature_header: str) -> bool:
    if not signature_header or not APP_SECRET:
        return False
    expected = "sha256=" + hmac.new(
        APP_SECRET.encode(), payload, hashlib.sha256
    ).hexdigest()
    return hmac.compare_digest(expected, signature_header)


@router.get("/webhook/instagram")
async def webhook_verify(request: Request):
    """Facebook webhook verification challenge."""
    params = dict(request.query_params)
    mode = params.get("hub.mode")
    token = params.get("hub.verify_token")
    challenge = params.get("hub.challenge")

    if mode == "subscribe" and token == WEBHOOK_VERIFY_TOKEN:
        logger.info("[Webhook] Verification successful.")
        return Response(content=challenge, media_type="text/plain")

    logger.warning("[Webhook] Verification failed.")
    raise HTTPException(status_code=403, detail="Verification failed")


@router.post("/webhook/instagram")
async def webhook_receive(request: Request, db: Session = Depends(get_db)):
    """Receive and process Instagram comment events."""
    body = await request.body()
    sig = request.headers.get("X-Hub-Signature-256", "")

    if APP_SECRET and not verify_signature(body, sig):
        logger.warning("[Webhook] Invalid signature — rejecting request.")
        raise HTTPException(status_code=403, detail="Invalid signature")

    try:
        payload = json.loads(body)
    except Exception:
        raise HTTPException(status_code=400, detail="Invalid JSON")

    logger.info(f"[Webhook] Received payload: {payload}")

    # Load config for API calls
    config = db.query(Config).first()
    access_token = config.access_token if config else None
    ig_account_id = config.instagram_account_id if config else os.getenv("INSTAGRAM_BUSINESS_ACCOUNT_ID", "")

    for entry in payload.get("entry", []):
        for change in entry.get("changes", []):
            if change.get("field") != "comments":
                continue

            value = change.get("value", {})
            comment_id = value.get("id")
            post_id = value.get("media", {}).get("id") or value.get("post_id")
            comment_text = value.get("text", "")
            commenter_id = value.get("from", {}).get("id")

            if not comment_id:
                continue

            # Deduplication check
            existing = db.query(ProcessedComment).filter_by(comment_id=comment_id).first()
            if existing:
                logger.info(f"[Webhook] Skipping already-processed comment {comment_id}")
                continue

            # Find matching active campaign
            campaigns = db.query(Campaign).filter_by(is_active=True).all()
            matched_campaign = None
            for campaign in campaigns:
                if campaign.post_id != post_id:
                    continue
                keywords = [k.strip().lower() for k in campaign.keywords.split(",") if k.strip()]
                if any(kw in comment_text.lower() for kw in keywords):
                    matched_campaign = campaign
                    break

            if not matched_campaign:
                continue

            logger.info(f"[Webhook] Matched campaign {matched_campaign.id} for comment {comment_id}")

            # Mark as processed immediately to prevent race conditions
            db.add(ProcessedComment(comment_id=comment_id, campaign_id=matched_campaign.id))
            db.commit()

            # Fetch commenter ID if not in payload
            if not commenter_id:
                commenter_id = await instagram.get_comment_user_id(comment_id, access_token)

            # Reply to comment
            try:
                await instagram.reply_to_comment(comment_id, matched_campaign.comment_reply, access_token)
            except Exception as e:
                logger.error(f"[Webhook] Failed to reply to comment {comment_id}: {e}")

            # Send DM
            if commenter_id:
                try:
                    await instagram.send_dm(commenter_id, matched_campaign.dm_message, ig_account_id, access_token)
                except Exception as e:
                    logger.error(f"[Webhook] Failed to send DM to {commenter_id}: {e}")

    return {"status": "ok"}
