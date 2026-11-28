"""
Rutas de la API REST para consultar información histórica y administrar interacciones.
Incluye validación completa de datos recibidos y códigos HTTP apropiados
(200, 201, 400, 401, 403, 404, 422).
"""

from datetime import datetime, timezone
import math
import uuid
from typing import Optional
from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from sqlalchemy.orm import Session
from sqlalchemy import func, desc, asc

from app.database import get_db
from app.models import UsuarioAdmin, UsuarioComunidad, InteraccionComunidad
from app.schemas import (
    InteraccionCreate,
    InteraccionUpdate,
    InteraccionPatch,
    InteraccionResponse,
    InteraccionDetalleResponse,
    PaginatedInteracciones,
    ReaccionRequest,
    OperacionExitosaResponse,
    EstadisticasHistoricasResponse,
    TemaEstadistica,
    CanalEstadistica,
    DispositivoEstadistica,
    TendenciaTemporal,
)
from app.dependencies import get_current_user
from app.websocket import manager, calcular_metricas_resumen

router = APIRouter(prefix="/api/interacciones", tags=["Interacciones"])


def _generar_id_interaccion(db: Session) -> str:
    """Genera un identificador único seguro para una nueva interacción."""
    # Buscar el conteo o un identificador con prefijo I
    for _ in range(5):
        random_suffix = str(uuid.uuid4().hex[:7]).upper()
        cand = f"I{random_suffix}"
        if not db.query(InteraccionComunidad).filter(InteraccionComunidad.id_interaccion == cand).first():
            return cand
    return f"I{int(datetime.now(timezone.utc).timestamp())}"


# ============================================================
# 1. CONSULTA HISTÓRICA CON FILTRADO AVANZADO Y PAGINACIÓN
# ============================================================

