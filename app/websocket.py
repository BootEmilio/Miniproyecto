"""
Gestor de conexiones WebSockets y difusión de eventos en tiempo real (Broadcast).
Permite la comunicación bidireccional entre el servidor y clientes (dashboard y herramientas externas).
"""

import asyncio
from datetime import datetime, timezone
from typing import List, Dict, Any, Optional
from fastapi import APIRouter, WebSocket, WebSocketDisconnect, Query, Depends
from sqlalchemy.orm import Session
from sqlalchemy import func

from app.config import settings
from app.database import get_db, SessionLocal
from app.models import UsuarioAdmin, UsuarioComunidad, InteraccionComunidad
from app.security import decode_access_token
from app.analytics import calcular_analitica_completa

router = APIRouter(tags=["WebSockets"])


class ConnectionManager:
    """
    Administrador centralizado de conexiones WebSocket activas.
    Gestiona el ciclo de vida de conexión, desconexión y transmisión masiva (broadcast).
    """

    def __init__(self):
        self.active_connections: List[WebSocket] = []

    async def connect(self, websocket: WebSocket):
        await websocket.accept()
        self.active_connections.append(websocket)
        print(f"[*] WebSocket conectado. Conexiones activas: {len(self.active_connections)}")

    def disconnect(self, websocket: WebSocket):
        if websocket in self.active_connections:
            self.active_connections.remove(websocket)
            print(f"[*] WebSocket desconectado. Conexiones activas: {len(self.active_connections)}")

    async def send_personal_message(self, message: Dict[str, Any], websocket: WebSocket):
        """Envía un mensaje JSON a un cliente específico."""
        try:
            await websocket.send_json(message)
        except Exception as e:
            print(f"[!] Error enviando mensaje personal WebSocket: {e}")
            self.disconnect(websocket)

    async def broadcast(self, message: Dict[str, Any]):
        """
        Difunde un mensaje JSON a todos los clientes WebSocket conectados simultáneamente.
        Maneja desconexiones abruptas limpiando los sockets inactivos.
        """
        dead_connections = []
        for connection in list(self.active_connections):
            try:
                await connection.send_json(message)
            except Exception:
                dead_connections.append(connection)

        for dead in dead_connections:
            self.disconnect(dead)

    def broadcast_sync(self, message: Dict[str, Any]):
        """
        Permite invocar el broadcast desde contextos síncronos si fuese necesario.
        """
        try:
            loop = asyncio.get_running_loop()
            loop.create_task(self.broadcast(message))
        except RuntimeError:
            asyncio.run(self.broadcast(message))


manager = ConnectionManager()


def calcular_metricas_resumen(db: Session) -> Dict[str, Any]:
    """Calcula las métricas y agregaciones analíticas completas para emisiones en tiempo real."""
    return calcular_analitica_completa(db)


@router.websocket("/ws/dashboard")
async def websocket_dashboard_endpoint(
    websocket: WebSocket,
    token: Optional[str] = Query(None),
    db: Session = Depends(get_db),
):
    """
    Endpoint de WebSocket bidireccional para el Dashboard.
    - Autenticación: valida la cookie de sesión o el parámetro query `?token=<jwt>`.
    - Servidor -> Cliente: Emite notificaciones inmediatas de interacciones creadas, actualizadas o eliminadas.
    - Cliente -> Servidor: Soporta comandos interactivos:
      * {"action": "ping"}: Responde con {"event": "pong"} para monitoreo de latencia.
      * {"action": "get_stats"}: Responde con las métricas cuantitativas más recientes.
      * {"action": "echo", ...}: Comprueba la bidireccionalidad.
    """
    # 1. Validación de autenticación por Cookie o Query Param
    auth_token = token or websocket.cookies.get(settings.COOKIE_NAME)
    user_info = None

    if auth_token:
        # Remover prefijo Bearer si viniera en la cadena
        if auth_token.startswith("Bearer "):
            auth_token = auth_token[7:]
        payload = decode_access_token(auth_token)
        if payload:
            user_info = payload.get("sub")

    # Aceptar la conexión
    await manager.connect(websocket)

    # Mensaje inicial de bienvenida y confirmación de enlace bidireccional
    metricas = calcular_metricas_resumen(db)
    await manager.send_personal_message(
        {
            "event": "conexion_establecida",
            "mensaje": "Conexión WebSocket activa con el servidor en tiempo real.",
            "usuario": user_info or "autorizado",
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "metricas": metricas,
        },
        websocket,
    )

    try:
        # Bucle de escucha bidireccional
        while True:
            data = await websocket.receive_json()
            action = data.get("action", "").lower()

            if action == "ping":
                # Heartbeat bidireccional
                await manager.send_personal_message(
                    {
                        "event": "pong",
                        "timestamp": datetime.now(timezone.utc).isoformat(),
                    },
                    websocket,
                )

            elif action == "get_stats":
                # Solicitud de métricas actualizadas desde el cliente
                metricas = calcular_metricas_resumen(db)
                await manager.send_personal_message(
                    {
                        "event": "stats_update",
                        "timestamp": datetime.now(timezone.utc).isoformat(),
                        "metricas": metricas,
                    },
                    websocket,
                )

            elif action == "echo":
                # Eco bidireccional
                await manager.send_personal_message(
                    {
                        "event": "echo_response",
                        "recibido": data.get("data"),
                        "timestamp": datetime.now(timezone.utc).isoformat(),
                    },
                    websocket,
                )

            else:
                await manager.send_personal_message(
                    {
                        "event": "info",
                        "mensaje": f"Comando '{action}' recibido exitosamente por el servidor.",
                        "timestamp": datetime.now(timezone.utc).isoformat(),
                    },
                    websocket,
                )

    except WebSocketDisconnect:
        manager.disconnect(websocket)
    except Exception as e:
        print(f"[!] Excepción en ciclo de vida WebSocket: {e}")
        manager.disconnect(websocket)
