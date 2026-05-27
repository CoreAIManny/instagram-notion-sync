#!/usr/bin/env python3
"""Instagram Saves → Notion sync.

Pulls saved posts from Instagram via web session cookies
and writes new ones to a Notion database. Deduplicates via state.json.
"""

import json
import logging
import re
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

import requests

# ---------------------------------------------------------------------------
# Paths
# ---------------------------------------------------------------------------

SCRIPT_DIR = Path(__file__).parent
CONFIG_FILE = SCRIPT_DIR / "config.json"
STATE_FILE = SCRIPT_DIR / "state.json"
LOG_FILE = SCRIPT_DIR / "sync.log"

# ---------------------------------------------------------------------------
# Logging
# ---------------------------------------------------------------------------

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    handlers=[
        logging.FileHandler(LOG_FILE),
        logging.StreamHandler(),
    ],
)
log = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Config
# ---------------------------------------------------------------------------


def load_config() -> dict:
    if not CONFIG_FILE.exists():
        log.error(f"Config file not found: {CONFIG_FILE}")
        log.error("Copy config.example.json to config.json and fill in your values.")
        sys.exit(1)
    return json.loads(CONFIG_FILE.read_text())


# ---------------------------------------------------------------------------
# State (dedup)
# ---------------------------------------------------------------------------


def load_state() -> dict:
    if STATE_FILE.exists():
        return json.loads(STATE_FILE.read_text())
    return {"synced_ids": [], "last_run": None}


def save_state(state: dict):
    state["last_run"] = datetime.now(timezone.utc).isoformat()
    STATE_FILE.write_text(json.dumps(state, indent=2))


# ---------------------------------------------------------------------------
# Instagram API
# ---------------------------------------------------------------------------

IG_BASE = "https://www.instagram.com/api/v1"


def make_ig_session(config: dict) -> requests.Session:
    session = requests.Session()
    session.headers.update({
        "User-Agent": (
            "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
            "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/125.0.0.0 Safari/537.36"
        ),
        "X-CSRFToken": config["ig_csrftoken"],
        "X-IG-App-ID": "936619743392459",
        "X-Requested-With": "XMLHttpRequest",
        "Referer": "https://www.instagram.com/",
        "Origin": "https://www.instagram.com",
    })
    session.cookies.update({
        "sessionid": config["ig_session_id"],
        "csrftoken": config["ig_csrftoken"],
        "ds_user_id": config["ig_user_id"],
    })
    return session


def validate_session(session: requests.Session) -> str:
    """Validate the Instagram session. Returns username or exits."""
    resp = session.get(f"{IG_BASE}/accounts/edit/web_form_data/")
    if resp.status_code == 401 or resp.status_code == 403:
        log.error("Instagram session is invalid or expired.")
        log.error("Open Chrome → instagram.com → DevTools → Application → Cookies")
        log.error("Copy fresh sessionid, csrftoken, ds_user_id into config.json")
        sys.exit(1)
    resp.raise_for_status()
    data = resp.json()
    username = data.get("form_data", {}).get("username", "unknown")
    log.info(f"Instagram session valid for @{username}")
    return username


def fetch_collections(session: requests.Session) -> dict[str, str]:
    """Return {collection_id: collection_name}."""
    collections = {}
    has_more = True
    max_id = None

    while has_more:
        params = {
            "collection_types": '["ALL_MEDIA_AUTO_COLLECTION","PRODUCT_AUTO_COLLECTION","MEDIA"]',
        }
        if max_id:
            params["max_id"] = max_id

        resp = session.get(f"{IG_BASE}/collections/list/", params=params)
        resp.raise_for_status()
        data = resp.json()

        for item in data.get("items", []):
            cid = str(item.get("collection_id", ""))
            name = item.get("collection_name", "Uncategorized")
            # Skip auto-collections that aren't real numeric IDs
            if cid and cid.isdigit():
                collections[cid] = name

        has_more = data.get("more_available", False)
        max_id = data.get("next_max_id")
        if has_more:
            time.sleep(1)

    return collections


