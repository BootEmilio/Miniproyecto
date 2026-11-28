"""
Pruebas integrales para la API REST de consulta histórica y administración de interacciones.
Valida todas las operaciones CRUD, filtros analíticos y códigos HTTP (200, 201, 400, 401, 404, 422).
"""

import pytest


@pytest.fixture
def auth_headers(client):
    """Fixture que realiza login y devuelve cabecera Authorization con token Bearer."""
    resp = client.post(
        "/api/auth/login",
        json={
            "username_or_email": "admin_test",
            "password": "AdminTestPass123!",
        },
    )
    assert resp.status_code == 200
    token = resp.json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


# ============================================================
# 1. PRUEBAS DE CONSULTA HISTÓRICA Y FILTRADO (GET /api/interacciones)
# ============================================================

def test_listar_interacciones_sin_autenticacion(client):
    """Verifica que la consulta requiera autenticación (401)."""
    response = client.get("/api/interacciones")
    assert response.status_code == 401


def test_listar_interacciones_autenticado(client, auth_headers):
    """Verifica la consulta exitosa paginada de interacciones (200 OK)."""
    response = client.get("/api/interacciones", headers=auth_headers)
    assert response.status_code == 200
    data = response.json()
    assert "total" in data
    assert "page" in data
    assert "page_size" in data
    assert "items" in data
    assert isinstance(data["items"], list)
    assert len(data["items"]) >= 1


def test_listar_interacciones_con_filtros(client, auth_headers):
    """Verifica filtrado histórico por tema, canal y rango de sentimiento."""
    # Filtro por tema existente
    resp_tema = client.get(
        "/api/interacciones?tema=arte_comisiones",
        headers=auth_headers,
    )
    assert resp_tema.status_code == 200
    items = resp_tema.json()["items"]
    assert all(it["tema"] == "arte_comisiones" for it in items)

    # Filtro por canal
    resp_canal = client.get(
        "/api/interacciones?canal=facebook",
        headers=auth_headers,
    )
    assert resp_canal.status_code == 200
    assert len(resp_canal.json()["items"]) >= 1


def test_listar_interacciones_validacion_rangos_invalidos(client, auth_headers):
    """Verifica códigos HTTP 400 ante rangos lógicamente invertidos."""
    # Sentimiento mínimo > máximo
    resp1 = client.get(
        "/api/interacciones?sentimiento_min=0.8&sentimiento_max=0.2",
        headers=auth_headers,
    )
    assert resp1.status_code == 400
    assert "sentimiento_min" in resp1.json()["detail"]

    # Fecha inicio > fecha fin
    resp2 = client.get(
        "/api/interacciones?fecha_inicio=2026-11-20&fecha_fin=2026-10-01",
        headers=auth_headers,
    )
    assert resp2.status_code == 400
    assert "fecha_inicio" in resp2.json()["detail"]


# ============================================================
# 2. PRUEBAS DE DETALLE (GET /api/interacciones/{id})
# ============================================================

def test_obtener_interaccion_por_id_existente(client, auth_headers):
    """Verifica consulta de detalle de interacción con datos del autor (200 OK)."""
    response = client.get("/api/interacciones/I_TEST_01", headers=auth_headers)
    assert response.status_code == 200
    data = response.json()
    assert data["id_interaccion"] == "I_TEST_01"
    assert data["id_usuario"] == "U_TEST_01"
    assert data["usuario_alias"] == "PixelTest"
    assert data["usuario_estatus"] == "en_riesgo"


def test_obtener_interaccion_por_id_inexistente(client, auth_headers):
    """Verifica código HTTP 404 Not Found ante recurso inexistente."""
    response = client.get("/api/interacciones/I_INEXISTENTE_999", headers=auth_headers)
    assert response.status_code == 404
    assert "no fue encontrada" in response.json()["detail"]


# ============================================================
# 3. PRUEBAS DE CREACIÓN (POST /api/interacciones - 201 Created)
# ============================================================

