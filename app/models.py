"""
Modelos ORM de SQLAlchemy para usuarios autorizados del sistema y entidades de la comunidad.
"""

from datetime import datetime, timezone
from sqlalchemy import (
    Column,
    Integer,
    String,
    Boolean,
    DateTime,
    Float,
    Text,
    ForeignKey,
    func,
)
from sqlalchemy.orm import relationship
from app.database import Base


class UsuarioAdmin(Base):
    """
    Usuarios autorizados con credenciales para acceder al sistema y dashboard.
    Las contraseñas se almacenan SIEMPRE en formato hash (bcrypt), nunca en texto plano.
    """
    __tablename__ = "usuarios_admin"

    id = Column(Integer, primary_key=True, index=True)
    username = Column(String(50), unique=True, index=True, nullable=False)
    email = Column(String(120), unique=True, index=True, nullable=False)
    hashed_password = Column(String(255), nullable=False)
    nombre_completo = Column(String(100), nullable=True)
    rol = Column(String(30), default="administrador", nullable=False)
    activo = Column(Boolean, default=True, nullable=False)
    fecha_creacion = Column(DateTime, default=lambda: datetime.now(timezone.utc), nullable=False)
    ultimo_login = Column(DateTime, nullable=True)

    def __repr__(self):
        return f"<UsuarioAdmin(id={self.id}, username='{self.username}', rol='{self.rol}')>"


class UsuarioComunidad(Base):
    """
    Entidad de usuarios de la comunidad virtual (datos depurados).
    """
    __tablename__ = "usuario_comunidad"

    id_usuario = Column(String(20), primary_key=True, index=True)
    alias = Column(String(100), index=True, nullable=True)
    fecha_ingreso = Column(String(30), nullable=True)
    pais = Column(String(50), nullable=True)
    estado = Column(String(50), nullable=True)
    ciudad = Column(String(50), nullable=True)
    latitud = Column(Float, nullable=True)
    longitud = Column(Float, nullable=True)
    zona_horaria = Column(String(50), nullable=True)
    rango_edad = Column(String(20), nullable=True)
    especie_fursona = Column(String(50), nullable=True)
    interes_principal = Column(String(50), nullable=True)
    plataforma_principal = Column(String(50), nullable=True)
    es_artista = Column(Boolean, nullable=True)
    mensajes_30d = Column(Integer, default=0)
    reacciones_30d = Column(Integer, default=0)
    eventos_asistidos = Column(Integer, default=0)
    comisiones_compradas = Column(Integer, default=0)
    sentimiento_promedio = Column(Float, nullable=True)
    ultima_actividad = Column(String(30), nullable=True)
    estatus = Column(String(30), default="activo")
    consentimiento_datos = Column(Boolean, default=True)

    interacciones = relationship("InteraccionComunidad", back_populates="usuario")


class InteraccionComunidad(Base):
    """
    Entidad de interacciones registradas en la comunidad virtual.
    """
    __tablename__ = "interaccion_comunidad"

    id_interaccion = Column(String(20), primary_key=True, index=True)
    id_usuario = Column(String(20), ForeignKey("usuario_comunidad.id_usuario"), index=True, nullable=False)
    timestamp = Column(String(50), nullable=True, index=True)
    canal = Column(String(50), nullable=True, index=True)
    tipo = Column(String(50), nullable=True, index=True)
    texto = Column(Text, nullable=True)
    tema = Column(String(50), nullable=True, index=True)
    sentimiento = Column(Float, nullable=True)
    idioma = Column(String(10), nullable=True)
    pais = Column(String(50), nullable=True)
    estado = Column(String(50), nullable=True)
    ciudad = Column(String(50), nullable=True)
    dispositivo = Column(String(30), nullable=True)
    longitud_texto = Column(Integer, nullable=True)
    reacciones_recibidas = Column(Integer, default=0)
    etiquetas = Column(String(255), nullable=True)

    usuario = relationship("UsuarioComunidad", back_populates="interacciones")
