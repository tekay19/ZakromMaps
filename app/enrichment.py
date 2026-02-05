from __future__ import annotations

import os
import re
import sqlite3
from datetime import datetime, timedelta, timezone
from html.parser import HTMLParser
from typing import Dict, Iterable, List, Optional, Set, Tuple
from urllib.parse import urljoin, urlparse
from urllib.request import urlopen

from .config import Settings
from .utils import log, utc_now

EMAIL_REGEX = re.compile(r"[A-Z0-9._%+-]+@[A-Z0-9.-]+\.[A-Z]{2,}", re.IGNORECASE)
SOCIAL_DOMAINS = {
    "instagram.com": "instagram",
    "facebook.com": "facebook",
    "linkedin.com": "linkedin",
    "tiktok.com": "tiktok",
    "twitter.com": "twitter",
    "x.com": "twitter",
}


class LinkParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.links: List[str] = []
        self.text_chunks: List[str] = []

    def handle_starttag(self, tag: str, attrs: List[Tuple[str, Optional[str]]]) -> None:
        if tag != "a":
            return
        for key, value in attrs:
            if key == "href" and value:
                self.links.append(value)

    def handle_data(self, data: str) -> None:
        if data:
            self.text_chunks.append(data)


def fetch_html(url: str, timeout: int = 6) -> Optional[str]:
    try:
        with urlopen(url, timeout=timeout) as response:
            return response.read().decode("utf-8", errors="ignore")
    except Exception:
        return None


def candidate_pages(base_url: str) -> List[str]:
    parsed = urlparse(base_url)
    if not parsed.scheme:
        return []

    if parsed.scheme == "file":
        base_path = parsed.path
        directory = os.path.dirname(base_path)
        pages = [base_url]
        for filename in ["contact.html", "kontakt.html", "about.html", "impressum.html"]:
            pages.append(f"file://{os.path.join(directory, filename)}")
        return pages

    suffixes = ["/contact", "/kontakt", "/about", "/impressum"]
    pages = [base_url]
    for suffix in suffixes:
        pages.append(urljoin(base_url.rstrip("/") + "/", suffix.lstrip("/")))
    return pages


def extract_emails(html: str) -> Set[str]:
    return set(EMAIL_REGEX.findall(html))


def extract_links(html: str) -> List[str]:
    parser = LinkParser()
    parser.feed(html)
    return parser.links


def normalize_social(url: str) -> Optional[Tuple[str, str]]:
    parsed = urlparse(url)
    host = parsed.netloc.lower().replace("www.", "")
    platform = SOCIAL_DOMAINS.get(host)
    if not platform:
        return None
    return platform, url


def enrich_places(conn: sqlite3.Connection, settings: Settings, limit: int = 50) -> int:
    cutoff = datetime.now(timezone.utc) - timedelta(days=settings.enrichment_retry_days)
    rows = conn.execute(
        """
        SELECT id, website, last_enrichment
        FROM places
        WHERE website IS NOT NULL
          AND (last_enrichment IS NULL OR last_enrichment <= ?)
        LIMIT ?
        """,
        (cutoff.isoformat(), limit),
    ).fetchall()

    enriched = 0
    for row in rows:
        place_id = row["id"]
        website = row["website"]
        if not website:
            continue
        log(f"[enrich] id={place_id} url={website}")
        emails, socials = scrape_contacts(website)
        now = utc_now()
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
        enriched += 1

    conn.commit()
    return enriched


def scrape_contacts(base_url: str) -> Tuple[List[Tuple[str, str, float]], List[Tuple[str, str, str, float]]]:
    emails: List[Tuple[str, str, float]] = []
    socials: List[Tuple[str, str, str, float]] = []
    seen_emails: Set[str] = set()
    seen_socials: Set[str] = set()

    for page_url in candidate_pages(base_url):
        html = fetch_html(page_url)
        if not html:
            continue

        for email in extract_emails(html):
            if email in seen_emails:
                continue
            seen_emails.add(email)
            confidence = 0.9 if "contact" in page_url or "kontakt" in page_url else 0.7
            emails.append((email, page_url, confidence))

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
