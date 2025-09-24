from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker, declarative_base
import os

SYNC_DATABASE_URL = os.getenv("SYNC_DATABASE_URL", "postgresql://postgres:password@postgres:5432/classification_db")

sync_engine = create_engine(SYNC_DATABASE_URL, echo=False)

SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=sync_engine)

Base = declarative_base()

def get_sync_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()

def get_sync_session():
   
    return SessionLocal()

def create_tables():
    Base.metadata.create_all(bind=sync_engine)


def drop_tables():
    Base.metadata.drop_all(bind=sync_engine)