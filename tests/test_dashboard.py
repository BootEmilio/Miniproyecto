"""
Pruebas para las rutas protegidas del Dashboard y endpoints de analítica.
"""

from app.config import settings


def test_dashboard_route_redirects_when_unauthenticated(client):
    """
    Verifica que intentar acceder al dashboard sin autenticación
    redirige automáticamente al formulario de login con aviso.
    """
    response = client.get("/dashboard", follow_redirects=False)
    assert response.status_code == 303
    assert "/login" in response.headers["location"]


def test_dashboard_route_accessible_when_authenticated(client):
    """
    Verifica que al poseer sesión válida (cookie HTTP-only),
    la ruta /dashboard responde 200 con la plantilla HTML correspondiente.
    """
    # 1. Login para generar cookie de sesión
    login_resp = client.post(
        "/api/auth/login",
        json={
            "username_or_email": "admin_test",
            "password": "AdminTestPass123!",
        },
    )
    assert login_resp.status_code == 200

    # 2. Acceder al dashboard
    dashboard_resp = client.get("/dashboard")
    assert dashboard_resp.status_code == 200
    assert "Dashboard Analítico" in dashboard_resp.text
    assert "Indicadores Dinámicos" in dashboard_resp.text
    assert "Salir" in dashboard_resp.text


def test_dashboard_stats_endpoint_requires_auth(client):
    """Verifica que el endpoint REST /api/dashboard/stats esté protegido."""
    response = client.get("/api/dashboard/stats")
    assert response.status_code == 401


def test_dashboard_stats_endpoint_with_auth(client):
    """Verifica que el endpoint REST retorne las métricas tras autenticarse."""
    login_resp = client.post(
        "/api/auth/login",
        json={
            "username_or_email": "admin_test",
            "password": "AdminTestPass123!",
        },
    )
    token = login_resp.json()["access_token"]

    response = client.get(
        "/api/dashboard/stats",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert response.status_code == 200
    data = response.json()
    assert "total_usuarios" in data
    assert "usuarios_activos" in data
    assert "usuarios_en_riesgo" in data
    assert "total_interacciones" in data
    assert "sentimiento_promedio" in data
    assert "usuarios_riesgo_recientes" in data


def test_web_logout_clears_cookie_and_redirects(client):
    """Verifica que /logout elimine la cookie y redirija al login."""
    # Iniciar sesión primero
    client.post(
        "/api/auth/login",
        json={
            "username_or_email": "admin_test",
            "password": "AdminTestPass123!",
        },
    )

    # Invocar ruta de logout
    response = client.get("/logout", follow_redirects=False)
    assert response.status_code == 303
    assert "/login?logout=success" in response.headers["location"]

    # Acceder a dashboard después de logout debe ser rechazado
    dash_resp = client.get("/dashboard", follow_redirects=False)
    assert dash_resp.status_code == 303
    assert "/login" in dash_resp.headers["location"]


def test_dashboard_analytics_endpoint_with_auth(client):
    """
    Verifica que /api/dashboard/analytics retorne el conjunto completo de
    indicadores con fundamento matemático, distribuciones para gráficas
    (barras, dona, mapa de calor, tendencias) y metadatos de BD.
    """
    login_resp = client.post(
        "/api/auth/login",
        json={
            "username_or_email": "admin_test",
            "password": "AdminTestPass123!",
        },
    )
    token = login_resp.json()["access_token"]

    response = client.get(
        "/api/dashboard/analytics",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert response.status_code == 200
    data = response.json()

    # Indicadores matemáticos
    assert "total_usuarios" in data
    assert "total_interacciones" in data
    assert "sentimiento_promedio" in data
    assert "desviacion_sentimiento" in data
    assert "total_reacciones" in data
    assert "reacciones_promedio" in data
    assert "indice_salud_comunidad" in data
    assert "tasa_riesgo_pct" in data

    # Gráficas
    assert "distribucion_polaridad" in data
    assert "top_temas" in data
    assert "top_canales" in data
    assert "mapa_calor" in data
    assert "canales" in data["mapa_calor"]
    assert "temas" in data["mapa_calor"]
    assert "celdas" in data["mapa_calor"]
    assert "tendencia_historica" in data

    # Definiciones matemáticas y base de datos
    assert "definiciones_matematicas" in data
    assert "sentimiento_promedio" in data["definiciones_matematicas"]
    assert "indice_salud_comunidad" in data["definiciones_matematicas"]
    assert "db_info" in data


def test_dashboard_definiciones_matematicas_endpoint(client):
    """Verifica que el catálogo formal de definiciones matemáticas esté disponible."""
    login_resp = client.post(
        "/api/auth/login",
        json={
            "username_or_email": "admin_test",
            "password": "AdminTestPass123!",
        },
    )
    token = login_resp.json()["access_token"]

    response = client.get(
        "/api/dashboard/definiciones-matematicas",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert response.status_code == 200
    defs = response.json()
    assert "sentimiento_promedio" in defs
    assert "formula" in defs["sentimiento_promedio"]
    assert "indice_salud_comunidad" in defs
    assert "intensidad_mapa_calor" in defs