@router.get("", response_model=PaginatedInteracciones, status_code=status.HTTP_200_OK)
def listar_interacciones_historicas(
    page: int = Query(1, ge=1, description="Número de página (inicia en 1)"),
    page_size: int = Query(20, ge=1, le=100, description="Cantidad de registros por página"),
    id_usuario: Optional[str] = Query(None, description="Filtrar por ID de usuario específico"),
    tema: Optional[str] = Query(None, description="Filtrar por tema temático"),
    canal: Optional[str] = Query(None, description="Filtrar por red o canal"),
    tipo: Optional[str] = Query(None, description="Filtrar por tipo de interacción"),
    dispositivo: Optional[str] = Query(None, description="Filtrar por dispositivo"),
    idioma: Optional[str] = Query(None, description="Filtrar por idioma"),
    sentimiento_min: Optional[float] = Query(None, ge=-1.0, le=1.0, description="Sentimiento mínimo"),
    sentimiento_max: Optional[float] = Query(None, ge=-1.0, le=1.0, description="Sentimiento máximo"),
    fecha_inicio: Optional[str] = Query(None, description="Fecha de inicio (filtro cronológico >=)"),
    fecha_fin: Optional[str] = Query(None, description="Fecha de fin (filtro cronológico <=)"),
    busqueda: Optional[str] = Query(None, min_length=1, description="Búsqueda de texto en mensaje o etiquetas"),
    ordenar_por: str = Query("timestamp", description="Campo de orden: timestamp, sentimiento, reacciones_recibidas, longitud_texto"),
    direccion: str = Query("desc", description="Dirección: asc o desc"),
    db: Session = Depends(get_db),
    current_user: UsuarioAdmin = Depends(get_current_user),
):
    """
    Consulta información histórica de interacciones con múltiples filtros de analítica.
    Permite segmentar por tema, canal, fechas, sentimiento y dispositivos.
    """
    # Validación semántica de rangos
    if sentimiento_min is not None and sentimiento_max is not None:
        if sentimiento_min > sentimiento_max:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="El parámetro 'sentimiento_min' no puede ser mayor que 'sentimiento_max'.",
            )

    if fecha_inicio and fecha_fin:
        if fecha_inicio > fecha_fin:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="El parámetro 'fecha_inicio' no puede ser posterior a 'fecha_fin'.",
            )

    query = db.query(InteraccionComunidad)

    # Filtros
    if id_usuario:
        query = query.filter(InteraccionComunidad.id_usuario.ilike(f"%{id_usuario.strip()}%"))
    if tema:
        query = query.filter(InteraccionComunidad.tema.ilike(f"%{tema.strip()}%"))
    if canal:
        query = query.filter(InteraccionComunidad.canal.ilike(f"%{canal.strip()}%"))
    if tipo:
        query = query.filter(InteraccionComunidad.tipo.ilike(f"%{tipo.strip()}%"))
    if dispositivo:
        query = query.filter(InteraccionComunidad.dispositivo.ilike(f"%{dispositivo.strip()}%"))
    if idioma:
        query = query.filter(InteraccionComunidad.idioma == idioma.strip().lower())
    if sentimiento_min is not None:
        query = query.filter(InteraccionComunidad.sentimiento >= sentimiento_min)
    if sentimiento_max is not None:
        query = query.filter(InteraccionComunidad.sentimiento <= sentimiento_max)
    if fecha_inicio:
        query = query.filter(InteraccionComunidad.timestamp >= fecha_inicio.strip())
    if fecha_fin:
        query = query.filter(InteraccionComunidad.timestamp <= fecha_fin.strip())
    if busqueda:
        b_term = f"%{busqueda.strip()}%"
        query = query.filter(
            (InteraccionComunidad.texto.ilike(b_term)) |
            (InteraccionComunidad.etiquetas.ilike(b_term))
        )

    # Total de registros coincidentes
    total = query.count()
    total_paginas = max(1, math.ceil(total / page_size))

    # Ordenamiento dinámico seguro
    order_column_map = {
        "timestamp": InteraccionComunidad.timestamp,
        "sentimiento": InteraccionComunidad.sentimiento,
        "reacciones_recibidas": InteraccionComunidad.reacciones_recibidas,
        "longitud_texto": InteraccionComunidad.longitud_texto,
    }
    col = order_column_map.get(ordenar_por.lower(), InteraccionComunidad.timestamp)
    if direccion.lower() == "asc":
        query = query.order_by(asc(col))
    else:
        query = query.order_by(desc(col))

    # Paginación
    offset = (page - 1) * page_size
    items = query.offset(offset).limit(page_size).all()

    return PaginatedInteracciones(
        total=total,
        page=page,
        page_size=page_size,
        total_paginas=total_paginas,
        items=[InteraccionResponse.model_validate(it) for it in items],
    )


# ============================================================
# 2. ESTADÍSTICAS HISTÓRICAS Y AGREGACIONES
# ============================================================

