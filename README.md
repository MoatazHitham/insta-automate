# InstaFlow — Instagram Comment-to-DM Automation

Automate Instagram comment replies and DMs when users comment specific keywords on your posts — similar to ManyChat, built on the official Instagram Graph API.

---

## Table of Contents

1. [How It Works](#how-it-works)
2. [Instagram API Setup (Step-by-Step)](#instagram-api-setup)
3. [Local Development](#local-development)
4. [Deployment](#deployment)
5. [Environment Variables](#environment-variables)
6. [DM Permission Note](#dm-permission-note)
7. [API Reference](#api-reference)

---

## How It Works

1. A user comments on your Instagram post.
2. Instagram sends a webhook event to `POST /webhook/instagram`.
3. The app checks if the post is tracked AND the comment contains a trigger keyword.
4. If matched: it **replies publicly to the comment** + **sends the commenter a private DM**.
5. The comment ID is stored to prevent duplicate processing.

---

## Instagram API Setup

### Step 1 — Convert to Business/Creator Account

Your Instagram account must be a **Business** or **Creator** account.

- Go to Instagram → Settings → Account → Switch to Professional Account.
- Link it to a **Facebook Page** (required for API access).

---

### Step 2 — Create a Facebook Developer App

1. Go to [developers.facebook.com](https://developers.facebook.com) and log in.
2. Click **My Apps → Create App**.
3. Choose **Business** as the app type.
4. Fill in the app name and contact email, then click **Create App**.

---

### Step 3 — Add Instagram Graph API

1. Inside your app dashboard, click **Add Product**.
2. Find **Instagram Graph API** and click **Set Up**.
3. Also add **Webhooks** from the same Add Product page.

---

### Step 4 — Request Permissions

Go to **App Review → Permissions and Features** and request:

- `instagram_manage_comments` — required to reply to comments
- `instagram_manage_messages` — required to send DMs (see note below)
- `pages_read_engagement` — needed to read page info
- `pages_manage_metadata` — needed for webhook subscriptions

> **For development/testing**, you can use these permissions without App Review on accounts that are added as Testers in your app's Roles section.

---

### Step 5 — Generate a Long-Lived Access Token

1. Go to **Graph API Explorer** at [developers.facebook.com/tools/explorer](https://developers.facebook.com/tools/explorer).
2. Select your app from the top-right dropdown.
3. Click **Generate Access Token** and grant all required permissions.
4. This gives you a **short-lived token** (1 hour). To exchange it for a **long-lived token** (60 days), run:

```bash
curl -X GET \
  "https://graph.facebook.com/v19.0/oauth/access_token" \
  -d "grant_type=fb_exchange_token" \
  -d "client_id=YOUR_APP_ID" \
  -d "client_secret=YOUR_APP_SECRET" \
  -d "fb_exchange_token=SHORT_LIVED_TOKEN"
```

5. Copy the returned `access_token` and save it in your `.env` as `INSTAGRAM_ACCESS_TOKEN`.

**Refreshing tokens (before 60-day expiry):**

```bash
curl -X GET \
  "https://graph.facebook.com/v19.0/oauth/access_token" \
  -d "grant_type=fb_exchange_token" \
  -d "client_id=YOUR_APP_ID" \
  -d "client_secret=YOUR_APP_SECRET" \
  -d "fb_exchange_token=YOUR_CURRENT_LONG_LIVED_TOKEN"
```

Set a calendar reminder every 50 days to refresh.

---

### Step 6 — Get Your Instagram Business Account ID

In Graph API Explorer, run:

```
GET /me/accounts
```

Find your Facebook Page in the response. Then run:

```
GET /{page-id}?fields=instagram_business_account
```

The `instagram_business_account.id` is your `INSTAGRAM_BUSINESS_ACCOUNT_ID`.

---

### Step 7 — Configure the Webhook

1. In your Facebook App, go to **Webhooks → Instagram**.
2. Click **Subscribe to this object**.
3. Set:
   - **Callback URL**: `https://your-deployed-app.com/webhook/instagram`
   - **Verify Token**: the same random string you set as `WEBHOOK_VERIFY_TOKEN` in `.env`
4. Click **Verify and Save**.
5. After verifying, click **Subscribe** next to the `comments` field.

> Your app must be publicly accessible for the webhook verification to work. Use [ngrok](https://ngrok.com) for local testing: `ngrok http 8000`

---

### Step 8 — Get a Post ID

To find the ID of a specific post, run in Graph API Explorer:

```
GET /{instagram-business-account-id}/media?fields=id,caption,media_url,timestamp
```

The `id` field on each media object is the Post ID you'll use when creating a campaign.

---

## Local Development

```bash
# Clone and setup
git clone <repo>
cd instagram-dm-tool

# Create virtual environment
python -m venv venv
source venv/bin/activate   # Windows: venv\Scripts\activate

# Install dependencies
pip install -r requirements.txt

# Configure environment
cp .env.example .env
# Edit .env with your credentials

# Run the app
uvicorn main:app --reload --port 8000
```

Open [http://localhost:8000/dashboard](http://localhost:8000/dashboard)

**For webhook testing locally**, use ngrok:

```bash
ngrok http 8000
# Use the https://xxxx.ngrok.io URL as your webhook callback URL
```

---

## Deployment

### Railway (Recommended)

1. Push code to GitHub.
2. Go to [railway.app](https://railway.app) → New Project → Deploy from GitHub.
3. Add environment variables in the Railway dashboard.
4. Your app URL will be something like `https://instaflow-production.up.railway.app`.
5. Use that URL in your Facebook Webhook configuration.

### Render

1. Connect your GitHub repo at [render.com](https://render.com).
2. The `render.yaml` file handles configuration automatically.
3. Add secrets in Render's Environment section.

### Docker

```bash
docker build -t instaflow .
docker run -p 8000:8000 --env-file .env instaflow
```

---

## Environment Variables

| Variable | Description |
|---|---|
| `INSTAGRAM_ACCESS_TOKEN` | Long-lived User Access Token from Graph API |
| `INSTAGRAM_BUSINESS_ACCOUNT_ID` | Your IG Business Account ID (numeric) |
| `FACEBOOK_APP_SECRET` | Found in your Facebook App → Settings → Basic |
| `WEBHOOK_VERIFY_TOKEN` | Any random string — must match what you set in Facebook Webhook config |
| `DATABASE_URL` | SQLite path (default) or Postgres URL for production |

---

## DM Permission Note

The Instagram Graph API's messaging endpoint has restrictions:

- **Standard Access**: You can only send DMs to users who have **previously messaged your business** first (24-hour window rule).
- **Advanced Access**: You need to submit your app for **App Review** with the `instagram_manage_messages` use case approved by Meta.

**How to apply for Advanced Access:**

1. Go to your Facebook App → App Review → Permissions and Features.
2. Find `instagram_manage_messages` → click **Request Advanced Access**.
3. Fill in the use case, provide a screencast showing the user flow.
4. Meta typically reviews within 5-10 business days.

Until approved, the DM feature will work only for users who have already initiated a conversation with your business. The comment reply feature works without Advanced Access.

---

## API Reference

| Endpoint | Method | Description |
|---|---|---|
| `/health` | GET | Health check — returns `{"status":"ok"}` |
| `/webhook/instagram` | GET | Webhook verification challenge |
| `/webhook/instagram` | POST | Receive Instagram comment events |
| `/dashboard` | GET | Web dashboard UI |
| `/api/config` | GET/POST | Read or save Instagram credentials |
| `/api/campaigns` | GET/POST | List or create campaigns |
| `/api/campaigns/{id}` | PUT/DELETE | Update or delete a campaign |
| `/api/campaigns/{id}/toggle` | POST | Toggle campaign active/inactive |
| `/api/post-preview/{post_id}` | GET | Fetch post preview from Instagram |
| `/api/stats` | GET | Dashboard statistics |
| `/docs` | GET | Auto-generated Swagger/OpenAPI docs |

---

## Security Notes

- Webhook signature (`X-Hub-Signature-256`) is verified on every incoming request using your `FACEBOOK_APP_SECRET`.
- Credentials are stored server-side only; the dashboard never exposes the raw access token.
- All API calls use HTTPS.
- Duplicate comment processing is prevented via the `ProcessedComment` table.