def fetch_saved_posts(session: requests.Session, collection_id: str = None) -> list[dict]:
    """Fetch saved posts, optionally from a specific collection."""
    if collection_id:
        endpoint = f"{IG_BASE}/feed/collection/{collection_id}/"
    else:
        endpoint = f"{IG_BASE}/feed/saved/posts/"

    posts = []
    has_more = True
    max_id = None
    retries = 0
    max_retries = 2

    while has_more:
        params = {"count": "20"}
        if max_id:
            params["max_id"] = max_id

        resp = session.get(endpoint, params=params)

        if resp.status_code >= 500:
            retries += 1
            if retries <= max_retries:
                log.warning(f"  Got {resp.status_code}, retry {retries}/{max_retries} after 10s...")
                time.sleep(10)
                continue
            else:
                log.warning(f"  Got {resp.status_code} after {max_retries} retries, stopping pagination with {len(posts)} posts fetched")
                break

        resp.raise_for_status()
        retries = 0
        data = resp.json()

        for item in data.get("items", []):
            media = item.get("media", item)
            posts.append(media)

        has_more = data.get("more_available", False)
        max_id = data.get("next_max_id")
        if has_more:
            time.sleep(3)

    return posts


# ---------------------------------------------------------------------------
# Post processing
# ---------------------------------------------------------------------------


def classify_media(media: dict) -> str:
    media_type = media.get("media_type")
    product_type = media.get("product_type", "")
    if product_type == "clips":
        return "Reel"
    if media_type == 8:
        return "Carousel"
    if product_type == "igtv":
        return "IGTV"
    return "Post"


def build_url(media: dict) -> str:
    code = media.get("code", "")
    if not code:
        return ""
    content_type = classify_media(media)
    if content_type == "Reel":
        return f"https://instagram.com/reel/{code}/"
    return f"https://instagram.com/p/{code}/"


TOPIC_KEYWORDS = {
    "AI": ["ai", "artificial intelligence", "chatgpt", "gpt", "claude", "llm", "machine learning", "automation", "openai", "prompt"],
    "Business": ["business", "revenue", "clients", "startup", "entrepreneur", "founder", "agency", "b2b", "sales", "profit", "company"],
    "Marketing": ["marketing", "ads", "funnel", "leads", "outreach", "brand", "seo", "email marketing", "cold email", "copywriting"],
    "Gym/Fitness": ["gym", "workout", "fitness", "muscle", "protein", "training", "bulk", "cut", "lift", "exercise", "shred"],
    "Food/Recipes": ["recipe", "cook", "meal prep", "food", "baking", "ingredients", "dinner", "breakfast", "lunch"],
    "Finance": ["invest", "stock", "crypto", "money", "savings", "budget", "wealth", "portfolio", "dividend", "compound"],
    "Property": ["property", "real estate", "airbnb", "mortgage", "tenant", "rental", "landlord", "house"],
    "SaaS": ["saas", "software", "app", "subscription", "mrr", "churn", "product", "ship", "deploy"],
    "Content Creation": ["content", "video", "reel", "tiktok", "youtube", "thumbnail", "hook", "viral", "editing", "creator"],
    "Personal Dev": ["mindset", "habit", "discipline", "self improvement", "stoic", "journal", "meditat", "morning routine", "book"],
    "Family/Kids": ["baby", "kids", "family", "parent", "nursery", "toddler", "child", "daughter", "son"],
    "Travel": ["travel", "flight", "hotel", "vacation", "trip", "destination", "explore", "backpack"],
}


def detect_topics(text: str, collection: str = None) -> list[str]:
    """Detect topics from caption text and collection name."""
    combined = (text + " " + (collection or "")).lower()
    matched = []
    for topic, keywords in TOPIC_KEYWORDS.items():
        if any(kw in combined for kw in keywords):
            matched.append(topic)
    return matched or ["Other"]


def summarize_caption(caption: str) -> str:
    """Extract a short summary from the caption."""
    if not caption:
        return "No caption"

    # Strip hashtags and mentions from the end
    clean = re.sub(r"[\n\r]+", " ", caption)
    clean = re.sub(r"(#\w+\s*)+$", "", clean).strip()
    clean = re.sub(r"(@\w+\s*)+$", "", clean).strip()

    # Take first sentence or first 150 chars
    sentences = re.split(r"[.!?\n]", clean)
    first = sentences[0].strip() if sentences else clean

    if len(first) > 150:
        first = first[:147] + "..."
    elif len(first) < 20 and len(sentences) > 1:
        # First sentence too short, grab more
        first = ". ".join(s.strip() for s in sentences[:2] if s.strip())
        if len(first) > 150:
            first = first[:147] + "..."

    return first or "No caption"


def extract_post(media: dict, collection_name: str = None) -> dict:
    user = media.get("user", {})
    caption_obj = media.get("caption") or {}
    caption_text = caption_obj.get("text", "") if isinstance(caption_obj, dict) else ""
    code = media.get("code", "")

    return {
        "pk": str(media.get("pk", "")),
        "code": code,
        "url": build_url(media),
        "username": user.get("username", ""),
        "content_type": classify_media(media),
        "caption": caption_text[:1900],
        "summary": summarize_caption(caption_text),
        "topics": detect_topics(caption_text, collection_name),
        "collection": collection_name,
    }


