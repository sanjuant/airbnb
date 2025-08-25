import os
import sqlite3
from contextlib import closing
from typing import List, Optional, Literal, Dict, Any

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

# --- Utils ---

def get_conn():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn

SORT_FIELDS = {
    "price_amount": "l.price_amount",
    "rating": "l.rating",
    "reviews_count": "l.reviews_count",
    "beds": "l.beds",
    "bedrooms": "l.bedrooms",
    "bathrooms": "l.bathrooms",
    "guests": "l.guests",
    "title": "l.title COLLATE NOCASE",
}

# Sélection de base + cover + pré‑images + amenities agrégées
BASE_SELECT = """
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
    SELECT imgcov.url FROM images AS imgcov
    WHERE imgcov.listing_id = l.id
    ORDER BY imgcov.order_index ASC, imgcov.id ASC
    LIMIT 1
  ) AS image_url,
  (
    SELECT GROUP_CONCAT(img.url, '||') FROM (
      SELECT url FROM images WHERE listing_id = l.id
      ORDER BY order_index ASC, id ASC
      LIMIT :images_preview
    ) AS img
  ) AS image_urls,
  (
    SELECT GROUP_CONCAT(a.name, '||')
    FROM listing_amenities la
    JOIN amenities a ON a.id = la.amenity_id
    WHERE la.listing_id = l.id
  ) AS amenity_names
FROM listings AS l
LEFT JOIN locations AS loc ON loc.listing_id = l.id
"""

# --- Endpoints ---

@app.get("/api/amenities")
def list_amenities():
    sql = (
        "SELECT a.id, a.name, COUNT(DISTINCT la.listing_id) AS listings_count "
        "FROM amenities a LEFT JOIN listing_amenities la ON la.amenity_id=a.id "
        "GROUP BY a.id, a.name ORDER BY a.name COLLATE NOCASE ASC"
    )
    with closing(get_conn()) as conn:
        rows = conn.execute(sql).fetchall()
    return {"items": [dict(r) for r in rows]}

