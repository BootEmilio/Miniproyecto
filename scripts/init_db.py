"""
Script de inicialización de la base de datos y usuario administrador autorizado.
Crea las tablas necesarias, asegura el hashing seguro de contraseñas con bcrypt,
y sincroniza opcionalmente los datos depurados de la comunidad virtual.
"""

import sys
from pathlib import Path
import csv

# Asegurar que el directorio raíz esté en sys.path
BASE_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BASE_DIR))

from app.config import settings
from app.database import engine, SessionLocal, Base
from app.models import UsuarioAdmin, UsuarioComunidad, InteraccionComunidad
from app.security import hash_password


def init_database(populate_community_data: bool = True):
    print("=" * 65)
    print("INICIALIZACIÓN DE BASE DE DATOS Y GESTIÓN DE ACCESO")
    print("=" * 65)
    print(f"Destino DB: {settings.DATABASE_URL.split('@')[-1] if '@' in settings.DATABASE_URL else settings.DATABASE_URL}")

    # 1. Crear tablas en la base de datos
    print("\n1. Creando tablas en la base de datos...")
    Base.metadata.create_all(bind=engine)
    print("   ✓ Tablas creadas/verificadas exitosamente.")

    db = SessionLocal()
    try:
        # 2. Crear usuario administrador por defecto si no existe
        print("\n2. Verificando usuario administrador inicial...")
        admin = (
            db.query(UsuarioAdmin)
            .filter(
                (UsuarioAdmin.username == settings.DEFAULT_ADMIN_USERNAME) |
                (UsuarioAdmin.email == settings.DEFAULT_ADMIN_EMAIL)
            )
            .first()
        )

        if not admin:
            print(f"   Creando usuario administrador autorizada: '{settings.DEFAULT_ADMIN_USERNAME}'")
            # Hashing seguro con bcrypt (12 rounds)
            hashed_pw = hash_password(settings.DEFAULT_ADMIN_PASSWORD)
            
            admin_user = UsuarioAdmin(
                username=settings.DEFAULT_ADMIN_USERNAME,
                email=settings.DEFAULT_ADMIN_EMAIL,
                hashed_password=hashed_pw,
                nombre_completo=settings.DEFAULT_ADMIN_NOMBRE,
                rol="administrador",
                activo=True,
            )
            db.add(admin_user)
            db.commit()
            print("   ✓ Usuario administrador creado.")
            print(f"     Usuario : {settings.DEFAULT_ADMIN_USERNAME}")
            print(f"     Correo  : {settings.DEFAULT_ADMIN_EMAIL}")
            print(f"     Hash PW : {hashed_pw[:15]}... (bcrypt)")
        else:
            print(f"   ✓ El usuario administrador '{admin.username}' ya existe.")

        # 3. Poblar datos depurados si la tabla de comunidad está vacía
        if populate_community_data:
            print("\n3. Verificando datos depurados de la comunidad...")
            total_comunidad = db.query(UsuarioComunidad).count()
            if total_comunidad == 0:
                csv_u = BASE_DIR / "datos_depurados" / "usuarios_depurados.csv"
                csv_i = BASE_DIR / "datos_depurados" / "interacciones_depuradas.csv"
                
                def clean_val(v):
                    if v is None:
                        return None
                    s = str(v).strip()
                    if s in ('', 'nan', 'NaN', 'NULL', 'null', 'None'):
                        return None
                    return s

                def to_float(v):
                    c = clean_val(v)
                    try:
                        return float(c) if c is not None else None
                    except (ValueError, TypeError):
                        return None

                def to_int(v, default=0):
                    c = clean_val(v)
                    try:
                        return int(float(c)) if c is not None else default
                    except (ValueError, TypeError):
                        return default

                def to_bool(v):
                    c = clean_val(v)
                    if c is None:
                        return None
                    return str(c).lower() in ('true', '1', 't', 'yes', 'si')

                if csv_u.exists():
                    print(f"   Importando usuarios desde {csv_u.name}...")
                    usuarios_batch = []
                    with open(csv_u, mode='r', encoding='utf-8-sig') as f:
                        reader = csv.DictReader(f)
                        for row in reader:
                            u = UsuarioComunidad(
                                id_usuario=clean_val(row.get('id_usuario')),
                                alias=clean_val(row.get('alias')),
                                fecha_ingreso=clean_val(row.get('fecha_ingreso')),
                                pais=clean_val(row.get('pais')),
                                estado=clean_val(row.get('estado')),
                                ciudad=clean_val(row.get('ciudad')),
                                latitud=to_float(row.get('latitud')),
                                longitud=to_float(row.get('longitud')),
                                zona_horaria=clean_val(row.get('zona_horaria')),
                                rango_edad=clean_val(row.get('rango_edad')),
                                especie_fursona=clean_val(row.get('especie_fursona')),
                                interes_principal=clean_val(row.get('interes_principal')),
                                plataforma_principal=clean_val(row.get('plataforma_principal')),
                                es_artista=to_bool(row.get('es_artista')),
                                mensajes_30d=to_int(row.get('mensajes_30d'), 0),
                                reacciones_30d=to_int(row.get('reacciones_30d'), 0),
                                eventos_asistidos=to_int(row.get('eventos_asistidos'), 0),
                                comisiones_compradas=to_int(row.get('comisiones_compradas'), 0),
                                sentimiento_promedio=to_float(row.get('sentimiento_promedio')),
                                ultima_actividad=clean_val(row.get('ultima_actividad')),
                                estatus=clean_val(row.get('estatus')) or "activo",
                                consentimiento_datos=to_bool(row.get('consentimiento_datos')) if row.get('consentimiento_datos') is not None else True,
                            )
                            usuarios_batch.append(u)
                    db.add_all(usuarios_batch)
                    db.commit()
                    print(f"   ✓ {len(usuarios_batch)} usuarios de la comunidad importados.")

                if csv_i.exists():
                    print(f"   Importando interacciones desde {csv_i.name}...")
                    interacciones_batch = []
                    with open(csv_i, mode='r', encoding='utf-8-sig') as f:
                        reader = csv.DictReader(f)
                        for row in reader:
                            inter = InteraccionComunidad(
                                id_interaccion=clean_val(row.get('id_interaccion')),
                                id_usuario=clean_val(row.get('id_usuario')),
                                timestamp=clean_val(row.get('timestamp')),
                                canal=clean_val(row.get('canal')),
                                tipo=clean_val(row.get('tipo')),
                                texto=clean_val(row.get('texto')),
                                tema=clean_val(row.get('tema')),
                                sentimiento=to_float(row.get('sentimiento')),
                                idioma=clean_val(row.get('idioma')),
                                pais=clean_val(row.get('pais')),
                                estado=clean_val(row.get('estado')),
                                ciudad=clean_val(row.get('ciudad')),
                                dispositivo=clean_val(row.get('dispositivo')),
                                longitud_texto=to_int(row.get('longitud_texto'), None),
                                reacciones_recibidas=to_int(row.get('reacciones_recibidas'), 0),
                                etiquetas=clean_val(row.get('etiquetas')),
                            )
                            interacciones_batch.append(inter)
                    db.add_all(interacciones_batch)
                    db.commit()
                    print(f"   ✓ {len(interacciones_batch)} interacciones importadas.")
            else:
                print(f"   ✓ La base de datos ya contiene {total_comunidad} usuarios registrados.")

    finally:
        db.close()

    print("\n" + "=" * 65)
    print("INICIALIZACIÓN COMPLETADA CON ÉXITO")
    print("=" * 65)


if __name__ == "__main__":
    init_database()
