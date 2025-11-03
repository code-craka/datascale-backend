"""
Test Neon PostgreSQL connection with asyncpg
This will help diagnose connection issues before running the full app
"""
import asyncio
import asyncpg
import os
from dotenv import load_dotenv

# Load environment variables
load_dotenv()

async def test_connection():
    # Get the connection string
    db_url = os.getenv("DATABASE_URL")
    print(f"Testing connection to Neon...")
    print(f"Database URL format: {db_url[:50]}..." if db_url else "No DATABASE_URL found")

    # Parse the SQLAlchemy URL to asyncpg format
    # postgresql+asyncpg://user:pass@host/db?ssl=require
    # asyncpg.connect needs: postgresql://user:pass@host/db?ssl=require

    if db_url and db_url.startswith("postgresql+asyncpg://"):
        # Remove the +asyncpg part for direct asyncpg connection
        asyncpg_url = db_url.replace("postgresql+asyncpg://", "postgresql://")
        print(f"\nConnecting with asyncpg URL format...")
    else:
        print("ERROR: DATABASE_URL not found or wrong format")
        return

    try:
        # Try connecting with asyncpg directly
        conn = await asyncpg.connect(asyncpg_url)
        print("✅ Connection successful!")

        # Test a simple query
        version = await conn.fetchval("SELECT version();")
        print(f"\n✅ PostgreSQL version: {version[:50]}...")

        # Close connection
        await conn.close()
        print("\n✅ All tests passed! Your Neon connection is working.")

    except Exception as e:
        print(f"\n❌ Connection failed!")
        print(f"Error type: {type(e).__name__}")
        print(f"Error message: {str(e)}")
        print("\nTroubleshooting:")
        print("1. Check your DATABASE_URL in .env file")
        print("2. For asyncpg, use: postgresql+asyncpg://user:pass@host/db?ssl=require")
        print("3. Note: asyncpg uses 'ssl=require', NOT 'sslmode=require'")

if __name__ == "__main__":
    asyncio.run(test_connection())
