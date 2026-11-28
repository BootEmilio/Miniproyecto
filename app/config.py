"""
Configuración centralizada de variables de entorno y parámetros de la aplicación.
Protege credenciales, claves de firma y cadenas de conexión.
"""

import os
from pathlib import Path
from dotenv import load_dotenv

# Cargar variables de entorno desde el archivo .env
BASE_DIR = Path(__file__).resolve().parent.parent
ENV_PATH = BASE_DIR / ".env"
try:
    from dotenv import load_dotenv
    if ENV_PATH.exists():
        load_dotenv(dotenv_path=ENV_PATH)
    else:
        load_dotenv()
except ImportError:
    pass


class Settings:
    """Configuración inmutable de la aplicación obtenida de variables de entorno."""

    # Entorno
    ENVIRONMENT: str = os.getenv("ENVIRONMENT", "development")
    DEBUG: bool = ENVIRONMENT.lower() == "development"

    # Seguridad y firma JWT
    SECRET_KEY: str = os.getenv(
        "SECRET_KEY",
        "cambiar_esta_clave_secreta_por_una_cadena_aleatoria_de_al_menos_32_bytes_1234567890",
    )
    ALGORITHM: str = os.getenv("ALGORITHM", "HS256")
    ACCESS_TOKEN_EXPIRE_MINUTES: int = int(os.getenv("ACCESS_TOKEN_EXPIRE_MINUTES", "120"))

    # Configuración de Cookie de sesión segura
    COOKIE_NAME: str = os.getenv("COOKIE_NAME", "access_token")
    COOKIE_SECURE: bool = os.getenv("COOKIE_SECURE", "false").lower() == "true"
    COOKIE_SAMESITE: str = "lax"

    # Base de datos: PostgreSQL en la nube o SQLite de desarrollo
    # Soporta DATABASE_URL o POSTGRESQL_URI (para retrocompatibilidad con pipeline.py)
    _raw_db_url: str = os.getenv(
        "DATABASE_URL",
        os.getenv("POSTGRESQL_URI", "sqlite:///./comunidad_virtual.db")
    )

    @property
    def DATABASE_URL(self) -> str:
        """
        Normaliza la cadena de conexión de PostgreSQL para usar el driver psycopg2 de SQLAlchemy
        y corrige el prefijo obsoleto 'postgres://' comúnmente provisto por servicios cloud.
        """
        url = self._raw_db_url
        if url.startswith("postgres://"):
            url = url.replace("postgres://", "postgresql+psycopg2://", 1)
        elif url.startswith("postgresql://") and not url.startswith("postgresql+"):
            url = url.replace("postgresql://", "postgresql+psycopg2://", 1)
        return url

    # Credenciales por defecto para inicialización del usuario administrador
    DEFAULT_ADMIN_EMAIL: str = os.getenv("DEFAULT_ADMIN_EMAIL", "admin@comunidad.org")
    DEFAULT_ADMIN_USERNAME: str = os.getenv("DEFAULT_ADMIN_USERNAME", "admin")
    DEFAULT_ADMIN_PASSWORD: str = os.getenv("DEFAULT_ADMIN_PASSWORD", "AdminSecurePass2026!")
    DEFAULT_ADMIN_NOMBRE: str = os.getenv("DEFAULT_ADMIN_NOMBRE", "Administrador General")

    # Neo4j Aura - Capa analítica GDS (comunidades, PageRank, grafo de relaciones)
    NEO4J_URI: str = os.getenv("NEO4J_URI", "bolt://localhost:7687")
    NEO4J_USER: str = os.getenv("NEO4J_USER", "neo4j")
    NEO4J_PASSWORD: str = os.getenv("NEO4J_PASSWORD", "password")
    NEO4J_DATABASE: str = os.getenv("NEO4J_DATABASE", "neo4j")


settings = Settings()