def test_crear_interaccion_exitosa(client, auth_headers):
    """Verifica creación de interacción con validación y código HTTP 201."""
    payload = {
        "id_usuario": "U_TEST_01",
        "texto": "Nueva interacción de prueba para API REST",
        "canal": "telegram",
        "tipo": "mensaje",
        "tema": "videojuegos",
        "sentimiento": 0.85,
        "idioma": "es",
        "dispositivo": "Android",
        "reacciones_recibidas": 2,
        "etiquetas": "juegos|comunidad",
    }
    response = client.post("/api/interacciones", json=payload, headers=auth_headers)
    assert response.status_code == 201
    data = response.json()
    assert data["id_usuario"] == "U_TEST_01"
    assert data["tema"] == "videojuegos"
    assert data["sentimiento"] == 0.85
    assert data["longitud_texto"] == len(payload["texto"])
    assert "id_interaccion" in data
    assert "Location" in response.headers
    assert response.headers["Location"].startswith("/api/interacciones/")


def test_crear_interaccion_usuario_inexistente(client, auth_headers):
    """Verifica rechazo con código 400 si el usuario referenciado no existe."""
    payload = {
        "id_usuario": "U_FANTASMA_999",
        "texto": "Texto de prueba",
    }
    response = client.post("/api/interacciones", json=payload, headers=auth_headers)
    assert response.status_code == 400
    assert "no existe" in response.json()["detail"]


def test_crear_interaccion_sentimiento_invalido(client, auth_headers):
    """Verifica validación de esquema Pydantic (422) si el sentimiento está fuera de rango."""
    payload = {
        "id_usuario": "U_TEST_01",
        "texto": "Sentimiento fuera de rango",
        "sentimiento": 3.5,  # Debe ser <= 1.0
    }
    response = client.post("/api/interacciones", json=payload, headers=auth_headers)
    assert response.status_code == 422


def test_crear_interaccion_id_duplicado(client, auth_headers):
    """Verifica rechazo con 400 si se envía un id_interaccion duplicado."""
    payload = {
        "id_interaccion": "I_TEST_01",  # Ya existe
        "id_usuario": "U_TEST_01",
        "texto": "Intento de duplicación",
    }
    response = client.post("/api/interacciones", json=payload, headers=auth_headers)
    assert response.status_code == 400
    assert "Ya existe" in response.json()["detail"]


# ============================================================
# 4. PRUEBAS DE ACTUALIZACIÓN (PUT y PATCH)
# ============================================================

def test_actualizar_interaccion_put_completo(client, auth_headers):
    """Verifica reemplazo completo con PUT (200 OK)."""
    # 1. Crear interacción primero
    crear_resp = client.post(
        "/api/interacciones",
        json={"id_usuario": "U_TEST_01", "texto": "Original"},
        headers=auth_headers,
    )
    nuevo_id = crear_resp.json()["id_interaccion"]

    # 2. Actualizar con PUT
    put_payload = {
        "id_usuario": "U_TEST_02",
        "texto": "Texto completamente modificado vía PUT",
        "canal": "instagram",
        "tipo": "comentario",
        "tema": "musica",
        "sentimiento": -0.4,
        "idioma": "es",
        "dispositivo": "iOS",
        "reacciones_recibidas": 10,
        "etiquetas": "musica|rock",
    }
    put_resp = client.put(f"/api/interacciones/{nuevo_id}", json=put_payload, headers=auth_headers)
    assert put_resp.status_code == 200
    data = put_resp.json()
    assert data["id_usuario"] == "U_TEST_02"
    assert data["texto"] == "Texto completamente modificado vía PUT"
    assert data["tema"] == "musica"
    assert data["reacciones_recibidas"] == 10


