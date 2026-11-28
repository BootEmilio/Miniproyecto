"""
Endpoints REST protegidos para métricas y datos analíticos del Dashboard.
"""

from typing import Dict, Any
from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session
from sqlalchemy import func
from app.database import get_db
from app.models import UsuarioAdmin, UsuarioComunidad, InteraccionComunidad
from app.schemas import DashboardStats, CommunityUserSummary
from app.dependencies import get_current_user
from app.analytics import calcular_analitica_completa, DEFINICIONES_MATEMATICAS

router = APIRouter(prefix="/api/dashboard", tags=["Dashboard"])


@router.get("/stats", response_model=DashboardStats)
def get_dashboard_statistics(
    db: Session = Depends(get_db),
    current_user: UsuarioAdmin = Depends(get_current_user),
):
    """
    Retorna las métricas clave de la comunidad virtual:
    - Conteo de usuarios por estatus (activo, en riesgo, inactivo)
    - Total de interacciones procesadas
    - Sentimiento promedio general
    - Usuarios en riesgo de abandono para alertas inmediatas
    """
    total_usuarios = db.query(UsuarioComunidad).count()
    usuarios_activos = (
        db.query(UsuarioComunidad)
        .filter(UsuarioComunidad.estatus.ilike("%activo%"))
        .filter(~UsuarioComunidad.estatus.ilike("%inactivo%"))
        .count()
    )
    usuarios_en_riesgo = (
        db.query(UsuarioComunidad)
        .filter(UsuarioComunidad.estatus.ilike("%riesgo%"))
        .count()
    )
    usuarios_inactivos = (
        db.query(UsuarioComunidad)
        .filter(UsuarioComunidad.estatus.ilike("%inactivo%"))
        .count()
    )
    total_interacciones = db.query(InteraccionComunidad).count()

    # Sentimiento promedio
    avg_sent = db.query(func.avg(UsuarioComunidad.sentimiento_promedio)).scalar()
    sentimiento_promedio = round(float(avg_sent), 3) if avg_sent is not None else 0.0

    # Muestra de usuarios en riesgo para la tabla de monitoreo
    riesgo_query = (
        db.query(UsuarioComunidad)
        .filter(UsuarioComunidad.estatus.ilike("%riesgo%"))
        .limit(10)
        .all()
    )

    usuarios_riesgo = [
        CommunityUserSummary(
            id_usuario=u.id_usuario,
            alias=u.alias,
            estatus=u.estatus or "en_riesgo",
            interes_principal=u.interes_principal,
            mensajes_30d=u.mensajes_30d or 0,
            sentimiento_promedio=u.sentimiento_promedio,
        )
        for u in riesgo_query
    ]

    return DashboardStats(
        total_usuarios=total_usuarios,
        usuarios_activos=usuarios_activos,
        usuarios_en_riesgo=usuarios_en_riesgo,
        usuarios_inactivos=usuarios_inactivos,
        total_interacciones=total_interacciones,
        sentimiento_promedio=sentimiento_promedio,
        usuarios_riesgo_recientes=usuarios_riesgo,
    )


@router.get("/analytics")
def get_dashboard_analytics(
    db: Session = Depends(get_db),
    current_user: UsuarioAdmin = Depends(get_current_user),
) -> Dict[str, Any]:
    """
    Retorna el modelo analítico completo de la comunidad virtual:
    - Indicadores dinámicos con base matemática consistente.
    - Datos agregados para gráficas de barras (temas y canales).
    - Datos agregados para gráfica de dona (distribución de polaridad).
    - Matriz completa de datos para mapa de calor (Canales vs Temas).
    - Serie histórica para gráficas de tendencia temporal.
    - Metadatos de la base de datos (Cloud / Nube).
    - Definiciones matemáticas formales de cada indicador.
    """
    return calcular_analitica_completa(db)


@router.get("/definiciones-matematicas")
def get_mathematical_definitions(
    current_user: UsuarioAdmin = Depends(get_current_user),
) -> Dict[str, Any]:
    """
    Retorna el catálogo documentado de fórmulas y definiciones matemáticas
    empleadas para cada indicador del dashboard analítico.
    """
    return DEFINICIONES_MATEMATICAS

