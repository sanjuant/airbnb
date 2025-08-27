"""Database migration utilities and scripts."""

from typing import List

from sqlalchemy import text
from sqlalchemy.orm import Session

from .database import get_database_manager, session_scope
from .models import Base


def create_all_tables() -> None:
    """Create all tables defined in models."""
    db_manager = get_database_manager()
    db_manager.create_tables()
    print("All tables created successfully")


def drop_all_tables() -> None:
    """Drop all tables. Use with extreme caution!"""
    db_manager = get_database_manager()
    db_manager.drop_all_tables()
    print("All tables dropped")


def reset_database() -> None:
    """Drop and recreate all tables. All data will be lost!"""
    print("WARNING: This will delete all data in the database!")
    response = input("Are you sure you want to continue? (yes/no): ")
    if response.lower() == 'yes':
        drop_all_tables()
        create_all_tables()
        print("Database reset completed")
    else:
        print("Database reset cancelled")


def get_table_info() -> dict:
    """Get information about database tables.
    
    Returns
    -------
    dict
        Table information including row counts.
    """
    table_info = {}
    
    with session_scope() as session:
        # Get table names from metadata
        tables = Base.metadata.tables.keys()
        
        for table_name in tables:
            try:
                # Get row count for each table
                result = session.execute(text(f"SELECT COUNT(*) FROM {table_name}"))
                count = result.scalar()
                table_info[table_name] = {"row_count": count}
            except Exception as e:
                table_info[table_name] = {"error": str(e)}
    
    return table_info


def create_indexes() -> None:
    """Create additional indexes for better query performance."""
    
    indexes = [
        "CREATE INDEX IF NOT EXISTS idx_listings_session_id ON listings(session_id)",
        "CREATE INDEX IF NOT EXISTS idx_listings_rating ON listings(rating)",
        "CREATE INDEX IF NOT EXISTS idx_listings_price_amount ON listings(price_amount)",
        "CREATE INDEX IF NOT EXISTS idx_listings_price_min ON listings(price_min)",
        "CREATE INDEX IF NOT EXISTS idx_listings_price_max ON listings(price_max)",
        "CREATE INDEX IF NOT EXISTS idx_listings_guests ON listings(guests)",
        "CREATE INDEX IF NOT EXISTS idx_listings_bedrooms ON listings(bedrooms)",
        "CREATE INDEX IF NOT EXISTS idx_listings_guest_favorite ON listings(guest_favorite)",
        "CREATE INDEX IF NOT EXISTS idx_listings_superhost ON listings(superhost)",
        "CREATE INDEX IF NOT EXISTS idx_locations_city ON locations(city)",
        "CREATE INDEX IF NOT EXISTS idx_locations_department ON locations(department)",
        "CREATE INDEX IF NOT EXISTS idx_locations_region ON locations(region)",
        "CREATE INDEX IF NOT EXISTS idx_locations_country ON locations(country)",
        "CREATE INDEX IF NOT EXISTS idx_locations_lat_lng ON locations(latitude, longitude)",
        "CREATE INDEX IF NOT EXISTS idx_images_listing_id ON images(listing_id)",
        "CREATE INDEX IF NOT EXISTS idx_amenities_name ON amenities(name)",
        "CREATE INDEX IF NOT EXISTS idx_scraping_sessions_scraped_at ON scraping_sessions(scraped_at)"
    ]
    
    with session_scope() as session:
        for index_sql in indexes:
            try:
                session.execute(text(index_sql))
                print(f"Created index: {index_sql.split('idx_')[1].split(' ')[0]}")
            except Exception as e:
                print(f"Failed to create index: {e}")
        
        print("Index creation completed")


