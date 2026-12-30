"""SQLAlchemy engine and session. Credentials come from settings (.env)."""
from sqlalchemy import URL, create_engine
from sqlalchemy.orm import DeclarativeBase, sessionmaker

from app.settings import settings


def dbUrl(database=None):
    return URL.create("postgresql+psycopg2", username=settings.dbUser, password=settings.dbPassword,
                      host=settings.dbHost, port=settings.dbPort, database=database or settings.dbName)


engine = create_engine(dbUrl(), pool_pre_ping=True, future=True)
SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)


class Base(DeclarativeBase):
    pass


def getDb():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
