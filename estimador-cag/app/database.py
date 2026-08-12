"""Engine y sesión async de SQLAlchemy para Postgres + pgvector (Sesión 08)."""

from collections.abc import AsyncGenerator

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.orm import DeclarativeBase

from app.config import get_settings

_settings = get_settings()

engine = create_async_engine(_settings.database_url, pool_pre_ping=True)

AsyncSessionLocal = async_sessionmaker(engine, expire_on_commit=False)


class Base(DeclarativeBase):
    """Base declarativa compartida por los modelos ORM del proyecto."""


async def get_db_session() -> AsyncGenerator[AsyncSession, None]:
    """Dependencia de FastAPI: una sesión async por request."""
    async with AsyncSessionLocal() as session:
        yield session
