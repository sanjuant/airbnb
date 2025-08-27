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
  l.price_min,
  l.price_max,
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

@app.get("/api/locations/options")
def list_location_options():
    """Récupère toutes les options disponibles pour les filtres géographiques"""
    with closing(get_conn()) as conn:
        # Villes
        cities = conn.execute(
            "SELECT DISTINCT city, COUNT(DISTINCT listing_id) AS count "
            "FROM locations WHERE city IS NOT NULL AND city != '' "
            "GROUP BY city ORDER BY city COLLATE NOCASE ASC"
        ).fetchall()
        
        # Départements  
        departments = conn.execute(
            "SELECT DISTINCT department, COUNT(DISTINCT listing_id) AS count "
            "FROM locations WHERE department IS NOT NULL AND department != '' "
            "GROUP BY department ORDER BY department COLLATE NOCASE ASC"
        ).fetchall()
        
        # Régions
        regions = conn.execute(
            "SELECT DISTINCT region, COUNT(DISTINCT listing_id) AS count "
            "FROM locations WHERE region IS NOT NULL AND region != '' "
            "GROUP BY region ORDER BY region COLLATE NOCASE ASC"
        ).fetchall()
        
        # Pays
        countries = conn.execute(
            "SELECT DISTINCT country, COUNT(DISTINCT listing_id) AS count "
            "FROM locations WHERE country IS NOT NULL AND country != '' "
            "GROUP BY country ORDER BY country COLLATE NOCASE ASC"
        ).fetchall()
    
    return {
        "cities": [{"value": row["city"], "count": row["count"]} for row in cities],
        "departments": [{"value": row["department"], "count": row["count"]} for row in departments], 
        "regions": [{"value": row["region"], "count": row["count"]} for row in regions],
        "countries": [{"value": row["country"], "count": row["count"]} for row in countries]
    }