@router.get("/historico/estadisticas", response_model=EstadisticasHistoricasResponse, status_code=status.HTTP_200_OK)
def consultar_estadisticas_historicas(
    fecha_inicio: Optional[str] = Query(None, description="Fecha de inicio (ISO 8601)"),
    fecha_fin: Optional[str] = Query(None, description="Fecha de fin (ISO 8601)"),
    canal: Optional[str] = Query(None, description="Filtrar por canal"),
    tema: Optional[str] = Query(None, description="Filtrar por tema"),
    db: Session = Depends(get_db),
    current_user: UsuarioAdmin = Depends(get_current_user),
):
    """
    Retorna análisis cuantitativo histórico de las interacciones:
    - Sentimiento promedio y volumen
    - Distribución por temas de mayor interés (para eventos y contenido)
    - Distribución por canal y dispositivo (para moderación técnica)
    - Tendencia temporal cronológica
    """
    base_query = db.query(InteraccionComunidad)
    if fecha_inicio:
        base_query = base_query.filter(InteraccionComunidad.timestamp >= fecha_inicio.strip())
    if fecha_fin:
        base_query = base_query.filter(InteraccionComunidad.timestamp <= fecha_fin.strip())
    if canal:
        base_query = base_query.filter(InteraccionComunidad.canal.ilike(f"%{canal.strip()}%"))
    if tema:
        base_query = base_query.filter(InteraccionComunidad.tema.ilike(f"%{tema.strip()}%"))

    total = base_query.count()
    if total == 0:
        return EstadisticasHistoricasResponse(
            total_interacciones=0,
            sentimiento_promedio=0.0,
            total_reacciones=0,
            longitud_promedio_texto=0.0,
            top_temas=[],
            distribucion_canales=[],
            distribucion_dispositivos=[],
            tendencia_historica=[],
        )

    # Métricas agregadas globales
    avg_sent = base_query.with_entities(func.avg(InteraccionComunidad.sentimiento)).scalar() or 0.0
    sum_reacc = base_query.with_entities(func.sum(InteraccionComunidad.reacciones_recibidas)).scalar() or 0
    avg_len = base_query.with_entities(func.avg(InteraccionComunidad.longitud_texto)).scalar() or 0.0

    # Top Temas
    temas_raw = (
        base_query.filter(InteraccionComunidad.tema.isnot(None))
        .with_entities(
            InteraccionComunidad.tema,
            func.count(InteraccionComunidad.id_interaccion).label("conteo"),
            func.avg(InteraccionComunidad.sentimiento).label("avg_sent"),
            func.sum(InteraccionComunidad.reacciones_recibidas).label("sum_reacc"),
        )
        .group_by(InteraccionComunidad.tema)
        .order_by(desc("conteo"))
        .limit(10)
        .all()
    )

    top_temas = [
        TemaEstadistica(
            tema=t[0] or "Sin tema",
            total=t[1],
            sentimiento_promedio=round(float(t[2] or 0.0), 3),
            reacciones_totales=int(t[3] or 0),
            porcentaje=round((t[1] / total) * 100, 2),
        )
        for t in temas_raw
    ]

    # Canales
    canales_raw = (
        base_query.filter(InteraccionComunidad.canal.isnot(None))
        .with_entities(
            InteraccionComunidad.canal,
            func.count(InteraccionComunidad.id_interaccion).label("conteo"),
            func.avg(InteraccionComunidad.sentimiento).label("avg_sent"),
        )
        .group_by(InteraccionComunidad.canal)
        .order_by(desc("conteo"))
        .all()
    )

    distribucion_canales = [
        CanalEstadistica(
            canal=c[0],
            total=c[1],
            porcentaje=round((c[1] / total) * 100, 2),
            sentimiento_promedio=round(float(c[2] or 0.0), 3),
        )
        for c in canales_raw
    ]

    # Dispositivos
    disp_raw = (
        base_query.filter(InteraccionComunidad.dispositivo.isnot(None))
        .with_entities(
            InteraccionComunidad.dispositivo,
            func.count(InteraccionComunidad.id_interaccion).label("conteo"),
        )
        .group_by(InteraccionComunidad.dispositivo)
        .order_by(desc("conteo"))
        .all()
    )

    distribucion_dispositivos = [
        DispositivoEstadistica(
            dispositivo=d[0],
            total=d[1],
            porcentaje=round((d[1] / total) * 100, 2),
        )
        for d in disp_raw
    ]

    # Tendencia temporal (agrupada por fecha YYYY-MM-DD usando substr de timestamp)
    tendencia_raw = (
        base_query.filter(InteraccionComunidad.timestamp.isnot(None))
        .with_entities(
            func.substr(InteraccionComunidad.timestamp, 1, 10).label("fecha"),
            func.count(InteraccionComunidad.id_interaccion).label("conteo"),
            func.avg(InteraccionComunidad.sentimiento).label("avg_sent"),
            func.sum(InteraccionComunidad.reacciones_recibidas).label("sum_reacc"),
        )
        .group_by("fecha")
        .order_by("fecha")
        .limit(30)
        .all()
    )

    tendencia_historica = [
        TendenciaTemporal(
            periodo=str(r[0]),
            total_interacciones=r[1],
            sentimiento_promedio=round(float(r[2] or 0.0), 3),
            reacciones_totales=int(r[3] or 0),
        )
        for r in tendencia_raw
    ]

    return EstadisticasHistoricasResponse(
        total_interacciones=total,
        sentimiento_promedio=round(float(avg_sent), 3),
        total_reacciones=int(sum_reacc),
        longitud_promedio_texto=round(float(avg_len), 1),
        top_temas=top_temas,
        distribucion_canales=distribucion_canales,
        distribucion_dispositivos=distribucion_dispositivos,
        tendencia_historica=tendencia_historica,
    )


