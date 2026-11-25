"""Database engine, scoped session and model registry."""

import os

from sqlalchemy import create_engine
from sqlalchemy.orm import DeclarativeBase, scoped_session, sessionmaker

from config import Config


class Base(DeclarativeBase):
    """Declarative base shared by all models."""


engine = None

# One session per thread; removed at the end of each request.
db_session = scoped_session(sessionmaker(autoflush=False, expire_on_commit=False))


DEFAULT_CATEGORIES = [
    "Education",
    "Programming",
    "Mathematics",
    "Technology",
    "Personal Development",
    "Physical Activity",
    "Other",
]


def init_db(database_uri=None):
    """Create (or bind) the database and ensure default data exists."""
    global engine

    uri = database_uri or Config.DATABASE_URI
    # Accept plain file paths as a convenience (e.g. "actionlog.db").
    if "://" not in uri:
        path = os.path.abspath(uri).replace("\\", "/")
        uri = f"sqlite:///{path}"
    connect_args = {}
    if uri.startswith("sqlite"):
        # Flask serves requests in multiple threads.
        connect_args["check_same_thread"] = False

    db_session.remove()
    engine = create_engine(uri, connect_args=connect_args)

    if uri.startswith("sqlite"):
        # Enforce foreign keys (SQLite ignores them unless asked).
        from sqlalchemy import event

        @event.listens_for(engine, "connect")
        def _set_sqlite_pragma(dbapi_connection, _record):
            cursor = dbapi_connection.cursor()
            cursor.execute("PRAGMA foreign_keys=ON")
            cursor.close()

    db_session.configure(bind=engine)

    # Import models so they are registered on Base.metadata.
    from models.habit import Category, Habit  # noqa: F401
    from models.habit_record import HabitRecord  # noqa: F401

    Base.metadata.create_all(engine)
    _seed_categories()
    return engine


def _seed_categories():
    """Make sure the default categories exist."""
    from models.habit import Category

    for name in DEFAULT_CATEGORIES:
        exists = db_session.query(Category).filter_by(name=name).first()
        if not exists:
            db_session.add(Category(name=name))
    db_session.commit()
