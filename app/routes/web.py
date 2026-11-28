"""
Rutas web que renderizan las vistas HTML del sistema (Login y Dashboard protegido).
"""

from pathlib import Path
from typing import Optional
from fastapi import APIRouter, Depends, Request, Response
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.templating import Jinja2Templates
from sqlalchemy.orm import Session
from sqlalchemy import func
from app.config import settings
from app.database import get_db
from app.models import UsuarioAdmin, UsuarioComunidad, InteraccionComunidad
from app.dependencies import get_current_user_optional
from app.analytics import calcular_analitica_completa

BASE_DIR = Path(__file__).resolve().parent.parent
templates = Jinja2Templates(directory=str(BASE_DIR / "templates"))

router = APIRouter(include_in_schema=False)


@router.get("/", response_class=HTMLResponse)
def index(
    request: Request,
    current_user: Optional[UsuarioAdmin] = Depends(get_current_user_optional),
):
    """
    Ruta raíz: redirige al dashboard si hay sesión activa, o a la pantalla de login.
    """
    if current_user:
        return RedirectResponse(url="/dashboard", status_code=303)
    return RedirectResponse(url="/login", status_code=303)


@router.get("/login", response_class=HTMLResponse)
def login_page(
    request: Request,
    current_user: Optional[UsuarioAdmin] = Depends(get_current_user_optional),
):
    """
    Pantalla de inicio de sesión.
    Si el usuario ya tiene sesión activa, se le redirige directamente al dashboard.
    """
    if current_user:
        return RedirectResponse(url="/dashboard", status_code=303)

    return templates.TemplateResponse(
        request=request,
        name="login.html",
        context={"title": "Inicio de Sesión | Comunidad Virtual"},
    )


@router.get("/dashboard", response_class=HTMLResponse)
def dashboard_page(
    request: Request,
    db: Session = Depends(get_db),
    current_user: Optional[UsuarioAdmin] = Depends(get_current_user_optional),
):
    """
    Ruta protegida del Dashboard.
    Exige autenticación activa. Si no existe sesión válida o el token expiró,
    redirige inmediatamente a /login?error=auth_required.
    """
    if not current_user:
        return RedirectResponse(
            url="/login?error=auth_required",
            status_code=303,
        )

    # Métricas para poblar el dashboard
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

    avg_sent = db.query(func.avg(UsuarioComunidad.sentimiento_promedio)).scalar()
    sentimiento_promedio = round(float(avg_sent), 2) if avg_sent is not None else 0.0

    usuarios_riesgo_recientes = (
        db.query(UsuarioComunidad)
        .filter(UsuarioComunidad.estatus.ilike("%riesgo%"))
        .limit(8)
        .all()
    )

    analitica = calcular_analitica_completa(db)

    return templates.TemplateResponse(
        request=request,
        name="dashboard.html",
        context={
            "title": "Panel Principal | Analítica de Comunidad",
            "user": current_user,
            "stats": {
                "total_usuarios": total_usuarios,
                "usuarios_activos": usuarios_activos,
                "usuarios_en_riesgo": usuarios_en_riesgo,
                "usuarios_inactivos": usuarios_inactivos,
                "total_interacciones": total_interacciones,
                "sentimiento_promedio": sentimiento_promedio,
            },
            "usuarios_riesgo": usuarios_riesgo_recientes,
            "analitica": analitica,
        },
    )


@router.get("/logout")
def web_logout(response: Response):
    """
    Cierre de sesión desde el navegador. Elimina la cookie de sesión y redirige al login.
    """
    redirect = RedirectResponse(url="/login?logout=success", status_code=303)
    redirect.delete_cookie(
        key=settings.COOKIE_NAME,
        httponly=True,
        secure=settings.COOKIE_SECURE,
        samesite=settings.COOKIE_SAMESITE,
    )
    return redirect