# ============================================================
# 3. DETALLE DE INTERACCIÓN POR ID
# ============================================================

@router.get("/{id_interaccion}", response_model=InteraccionDetalleResponse, status_code=status.HTTP_200_OK)
def obtener_interaccion_por_id(
    id_interaccion: str,
    db: Session = Depends(get_db),
    current_user: UsuarioAdmin = Depends(get_current_user),
):
    """
    Consulta los detalles de una interacción individual junto con los datos
    asociados del usuario autor. Devuelve 404 si no existe.
    """
    interaccion = (
        db.query(InteraccionComunidad)
        .filter(InteraccionComunidad.id_interaccion == id_interaccion.strip())
        .first()
    )
    if not interaccion:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Interacción con ID '{id_interaccion}' no fue encontrada.",
        )

    # Datos del autor si existe
    usuario = interaccion.usuario

    return InteraccionDetalleResponse(
        id_interaccion=interaccion.id_interaccion,
        id_usuario=interaccion.id_usuario,
        timestamp=interaccion.timestamp,
        canal=interaccion.canal,
        tipo=interaccion.tipo,
        texto=interaccion.texto,
        tema=interaccion.tema,
        sentimiento=interaccion.sentimiento,
        idioma=interaccion.idioma,
        pais=interaccion.pais,
        estado=interaccion.estado,
        ciudad=interaccion.ciudad,
        dispositivo=interaccion.dispositivo,
        longitud_texto=interaccion.longitud_texto,
        reacciones_recibidas=interaccion.reacciones_recibidas,
        etiquetas=interaccion.etiquetas,
        usuario_alias=usuario.alias if usuario else None,
        usuario_estatus=usuario.estatus if usuario else None,
        usuario_rango_edad=usuario.rango_edad if usuario else None,
        usuario_especie_fursona=usuario.especie_fursona if usuario else None,
        usuario_interes_principal=usuario.interes_principal if usuario else None,
    )


# ============================================================
# 4. CREAR INTERACCIÓN (POST - 201 Created)
# ============================================================