def test_actualizar_interaccion_patch_parcial(client, auth_headers):
    """Verifica actualización parcial con PATCH (200 OK)."""
    crear_resp = client.post(
        "/api/interacciones",
        json={"id_usuario": "U_TEST_01", "texto": "Original", "sentimiento": 0.1},
        headers=auth_headers,
    )
    nuevo_id = crear_resp.json()["id_interaccion"]

    # Modificar únicamente el sentimiento y el tema
    patch_resp = client.patch(
        f"/api/interacciones/{nuevo_id}",
        json={"sentimiento": 0.95, "tema": "eventos_convenciones"},
        headers=auth_headers,
    )
    assert patch_resp.status_code == 200
    data = patch_resp.json()
    assert data["sentimiento"] == 0.95
    assert data["tema"] == "eventos_convenciones"
    assert data["texto"] == "Original"  # Se conserva el texto


def test_actualizar_interaccion_inexistente(client, auth_headers):
    """Verifica 404 al intentar actualizar una interacción inexistente."""
    resp = client.put(
        "/api/interacciones/I_FANTASMA_000",
        json={"id_usuario": "U_TEST_01", "texto": "X", "reacciones_recibidas": 0},
        headers=auth_headers,
    )
    assert resp.status_code == 404


# ============================================================
# 5. PRUEBAS DE ELIMINACIÓN (DELETE /api/interacciones/{id})
# ============================================================

def test_eliminar_interaccion_exitosa(client, auth_headers):
    """Verifica eliminación de interacción y posterior 404 (200 OK)."""
    # 1. Crear
    crear = client.post(
        "/api/interacciones",
        json={"id_usuario": "U_TEST_01", "texto": "Interacción para borrar"},
        headers=auth_headers,
    )
    target_id = crear.json()["id_interaccion"]

    # 2. Eliminar
    del_resp = client.delete(f"/api/interacciones/{target_id}", headers=auth_headers)
    assert del_resp.status_code == 200
    assert "eliminada exitosamente" in del_resp.json()["mensaje"]

    # 3. Verificar que ya no existe
    get_resp = client.get(f"/api/interacciones/{target_id}", headers=auth_headers)
    assert get_resp.status_code == 404


def test_eliminar_interaccion_inexistente(client, auth_headers):
    """Verifica 404 al intentar borrar interacción que no existe."""
    del_resp = client.delete("/api/interacciones/I_INEXISTENTE_XYZ", headers=auth_headers)
    assert del_resp.status_code == 404


# ============================================================
# 6. PRUEBAS DE REACCIONES (POST /reacciones)
# ============================================================

def test_agregar_reacciones_a_interaccion(client, auth_headers):
    """Verifica incremento de reacciones recibidas (200 OK)."""
    resp = client.post(
        "/api/interacciones/I_TEST_01/reacciones",
        json={"cantidad": 5},
        headers=auth_headers,
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["reacciones_recibidas"] >= 8  # 3 iniciales + 5


# ============================================================
# 7. PRUEBAS DE ESTADÍSTICAS HISTÓRICAS (GET /historico/estadisticas)
# ============================================================

def test_estadisticas_historicas(client, auth_headers):
    """Verifica consulta de métricas y agregaciones analíticas históricas."""
    resp = client.get("/api/interacciones/historico/estadisticas", headers=auth_headers)
    assert resp.status_code == 200
    data = resp.json()
    assert "total_interacciones" in data
    assert "sentimiento_promedio" in data
    assert "top_temas" in data
    assert "distribucion_canales" in data
    assert "distribucion_dispositivos" in data
    assert "tendencia_historica" in data


# ============================================================
# 8. PRUEBAS DE HISTORIAL POR USUARIO (GET /api/usuarios/{id}/interacciones)
# ============================================================

def test_historial_interacciones_usuario_existente(client, auth_headers):
    """Verifica consulta histórica de interacciones de un usuario específico."""
    resp = client.get("/api/usuarios/U_TEST_01/interacciones", headers=auth_headers)
    assert resp.status_code == 200
    data = resp.json()
    assert data["id_usuario"] == "U_TEST_01"
    assert data["total_interacciones"] >= 1
    assert isinstance(data["interacciones"], list)


def test_historial_interacciones_usuario_inexistente(client, auth_headers):
    """Verifica 404 al consultar historial de un usuario inexistente."""
    resp = client.get("/api/usuarios/U_NO_EXISTE/interacciones", headers=auth_headers)
    assert resp.status_code == 404
