"""
Endpoints REST de la capa analítica Neo4j.

Neo4j es el almacén de lecturas analíticas: comunidades Louvain,
usuarios influyentes (PageRank) y grafo de relaciones entre usuarios.
PostgreSQL sigue siendo la fuente de verdad para escritura y transacciones.
"""

from typing import Dict, Any, List, Optional
from fastapi import APIRouter, Depends, HTTPException, status, Query
from neo4j import Driver

from app.neo4j_db import get_neo4j_driver_dependency, test_neo4j_connection, close_neo4j_driver
from app.dependencies import get_current_user
from app.models import UsuarioAdmin
from app.schemas import (
    ComunidadDetectada,
    UsuarioInfluente,
    GrafoInteracciones,
    NodoGrafo,
    AristaGrafo,
    ResultadoETLNeo4j,
)

router = APIRouter(prefix="/api/neo4j", tags=["Neo4j Analítica"])


@router.get("/estado-conexion")
def get_neo4j_connection_status(
    current_user: UsuarioAdmin = Depends(get_current_user),
) -> Dict[str, Any]:
    """
    Verifica la conectividad a Neo4j Aura.
    """
    return test_neo4j_connection()


@router.get("/comunidades", response_model=List[ComunidadDetectada])
def get_comunidades(
    driver: Driver = Depends(get_neo4j_driver_dependency),
    current_user: UsuarioAdmin = Depends(get_current_user),
    limit: int = Query(100, ge=1, le=1000),
):
    """
    Retorna las comunidades detectadas por Louvain almacenadas en Neo4j.
    Los datos provienen de la tabla `comunidad_detectada` de PostgreSQL
    sincronizada vía ETL.
    """
    with driver.session(database=None) as session:
        # Consulta única: comunidades con sus usuarios (evita N+1)
        result = session.run(
            "MATCH (u:Usuario)-[:PERTENECE_A]->(c:Comunidad) "
            "RETURN c.id_comunidad AS id_comunidad, "
            "c.densidad AS densidad, c.fecha_calculo AS fecha_calculo, "
            "collect(u.id_usuario) AS usuarios "
            "ORDER BY c.id_comunidad LIMIT $limit",
            limit=limit,
        )
        comunidades = []
        for record in result:
            cid = record["id_comunidad"]
            usuarios = record["usuarios"] or []
            for id_usuario in usuarios:
                comunidades.append(
                    ComunidadDetectada(
                        id_usuario=str(id_usuario),
                        id_comunidad=int(cid) if cid is not None else 0,
                        densidad=record["densidad"],
                        fecha_calculo=str(record["fecha_calculo"]) if record["fecha_calculo"] else None,
                    )
                )
        return comunidades


@router.get("/usuarios-influentes", response_model=List[UsuarioInfluente])
def get_usuarios_influentes(
    driver: Driver = Depends(get_neo4j_driver_dependency),
    current_user: UsuarioAdmin = Depends(get_current_user),
    limit: int = Query(20, ge=1, le=100),
):
    """
    Retorna los usuarios más influyentes según PageRank calculado en Neo4j.
    """
    with driver.session(database=None) as session:
        result = session.run(
            "MATCH (u:Usuario) "
            "WHERE u.score_centralidad IS NOT NULL "
            "RETURN u.id_usuario AS id_usuario, u.score_centralidad AS score_centralidad, "
            "u.algoritmo AS algoritmo, u.fecha_calculo AS fecha_calculo "
            "ORDER BY u.score_centralidad DESC LIMIT $limit",
            limit=limit,
        )
        return [
            UsuarioInfluente(
                id_usuario=record["id_usuario"],
                score_centralidad=float(record["score_centralidad"]) if record["score_centralidad"] is not None else 0.0,
                algoritmo=record["algoritmo"],
                fecha_calculo=str(record["fecha_calculo"]) if record["fecha_calculo"] else None,
            )
            for record in result
        ]


