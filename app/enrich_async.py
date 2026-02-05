import asyncio
import aiohttp
import sqlite3
import re
from typing import List, Tuple, Set, Optional
from urllib.parse import urljoin, urlparse
from .utils import log, utc_now
from .config import Settings
from .enrichment import candidate_pages, extract_emails, extract_links, normalize_social

async def fetch_html_async(session: aiohttp.ClientSession, url: str, timeout: int = 10) -> Optional[str]:
    try:
        async with session.get(url, timeout=timeout) as response:
            if response.status == 200:
                return await response.text(errors="ignore")
            return None
    except Exception:
        return None

async def scrape_contacts_async(session: aiohttp.ClientSession, base_url: str) -> Tuple[List[Tuple[str, str, float]], List[Tuple[str, str, str, float]]]:
    emails: List[Tuple[str, str, float]] = []
    socials: List[Tuple[str, str, str, float]] = []
    seen_emails: Set[str] = set()
    seen_socials: Set[str] = set()

    pages = candidate_pages(base_url)
    tasks = [fetch_html_async(session, url) for url in pages]
    results = await asyncio.gather(*tasks)

    for i, html in enumerate(results):
        if not html:
            continue
        page_url = pages[i]
        
        # Extract emails
        for email in extract_emails(html):
            if email in seen_emails:
                continue
            seen_emails.add(email)
            confidence = 0.9 if "contact" in page_url or "kontakt" in page_url else 0.7
            emails.append((email, page_url, confidence))

        # Extract links
        for link in extract_links(html):
            if link.startswith("mailto:"):
                email = link.split(":", 1)[1]
                if email and email not in seen_emails:
                    seen_emails.add(email)
                    emails.append((email, page_url, 0.95))
                continue
            
            normalized = normalize_social(urljoin(page_url, link))
            if not normalized:
                continue
            platform, url = normalized
            key = f"{platform}:{url}"
            if key in seen_socials:
                continue
            seen_socials.add(key)
            socials.append((platform, url, page_url, 0.75))

    return emails, socials

async def process_place_async(session: aiohttp.ClientSession, place_id: int, website: str):
    log(f"[enrich-async] id={place_id} url={website}")
    emails, socials = await scrape_contacts_async(session, website)
    return place_id, emails, socials

async def enrich_places_async(conn: sqlite3.Connection, settings: Settings, limit: int = 50) -> int:
    import aiosqlite
    from datetime import datetime, timedelta, timezone

    cutoff = datetime.now(timezone.utc) - timedelta(days=settings.enrichment_retry_days)
    
    # Get places needing enrichment
    cursor = conn.execute(
        """
        SELECT id, website FROM places
        WHERE website IS NOT NULL
          AND (last_enrichment IS NULL OR last_enrichment <= ?)
        LIMIT ?
        """,
        (cutoff.isoformat(), limit),
    )
    rows = cursor.fetchall()
    if not rows:
        return 0

    async with aiohttp.ClientSession(headers={"User-Agent": "AIES-Bot/1.0"}) as session:
        tasks = [process_place_async(session, row["id"], row["website"]) for row in rows]
        results = await asyncio.gather(*tasks)

    enriched_count = 0
    now = utc_now()
    
    # Batch update database
    for place_id, emails, socials in results:
        for email, source, confidence in emails:
            conn.execute(
                """
                INSERT OR IGNORE INTO place_contacts (place_id, email, source, confidence, found_at)
                VALUES (?, ?, ?, ?, ?)
                """,
                (place_id, email, source, confidence, now),
            )
        for platform, url, source, confidence in socials:
            conn.execute(
                """
                INSERT OR IGNORE INTO place_socials (place_id, platform, url, source, confidence, found_at)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (place_id, platform, url, source, confidence, now),
            )
        conn.execute(
            "UPDATE places SET last_enrichment = ? WHERE id = ?",
            (now, place_id),
        )
        enriched_count += 1
    
    conn.commit()
    return enriched_count