@app.get("/api/listings")
def list_listings(
        # recherche & localisation
        q: Optional[str] = Query(None, description="Recherche: titre / ville / région / département"),
        city: Optional[str] = Query(None, description="Ville(s) - multiples séparées par des virgules"),
        region: Optional[str] = Query(None, description="Région(s) - multiples séparées par des virgules"),
        department: Optional[str] = Query(None, description="Département(s) - multiples séparés par des virgules"),
        country: Optional[str] = Query(None, description="Pays - multiples séparés par des virgules"),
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
        # filtres de tendance des prix
        price_increased: Optional[bool] = None,
        price_decreased: Optional[bool] = None,
        # amenities
        amenities: Optional[str] = Query(None, description="Liste de noms d'amenities séparés par '||'"),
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
        where.append("(l.title LIKE :q OR loc.city LIKE :q OR loc.region LIKE :q OR loc.department LIKE :q)")
        params["q"] = f"%{q}%"
    
    # Support multiple values for geographical filters (comma-separated)
    if city:
        cities = [c.strip() for c in city.split(",") if c.strip()]
        if cities:
            if len(cities) == 1:
                where.append("loc.city = :city")
                params["city"] = cities[0]
            else:
                placeholders = [f":city_{i}" for i in range(len(cities))]
                where.append(f"loc.city IN ({','.join(placeholders)})")
                for i, c in enumerate(cities):
                    params[f"city_{i}"] = c
                    
    if region:
        regions = [r.strip() for r in region.split(",") if r.strip()]
        if regions:
            if len(regions) == 1:
                where.append("loc.region = :region")
                params["region"] = regions[0]
            else:
                placeholders = [f":region_{i}" for i in range(len(regions))]
                where.append(f"loc.region IN ({','.join(placeholders)})")
                for i, r in enumerate(regions):
                    params[f"region_{i}"] = r
                    
    if department:
        departments = [d.strip() for d in department.split(",") if d.strip()]
        if departments:
            if len(departments) == 1:
                where.append("loc.department = :department")
                params["department"] = departments[0]
            else:
                placeholders = [f":department_{i}" for i in range(len(departments))]
                where.append(f"loc.department IN ({','.join(placeholders)})")
                for i, d in enumerate(departments):
                    params[f"department_{i}"] = d
                    
    if country:
        countries = [c.strip() for c in country.split(",") if c.strip()]
        if countries:
            if len(countries) == 1:
                where.append("loc.country = :country")
                params["country"] = countries[0]
            else:
                placeholders = [f":country_{i}" for i in range(len(countries))]
                where.append(f"loc.country IN ({','.join(placeholders)})")
                for i, c in enumerate(countries):
                    params[f"country_{i}"] = c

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

    # Filtres de tendance des prix
    if price_increased is not None and price_increased:
        where.append("l.price_amount > l.price_min AND l.price_min IS NOT NULL")
    if price_decreased is not None and price_decreased:
        where.append("l.price_amount < l.price_max AND l.price_max IS NOT NULL")

    # Filtre amenities (par noms)
    am_list: List[str] = []
    if amenities:
        am_list = [a.strip() for a in amenities.split("||") if a.strip()]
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
        # Préparer les paramètres pour l'exécution
        named_params = params.copy()
        named_params["limit"] = per_page
        named_params["offset"] = offset
        
        # Construire les paramètres pour les amenities (placeholders ?)
        def build_final_params(sql_stmt: str, base_params: dict) -> (str, dict):
            """Construit les paramètres finaux en remplaçant les placeholders ? par des noms"""
            if not am_list:
                return sql_stmt, base_params
                
            final_params = base_params.copy()
            final_sql = sql_stmt
            
            # Remplacer les placeholders ? par des paramètres nommés
            placeholder_count = sql_stmt.count('?')
            if amenities_mode == "all":
                # Pour mode "all": amenities + count
                for i, amenity in enumerate(am_list):
                    param_name = f"amenity_{i}"
                    final_params[param_name] = amenity
                    final_sql = final_sql.replace('?', f':{param_name}', 1)
                # Le dernier ? est pour le count
                final_params["amenity_count"] = len(am_list)
                final_sql = final_sql.replace('?', ':amenity_count', 1)
            else:
                # Pour mode "any": juste les amenities
                for i, amenity in enumerate(am_list):
                    param_name = f"amenity_{i}"
                    final_params[param_name] = amenity
                    final_sql = final_sql.replace('?', f':{param_name}', 1)
                    
            return final_sql, final_params

        # Exécuter COUNT
        total_sql_final, total_params_final = build_final_params(sql_total, named_params)
        cur_total = conn.execute(total_sql_final, total_params_final)
        total = cur_total.fetchone()[0]

        # Exécuter requête principale
        items_sql_final, items_params_final = build_final_params(sql, named_params)
        
        # Debug: afficher la requête et les paramètres pour comparaison
        print(f"LISTINGS SQL: {items_sql_final}")
        print(f"LISTINGS PARAMS: {items_params_final}")
        
        cur_items = conn.execute(items_sql_final, items_params_final)
        rows = cur_items.fetchall()
        
        print(f"LISTINGS RESULTS: {len(rows)} items found")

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
        # recherche & localisation
        q: Optional[str] = Query(None, description="Recherche: titre / ville / région / département"),
        city: Optional[str] = Query(None, description="Ville(s) - multiples séparées par des virgules"),
        region: Optional[str] = Query(None, description="Région(s) - multiples séparées par des virgules"),
        department: Optional[str] = Query(None, description="Département(s) - multiples séparés par des virgules"),
        country: Optional[str] = Query(None, description="Pays - multiples séparés par des virgules"),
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
        # filtres de tendance des prix
        price_increased: Optional[bool] = None,
        price_decreased: Optional[bool] = None,
        # amenities
        amenities: Optional[str] = Query(None, description="Liste de noms d'amenities séparés par '||'"),
        amenities_mode: Literal["any","all"] = "any",
        # limite
        limit: int = Query(2000, ge=1, le=5000)
):
    where: List[str] = []
    params: Dict[str, Any] = {}

    if q:
        where.append("(l.title LIKE :q OR loc.city LIKE :q OR loc.region LIKE :q OR loc.department LIKE :q)")
        params["q"] = f"%{q}%"
    
    # Support multiple values for geographical filters (comma-separated)
    if city:
        cities = [c.strip() for c in city.split(",") if c.strip()]
        if cities:
            if len(cities) == 1:
                where.append("loc.city = :city")
                params["city"] = cities[0]
            else:
                placeholders = [f":city_{i}" for i in range(len(cities))]
                where.append(f"loc.city IN ({','.join(placeholders)})")
                for i, c in enumerate(cities):
                    params[f"city_{i}"] = c
                    
    if region:
        regions = [r.strip() for r in region.split(",") if r.strip()]
        if regions:
            if len(regions) == 1:
                where.append("loc.region = :region")
                params["region"] = regions[0]
            else:
                placeholders = [f":region_{i}" for i in range(len(regions))]
                where.append(f"loc.region IN ({','.join(placeholders)})")
                for i, r in enumerate(regions):
                    params[f"region_{i}"] = r
                    
    if department:
        departments = [d.strip() for d in department.split(",") if d.strip()]
        if departments:
            if len(departments) == 1:
                where.append("loc.department = :department")
                params["department"] = departments[0]
            else:
                placeholders = [f":department_{i}" for i in range(len(departments))]
                where.append(f"loc.department IN ({','.join(placeholders)})")
                for i, d in enumerate(departments):
                    params[f"department_{i}"] = d
                    
    if country:
        countries = [c.strip() for c in country.split(",") if c.strip()]
        if countries:
            if len(countries) == 1:
                where.append("loc.country = :country")
                params["country"] = countries[0]
            else:
                placeholders = [f":country_{i}" for i in range(len(countries))]
                where.append(f"loc.country IN ({','.join(placeholders)})")
                for i, c in enumerate(countries):
                    params[f"country_{i}"] = c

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

    # Filtres de tendance des prix
    if price_increased is not None and price_increased:
        where.append("l.price_amount > l.price_min AND l.price_min IS NOT NULL")
    if price_decreased is not None and price_decreased:
        where.append("l.price_amount < l.price_max AND l.price_max IS NOT NULL")

    # Filtre amenities (par noms)
    am_list: List[str] = []
    if amenities:
        am_list = [a.strip() for a in amenities.split("||") if a.strip()]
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

    sql = (
        "SELECT l.id, l.title, l.url, l.price_amount, loc.latitude AS lat, loc.longitude AS lng, "
        "(SELECT url FROM images WHERE listing_id=l.id ORDER BY order_index ASC, id ASC LIMIT 1) AS image_url "
        "FROM listings l LEFT JOIN locations loc ON loc.listing_id=l.id"
    )
    
    if where:
        sql += "\nWHERE " + " AND ".join([w for w in where if w])
    
    sql += f"\nORDER BY l.price_amount ASC\nLIMIT :limit"
    params["limit"] = limit
    
    with closing(get_conn()) as conn:
        # Construire les paramètres finaux comme pour l'endpoint listings
        def build_final_params(sql_stmt: str, base_params: dict) -> (str, dict):
            if not am_list:
                return sql_stmt, base_params
                
            final_params = base_params.copy()
            final_sql = sql_stmt
            
            if amenities_mode == "all":
                # Pour mode "all": amenities + count
                for i, amenity in enumerate(am_list):
                    param_name = f"amenity_{i}"
                    final_params[param_name] = amenity
                    final_sql = final_sql.replace('?', f':{param_name}', 1)
                # Le dernier ? est pour le count
                final_params["amenity_count"] = len(am_list)
                final_sql = final_sql.replace('?', ':amenity_count', 1)
            else:
                # Pour mode "any": juste les amenities
                for i, amenity in enumerate(am_list):
                    param_name = f"amenity_{i}"
                    final_params[param_name] = amenity
                    final_sql = final_sql.replace('?', f':{param_name}', 1)
                    
            return final_sql, final_params

        final_sql, final_params = build_final_params(sql, params)
        rows = conn.execute(final_sql, final_params).fetchall()
    
    return {"items": [dict(r) for r in rows]}