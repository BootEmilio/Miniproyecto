"""
Dependencias de FastAPI para inyección de dependencias y control de autenticación/autorización.
Protege las rutas del dashboard y valida la autenticación en los endpoints REST.
"""

from typing import Optional
from fastapi import Depends, HTTPException, Request, status
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from sqlalchemy.orm import Session
from app.config import settings
from app.database import get_db
from app.models import UsuarioAdmin
from app.security import decode_access_token

# Soporte opcional para encabezado Authorization: Bearer <token>
bearer_scheme = HTTPBearer(auto_error=False)


def extract_token(request: Request, credentials: Optional[HTTPAuthorizationCredentials] = Depends(bearer_scheme)) -> Optional[str]:
    """
    Extrae el token JWT tanto del encabezado Bearer (para clientes API)
    como de la Cookie HTTP-only (para navegación web en el navegador).
    """
    # 1. Prioridad: Encabezado Authorization: Bearer <token>
    if credentials and credentials.credentials:
        return credentials.credentials

    # 2. Respaldo: Cookie HTTP-only
    cookie_token = request.cookies.get(settings.COOKIE_NAME)
    if cookie_token:
        # Si la cookie incluye el prefijo 'Bearer ', retirarlo
        if cookie_token.startswith("Bearer "):
            return cookie_token[7:]
        return cookie_token

    return None


def get_current_user(
    token: Optional[str] = Depends(extract_token),
    db: Session = Depends(get_db),
) -> UsuarioAdmin:
    """
    Valida el token y obtiene el usuario autenticado desde la base de datos.
    Lanza excepción 401 si el token es inválido, ha expirado o el usuario está inactivo.
    """
    if not token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Credenciales de autenticación no proporcionadas.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    payload = decode_access_token(token)
    if not payload:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Token de autenticación inválido o expirado. Inicie sesión nuevamente.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    username: Optional[str] = payload.get("sub")
    if not username:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Información de identidad no encontrada en el token.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    user = db.query(UsuarioAdmin).filter(UsuarioAdmin.username == username).first()
    if not user:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="El usuario autenticado ya no existe.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    if not user.activo:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="La cuenta de usuario está desactivada.",
        )

    return user


def get_current_user_optional(
    request: Request,
    db: Session = Depends(get_db),
) -> Optional[UsuarioAdmin]:
    """
    Variante no estricta: retorna el usuario si las credenciales son válidas,
    o None si no hay sesión o el token expiró (útil para redirección en vistas HTML).
    """
    token = extract_token(request, None)
    if not token:
        return None

    payload = decode_access_token(token)
    if not payload:
        return None

    username = payload.get("sub")
    if not username:
        return None

    user = db.query(UsuarioAdmin).filter(UsuarioAdmin.username == username).first()
    if not user or not user.activo:
        return None

    return user


def require_admin(current_user: UsuarioAdmin = Depends(get_current_user)) -> UsuarioAdmin:
    """
    Exige que el usuario autenticado posea el rol de administrador.
    """
    if current_user.rol != "administrador":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Acceso restringido: requiere privilegios de administrador.",
        )
    return current_user
