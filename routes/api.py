from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from pydantic import BaseModel
from typing import Optional
from database import get_db
from models import Campaign, Config, ProcessedComment
import instagram

router = APIRouter(prefix="/api")


# --- Schemas ---

class ConfigIn(BaseModel):
    access_token: str
    page_id: Optional[str] = None
    instagram_account_id: str


class CampaignIn(BaseModel):
    post_id: str
    keywords: str
    comment_reply: str
    dm_message: str
    is_active: bool = True


class CampaignUpdate(BaseModel):
    keywords: Optional[str] = None
    comment_reply: Optional[str] = None
    dm_message: Optional[str] = None
    is_active: Optional[bool] = None


# --- Config endpoints ---

@router.get("/config")
def get_config(db: Session = Depends(get_db)):
    config = db.query(Config).first()
    if not config:
        return {}
    return {
        "page_id": config.page_id,
        "instagram_account_id": config.instagram_account_id,
        "has_token": bool(config.access_token),
        "updated_at": config.updated_at,
    }


@router.post("/config")
def save_config(data: ConfigIn, db: Session = Depends(get_db)):
    config = db.query(Config).first()
    if config:
        config.access_token = data.access_token
        config.page_id = data.page_id
        config.instagram_account_id = data.instagram_account_id
    else:
        config = Config(**data.model_dump())
        db.add(config)
    db.commit()
    return {"status": "saved"}


# --- Campaign endpoints ---

@router.get("/campaigns")
def list_campaigns(db: Session = Depends(get_db)):
    campaigns = db.query(Campaign).order_by(Campaign.created_at.desc()).all()
    return [
        {
            "id": c.id,
            "post_id": c.post_id,
            "post_caption": c.post_caption,
            "post_thumbnail_url": c.post_thumbnail_url,
            "keywords": c.keywords,
            "comment_reply": c.comment_reply,
            "dm_message": c.dm_message,
            "is_active": c.is_active,
            "created_at": c.created_at,
        }
        for c in campaigns
    ]


@router.post("/campaigns")
async def create_campaign(data: CampaignIn, db: Session = Depends(get_db)):
    config = db.query(Config).first()
    access_token = config.access_token if config else None

    # Fetch post preview
    caption = None
    thumbnail_url = None
    try:
        post_data = await instagram.get_post_details(data.post_id, access_token)
        caption = post_data.get("caption", "")
        thumbnail_url = post_data.get("thumbnail_url") or post_data.get("media_url")
    except Exception:
        pass  # Continue even if preview fetch fails

    campaign = Campaign(
        post_id=data.post_id,
        post_caption=caption,
        post_thumbnail_url=thumbnail_url,
        keywords=data.keywords,
        comment_reply=data.comment_reply,
        dm_message=data.dm_message,
        is_active=data.is_active,
    )
    db.add(campaign)
    db.commit()
    db.refresh(campaign)
    return {"id": campaign.id, "status": "created"}


@router.put("/campaigns/{campaign_id}")
def update_campaign(campaign_id: int, data: CampaignUpdate, db: Session = Depends(get_db)):
    campaign = db.query(Campaign).filter_by(id=campaign_id).first()
    if not campaign:
        raise HTTPException(status_code=404, detail="Campaign not found")
    for field, value in data.model_dump(exclude_none=True).items():
        setattr(campaign, field, value)
    db.commit()
    return {"status": "updated"}


@router.delete("/campaigns/{campaign_id}")
def delete_campaign(campaign_id: int, db: Session = Depends(get_db)):
    campaign = db.query(Campaign).filter_by(id=campaign_id).first()
    if not campaign:
        raise HTTPException(status_code=404, detail="Campaign not found")
    db.delete(campaign)
    db.commit()
    return {"status": "deleted"}


@router.post("/campaigns/{campaign_id}/toggle")
def toggle_campaign(campaign_id: int, db: Session = Depends(get_db)):
    campaign = db.query(Campaign).filter_by(id=campaign_id).first()
    if not campaign:
        raise HTTPException(status_code=404, detail="Campaign not found")
    campaign.is_active = not campaign.is_active
    db.commit()
    return {"is_active": campaign.is_active}


@router.get("/post-preview/{post_id}")
async def post_preview(post_id: str, db: Session = Depends(get_db)):
    config = db.query(Config).first()
    access_token = config.access_token if config else None
    try:
        data = await instagram.get_post_details(post_id, access_token)
        return {
            "caption": data.get("caption"),
            "thumbnail_url": data.get("thumbnail_url") or data.get("media_url"),
            "media_type": data.get("media_type"),
        }
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.get("/stats")
def get_stats(db: Session = Depends(get_db)):
    total_campaigns = db.query(Campaign).count()
    active_campaigns = db.query(Campaign).filter_by(is_active=True).count()
    total_processed = db.query(ProcessedComment).count()
    return {
        "total_campaigns": total_campaigns,
        "active_campaigns": active_campaigns,
        "total_processed": total_processed,
    }