def migrate_add_price_min_max() -> None:
    """Add price_min and price_max columns to existing database.
    
    This migration adds the new price tracking columns and initializes them
    with current price_amount values for existing records.
    """
    with session_scope() as session:
        try:
            # Check if columns already exist
            result = session.execute(text("PRAGMA table_info(listings)"))
            columns = [row[1] for row in result.fetchall()]
            
            if 'price_min' in columns and 'price_max' in columns:
                print("price_min and price_max columns already exist")
                return
            
            # Add the columns if they don't exist
            if 'price_min' not in columns:
                session.execute(text("ALTER TABLE listings ADD COLUMN price_min REAL"))
                print("Added price_min column")
            
            if 'price_max' not in columns:
                session.execute(text("ALTER TABLE listings ADD COLUMN price_max REAL"))
                print("Added price_max column")
            
            session.commit()
            
            # Initialize price_min and price_max with current price_amount values
            result = session.execute(text("""
                UPDATE listings 
                SET price_min = price_amount, price_max = price_amount 
                WHERE price_amount IS NOT NULL 
                AND (price_min IS NULL OR price_max IS NULL)
            """))
            rows_updated = result.rowcount
            
            session.commit()
            print(f"Initialized price_min and price_max for {rows_updated} existing listings")
            
        except Exception as e:
            session.rollback()
            print(f"Migration failed: {e}")
            raise


def vacuum_and_analyze() -> None:
    """Optimize database performance."""
    db_manager = get_database_manager()
    
    with db_manager.engine.connect() as conn:
        print("Running VACUUM...")
        conn.execute(text("VACUUM"))
        
        print("Running ANALYZE...")
        conn.execute(text("ANALYZE"))
        
        print("Database optimization completed")


def get_database_statistics() -> dict:
    """Get comprehensive database statistics.
    
    Returns
    -------
    dict
        Database statistics including table sizes, indexes, etc.
    """
    stats = {}
    
    with session_scope() as session:
        try:
            # Database file size
            result = session.execute(text("PRAGMA page_count"))
            page_count = result.scalar()
            result = session.execute(text("PRAGMA page_size"))
            page_size = result.scalar()
            
            stats["database_size_bytes"] = page_count * page_size if page_count and page_size else 0
            
            # Table information
            stats["tables"] = get_table_info()
            
            # Index information
            result = session.execute(text("PRAGMA index_list('listings')"))
            indexes = result.fetchall()
            stats["indexes_count"] = len(indexes)
            
            # Foreign key info
            result = session.execute(text("PRAGMA foreign_key_check"))
            fk_violations = result.fetchall()
            stats["foreign_key_violations"] = len(fk_violations)
            
        except Exception as e:
            stats["error"] = str(e)
    
    return stats


