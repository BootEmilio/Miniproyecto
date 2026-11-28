"""
Pruebas para la comunicación bidireccional y difusión de eventos mediante WebSockets.
"""

import pytest
from app.config import settings


@pytest.fixture
def auth_token(client):
    """Obtiene un token JWT válido para las peticiones."""
    resp = client.post(
        "/api/auth/login",
        json={
            "username_or_email": "admin_test",
            "password": "AdminTestPass123!",
        },
    )
    assert resp.status_code == 200
    return resp.json()["access_token"]


def test_websocket_connection_and_initial_event(client, auth_token):
    """
    Verifica que el cliente WebSocket pueda conectarse al endpoint /ws/dashboard
    y reciba inmediatamente el evento 'conexion_establecida' con métricas.
    """
    with client.websocket_connect(f"/ws/dashboard?token={auth_token}") as websocket:
        data = websocket.receive_json()
        assert data["event"] == "conexion_establecida"
        assert "metricas" in data
        assert data["usuario"] == "admin_test"


def test_websocket_bidirectional_ping_pong(client, auth_token):
    """
    Verifica la comunicación bidireccional cliente -> servidor -> cliente (ping -> pong).
    """
    with client.websocket_connect(f"/ws/dashboard?token={auth_token}") as websocket:
        # Descartar mensaje de bienvenida
        _ = websocket.receive_json()

        # Enviar comando ping desde el cliente
        websocket.send_json({"action": "ping"})

        # Recibir respuesta pong del servidor
        response = websocket.receive_json()
        assert response["event"] == "pong"
        assert "timestamp" in response


def test_websocket_bidirectional_get_stats(client, auth_token):
    """
    Verifica que el cliente pueda solicitar métricas cuantitativas en vivo por WebSocket.
    """
    with client.websocket_connect(f"/ws/dashboard?token={auth_token}") as websocket:
        _ = websocket.receive_json()

        # Solicitar actualización de métricas
        websocket.send_json({"action": "get_stats"})

        response = websocket.receive_json()
        assert response["event"] == "stats_update"
        assert "metricas" in response
        assert "total_interacciones" in response["metricas"]
        assert "sentimiento_promedio" in response["metricas"]


def test_websocket_broadcast_on_interaction_created(client, auth_token):
    """
    Verifica que al registrar una nueva interacción vía API REST (simulando Postman),
    el servidor difunda en tiempo real el evento 'interaccion_creada' a los clientes WebSocket.
    """
    with client.websocket_connect(f"/ws/dashboard?token={auth_token}") as websocket:
        _ = websocket.receive_json()

        # Simular envío externo (Postman) mediante POST /api/interacciones
        post_resp = client.post(
            "/api/interacciones",
            headers={"Authorization": f"Bearer {auth_token}"},
            json={
                "id_usuario": "U_TEST_01",
                "texto": "Mensaje creado externamente desde Postman",
                "canal": "telegram",
                "tema": "videojuegos",
                "sentimiento": 0.88,
                "reacciones_recibidas": 7,
            },
        )
        assert post_resp.status_code == 201
        created_id = post_resp.json()["id_interaccion"]

        # El cliente WebSocket debe recibir la notificación del evento de inmediato
        ws_event = websocket.receive_json()
        assert ws_event["event"] == "interaccion_creada"
        assert ws_event["tipo_operacion"] == "POST"
        assert ws_event["id_interaccion"] == created_id
        assert ws_event["data"]["texto"] == "Mensaje creado externamente desde Postman"
        assert ws_event["data"]["sentimiento"] == 0.88
        assert "metricas" in ws_event


