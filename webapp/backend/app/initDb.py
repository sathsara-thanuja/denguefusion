"""
One-time set-up:  python -m app.initDb
  1. creates the database DB_NAME (if it does not exist) using the DB_* values in .env
  2. CREATE EXTENSION postgis
  3. creates the tables
  4. asks for an admin and a PHI account (skipped if users already exist)
Safe to run again: nothing that exists is changed.  --reset drops all app tables first (asks to confirm).
"""
import argparse
import getpass

from sqlalchemy import create_engine, select, text
from sqlalchemy.exc import OperationalError, ProgrammingError

from app.db import Base, SessionLocal, dbUrl, engine
from app.settings import settings
from app import models  # noqa: F401  (registers the tables)
from app.models import User
from app.security import hashPassword


def createDatabase():
    admin = create_engine(dbUrl("postgres"), isolation_level="AUTOCOMMIT")
    try:
        with admin.connect() as c:
            exists = c.scalar(text("SELECT 1 FROM pg_database WHERE datname = :n"), {"n": settings.dbName})
            if not exists:
                c.execute(text(f'CREATE DATABASE "{settings.dbName}" ENCODING \'UTF8\''))
                print(f"Created database {settings.dbName}")
            else:
                print(f"Database {settings.dbName} already exists")
    except OperationalError as e:
        raise SystemExit(f"Cannot connect to PostgreSQL at {settings.dbHost}:{settings.dbPort} as {settings.dbUser}.\n"
                         f"Check DB_* in .env and that the PostgreSQL service is running.\n{e.orig}")
    finally:
        admin.dispose()


def enablePostgis():
    try:
        with engine.begin() as c:
            c.execute(text("CREATE EXTENSION IF NOT EXISTS postgis"))
            print("PostGIS", c.scalar(text("SELECT postgis_version()")))
    except (OperationalError, ProgrammingError) as e:
        raise SystemExit("PostGIS is not installed for this PostgreSQL. On Windows: Start menu -> Application "
                         "Stack Builder -> your PostgreSQL -> Spatial Extensions -> PostGIS, then run this again.\n"
                         f"{e.orig}")


def askUser(db, role, default):
    name = input(f"{role} username [{default}]: ").strip() or default
    while True:
        pw = getpass.getpass(f"password for {name} (min 6 characters): ")
        if len(pw) >= 6 and pw == getpass.getpass("again: "):
            break
        print("too short or not the same, try again")
    full = input(f"full name for {name} (optional): ").strip()
    db.add(User(username=name, fullName=full, role=role, passwordHash=hashPassword(pw)))
    print(f"created {role} user {name}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--reset", action="store_true", help="drop all app tables first (deletes all data)")
    ap.add_argument("--noUsers", action="store_true", help="do not ask for admin / PHI accounts")
    args = ap.parse_args()
    createDatabase()
    enablePostgis()
    if args.reset:
        if input(f"Delete ALL DengueFusion data in {settings.dbName}? type yes: ").strip() != "yes":
            raise SystemExit("not reset")
        Base.metadata.drop_all(engine)
        print("dropped app tables")
    Base.metadata.create_all(engine)
    print("tables ready:", ", ".join(sorted(Base.metadata.tables)))
    if args.noUsers:
        return
    with SessionLocal() as db:
        if db.scalar(select(User.id).limit(1)) is None:
            askUser(db, "admin", "admin")
            askUser(db, "phi", "phi1")
            db.commit()
        else:
            print("users already exist (add more from the Admin screen)")


if __name__ == "__main__":
    main()
