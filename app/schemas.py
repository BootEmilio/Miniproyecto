"""
Esquemas de validación y serialización de datos con Pydantic.
"""

from typing import Optional, List
from datetime import datetime
from pydantic import BaseModel, EmailStr, Field, ConfigDict


class LoginRequest(BaseModel):
    """Esquema para la solicitud de inicio de sesión."""
    username_or_email: str = Field(..., description="Nombre de usuario o correo electrónico")
    password: str = Field(..., min_length=4, description="Contraseña del usuario")


class UserResponse(BaseModel):
    """Esquema de respuesta de usuario (nunca expone contraseñas ni hashes)."""
    model_config = ConfigDict(from_attributes=True)

    id: int
    username: str
    email: str
    nombre_completo: Optional[str] = None
    rol: str
    activo: bool
    ultimo_login: Optional[datetime] = None
    fecha_creacion: Optional[datetime] = None


class UserCreate(BaseModel):
    """Esquema para registro o adición de nuevos usuarios autorizados."""
    username: str = Field(..., min_length=3, max_length=50)
    email: str = Field(..., max_length=120)
    password: str = Field(..., min_length=6, max_length=100)
    nombre_completo: Optional[str] = None
    rol: str = Field(default="administrador")


class TokenResponse(BaseModel):
    """Esquema de respuesta al autenticarse exitosamente."""
    access_token: str
    token_type: str = "bearer"
    user: UserResponse


class MessageResponse(BaseModel):
    """Esquema genérico para mensajes de respuesta."""
    mensaje: str
    detalle: Optional[str] = None


class CommunityUserSummary(BaseModel):
    """Resumen de usuario de comunidad para tablas del dashboard."""
    model_config = ConfigDict(from_attributes=True)

    id_usuario: str
    alias: Optional[str]
    estatus: str
    interes_principal: Optional[str]
    mensajes_30d: int
    sentimiento_promedio: Optional[float]


class DashboardStats(BaseModel):
    """Estadísticas principales para la visualización del dashboard."""
    total_usuarios: int
    usuarios_activos: int
    usuarios_en_riesgo: int
    usuarios_inactivos: int
    total_interacciones: int
    sentimiento_promedio: float
    usuarios_riesgo_recientes: List[CommunityUserSummary] = []


# ============================================================
# ESQUEMAS PARA GESTIÓN Y CONSULTA DE INTERACCIONES
# ============================================================

class InteraccionBase(BaseModel):
    """Atributos comunes de una interacción."""
    id_usuario: str = Field(..., min_length=1, max_length=20, description="Identificador del usuario autor")
    canal: Optional[str] = Field(None, max_length=50, description="Canal de la interacción (facebook, instagram, twitter/x, telegram, tiktok)")
    tipo: Optional[str] = Field(None, max_length=50, description="Tipo de interacción (comentario, mensaje, respuesta_encuesta, reaccion)")
    texto: Optional[str] = Field(None, description="Contenido textual de la interacción")
    tema: Optional[str] = Field(None, max_length=50, description="Tema temático (musica, videojuegos, eventos_convenciones, fursuits, reglas_moderacion, arte_comisiones)")
    sentimiento: Optional[float] = Field(None, ge=-1.0, le=1.0, description="Puntaje de polaridad de sentimiento entre -1.0 y 1.0")
    idioma: Optional[str] = Field("es", max_length=10, description="Código de idioma (es, en, etc.)")
    pais: Optional[str] = Field(None, max_length=50)
    estado: Optional[str] = Field(None, max_length=50)
    ciudad: Optional[str] = Field(None, max_length=50)
    dispositivo: Optional[str] = Field(None, max_length=30, description="Dispositivo usado (Android, iOS, Escritorio)")
    longitud_texto: Optional[int] = Field(None, ge=0, description="Cantidad de caracteres del texto")
    reacciones_recibidas: Optional[int] = Field(0, ge=0, description="Contador de reacciones recibidas")
    etiquetas: Optional[str] = Field(None, max_length=255, description="Etiquetas temáticas separadas por plecas (|)")


class InteraccionCreate(InteraccionBase):
    """Esquema para crear una nueva interacción."""
    id_interaccion: Optional[str] = Field(None, max_length=20, description="ID único. Se genera automáticamente si se omite.")
    timestamp: Optional[str] = Field(None, description="Fecha y hora de la interacción (ISO 8601). Se asigna la hora actual si se omite.")


class InteraccionUpdate(BaseModel):
    """Esquema para reemplazo completo (PUT) de una interacción existente."""
    id_usuario: str = Field(..., min_length=1, max_length=20)
    canal: Optional[str] = Field(None, max_length=50)
    tipo: Optional[str] = Field(None, max_length=50)
    texto: Optional[str] = None
    tema: Optional[str] = Field(None, max_length=50)
    sentimiento: Optional[float] = Field(None, ge=-1.0, le=1.0)
    idioma: Optional[str] = Field("es", max_length=10)
    pais: Optional[str] = None
    estado: Optional[str] = None
    ciudad: Optional[str] = None
    dispositivo: Optional[str] = None
    longitud_texto: Optional[int] = Field(None, ge=0)
    reacciones_recibidas: int = Field(0, ge=0)
    etiquetas: Optional[str] = None