@router.post("", response_model=InteraccionResponse, status_code=status.HTTP_201_CREATED)
async def crear_interaccion(
    nueva: InteraccionCreate,
    response: Response,
    db: Session = Depends(get_db),
    current_user: UsuarioAdmin = Depends(get_current_user),
):
    """
    Crea una nueva interacción en el sistema validando:
    - Que el usuario autor exista en la base de datos (404/400).
    - Que el ID de interacción no esté duplicado si se proporciona (400).
    - Rango válido de sentimiento (-1.0 a 1.0).
    - Cálculo automático de longitud de texto y timestamp si se omiten.
    Retorna 201 Created y encabezado Location.
    Emite notificación en tiempo real mediante WebSocket a todos los clientes conectados.
    """
    # 1. Validar existencia del usuario referenciado
    usuario = (
        db.query(UsuarioComunidad)
        .filter(UsuarioComunidad.id_usuario == nueva.id_usuario.strip())
        .first()
    )
    if not usuario:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"El usuario con ID '{nueva.id_usuario}' no existe en la comunidad virtual.",
        )

    # 2. Asignar o validar id_interaccion
    if nueva.id_interaccion:
        id_final = nueva.id_interaccion.strip()
        existente = (
            db.query(InteraccionComunidad)
            .filter(InteraccionComunidad.id_interaccion == id_final)
            .first()
        )
        if existente:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Ya existe una interacción registrada con el ID '{id_final}'.",
            )
    else:
        id_final = _generar_id_interaccion(db)

    # 3. Timestamp por defecto si se omite
    timestamp_final = nueva.timestamp or datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S+00:00")

    # 4. Longitud de texto calculada si no viene
    longitud_final = nueva.longitud_texto
    if longitud_final is None and nueva.texto:
        longitud_final = len(nueva.texto)

    # 5. Crear instancia ORM
    interaccion = InteraccionComunidad(
        id_interaccion=id_final,
        id_usuario=nueva.id_usuario.strip(),
        timestamp=timestamp_final,
        canal=nueva.canal.strip().lower() if nueva.canal else None,
        tipo=nueva.tipo.strip().lower() if nueva.tipo else None,
        texto=nueva.texto,
        tema=nueva.tema.strip().lower() if nueva.tema else None,
        sentimiento=nueva.sentimiento,
        idioma=nueva.idioma.strip().lower() if nueva.idioma else "es",
        pais=nueva.pais,
        estado=nueva.estado,
        ciudad=nueva.ciudad,
        dispositivo=nueva.dispositivo,
        longitud_texto=longitud_final,
        reacciones_recibidas=nueva.reacciones_recibidas or 0,
        etiquetas=nueva.etiquetas,
    )

    db.add(interaccion)

    # Opcional: Actualizar métricas del usuario autor (mensajes y última actividad)
    usuario.mensajes_30d = (usuario.mensajes_30d or 0) + 1
    usuario.ultima_actividad = timestamp_final[:10]

    db.commit()
    db.refresh(interaccion)

    # Configurar cabecera Location según estándar REST
    response.headers["Location"] = f"/api/interacciones/{interaccion.id_interaccion}"

    interaccion_resp = InteraccionResponse.model_validate(interaccion)

    # DIFUSIÓN EN TIEMPO REAL MEDIANTE WEBSOCKETS (Broadcast)
    metricas = calcular_metricas_resumen(db)
    await manager.broadcast({
        "event": "interaccion_creada",
        "tipo_operacion": "POST",
        "id_interaccion": interaccion.id_interaccion,
        "mensaje": f"Nueva interacción {interaccion.id_interaccion} registrada por {interaccion.id_usuario} ({interaccion.canal or 'canal general'}).",
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "data": interaccion_resp.model_dump(),
        "metricas": metricas,
    })

    return interaccion_resp


# ============================================================
# 5. ACTUALIZACIÓN COMPLETA (PUT - 200 OK)
# ============================================================

