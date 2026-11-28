"""
Configuración de fixtures de pruebas con pytest y FastAPI TestClient.
"""

import pytest
import sys
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))

from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.database import Base, get_db
from app.models import UsuarioAdmin, UsuarioComunidad, InteraccionComunidad
from app.security import hash_password
from main import app

# Base de datos SQLite en memoria aislada para pruebas
SQLALCHEMY_TEST_DATABASE_URL = "sqlite:///:memory:"

test_engine = create_engine(
    SQLALCHEMY_TEST_DATABASE_URL,
    connect_args={"check_same_thread": False},
    poolclass=StaticPool,
)
TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=test_engine)


@pytest.fixture(scope="session", autouse=True)
def setup_test_db():
    Base.metadata.create_all(bind=test_engine)
    db = TestingSessionLocal()
    try:
        # Sembrar usuario admin para pruebas
        admin = UsuarioAdmin(
            username="admin_test",
            email="admin_test@comunidad.org",
            hashed_password=hash_password("AdminTestPass123!"),
            nombre_completo="Admin de Prueba",
            rol="administrador",
            activo=True,
        )
        db.add(admin)

        # Sembrar datos de prueba de comunidad
        u1 = UsuarioComunidad(
            id_usuario="U_TEST_01",
            alias="PixelTest",
            estatus="en_riesgo",
            interes_principal="arte digital",
            mensajes_30d=5,
            sentimiento_promedio=0.25,
        )
        u2 = UsuarioComunidad(
            id_usuario="U_TEST_02",
            alias="GamerTest",
            estatus="activo",
            interes_principal="videojuegos",
            mensajes_30d=120,
            sentimiento_promedio=0.65,
        )
        db.add_all([u1, u2])

        inter = InteraccionComunidad(
            id_interaccion="I_TEST_01",
            id_usuario="U_TEST_01",
            timestamp="2026-10-20 12:00:00+00:00",
            canal="facebook",
            tipo="comentario",
            texto="Hola comunidad!",
            tema="arte_comisiones",
            sentimiento=0.25,
            idioma="es",
            dispositivo="Android",
            longitud_texto=15,
            reacciones_recibidas=3,
            etiquetas="arte|comunidad",
        )
        db.add(inter)
        db.commit()
    finally:
        db.close()

    yield

    Base.metadata.drop_all(bind=test_engine)


@pytest.fixture
def db_session():
    db = TestingSessionLocal()
    try:
        yield db
    finally:
        db.close()


@pytest.fixture
def client(db_session):
    def override_get_db():
        try:
            yield db_session
        finally:
            pass

    app.dependency_overrides[get_db] = override_get_db
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()
