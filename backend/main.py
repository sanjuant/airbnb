import os
import sqlite3
from contextlib import closing
from typing import List, Optional, Literal

from fastapi import FastAPI, Query, HTTPException
from fastapi.middleware.cors import CORSMiddleware

DB_PATH = os.getenv("DB_PATH", os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "airbnb_data.db")))

app = FastAPI(title="Airbnb Listings API")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# --- Utilitaires ---

def get_conn():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn

SORT_MAP = {
    "price_asc": "l.price_amount ASC",
    "price_desc": "l.price_amount DESC",
    "rating_desc": "l.rating DESC NULLS LAST",
    "reviews_desc": "l.reviews_count DESC NULLS LAST",
    "beds_desc": "l.beds DESC NULLS LAST",
    "bedrooms_desc": "l.bedrooms DESC NULLS LAST",
    "guests_desc": "l.guests DESC NULLS LAST",
    "title_asc": "l.title COLLATE NOCASE ASC",
}

# SQLite n'a pas NULLS LAST natif; on simule avec IS NULL
for k, sql in list(SORT_MAP.items()):
    if "NULLS LAST" in sql:
        field = sql.split()[0].replace("l.", "")
        direction = sql.split()[1]
        SORT_MAP[k] = f"(l.{field} IS NULL), l.{field} {direction}"

# --- Schéma attendu (rappel) ---
# tables: listings(l.*), locations(loc.*), images(img.*)
# On récupère 1 image de couverture par listing (order_index minimal)

LISTING_SELECT = """
SELECT
  l.id,
  l.title,
  l.url,
  l.price_amount,
  l.price_currency,
  l.price_per,
  l.rating,
  l.reviews_count,
  l.guests,
  l.bedrooms,
  l.beds,
  l.bathrooms,
  l.guest_favorite,
  l.superhost,
  loc.city,
  loc.department,
  loc.region,
  loc.country,
  loc.full_address,
  loc.latitude,
  loc.longitude,
  (
    SELECT img.url FROM images AS img
    WHERE img.listing_id = l.id
    ORDER BY img.order_index ASC, img.id ASC
    LIMIT 1
  ) AS image_url
FROM listings AS l
LEFT JOIN locations AS loc ON loc.listing_id = l.id
"""

@app.get("/api/listings")
def list_listings(
        q: Optional[str] = Query(default=None, description="Recherche plein texte sur title / city / region"),
        city: Optional[str] = None,
        region: Optional[str] = None,
        min_beds: Optional[int] = None,
        min_bedrooms: Optional[int] = None,
        min_guests: Optional[int] = None,
        max_price: Optional[float] = None,
        guest_favorite: Optional[bool] = None,
        superhost: Optional[bool] = None,
        sort: Literal[
            "price_asc","price_desc","rating_desc","reviews_desc",
            "beds_desc","bedrooms_desc","guests_desc","title_asc"
        ] = "price_asc",
        limit: int = Query(30, ge=1, le=100),
        offset: int = Query(0, ge=0),
):
    where = []
    params: List = []

    if q:
        where.append("(l.title LIKE ? OR loc.city LIKE ? OR loc.region LIKE ?)")
        like = f"%{q}%"
        params += [like, like, like]
    if city:
        where.append("loc.city = ?")
        params.append(city)
    if region:
        where.append("loc.region = ?")
        params.append(region)
    if min_beds is not None:
        where.append("l.beds >= ?")
        params.append(min_beds)
    if min_bedrooms is not None:
        where.append("l.bedrooms >= ?")
        params.append(min_bedrooms)
    if min_guests is not None:
        where.append("l.guests >= ?")
        params.append(min_guests)
    if max_price is not None:
        where.append("l.price_amount <= ?")
        params.append(max_price)
    if guest_favorite is not None:
        where.append("l.guest_favorite = ?")
        params.append(1 if guest_favorite else 0)
    if superhost is not None:
        where.append("l.superhost = ?")
        params.append(1 if superhost else 0)

    order_clause = SORT_MAP.get(sort, SORT_MAP["price_asc"])  # garde-fou

    sql = LISTING_SELECT
    if where:
        sql += "\nWHERE " + " AND ".join(where)
    sql += f"\nORDER BY {order_clause}\nLIMIT ? OFFSET ?"
    params += [limit, offset]

    with closing(get_conn()) as conn:
        rows = conn.execute(sql, params).fetchall()
        total = conn.execute(
            "SELECT COUNT(*) AS c FROM listings AS l LEFT JOIN locations AS loc ON loc.listing_id=l.id "
            + (" WHERE " + " AND ".join(where) if where else ""),
            params[:-2] if where else [],
            ).fetchone()[0]

    data = [dict(r) for r in rows]
    return {"total": total, "items": data}

@app.get("/api/listings/{listing_id}")
def get_listing(listing_id: str):
    with closing(get_conn()) as conn:
        row = conn.execute(LISTING_SELECT + "\nWHERE l.id = ?\nLIMIT 1", (listing_id,)).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Listing not found")
        images = conn.execute(
            "SELECT id, url, order_index FROM images WHERE listing_id = ? ORDER BY order_index ASC, id ASC",
            (listing_id,),
        ).fetchall()
    item = dict(row)
    item["images"] = [dict(i) for i in images]
    return item

@app.get("/api/geo")
def geo_points(
        region: Optional[str] = None,
        limit: int = Query(500, ge=1, le=5000)
):
    """Renvoie uniquement les points (id, title, price, lat/lng, image_url) pour la carte."""
    where = []
    params: List = []
    if region:
        where.append("loc.region = ?")
        params.append(region)
    sql = (
            "SELECT l.id, l.title, l.url, l.price_amount, loc.latitude AS lat, loc.longitude AS lng, "
            "(SELECT url FROM images WHERE listing_id=l.id ORDER BY order_index ASC, id ASC LIMIT 1) AS image_url "
            "FROM listings l LEFT JOIN locations loc ON loc.listing_id=l.id "
            + (" WHERE " + " AND ".join(where) if where else "")
            + " ORDER BY l.price_amount ASC LIMIT ?"
    )
    params.append(limit)
    with closing(get_conn()) as conn:
        rows = conn.execute(sql, params).fetchall()
    return {"items": [dict(r) for r in rows]}