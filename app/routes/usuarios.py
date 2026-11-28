"""
Rutas de la API REST para consulta histórica de usuarios y su trazabilidad de interacciones.
"""

from typing import Optional, List
from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session
from sqlalchemy import desc

from app.database import get_db
from app.models import UsuarioAdmin, UsuarioComunidad, InteraccionComunidad
from app.schemas import (
    UsuarioHistorialResponse,
    InteraccionResponse,
    CommunityUserSummary,
)
from app.dependencies import get_current_user

router = APIRouter(prefix="/api/usuarios", tags=["Usuarios de la Comunidad"])


@router.get("", response_model=List[CommunityUserSummary], status_code=status.HTTP_200_OK)
def listar_usuarios_comunidad(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    estatus: Optional[str] = Query(None, description="Filtrar por estatus: activo, en_riesgo, inactivo"),
    busqueda: Optional[str] = Query(None, description="Búsqueda por ID o alias"),
    db: Session = Depends(get_db),
    current_user: UsuarioAdmin = Depends(get_current_user),
):
    """
    Lista usuarios de la comunidad virtual con paginación y filtros.
    """
    query = db.query(UsuarioComunidad)
    if estatus:
        query = query.filter(UsuarioComunidad.estatus.ilike(f"%{estatus.strip()}%"))
    if busqueda:
        term = f"%{busqueda.strip()}%"
        query = query.filter(
            (UsuarioComunidad.id_usuario.ilike(term)) |
            (UsuarioComunidad.alias.ilike(term))
        )

    offset = (page - 1) * page_size
    usuarios = query.order_by(UsuarioComunidad.id_usuario).offset(offset).limit(page_size).all()

    return [
        CommunityUserSummary(
            id_usuario=u.id_usuario,
            alias=u.alias,
            estatus=u.estatus or "activo",
            interes_principal=u.interes_principal,
            mensajes_30d=u.mensajes_30d or 0,
            sentimiento_promedio=u.sentimiento_promedio,
        )
        for u in usuarios
    ]


@router.get("/{id_usuario}/interacciones", response_model=UsuarioHistorialResponse, status_code=status.HTTP_200_OK)
def consultar_interacciones_de_usuario(
    id_usuario: str,
    db: Session = Depends(get_db),
    current_user: UsuarioAdmin = Depends(get_current_user),
):
    """
    Consulta todo el historial de interacciones realizadas por un usuario específico.
    Devuelve 404 si el usuario no existe.
    """
    usuario = (
        db.query(UsuarioComunidad)
        .filter(UsuarioComunidad.id_usuario == id_usuario.strip())
        .first()
    )
    if not usuario:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Usuario con ID '{id_usuario}' no encontrado en la comunidad.",
        )

    interacciones = (
        db.query(InteraccionComunidad)
        .filter(InteraccionComunidad.id_usuario == id_usuario.strip())
        .order_by(desc(InteraccionComunidad.timestamp))
        .all()
    )

    return UsuarioHistorialResponse(
        id_usuario=usuario.id_usuario,
        alias=usuario.alias,
        estatus=usuario.estatus or "activo",
        total_interacciones=len(interacciones),
        sentimiento_promedio=usuario.sentimiento_promedio,
        interacciones=[InteraccionResponse.model_validate(it) for it in interacciones],
    )
