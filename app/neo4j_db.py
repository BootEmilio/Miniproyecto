"""
Gestión de la conexión a Neo4j Aura como capa analítica del backend híbrido.

PostgreSQL es la fuente de verdad (escritura, transacciones, auditoría).
Neo4j es el almacén de lecturas analíticas (comunidades Louvain, PageRank,
grafo de relaciones entre usuarios e interacciones).

Provee un driver singleton y una dependencia FastAPI `get_neo4j_driver`.
"""

import os
from typing import Optional, Generator
from neo4j import GraphDatabase, Driver
from app.config import settings


_driver: Optional[Driver] = None


def get_neo4j_driver() -> Driver:
    """
    Retorna el driver de Neo4j, inicializándolo perezosamente si aún no existe.
    El driver es thread-safe y está diseñado para reutilizarse entre requests.
    """
    global _driver
    if _driver is None:
        uri = os.getenv("NEO4J_URI", settings.NEO4J_URI)
        user = os.getenv("NEO4J_USER", settings.NEO4J_USER)
        password = os.getenv("NEO4J_PASSWORD", settings.NEO4J_PASSWORD)
        _driver = GraphDatabase.driver(uri, auth=(user, password))
    return _driver


def get_neo4j_session(database: Optional[str] = None):
    """
    Crea una sesión de Neo4j apuntando a la base de datos configurada.
    Útil para operaciones de lectura/escritura analítica directas.
    """
    driver = get_neo4j_driver()
    db = database or settings.NEO4J_DATABASE
    return driver.session(database=db)


def close_neo4j_driver() -> None:
    """
    Cierra el driver de Neo4j si está inicializado.
    Se invoca al apagar la aplicación (lifespan cleanup).
    """
    global _driver
    if _driver is not None:
        _driver.close()
        _driver = None


def test_neo4j_connection() -> dict:
    """
    Verifica la conectividad a Neo4j ejecutando una consulta trivial.
    """
    try:
        driver = get_neo4j_driver()
        with driver.session(database=settings.NEO4J_DATABASE) as session:
            result = session.run("RETURN 1 AS test")
            record = result.single()
            return {"status": "ok", "conectado": True, "test": record["test"] if record else None}
    except Exception as error:
        return {"status": "error", "mensaje": str(error), "conectado": False}


def get_neo4j_driver_dependency() -> Generator[Driver, None, None]:
    """
    Dependencia de FastAPI que provee el driver de Neo4j por request.
    No cierra el driver al finalizar (es un singleton compartido).
    """
    yield get_neo4j_driver()


# Alias para claridad en las rutas: get_neo4j_driver como dependencia directa
get_neo4j = get_neo4j_driver_dependency
