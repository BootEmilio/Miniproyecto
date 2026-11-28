"""
Gestión de la conexión y sesiones de base de datos con SQLAlchemy.
Soporta PostgreSQL en la nube (Neon, Supabase, Render, RDS) y SQLite local para desarrollo.
"""

from typing import Generator
from sqlalchemy import create_engine
from sqlalchemy.orm import declarative_base, sessionmaker, Session
from app.config import settings

# Configuración del motor según el tipo de base de datos
db_url = settings.DATABASE_URL

if db_url.startswith("sqlite"):
    engine = create_engine(
        db_url,
        connect_args={"check_same_thread": False},
    )
else:
    # Opciones de resiliencia para conexiones cloud en PostgreSQL
    engine = create_engine(
        db_url,
        pool_pre_ping=True,      # Detecta conexiones caídas y las reconecta automáticamente
        pool_recycle=300,        # Recicla conexiones cada 5 minutos
        pool_size=10,
        max_overflow=20,
    )

SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
Base = declarative_base()


def get_db() -> Generator[Session, None, None]:
    """
    Dependencia de FastAPI para obtener una sesión de base de datos.
    Garantiza el cierre adecuado de la sesión tras completar la solicitud.
    """
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def test_connection() -> dict:
    """
    Verifica el estado y tipo de la conexión a la base de datos.
    """
    try:
        from sqlalchemy import text
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
        db_type = "PostgreSQL (Cloud)" if "postgres" in db_url else "SQLite"
        return {"status": "ok", "tipo": db_type, "conectado": True}
    except Exception as error:
        return {"status": "error", "mensaje": str(error), "conectado": False}