@app.get("/api/listings")
def list_listings(
        # recherche & localisation
        q: Optional[str] = Query(None, description="Recherche: titre / ville / région"),
        city: Optional[str] = None,
        region: Optional[str] = None,
        department: Optional[str] = None,
        country: Optional[str] = None,
        # filtres numériques
        price_min: Optional[float] = None,
        price_max: Optional[float] = None,
        rating_min: Optional[float] = None,
        rating_max: Optional[float] = None,
        reviews_min: Optional[int] = None,
        bedrooms_min: Optional[int] = None,
        beds_min: Optional[int] = None,
        bathrooms_min: Optional[float] = None,
        guests_min: Optional[int] = None,
        # booléens
        guest_favorite: Optional[bool] = None,
        superhost: Optional[bool] = None,
        # amenities
        amenities: Optional[str] = Query(None, description="Liste de noms d'amenities séparés par des virgules"),
        amenities_mode: Literal["any","all"] = "any",
        # tri
        sort_field: Literal[
            "price_amount","rating","reviews_count","beds","bedrooms","bathrooms","guests","title"
        ] = "price_amount",
        sort_dir: Literal["asc","desc"] = "asc",
        # pagination
        page: int = Query(1, ge=1),
        per_page: int = Query(24, ge=1, le=100),
        # images en preview dans la liste
        images_preview: int = Query(5, ge=1, le=12),
):
    where: List[str] = []
    params: Dict[str, Any] = {"images_preview": images_preview}

    if q:
        where.append("(l.title LIKE :q OR loc.city LIKE :q OR loc.region LIKE :q)")
        params["q"] = f"%{q}%"
    if city:
        where.append("loc.city = :city")
        params["city"] = city
    if region:
        where.append("loc.region = :region")
        params["region"] = region
    if department:
        where.append("loc.department = :department")
        params["department"] = department
    if country:
        where.append("loc.country = :country")
        params["country"] = country

    if price_min is not None:
        where.append("l.price_amount >= :price_min")
        params["price_min"] = price_min
    if price_max is not None:
        where.append("l.price_amount <= :price_max")
        params["price_max"] = price_max
    if rating_min is not None:
        where.append("l.rating >= :rating_min")
        params["rating_min"] = rating_min
    if rating_max is not None:
        where.append("l.rating <= :rating_max")
        params["rating_max"] = rating_max
    if reviews_min is not None:
        where.append("l.reviews_count >= :reviews_min")
        params["reviews_min"] = reviews_min
    if bedrooms_min is not None:
        where.append("l.bedrooms >= :bedrooms_min")
        params["bedrooms_min"] = bedrooms_min
    if beds_min is not None:
        where.append("l.beds >= :beds_min")
        params["beds_min"] = beds_min
    if bathrooms_min is not None:
        where.append("l.bathrooms >= :bathrooms_min")
        params["bathrooms_min"] = bathrooms_min
    if guests_min is not None:
        where.append("l.guests >= :guests_min")
        params["guests_min"] = guests_min

    if guest_favorite is not None:
        where.append("l.guest_favorite = :guest_favorite")
        params["guest_favorite"] = 1 if guest_favorite else 0
    if superhost is not None:
        where.append("l.superhost = :superhost")
        params["superhost"] = 1 if superhost else 0

    # Filtre amenities (par noms)
    am_list: List[str] = []
    if amenities:
        am_list = [a.strip() for a in amenities.split(",") if a.strip()]
        if am_list:
            if amenities_mode == "all":
                where.append(
                    "l.id IN ("
                    " SELECT la.listing_id FROM listing_amenities la"
                    " JOIN amenities a ON a.id = la.amenity_id"
                    f" WHERE a.name IN ({','.join(['?']*len(am_list))})"
                    " GROUP BY la.listing_id HAVING COUNT(DISTINCT a.name) = ?"
                    ")"
                )
                params[f"am_all_count"] = len(am_list)
            else:
                where.append(
                    "EXISTS ("
                    " SELECT 1 FROM listing_amenities la"
                    " JOIN amenities a ON a.id = la.amenity_id"
                    " WHERE la.listing_id = l.id"
                    f" AND a.name IN ({','.join(['?']*len(am_list))})"
                    ")"
                )

    order_sql = SORT_FIELDS.get(sort_field, "l.price_amount")
    direction = "ASC" if sort_dir.lower() == "asc" else "DESC"
    # Gestion NULLS LAST (simulée)
    if order_sql.startswith("l.") and sort_field in {"rating","reviews_count","beds","bedrooms","bathrooms","guests"}:
        order_clause = f"({order_sql} IS NULL), {order_sql} {direction}"
    else:
        order_clause = f"{order_sql} {direction}"

    # pagination
    offset = (page - 1) * per_page

    sql = BASE_SELECT
    if where:
        sql += "\nWHERE " + " AND ".join([w for w in where if w])

    sql_total = "SELECT COUNT(*) AS c FROM (" + sql + ") as sub"

    sql += f"\nORDER BY {order_clause}\nLIMIT :limit OFFSET :offset"

    with closing(get_conn()) as conn:
        # Construire la liste des paramètres pour les placeholders ? (amenities)
        flat_params: List[Any] = []
        for key, val in params.items():
            if key != "images_preview":
                pass
        # On utilise execute avec dictionnaire pour les noms + tuple pour IN
        # -> on construit un tuple final : (named params via dict) + (amenities via list)
        named_params = params.copy()
        named_params["limit"] = per_page
        named_params["offset"] = offset

        # Exécuter COUNT d'abord
        cur = conn.execute(sql_total, named_params if not am_list else (*[],))
        # SQLite n'accepte pas l'union dict + list; on reconstruit les requêtes avec execute + parameters

        # Pour simplifier, on reconstruit les requêtes avec `conn.execute` en substituant ? pour amenities sur une copie
        def exec_with_am(sql_stmt: str):
            # Remplace le dernier ? si mode=all pour COUNT len
            values: List[Any] = []
            # ordre: d'abord named params via `:name` → fournis via .execute(sql, named_params)
            # puis placeholders ? (amenities), puis éventuellement le dernier ? pour COUNT si mode=all
            am_vals = am_list[:]
            if amenities and am_list:
                if amenities_mode == "all":
                    am_vals = am_vals + [len(am_list)]
            return conn.execute(sql_stmt, (*am_vals,), named_params) if False else conn.execute(sql_stmt.replace(":images_preview", str(images_preview)), named_params if not am_list else named_params)

        # Comme l’injection de placeholders mixtes (:name + ?) est verbeuse en sqlite3 pur,
        # on fait deux chemins: sans amenities → dict; avec amenities → on fabrique le SQL avec des valeurs bindées

        def build_sql_with_am(sql_stmt: str) -> (str, List[Any]):
            if not am_list:
                return sql_stmt, []
            # On remplace :images_preview par sa valeur puis on utilisera `execute` avec la liste am + named
            stmt = sql_stmt.replace(":images_preview", str(images_preview))
            return stmt, am_list + ([len(am_list)] if amenities_mode == "all" else [])

        # total
        total_sql, total_args = build_sql_with_am(sql_total)
        if total_args:
            cur_total = conn.execute(total_sql, total_args)
            total = cur_total.fetchone()[0]
        else:
            cur_total = conn.execute(total_sql, named_params)
            total = cur_total.fetchone()[0]

        # items
        items_sql, items_args = build_sql_with_am(sql)
        if items_args:
            cur_items = conn.execute(items_sql, items_args + [])
        else:
            cur_items = conn.execute(items_sql, named_params)
        rows = cur_items.fetchall()

    data = []
    for r in rows:
        item = dict(r)
        # images en liste
        imgs = []
        if item.get("image_urls"):
            imgs = [u for u in str(item["image_urls"]).split("||") if u]
        elif item.get("image_url"):
            imgs = [item["image_url"]]
        item["images"] = imgs
        item.pop("image_urls", None)
        # amenities en liste
        ams = []
        if item.get("amenity_names"):
            ams = [a for a in str(item["amenity_names"]).split("||") if a]
        item["amenities"] = ams
        item.pop("amenity_names", None)
        data.append(item)

    return {"total": total, "items": data, "page": page, "per_page": per_page}