def test_websocket_broadcast_on_interaction_updated(client, auth_token):
    """
    Verifica que al modificar una interacción (PUT/PATCH),
    el servidor difunda en tiempo real el evento 'interaccion_actualizada'.
    """
    with client.websocket_connect(f"/ws/dashboard?token={auth_token}") as websocket:
        _ = websocket.receive_json()

        # 1. Crear interacción
        post_resp = client.post(
            "/api/interacciones",
            headers={"Authorization": f"Bearer {auth_token}"},
            json={"id_usuario": "U_TEST_01", "texto": "Original"},
        )
        target_id = post_resp.json()["id_interaccion"]
        _ = websocket.receive_json()  # Consumir evento de creación

        # 2. Modificar con PATCH
        patch_resp = client.patch(
            f"/api/interacciones/{target_id}",
            headers={"Authorization": f"Bearer {auth_token}"},
            json={"texto": "Texto modificado vía PATCH", "sentimiento": -0.5},
        )
        assert patch_resp.status_code == 200

        # 3. WebSocket recibe notificación
        ws_event = websocket.receive_json()
        assert ws_event["event"] == "interaccion_actualizada"
        assert ws_event["tipo_operacion"] == "PATCH"
        assert ws_event["id_interaccion"] == target_id
        assert ws_event["data"]["texto"] == "Texto modificado vía PATCH"
        assert ws_event["data"]["sentimiento"] == -0.5


def test_websocket_broadcast_on_interaction_deleted(client, auth_token):
    """
    Verifica que al eliminar una interacción (DELETE),
    el servidor difunda en tiempo real el evento 'interaccion_eliminada'.
    """
    with client.websocket_connect(f"/ws/dashboard?token={auth_token}") as websocket:
        _ = websocket.receive_json()

        # 1. Crear
        post_resp = client.post(
            "/api/interacciones",
            headers={"Authorization": f"Bearer {auth_token}"},
            json={"id_usuario": "U_TEST_01", "texto": "Para borrar"},
        )
        target_id = post_resp.json()["id_interaccion"]
        _ = websocket.receive_json()  # Consumir creación

        # 2. Eliminar vía DELETE
        del_resp = client.delete(
            f"/api/interacciones/{target_id}",
            headers={"Authorization": f"Bearer {auth_token}"},
        )
        assert del_resp.status_code == 200

        # 3. WebSocket recibe notificación de eliminación
        ws_event = websocket.receive_json()
        assert ws_event["event"] == "interaccion_eliminada"
        assert ws_event["tipo_operacion"] == "DELETE"
        assert ws_event["id_interaccion"] == target_id


def test_websocket_metrics_reflect_modifications_and_deletions(client, auth_token):
    """
    Verifica que las modificaciones y eliminaciones de registros se reflejen
    correctamente en los cálculos matemáticos transmitidos por WebSockets.
    """
    with client.websocket_connect(f"/ws/dashboard?token={auth_token}") as websocket:
        init_event = websocket.receive_json()
        base_total = init_event["metricas"]["total_interacciones"]

        # 1. Crear interacción con sentimiento extremo (+1.0)
        post_resp = client.post(
            "/api/interacciones",
            headers={"Authorization": f"Bearer {auth_token}"},
            json={
                "id_usuario": "U_TEST_01",
                "canal": "telegram",
                "tema": "videojuegos",
                "sentimiento": 1.0,
                "reacciones_recibidas": 20,
            },
        )
        assert post_resp.status_code == 201
        created_id = post_resp.json()["id_interaccion"]

        post_event = websocket.receive_json()
        assert post_event["metricas"]["total_interacciones"] == base_total + 1
        assert "mapa_calor" in post_event["metricas"]
        assert "indice_salud_comunidad" in post_event["metricas"]

        # 2. Modificar con PATCH: cambiar sentimiento a -1.0 y reacciones a 0
        patch_resp = client.patch(
            f"/api/interacciones/{created_id}",
            headers={"Authorization": f"Bearer {auth_token}"},
            json={"sentimiento": -1.0, "reacciones_recibidas": 0},
        )
        assert patch_resp.status_code == 200

        patch_event = websocket.receive_json()
        assert patch_event["metricas"]["total_interacciones"] == base_total + 1
        # El sentimiento promedio debió disminuir tras el cambio a -1.0
        assert patch_event["metricas"]["sentimiento_promedio"] < post_event["metricas"]["sentimiento_promedio"]

        # 3. Eliminar con DELETE: el conteo debe regresar exactamente al valor inicial
        del_resp = client.delete(
            f"/api/interacciones/{created_id}",
            headers={"Authorization": f"Bearer {auth_token}"},
        )
        assert del_resp.status_code == 200

        del_event = websocket.receive_json()
        assert del_event["metricas"]["total_interacciones"] == base_total