@router.put("/{id_interaccion}", response_model=InteraccionResponse, status_code=status.HTTP_200_OK)
async def actualizar_interaccion_completa(
    id_interaccion: str,
    datos: InteraccionUpdate,
    db: Session = Depends(get_db),
    current_user: UsuarioAdmin = Depends(get_current_user),
):
    """
    Reemplaza completamente los campos de una interacción existente.
    Devuelve 404 si la interacción no existe y 400 si el usuario referenciado no es válido.
    Emite notificación en tiempo real mediante WebSocket a todos los clientes conectados.
    """
    interaccion = (
        db.query(InteraccionComunidad)
        .filter(InteraccionComunidad.id_interaccion == id_interaccion.strip())
        .first()
    )
    if not interaccion:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Interacción con ID '{id_interaccion}' no fue encontrada.",
        )

    # Validar usuario si cambia
    if datos.id_usuario != interaccion.id_usuario:
        usuario = (
            db.query(UsuarioComunidad)
            .filter(UsuarioComunidad.id_usuario == datos.id_usuario.strip())
            .first()
        )
        if not usuario:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"El usuario con ID '{datos.id_usuario}' no existe.",
            )
        interaccion.id_usuario = datos.id_usuario.strip()

    # Calcular longitud de texto
    longitud = datos.longitud_texto
    if longitud is None and datos.texto:
        longitud = len(datos.texto)

    interaccion.canal = datos.canal.strip().lower() if datos.canal else None
    interaccion.tipo = datos.tipo.strip().lower() if datos.tipo else None
    interaccion.texto = datos.texto
    interaccion.tema = datos.tema.strip().lower() if datos.tema else None
    interaccion.sentimiento = datos.sentimiento
    interaccion.idioma = datos.idioma.strip().lower() if datos.idioma else "es"
    interaccion.pais = datos.pais
    interaccion.estado = datos.estado
    interaccion.ciudad = datos.ciudad
    interaccion.dispositivo = datos.dispositivo
    interaccion.longitud_texto = longitud
    interaccion.reacciones_recibidas = datos.reacciones_recibidas
    interaccion.etiquetas = datos.etiquetas

    db.commit()
    db.refresh(interaccion)

    interaccion_resp = InteraccionResponse.model_validate(interaccion)

    # DIFUSIÓN EN TIEMPO REAL MEDIANTE WEBSOCKETS (Broadcast)
    metricas = calcular_metricas_resumen(db)
    await manager.broadcast({
        "event": "interaccion_actualizada",
        "tipo_operacion": "PUT",
        "id_interaccion": interaccion.id_interaccion,
        "mensaje": f"Interacción {interaccion.id_interaccion} modificada completamente vía PUT.",
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "data": interaccion_resp.model_dump(),
        "metricas": metricas,
    })

    return interaccion_resp


# ============================================================
# 6. ACTUALIZACIÓN PARCIAL (PATCH - 200 OK)
# ============================================================

@router.patch("/{id_interaccion}", response_model=InteraccionResponse, status_code=status.HTTP_200_OK)
async def actualizar_interaccion_parcial(
    id_interaccion: str,
    cambios: InteraccionPatch,
    db: Session = Depends(get_db),
    current_user: UsuarioAdmin = Depends(get_current_user),
):
    """
    Actualiza exclusivamente los campos enviados en el payload.
    Devuelve 404 si no existe la interacción.
    Emite notificación en tiempo real mediante WebSocket a todos los clientes conectados.
    """
    interaccion = (
        db.query(InteraccionComunidad)
        .filter(InteraccionComunidad.id_interaccion == id_interaccion.strip())
        .first()
    )
    if not interaccion:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Interacción con ID '{id_interaccion}' no fue encontrada.",
        )

    datos = cambios.model_dump(exclude_unset=True)

    # Validar usuario si se incluye en los cambios
    if "id_usuario" in datos and datos["id_usuario"] != interaccion.id_usuario:
        usuario = (
            db.query(UsuarioComunidad)
            .filter(UsuarioComunidad.id_usuario == datos["id_usuario"].strip())
            .first()
        )
        if not usuario:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"El usuario con ID '{datos['id_usuario']}' no existe.",
            )
        interaccion.id_usuario = datos["id_usuario"].strip()

    if "texto" in datos:
        interaccion.texto = datos["texto"]
        if "longitud_texto" not in datos and datos["texto"]:
            interaccion.longitud_texto = len(datos["texto"])

    for campo in ["canal", "tipo", "tema", "sentimiento", "idioma", "pais", "estado", "ciudad", "dispositivo", "longitud_texto", "reacciones_recibidas", "etiquetas"]:
        if campo in datos:
            val = datos[campo]
            if isinstance(val, str) and campo in ["canal", "tipo", "tema", "idioma"]:
                val = val.strip().lower()
            setattr(interaccion, campo, val)

    db.commit()
    db.refresh(interaccion)

    interaccion_resp = InteraccionResponse.model_validate(interaccion)

    # DIFUSIÓN EN TIEMPO REAL MEDIANTE WEBSOCKETS (Broadcast)
    metricas = calcular_metricas_resumen(db)
    await manager.broadcast({
        "event": "interaccion_actualizada",
        "tipo_operacion": "PATCH",
        "id_interaccion": interaccion.id_interaccion,
        "mensaje": f"Interacción {interaccion.id_interaccion} actualizada parcialmente vía PATCH.",
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "data": interaccion_resp.model_dump(),
        "metricas": metricas,
    })

    return interaccion_resp


