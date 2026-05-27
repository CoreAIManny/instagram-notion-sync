# Instagram Saves to Notion Sync

Automatically sync your Instagram saved posts into a structured Notion database, with topic detection, collection mapping, and deduplication.

## The Problem

Instagram's saved posts are a black hole. You save content for later -- inspiration, business ideas, recipes, workouts -- and never look at it again. There is no search, no categorisation, and no way to act on what you saved. This tool pulls your saves into Notion where you can filter, tag, and actually use them.

## How It Works

1. Authenticates with Instagram using your browser session cookies
2. Fetches all saved posts across your collections (or specific ones you filter)
3. Classifies each post by type (Reel, Carousel, Post, IGTV)
4. Auto-detects topics from caption text (AI, Business, Fitness, Finance, etc.)
5. Extracts a short summary from each caption
6. Writes new posts to a Notion database with full metadata
7. Tracks synced posts in `state.json` to avoid duplicates on subsequent runs

## Tech Stack

- **Python 3.10+**
- **Instagram Private API** (web session, no official API needed)
- **Notion API** (official REST API v2022-06-28)
- **LaunchD** (macOS scheduling for hands-free automation)

## Setup

```bash
# Clone the repo
git clone https://github.com/CoreAIManny/instagram-notion-sync.git
cd instagram-notion-sync

# Create a virtual environment
python3 -m venv .venv
source .venv/bin/activate

# Install dependencies
pip install -r requirements.txt

# Configure credentials
cp config.example.json config.json
# Edit config.json with your values (see Configuration below)

# Create Notion databases (optional -- sets up the schema for you)
cp .env.example .env
# Fill in NOTION_TOKEN in .env
python3 create_notion_dbs.py <your_notion_parent_page_id>

# Run the sync
python3 sync.py
```

## Configuration

The sync reads credentials from `config.json`:

| Key | Description | Where to find it |
|-----|-------------|-----------------|
| `ig_session_id` | Instagram `sessionid` cookie | Chrome DevTools > Application > Cookies > instagram.com |
| `ig_csrftoken` | Instagram `csrftoken` cookie | Same as above |
| `ig_user_id` | Instagram `ds_user_id` cookie | Same as above |
| `notion_token` | Notion integration token | [notion.so/my-integrations](https://www.notion.so/my-integrations) |
| `notion_database_id` | Target Notion database ID | The 32-char hex ID from your database URL |
| `collections_filter` | (Optional) Array of collection names to sync | Only syncs these collections if set |

### Topic Detection

The sync auto-tags posts into topics based on caption keywords. Built-in topics: AI, Business, Marketing, Gym/Fitness, Food/Recipes, Finance, Property, SaaS, Content Creation, Personal Dev, Family/Kids, Travel. Edit `TOPIC_KEYWORDS` in `sync.py` to customise.

## Scheduling

On macOS, use the included LaunchD plist to run the sync automatically:

```bash
# Edit the plist example with your actual paths
cp com.instagram-notion-sync.plist.example ~/Library/LaunchAgents/com.instagram-notion-sync.plist

# Update the paths inside the plist to point to your clone location, then:
launchctl load ~/Library/LaunchAgents/com.instagram-notion-sync.plist
```

The example plist runs at **8:00 AM** and **8:00 PM** daily. Adjust `StartCalendarInterval` to change the schedule.

Alternatively, use `cron` on Linux:

```bash
0 8,20 * * * cd /path/to/instagram-notion-sync && .venv/bin/python3 sync.py >> sync.log 2>&1
```

## Session Expiry

Instagram session cookies expire periodically. When they do, the sync will log an error and exit. Grab fresh cookies from your browser and update `config.json`. This is a limitation of using web session auth rather than the official (and restrictive) Instagram Basic Display API.

## License

Apache 2.0 -- see [LICENSE](LICENSE) for details.
