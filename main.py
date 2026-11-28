"""
Punto de entrada de la aplicación FastAPI.
Configura rutas REST, vistas HTML, middleware de seguridad y ciclo de vida de la base de datos.
"""

from contextlib import asynccontextmanager
from pathlib import Path
from fastapi import FastAPI, Request, status
from fastapi.staticfiles import StaticFiles
from fastapi.responses import RedirectResponse
from fastapi.exceptions import HTTPException
from app.config import settings
from app.database import engine, Base, test_connection
from app.neo4j_db import close_neo4j_driver, test_neo4j_connection
from app.routes.auth import router as auth_router
from app.routes.dashboard import router as dashboard_router
from app.routes.interacciones import router as interacciones_router
from app.routes.usuarios import router as usuarios_router
from app.routes.web import router as web_router
from app.routes.neo4j import router as neo4j_router
from app.websocket import router as websocket_router
from scripts.init_db import init_database

BASE_DIR = Path(__file__).resolve().parent
STATIC_DIR = BASE_DIR / "app" / "static"


@asynccontextmanager
async def lifespan(app: FastAPI):
    """
    Ciclo de vida de la aplicación:
    Verifica la conectividad a la base de datos e inicializa tablas y usuario admin si es necesario.
    También inicializa y cierra la conexión a Neo4j (capa analítica).
    """
    conn_info = test_connection()
    print(f"[*] Base de datos: {conn_info.get('tipo', 'Desconocida')} | Conectado: {conn_info.get('conectado')}")
    try:
        # Asegura la existencia de tablas y del usuario administrador
        init_database(populate_community_data=False)
    except Exception as e:
        print(f"[!] Advertencia al inicializar base de datos: {e}")

    # Inicializar conexión a Neo4j (capa analítica)
    neo4j_info = test_neo4j_connection()
    print(f"[*] Neo4j: Conectado: {neo4j_info.get('conectado')} | {neo4j_info.get('mensaje', '')}")

    yield

    # Cierre ordenado de recursos
    close_neo4j_driver()
    print("[*] Aplicación detenida.")


app = FastAPI(
    title="Sistema de Integración y Analítica de Comunidad Virtual",
    description="Módulo 1: Control de Acceso, Autenticación Segura y Gestión de Sesiones",
    version="1.0.0",
    lifespan=lifespan,
)

# Montar archivos estáticos (CSS, JS, imágenes)
if STATIC_DIR.exists():
    app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")

# Registrar routers de la API REST, Vistas Web y WebSockets
app.include_router(auth_router)
app.include_router(dashboard_router)
app.include_router(interacciones_router)
app.include_router(usuarios_router)
app.include_router(neo4j_router)
app.include_router(websocket_router)
app.include_router(web_router)


# Manejador de excepciones 401 para solicitudes web en navegador
@app.exception_handler(status.HTTP_401_UNAUTHORIZED)
async def unauthorized_exception_handler(request: Request, exc: HTTPException):
    """
    Si la petición proviene de un navegador web pidiendo HTML, redirige al login con aviso.
    Si es una petición de API REST (Accept: application/json), retorna JSON 401.
    """
    accept = request.headers.get("accept", "")
    if "text/html" in accept and not request.url.path.startswith("/api/"):
        return RedirectResponse(url="/login?error=auth_required", status_code=303)
    
    from fastapi.responses import JSONResponse
    return JSONResponse(
        status_code=exc.status_code,
        content={"detail": exc.detail},
        headers=getattr(exc, "headers", None),
    )


if __name__ == "__main__":
    import uvicorn
    uvicorn.run("main:app", host="0.0.0.0", port=8000, reload=True)