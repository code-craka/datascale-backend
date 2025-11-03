#!/usr/bin/env python3
"""
Script to safely execute all database migrations
"""
import asyncio
import os
from alembic.config import Config
from alembic import command
from dotenv import load_dotenv

# Load environment variables
load_dotenv()

def main():
    """Run database migrations"""
    print("="*80)
    print("🚀 DataScale Backend - Database Migration Script")
    print("="*80)
    print()

    # Get database URL from environment
    db_url = os.getenv("DATABASE_URL")
    if not db_url:
        print("❌ ERROR: DATABASE_URL not found in environment")
        print("Please ensure .env file exists with valid DATABASE_URL")
        return 1

    print(f"📊 Database: {db_url.split('@')[1] if '@' in db_url else 'Unknown'}")
    print(f"🔧 Driver: asyncpg (async PostgreSQL)")
    print()

    # Create Alembic config
    alembic_cfg = Config("alembic.ini")
    alembic_cfg.set_main_option("sqlalchemy.url", db_url)

    try:
        print("📝 Running migrations...")
        print("-" * 80)

        # Run migrations
        command.upgrade(alembic_cfg, "head")

        print()
        print("=" * 80)
        print("✅ All migrations completed successfully!")
        print("=" * 80)
        print()
        print("Next steps:")
        print("1. Start Redis: docker-compose up -d redis")
        print("2. Start FastAPI: ./start.sh")
        print("3. Start Celery worker: celery -A app.workers.celery_app worker --loglevel=info")
        print()

        return 0

    except Exception as e:
        print()
        print("=" * 80)
        print("❌ Migration failed!")
        print("=" * 80)
        print(f"\nError: {str(e)}")
        print()
        print("Troubleshooting:")
        print("1. Check DATABASE_URL in .env file")
        print("2. Verify Neon PostgreSQL is accessible")
        print("3. Run: python test_neon_connection.py")
        print()

        return 1


if __name__ == "__main__":
    exit(main())
