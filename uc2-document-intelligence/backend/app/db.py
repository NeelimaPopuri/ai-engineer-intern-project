from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from .config import settings

engine = create_engine(settings.database_url)
SessionLocal = sessionmaker(bind=engine, expire_on_commit=False)


def init_db() -> None:
    """Create the tables if they do not exist yet. Alembic migrations replace this later."""
    from .models import Base

    Base.metadata.create_all(engine)
