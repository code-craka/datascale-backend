from sqlalchemy.ext.declarative import declarative_base

Base = declarative_base()

# Note: Model imports moved to alembic/env.py to avoid circular imports
# Models will be imported there for Alembic migration detection
