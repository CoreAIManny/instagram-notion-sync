#!/usr/bin/env python3
"""Create the two Notion databases needed for the Instagram → Content pipeline.

Run once: python3 create_notion_dbs.py <parent_page_id>

The parent_page_id is the Notion page where the databases will be created.
Get it from the page URL: notion.so/<workspace>/<page_title>-<PAGE_ID>
"""

import os
import sys
from pathlib import Path
from dotenv import load_dotenv
from notion_client import Client as NotionClient

load_dotenv(Path(__file__).parent / ".env")

notion = NotionClient(auth=os.environ["NOTION_TOKEN"])


def create_saves_db(parent_page_id: str) -> str:
    """Create the Instagram Saves database."""
    db = notion.databases.create(
        parent={"type": "page_id", "page_id": parent_page_id},
        title=[{"type": "text", "text": {"content": "Instagram Saves"}}],
        properties={
            "Name": {"title": {}},
            "Instagram ID": {"rich_text": {}},
            "Author": {"rich_text": {}},
            "URL": {"url": {}},
            "Content Type": {
                "select": {
                    "options": [
                        {"name": "Post", "color": "blue"},
                        {"name": "Reel", "color": "purple"},
                        {"name": "Carousel", "color": "green"},
                    ]
                }
            },
            "Collection": {"select": {}},
            "Caption": {"rich_text": {}},
            "Posted Date": {"date": {}},
            "Synced At": {"date": {}},
            "Processed": {"checkbox": {}},
        },
    )
    return db["id"]


def create_ideas_db(parent_page_id: str) -> str:
    """Create the Content Ideas database."""
    db = notion.databases.create(
        parent={"type": "page_id", "page_id": parent_page_id},
        title=[{"type": "text", "text": {"content": "Content Ideas"}}],
        properties={
            "Name": {"title": {}},
            "Source Save": {"relation": {"database_id": ""}},  # linked manually after
            "Hook Variations": {"rich_text": {}},
            "Outline": {"rich_text": {}},
            "Instagram Breakdown": {"rich_text": {}},
            "TikTok Breakdown": {"rich_text": {}},
            "YouTube Breakdown": {"rich_text": {}},
            "Status": {
                "select": {
                    "options": [
                        {"name": "Draft", "color": "gray"},
                        {"name": "Approved", "color": "green"},
                        {"name": "In Production", "color": "yellow"},
                        {"name": "Published", "color": "blue"},
                    ]
                }
            },
            "Platform Tags": {
                "multi_select": {
                    "options": [
                        {"name": "Instagram", "color": "pink"},
                        {"name": "TikTok", "color": "default"},
                        {"name": "YouTube", "color": "red"},
                    ]
                }
            },
            "Created At": {"date": {}},
            "Original Author": {"rich_text": {}},
            "Original URL": {"url": {}},
        },
    )
    return db["id"]


if __name__ == "__main__":
    if len(sys.argv) != 2:
        print("Usage: python3 create_notion_dbs.py <parent_page_id>")
        print("Get the page ID from your Notion page URL")
        sys.exit(1)

    parent_id = sys.argv[1].replace("-", "")

    print("Creating Instagram Saves database...")
    saves_id = create_saves_db(parent_id)
    print(f"  Saves DB ID: {saves_id}")

    print("Creating Content Ideas database...")
    ideas_id = create_ideas_db(parent_id)
    print(f"  Ideas DB ID: {ideas_id}")

    print()
    print("Add these to your .env file:")
    print(f"  NOTION_SAVES_DB_ID={saves_id}")
    print(f"  NOTION_IDEAS_DB_ID={ideas_id}")
    print()
    print("Note: Manually link the 'Source Save' relation in Content Ideas")
    print("to point to the Instagram Saves database in Notion.")