# ============================================================
# 7. ELIMINAR INTERACCIÓN (DELETE - 200 OK)
# ============================================================

@router.delete("/{id_interaccion}", response_model=OperacionExitosaResponse, status_code=status.HTTP_200_OK)
async def eliminar_interaccion(
    id_interaccion: str,
    db: Session = Depends(get_db),
    current_user: UsuarioAdmin = Depends(get_current_user),
):
    """
    Elimina permanentemente una interacción de la base de datos.
    Devuelve 404 si la interacción no existe.
    Emite notificación en tiempo real mediante WebSocket a todos los clientes conectados.
    """
    target_id = id_interaccion.strip()
    interaccion = (
        db.query(InteraccionComunidad)
        .filter(InteraccionComunidad.id_interaccion == target_id)
        .first()
    )
    if not interaccion:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Interacción con ID '{id_interaccion}' no fue encontrada para eliminar.",
        )

    db.delete(interaccion)
    db.commit()

    # DIFUSIÓN EN TIEMPO REAL MEDIANTE WEBSOCKETS (Broadcast)
    metricas = calcular_metricas_resumen(db)
    await manager.broadcast({
        "event": "interaccion_eliminada",
        "tipo_operacion": "DELETE",
        "id_interaccion": target_id,
        "mensaje": f"Interacción {target_id} eliminada permanentemente del sistema vía DELETE.",
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "metricas": metricas,
    })

    return OperacionExitosaResponse(
        mensaje="Interacción eliminada exitosamente del sistema.",
        id_interaccion=target_id,
        detalle="El registro fue removido de la base de datos relacional.",
    )


# ============================================================
# 8. GESTIÓN RÁPIDA DE REACCIONES (POST /reacciones)
# ============================================================

@router.post("/{id_interaccion}/reacciones", response_model=InteraccionResponse, status_code=status.HTTP_200_OK)
async def agregar_reacciones_a_interaccion(
    id_interaccion: str,
    reaccion: ReaccionRequest,
    db: Session = Depends(get_db),
    current_user: UsuarioAdmin = Depends(get_current_user),
):
    """
    Incrementa las reacciones recibidas en una interacción.
    Devuelve 404 si no existe.
    Emite notificación en tiempo real mediante WebSocket a todos los clientes conectados.
    """
    interaccion = (
        db.query(InteraccionComunidad)
        .filter(InteraccionComunidad.id_interaccion == id_interaccion.strip())
        .first()
    )
    if not interaccion:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Interacción con ID '{id_interaccion}' no fue encontrada.",
        )

    interaccion.reacciones_recibidas = (interaccion.reacciones_recibidas or 0) + reaccion.cantidad
    db.commit()
    db.refresh(interaccion)

    interaccion_resp = InteraccionResponse.model_validate(interaccion)

    # DIFUSIÓN EN TIEMPO REAL MEDIANTE WEBSOCKETS (Broadcast)
    metricas = calcular_metricas_resumen(db)
    await manager.broadcast({
        "event": "interaccion_actualizada",
        "tipo_operacion": "REACCION",
        "id_interaccion": interaccion.id_interaccion,
        "mensaje": f"Se registraron {reaccion.cantidad} reacción(es) a la interacción {interaccion.id_interaccion}.",
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "data": interaccion_resp.model_dump(),
        "metricas": metricas,
    })

    return interaccion_resp