@app.get("/api/listings/{listing_id}")
def get_listing(listing_id: str):
    with closing(get_conn()) as conn:
        row = conn.execute(BASE_SELECT + "\nWHERE l.id = :id\nLIMIT 1", {"id": listing_id, "images_preview": 50}).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Listing not found")
        images = conn.execute(
            "SELECT id, url, order_index FROM images WHERE listing_id = ? ORDER BY order_index ASC, id ASC",
            (listing_id,),
        ).fetchall()
        amenities = conn.execute(
            "SELECT a.id, a.name FROM listing_amenities la JOIN amenities a ON a.id=la.amenity_id WHERE la.listing_id=? ORDER BY a.name COLLATE NOCASE",
            (listing_id,),
        ).fetchall()
    item = dict(row)
    # images (complet)
    item["images"] = [dict(i) for i in images] or ([{"url": item.get("image_url"), "order_index": 0}] if item.get("image_url") else [])
    # amenities
    item["amenities"] = [i["name"] for i in amenities]
    return item

@app.get("/api/geo")
def geo_points(
        region: Optional[str] = None,
        price_max: Optional[float] = None,
        rating_min: Optional[float] = None,
        limit: int = Query(800, ge=1, le=5000)
):
    where = []
    params: List = []
    if region:
        where.append("loc.region = ?")
        params.append(region)
    if price_max is not None:
        where.append("l.price_amount <= ?")
        params.append(price_max)
    if rating_min is not None:
        where.append("l.rating >= ?")
        params.append(rating_min)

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