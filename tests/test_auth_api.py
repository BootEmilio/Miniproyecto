"""
Pruebas de integración para los endpoints REST de autenticación y sesiones.
"""

from app.config import settings


def test_login_successful(client):
    """Prueba inicio de sesión exitoso con credenciales válidas."""
    response = client.post(
        "/api/auth/login",
        json={
            "username_or_email": "admin_test",
            "password": "AdminTestPass123!",
        },
    )
    assert response.status_code == 200
    data = response.json()
    assert "access_token" in data
    assert data["token_type"] == "bearer"
    assert data["user"]["username"] == "admin_test"
    assert data["user"]["email"] == "admin_test@comunidad.org"

    # Verificar que se configuró la cookie de sesión HTTP-only
    cookies = response.cookies
    assert settings.COOKIE_NAME in cookies


def test_login_with_email_successful(client):
    """Prueba inicio de sesión con correo electrónico en lugar de nombre de usuario."""
    response = client.post(
        "/api/auth/login",
        json={
            "username_or_email": "admin_test@comunidad.org",
            "password": "AdminTestPass123!",
        },
    )
    assert response.status_code == 200
    data = response.json()
    assert data["user"]["username"] == "admin_test"


def test_login_invalid_password(client):
    """Prueba rechazo ante contraseña incorrecta (401)."""
    response = client.post(
        "/api/auth/login",
        json={
            "username_or_email": "admin_test",
            "password": "PasswordIncorrecta999!",
        },
    )
    assert response.status_code == 401
    assert "detail" in response.json()


def test_login_nonexistent_user(client):
    """Prueba rechazo ante usuario que no existe en base de datos (401)."""
    response = client.post(
        "/api/auth/login",
        json={
            "username_or_email": "usuario_fantasma",
            "password": "PasswordRandom123!",
        },
    )
    assert response.status_code == 401


def test_protected_me_endpoint_without_auth(client):
    """Prueba protección de endpoint REST /api/auth/me sin token (401)."""
    response = client.get("/api/auth/me")
    assert response.status_code == 401


def test_protected_me_endpoint_with_bearer_token(client):
    """Prueba acceso a /api/auth/me usando encabezado Bearer."""
    login_resp = client.post(
        "/api/auth/login",
        json={
            "username_or_email": "admin_test",
            "password": "AdminTestPass123!",
        },
    )
    token = login_resp.json()["access_token"]

    response = client.get(
        "/api/auth/me",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert response.status_code == 200
    data = response.json()
    assert data["username"] == "admin_test"
    assert "hashed_password" not in data  # Nunca exponer hash ni contraseña


def test_logout_endpoint(client):
    """Prueba cierre de sesión eliminando la cookie de sesión."""
    # 1. Login
    login_resp = client.post(
        "/api/auth/login",
        json={
            "username_or_email": "admin_test",
            "password": "AdminTestPass123!",
        },
    )
    assert login_resp.status_code == 200

    # 2. Logout
    logout_resp = client.post("/api/auth/logout")
    assert logout_resp.status_code == 200
    assert logout_resp.json()["mensaje"] == "Sesión cerrada correctamente."


def test_create_user_by_admin(client):
    """Prueba creación de nuevo usuario autorizado por parte de un administrador."""
    # Obtener token de admin
    login_resp = client.post(
        "/api/auth/login",
        json={
            "username_or_email": "admin_test",
            "password": "AdminTestPass123!",
        },
    )
    token = login_resp.json()["access_token"]

    # Crear nuevo usuario moderador
    new_user_data = {
        "username": "moderador_nuevo",
        "email": "moderador@comunidad.org",
        "password": "ModPassword2026!",
        "nombre_completo": "Moderador de Comunidad",
        "rol": "moderador",
    }
    create_resp = client.post(
        "/api/auth/users",
        json=new_user_data,
        headers={"Authorization": f"Bearer {token}"},
    )
    assert create_resp.status_code == 201
    created_user = create_resp.json()
    assert created_user["username"] == "moderador_nuevo"

    # Verificar que el nuevo usuario puede iniciar sesión
    mod_login_resp = client.post(
        "/api/auth/login",
        json={
            "username_or_email": "moderador_nuevo",
            "password": "ModPassword2026!",
        },
    )
    assert mod_login_resp.status_code == 200
    assert mod_login_resp.json()["user"]["rol"] == "moderador"
