from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from app.core.settings import settings

# === Create SQLAlchemy Engine ===
engine = create_engine(
    settings.database_url,
    pool_pre_ping=True,  # Validates connections before using them
    pool_size=5,         # Number of connections to keep open
    max_overflow=10      # Extra connections if pool is full
)

# === Create a configured "Session" class ===
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)

# === Dependency for FastAPI routes ===
def get_db():
    """Dependency for providing DB session in FastAPI routes."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
