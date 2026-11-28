"""
Rutas de la API REST para autenticación, gestión de sesiones y cierre de sesión.
"""

from datetime import datetime, timezone
from fastapi import APIRouter, Depends, HTTPException, Response, status
from sqlalchemy.orm import Session
from app.config import settings
from app.database import get_db
from app.models import UsuarioAdmin
from app.schemas import (
    LoginRequest,
    TokenResponse,
    UserResponse,
    UserCreate,
    MessageResponse,
)
from app.security import hash_password, verify_password, create_access_token
from app.dependencies import get_current_user, require_admin

router = APIRouter(prefix="/api/auth", tags=["Autenticación"])


@router.post("/login", response_model=TokenResponse)
def login(
    credentials: LoginRequest,
    response: Response,
    db: Session = Depends(get_db),
):
    """
    Inicia sesión validando credenciales contra la base de datos.
    Verifica el hash de la contraseña de forma segura con bcrypt.
    Emite un token JWT y establece una cookie HTTP-only para la sesión del navegador.
    """
    identificador = credentials.username_or_email.strip().lower()
    
    # Búsqueda por username o por email
    user = (
        db.query(UsuarioAdmin)
        .filter(
            (UsuarioAdmin.username.ilike(identificador)) |
            (UsuarioAdmin.email.ilike(identificador))
        )
        .first()
    )

    if not user:
        # Mitigación contra ataques de temporización
        verify_password("dummy_password", "$2b$12$KIXeW4V.gqN1m9q6G8N6m.x58vj/8/m5c9mNq6G8N6m.x58vj/8/m")
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Credenciales incorrectas. Verifique su usuario/correo y contraseña.",
        )

    if not verify_password(credentials.password, user.hashed_password):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Credenciales incorrectas. Verifique su usuario/correo y contraseña.",
        )

    if not user.activo:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Esta cuenta de usuario ha sido desactivada. Contacte al administrador.",
        )

    # Actualizar última fecha de inicio de sesión
    user.ultimo_login = datetime.now(timezone.utc)
    db.commit()
    db.refresh(user)

    # Crear token JWT con claims esenciales
    token_data = {
        "sub": user.username,
        "email": user.email,
        "rol": user.rol,
        "id": user.id,
    }
    access_token = create_access_token(token_data)

    # Configurar cookie HTTP-only segura en la respuesta
    response.set_cookie(
        key=settings.COOKIE_NAME,
        value=access_token,
        httponly=True,
        secure=settings.COOKIE_SECURE,
        samesite=settings.COOKIE_SAMESITE,
        max_age=settings.ACCESS_TOKEN_EXPIRE_MINUTES * 60,
    )

    return TokenResponse(
        access_token=access_token,
        token_type="bearer",
        user=UserResponse.model_validate(user),
    )


@router.post("/logout", response_model=MessageResponse)
def logout(response: Response):
    """
    Cierra la sesión del usuario invalidando y eliminando la cookie de autenticación.
    """
    response.delete_cookie(
        key=settings.COOKIE_NAME,
        httponly=True,
        secure=settings.COOKIE_SECURE,
        samesite=settings.COOKIE_SAMESITE,
    )
    return MessageResponse(mensaje="Sesión cerrada correctamente.")


@router.get("/me", response_model=UserResponse)
def get_current_user_profile(
    current_user: UsuarioAdmin = Depends(get_current_user),
):
    """
    Endpoint REST protegido que retorna el perfil del usuario autenticado.
    Requiere token JWT válido en encabezado Authorization o cookie de sesión.
    """
    return UserResponse.model_validate(current_user)


@router.post("/users", response_model=UserResponse, status_code=status.HTTP_201_CREATED)
def create_authorized_user(
    new_user: UserCreate,
    db: Session = Depends(get_db),
    admin_user: UsuarioAdmin = Depends(require_admin),
):
    """
    Crea un nuevo usuario autorizado con privilegios.
    Requiere ser administrador autenticado. La contraseña se almacena hasheada con bcrypt.
    """
    existing_username = db.query(UsuarioAdmin).filter(UsuarioAdmin.username == new_user.username).first()
    if existing_username:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"El nombre de usuario '{new_user.username}' ya está registrado.",
        )

    existing_email = db.query(UsuarioAdmin).filter(UsuarioAdmin.email == new_user.email).first()
    if existing_email:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"El correo electrónico '{new_user.email}' ya está registrado.",
        )

    user = UsuarioAdmin(
        username=new_user.username.strip(),
        email=new_user.email.strip().lower(),
        hashed_password=hash_password(new_user.password),
        nombre_completo=new_user.nombre_completo,
        rol=new_user.rol,
        activo=True,
    )
    db.add(user)
    db.commit()
    db.refresh(user)

    return UserResponse.model_validate(user)
