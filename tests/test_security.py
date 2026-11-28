"""
Pruebas unitarias para las funciones criptográficas y de seguridad (Bcrypt y JWT).
"""

import pytest
from datetime import timedelta
from app.security import (
    hash_password,
    verify_password,
    create_access_token,
    decode_access_token,
)


def test_password_hashing():
    raw_password = "MiPasswordSeguro!2026"
    hashed = hash_password(raw_password)

    # La contraseña nunca debe ser igual al texto plano
    assert hashed != raw_password
    # Formato estándar de bcrypt ($2b$...)
    assert hashed.startswith("$2b$")

    # Verificación correcta
    assert verify_password(raw_password, hashed) is True
    # Contraseña incorrecta rechazada
    assert verify_password("PasswordErroneo123", hashed) is False
    assert verify_password("", hashed) is False


def test_password_different_salts():
    raw = "MismaContraseña123"
    hash1 = hash_password(raw)
    hash2 = hash_password(raw)

    # Cada hash debe poseer una sal aleatoria diferente
    assert hash1 != hash2
    # Ambos hashes deben verificar correctamente
    assert verify_password(raw, hash1) is True
    assert verify_password(raw, hash2) is True


def test_jwt_token_creation_and_decoding():
    payload = {"sub": "admin_test", "email": "admin@comunidad.org", "rol": "administrador"}
    token = create_access_token(payload)

    assert isinstance(token, str)
    assert len(token.split(".")) == 3  # Header.Payload.Signature

    decoded = decode_access_token(token)
    assert decoded is not None
    assert decoded["sub"] == "admin_test"
    assert decoded["email"] == "admin@comunidad.org"
    assert decoded["rol"] == "administrador"
    assert "exp" in decoded
    assert "iat" in decoded


def test_jwt_expired_token():
    payload = {"sub": "usuario_expirado"}
    # Token con expiración negativa (-1 segundo)
    token = create_access_token(payload, expires_delta=timedelta(seconds=-1))
    decoded = decode_access_token(token)
    assert decoded is None


def test_jwt_invalid_token():
    assert decode_access_token("token_totalmente_invalido.123.456") is None
    assert decode_access_token("") is None