# ---------------------------------------------------------------------------
# Notion
# ---------------------------------------------------------------------------


NOTION_API_VERSION = "2022-06-28"


def notion_headers(token: str) -> dict:
    return {
        "Authorization": f"Bearer {token}",
        "Content-Type": "application/json",
        "Notion-Version": NOTION_API_VERSION,
    }


def write_to_notion(token: str, db_id: str, post: dict):
    name = f"@{post['username']}/{post['code']}" if post["username"] else post["code"]

    properties = {
        "Name": {"title": [{"text": {"content": name[:200]}}]},
        "URL": {"url": post["url"] or None},
        "Type": {"select": {"name": post["content_type"]}},
        "Author": {"rich_text": [{"text": {"content": f"@{post['username']}"}}]},
        "Status": {"select": {"name": "New"}},
        "Media ID": {"rich_text": [{"text": {"content": post["pk"]}}]},
        "Saved": {"date": {"start": datetime.now(timezone.utc).isoformat()}},
        "Caption": {"rich_text": [{"text": {"content": post["caption"]}}]},
        "Summary": {"rich_text": [{"text": {"content": post["summary"]}}]},
        "Topic": {"multi_select": [{"name": t} for t in post["topics"]]},
    }

    if post.get("collection"):
        properties["Collection"] = {"select": {"name": post["collection"]}}

    resp = requests.post(
        "https://api.notion.com/v1/pages",
        headers=notion_headers(token),
        json={"parent": {"database_id": db_id}, "properties": properties},
    )
    resp.raise_for_status()


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------


def sync():
    config = load_config()
    state = load_state()
    synced_ids = set(state.get("synced_ids", []))

    # Instagram session
    ig = make_ig_session(config)
    validate_session(ig)

    # Notion config
    notion_token = config["notion_token"]
    db_id = config["notion_database_id"]

    # Fetch collections
    log.info("Fetching saved posts...")
    collections = fetch_collections(ig)
    log.info(f"Found {len(collections)} collections")

    collections_filter = config.get("collections_filter")

    # Build map of posts → collection name
    all_posts = {}

    if collections_filter:
        target_collections = {name: cid for cid, name in collections.items() if name in collections_filter}
        missing = set(collections_filter) - set(target_collections.keys())
        for m in missing:
            log.warning(f"Collection '{m}' not found, skipping")
    else:
        target_collections = {name: cid for cid, name in collections.items()}

    # Fetch from each collection (more reliable than the all-saves endpoint)
    for cname, cid in target_collections.items():
        log.info(f"Fetching collection: {cname}")
        try:
            for media in fetch_saved_posts(ig, collection_id=cid):
                pk = str(media.get("pk", ""))
                if pk and pk not in synced_ids:
                    all_posts[pk] = extract_post(media, cname)
        except Exception as e:
            log.warning(f"  Skipping collection '{cname}': {e}")
        time.sleep(2)

    # Also fetch uncollected saves (the main feed, first page only to avoid throttle)
    if not collections_filter:
        log.info("Fetching uncollected saves (first page)...")
        params = {"count": "20"}
        resp = ig.get(f"{IG_BASE}/feed/saved/posts/", params=params)
        if resp.status_code == 200:
            data = resp.json()
            for item in data.get("items", []):
                media = item.get("media", item)
                pk = str(media.get("pk", ""))
                if pk and pk not in all_posts and pk not in synced_ids:
                    all_posts[pk] = extract_post(media)

    # Sync to Notion
    new_count = 0
    skip_count = 0
    error_count = 0
    total = len(all_posts)

    for pk, post in all_posts.items():
        if pk in synced_ids:
            skip_count += 1
            continue

        try:
            write_to_notion(notion_token, db_id, post)
            synced_ids.add(pk)
            new_count += 1
            log.info(f"  + @{post['username']} ({post['content_type']}) → {post.get('collection', 'All Posts')}")
        except Exception as e:
            error_count += 1
            log.error(f"  ! Failed {pk}: {e}")

        time.sleep(0.4)

    # Save state
    state["synced_ids"] = list(synced_ids)
    save_state(state)

    log.info(f"Sync complete: {new_count} new | {skip_count} skipped | {total} total | {error_count} errors")


if __name__ == "__main__":
    try:
        sync()
    except Exception as e:
        log.exception(f"Sync failed: {e}")
        sys.exit(1)
