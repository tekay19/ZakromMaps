from __future__ import annotations

import math
import os
from datetime import datetime, timezone

EARTH_RADIUS_M = 6371000.0


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def log(msg: str):
    timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    worker = os.getenv("AIES_WORKER_NAME")
    prefix = f"[{worker}] " if worker else ""
    formatted = f"[{timestamp}] {prefix}{msg}"
    print(formatted)
    with open("aies.log", "a", encoding="utf-8") as f:
        f.write(formatted + "\n")


def export_to_txt(conn):
    dialect = getattr(conn, "dialect", "sqlite")
    if dialect == "postgres":
        emails_expr = "(SELECT string_agg(email, ',') FROM place_contacts WHERE place_id = p.id) as emails"
        socials_expr = "(SELECT string_agg(url, ',') FROM place_socials WHERE place_id = p.id) as socials"
    else:
        emails_expr = "(SELECT group_concat(email) FROM place_contacts WHERE place_id = p.id) as emails"
        socials_expr = "(SELECT group_concat(url) FROM place_socials WHERE place_id = p.id) as socials"

    cursor = conn.execute(
        f"""
        SELECT p.name, p.address, p.website,
               {emails_expr},
               {socials_expr}
        FROM places p
        """
    )
    rows = cursor.fetchall()
    
    with open("VERITABANI.txt", "w", encoding="utf-8") as f:
        f.write(f"{'İsim':<40} | {'Adres':<60} | {'Website':<50} | {'E-postalar':<40} | {'Sosyal Medya'}\n")
        f.write("-" * 250 + "\n")
        for row in rows:
            name = str(row["name"])[:38]
            address = str(row["address"])[:58]
            website = str(row["website"])[:48]
            emails = str(row["emails"])[:38] if row["emails"] else ""
            socials = str(row["socials"])[:60] if row["socials"] else ""
            f.write(f"{name:<40} | {address:<60} | {website:<50} | {emails:<40} | {socials}\n")


def haversine_m(lat1: float, lng1: float, lat2: float, lng2: float) -> float:
    lat1_rad = math.radians(lat1)
    lat2_rad = math.radians(lat2)
    dlat = math.radians(lat2 - lat1)
    dlng = math.radians(lng2 - lng1)

    a = math.sin(dlat / 2) ** 2 + math.cos(lat1_rad) * math.cos(lat2_rad) * math.sin(dlng / 2) ** 2
    c = 2 * math.atan2(math.sqrt(a), math.sqrt(1 - a))
    return EARTH_RADIUS_M * c


def meters_to_lat_deg(meters: float) -> float:
    return meters / 111_320.0


def meters_to_lng_deg(meters: float, lat: float) -> float:
    return meters / (111_320.0 * math.cos(math.radians(lat)))