def export_data_summary() -> dict:
    """Export a summary of all data in the database.
    
    Returns
    -------
    dict
        Summary of all scraped data.
    """
    summary = {
        "scraping_sessions": 0,
        "total_listings": 0,
        "locations_with_coordinates": 0,
        "total_images": 0,
        "unique_amenities": 0,
        "top_cities": [],
        "top_amenities": [],
        "price_range": {"min": None, "max": None, "avg": None},
        "historical_price_range": {"absolute_min": None, "absolute_max": None, "avg_range": None},
        "rating_range": {"min": None, "max": None, "avg": None}
    }
    
    with session_scope() as session:
        try:
            # Basic counts
            result = session.execute(text("SELECT COUNT(*) FROM scraping_sessions"))
            summary["scraping_sessions"] = result.scalar() or 0
            
            result = session.execute(text("SELECT COUNT(*) FROM listings"))
            summary["total_listings"] = result.scalar() or 0
            
            result = session.execute(text("SELECT COUNT(*) FROM locations WHERE latitude IS NOT NULL AND longitude IS NOT NULL"))
            summary["locations_with_coordinates"] = result.scalar() or 0
            
            result = session.execute(text("SELECT COUNT(*) FROM images"))
            summary["total_images"] = result.scalar() or 0
            
            result = session.execute(text("SELECT COUNT(*) FROM amenities"))
            summary["unique_amenities"] = result.scalar() or 0
            
            # Top cities
            result = session.execute(text("""
                SELECT city, COUNT(*) as count 
                FROM locations 
                WHERE city IS NOT NULL 
                GROUP BY city 
                ORDER BY count DESC 
                LIMIT 10
            """))
            summary["top_cities"] = [{"city": row[0], "count": row[1]} for row in result.fetchall()]
            
            # Top amenities
            result = session.execute(text("""
                SELECT a.name, COUNT(*) as count
                FROM amenities a
                JOIN listing_amenities la ON a.id = la.amenity_id
                GROUP BY a.id, a.name
                ORDER BY count DESC
                LIMIT 10
            """))
            summary["top_amenities"] = [{"amenity": row[0], "count": row[1]} for row in result.fetchall()]
            
            # Price statistics (current prices)
            result = session.execute(text("""
                SELECT MIN(price_amount), MAX(price_amount), AVG(price_amount)
                FROM listings 
                WHERE price_amount IS NOT NULL
            """))
            price_stats = result.fetchone()
            if price_stats:
                summary["price_range"] = {
                    "min": price_stats[0],
                    "max": price_stats[1], 
                    "avg": round(price_stats[2], 2) if price_stats[2] else None
                }
            
            # Price min/max statistics (historical tracking)
            result = session.execute(text("""
                SELECT MIN(price_min), MAX(price_max), AVG((price_min + price_max) / 2)
                FROM listings 
                WHERE price_min IS NOT NULL AND price_max IS NOT NULL
            """))
            price_minmax_stats = result.fetchone()
            if price_minmax_stats:
                summary["historical_price_range"] = {
                    "absolute_min": price_minmax_stats[0],
                    "absolute_max": price_minmax_stats[1],
                    "avg_range": round(price_minmax_stats[2], 2) if price_minmax_stats[2] else None
                }
            
            # Rating statistics
            result = session.execute(text("""
                SELECT MIN(rating), MAX(rating), AVG(rating)
                FROM listings 
                WHERE rating IS NOT NULL
            """))
            rating_stats = result.fetchone()
            if rating_stats:
                summary["rating_range"] = {
                    "min": rating_stats[0],
                    "max": rating_stats[1],
                    "avg": round(rating_stats[2], 2) if rating_stats[2] else None
                }
            
        except Exception as e:
            summary["error"] = str(e)
    
    return summary


if __name__ == "__main__":
    """Command line interface for migration operations."""
    import sys
    
    if len(sys.argv) < 2:
        print("Usage: python migrations.py [command]")
        print("Commands:")
        print("  create_tables - Create all tables")
        print("  drop_tables - Drop all tables")
        print("  reset - Reset database (drop and recreate)")
        print("  info - Show table information")
        print("  indexes - Create performance indexes")
        print("  migrate_prices - Add price_min and price_max columns")
        print("  optimize - Vacuum and analyze database")
        print("  stats - Show database statistics")
        print("  summary - Show data summary")
        sys.exit(1)
    
    command = sys.argv[1].lower()
    
    try:
        # Initialize database first
        from .database import initialize_database
        initialize_database()
        
        if command == "create_tables":
            create_all_tables()
        elif command == "drop_tables":
            drop_all_tables()
        elif command == "reset":
            reset_database()
        elif command == "info":
            info = get_table_info()
            for table, data in info.items():
                print(f"{table}: {data}")
        elif command == "indexes":
            create_indexes()
        elif command == "migrate_prices":
            migrate_add_price_min_max()
        elif command == "optimize":
            vacuum_and_analyze()
        elif command == "stats":
            stats = get_database_statistics()
            for key, value in stats.items():
                print(f"{key}: {value}")
        elif command == "summary":
            summary = export_data_summary()
            for key, value in summary.items():
                print(f"{key}: {value}")
        else:
            print(f"Unknown command: {command}")
            sys.exit(1)
            
    except Exception as e:
        print(f"Error: {e}")
        sys.exit(1)