@router.get("/grafo", response_model=GrafoInteracciones)
def get_grafo_interacciones(
    driver: Driver = Depends(get_neo4j_driver_dependency),
    current_user: UsuarioAdmin = Depends(get_current_user),
    limit_nodos: int = Query(200, ge=1, le=1000),
    limit_aristas: int = Query(500, ge=1, le=2000),
):
    """
    Retorna el grafo de relaciones entre usuarios e interacciones desde Neo4j.
    Útil para visualización de redes y análisis de comunidades.
    """
    with driver.session(database=None) as session:
        # Nodos de tipo Usuario
        nodos_result = session.run(
            "MATCH (u:Usuario) RETURN u.id_usuario AS id, 'Usuario' AS etiqueta, u AS props "
            "LIMIT $limit_nodos",
            limit_nodos=limit_nodos,
        )
        nodos: List[NodoGrafo] = []
        for record in nodos_result:
            props = dict(record["props"]) if record["props"] else {}
            nodos.append(NodoGrafo(id=record["id"], etiqueta="Usuario", propiedades=props))

        # Nodos de tipo Interaccion
        inter_result = session.run(
            "MATCH (i:Interaccion) RETURN i.id_interaccion AS id, 'Interaccion' AS etiqueta, i AS props "
            "LIMIT $limit_nodos",
            limit_nodos=limit_nodos,
        )
        for record in inter_result:
            props = dict(record["props"]) if record["props"] else {}
            nodos.append(NodoGrafo(id=record["id"], etiqueta="Interaccion", propiedades=props))

        # Aristas de tipo INTERACTUO_CON (Usuario-Usuario)
        aristas_result = session.run(
            "MATCH (u1:Usuario)-[r:INTERACTUO_CON]-(u2:Usuario) "
            "RETURN u1.id_usuario AS origen, u2.id_usuario AS destino, type(r) AS tipo, r AS props "
            "LIMIT $limit_aristas",
            limit_aristas=limit_aristas,
        )
        aristas: List[AristaGrafo] = []
        for record in aristas_result:
            props = dict(record["props"]) if record["props"] else {}
            aristas.append(
                AristaGrafo(
                    origen=record["origen"],
                    destino=record["destino"],
                    tipo=record["tipo"],
                    propiedades=props,
                )
            )

        # Aristas de tipo REALIZO (Usuario-Interaccion)
        aristas2_result = session.run(
            "MATCH (u:Usuario)-[r:REALIZO]->(i:Interaccion) "
            "RETURN u.id_usuario AS origen, i.id_interaccion AS destino, type(r) AS tipo, r AS props "
            "LIMIT $limit_aristas",
            limit_aristas=limit_aristas,
        )
        for record in aristas2_result:
            props = dict(record["props"]) if record["props"] else {}
            aristas.append(
                AristaGrafo(
                    origen=record["origen"],
                    destino=record["destino"],
                    tipo=record["tipo"],
                    propiedades=props,
                )
            )

        return GrafoInteracciones(nodos=nodos, aristas=aristas)


@router.post("/sincronizar-etl", response_model=ResultadoETLNeo4j)
def sincronizar_etl_postgres_neo4j(
    current_user: UsuarioAdmin = Depends(get_current_user),
    driver: Driver = Depends(get_neo4j_driver_dependency),
) -> ResultadoETLNeo4j:
    """
    Dispara manualmente la sincronización ETL de PostgreSQL → Neo4j.

    Carga en Neo4j:
    - Nodos Usuario desde `usuario_comunidad`
    - Nodos Interaccion desde `interaccion_comunidad`
    - Relaciones INTERACTUO_CON entre usuarios que comparten interacciones
    - Relaciones REALIZO entre usuarios e interacciones
    - Comunidades Louvain y PageRank desde PostgreSQL (tabla `comunidad_detectada`, `usuario_influyente`)
    """
    from pipeline import actividad_8_cargar_bd
    from pathlib import Path

    BASE_DIR = Path(__file__).resolve().parent.parent.parent
    usuarios_path = str(BASE_DIR / "datos_depurados" / "usuarios_depurados.csv")
    interacciones_path = str(BASE_DIR / "datos_depurados" / "interacciones_depuradas.csv")

    try:
        resultado = actividad_8_cargar_bd(usuarios_path, interacciones_path)

        return ResultadoETLNeo4j(
            estado="exito",
            usuarios_cargados=resultado.get("usuarios_cargados", 0),
            interacciones_cargadas=resultado.get("interacciones_cargadas", 0),
            comunidades_detectadas=resultado.get("comunidades_detectadas", 0),
            usuarios_influentes=resultado.get("usuarios_influentes", 0),
            mensaje="ETL PostgreSQL → Neo4j ejecutado correctamente",
            detalle=None,
        )
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Error ejecutando ETL: {str(exc)}",
        )