class InteraccionPatch(BaseModel):
    """Esquema para actualización parcial (PATCH) de una interacción existente."""
    id_usuario: Optional[str] = Field(None, min_length=1, max_length=20)
    canal: Optional[str] = Field(None, max_length=50)
    tipo: Optional[str] = Field(None, max_length=50)
    texto: Optional[str] = None
    tema: Optional[str] = Field(None, max_length=50)
    sentimiento: Optional[float] = Field(None, ge=-1.0, le=1.0)
    idioma: Optional[str] = Field(None, max_length=10)
    pais: Optional[str] = None
    estado: Optional[str] = None
    ciudad: Optional[str] = None
    dispositivo: Optional[str] = None
    longitud_texto: Optional[int] = Field(None, ge=0)
    reacciones_recibidas: Optional[int] = Field(None, ge=0)
    etiquetas: Optional[str] = None


class InteraccionResponse(InteraccionBase):
    """Esquema de respuesta de una interacción."""
    model_config = ConfigDict(from_attributes=True)

    id_interaccion: str
    timestamp: Optional[str] = None


class InteraccionDetalleResponse(InteraccionResponse):
    """Esquema detallado de una interacción con datos enriquecidos del usuario autor."""
    usuario_alias: Optional[str] = None
    usuario_estatus: Optional[str] = None
    usuario_rango_edad: Optional[str] = None
    usuario_especie_fursona: Optional[str] = None
    usuario_interes_principal: Optional[str] = None


class PaginatedInteracciones(BaseModel):
    """Resultado paginado de interacciones históricas."""
    total: int
    page: int
    page_size: int
    total_paginas: int
    items: List[InteraccionResponse]


class ReaccionRequest(BaseModel):
    """Solicitud para incrementar o registrar reacciones."""
    cantidad: int = Field(1, ge=1, le=1000, description="Cantidad de reacciones a añadir")


class OperacionExitosaResponse(BaseModel):
    """Respuesta para operaciones de modificación o eliminación."""
    mensaje: str
    id_interaccion: str
    detalle: Optional[str] = None


# ============================================================
# ESQUEMAS PARA ESTADÍSTICAS Y CONSULTA HISTÓRICA
# ============================================================

class TemaEstadistica(BaseModel):
    tema: str
    total: int
    sentimiento_promedio: float
    reacciones_totales: int
    porcentaje: float


class CanalEstadistica(BaseModel):
    canal: str
    total: int
    porcentaje: float
    sentimiento_promedio: float


class DispositivoEstadistica(BaseModel):
    dispositivo: str
    total: int
    porcentaje: float


class TendenciaTemporal(BaseModel):
    periodo: str
    total_interacciones: int
    sentimiento_promedio: float
    reacciones_totales: int


class EstadisticasHistoricasResponse(BaseModel):
    """Agregación histórica de interacciones para toma de decisiones y moderación."""
    total_interacciones: int
    sentimiento_promedio: float
    total_reacciones: int
    longitud_promedio_texto: float
    top_temas: List[TemaEstadistica]
    distribucion_canales: List[CanalEstadistica]
    distribucion_dispositivos: List[DispositivoEstadistica]
    tendencia_historica: List[TendenciaTemporal]


class UsuarioHistorialResponse(BaseModel):
    """Historial de interacciones agrupado por usuario."""
    id_usuario: str
    alias: Optional[str]
    estatus: str
    total_interacciones: int
    sentimiento_promedio: Optional[float]
    interacciones: List[InteraccionResponse]


# ============================================================
# ESQUEMAS PARA LA CAPA ANALÍTICA NEO4J (comunidades, PageRank, grafo)
# ============================================================

class ComunidadDetectada(BaseModel):
    """Comunidad detectada por el algoritmo Louvain en Neo4j."""
    id_usuario: str
    id_comunidad: int
    densidad: Optional[float] = None
    fecha_calculo: Optional[str] = None


class UsuarioInfluente(BaseModel):
    """Usuario influyente según PageRank calculado en Neo4j."""
    id_usuario: str
    score_centralidad: float
    algoritmo: str
    fecha_calculo: Optional[str] = None


class NodoGrafo(BaseModel):
    """Nodo del grafo de interacciones (usuario o interacción)."""
    id: str
    etiqueta: str
    propiedades: Optional[dict] = None


class AristaGrafo(BaseModel):
    """Arista/relación del grafo de interacciones."""
    origen: str
    destino: str
    tipo: str
    propiedades: Optional[dict] = None


class GrafoInteracciones(BaseModel):
    """Grafo completo de relaciones entre usuarios e interacciones."""
    nodos: List[NodoGrafo]
    aristas: List[AristaGrafo]


class ResultadoETLNeo4j(BaseModel):
    """Resultado de la sincronización ETL PostgreSQL → Neo4j."""
    estado: str
    usuarios_cargados: int
    interacciones_cargadas: int
    comunidades_detectadas: int
    usuarios_influentes: int
    mensaje: str
    detalle: Optional[str] = None

