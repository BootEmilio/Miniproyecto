"""
Script de procesamiento reproducible para comunidad virtual.
Ejecuta secuencialmente las 8 actividades sobre los CSV originales.
Requisitos: pandas, sqlalchemy, psycopg2-binary, neo4j
Configuración de bases de datos mediante variables de entorno:
POSTGRESQL_URI, NEO4J_URI, NEO4J_USER y NEO4J_PASSWORD.
"""

import os
import pandas as pd
import numpy as np
from pathlib import Path
import json
from datetime import datetime
from dotenv import load_dotenv
import warnings
warnings.filterwarnings('ignore')

# Motor de grafos y algoritmos de comunidad (alternativa a GDS cuando no está disponible)
try:
    import networkx as nx
    from networkx.algorithms import community as nx_community
    HAS_NETWORKX = True
except ImportError:
    HAS_NETWORKX = False

# Cargar variables de entorno desde .env
load_dotenv()

# ============================================================
# CONFIGURACIÓN
# ============================================================
BASE_DIR = Path(__file__).parent
RAW_DIR = BASE_DIR / "datos_originales"
CLEAN_DIR = BASE_DIR / "datos_depurados"
AUDIT_DIR = BASE_DIR / "auditoria"
REJECTED_DIR = BASE_DIR / "rechazados"

for d in [CLEAN_DIR, AUDIT_DIR, REJECTED_DIR]:
    d.mkdir(exist_ok=True)

# Archivos de entrada
CSV_USUARIOS = RAW_DIR / "comunidad_virtual_usuarios.csv"
CSV_INTERACCIONES = RAW_DIR / "comunidad_virtual_1000_interacciones.csv"

# ============================================================
# ACTIVIDAD 1: ELIMINACIÓN DE REGISTROS DUPLICADOS
# ============================================================
def actividad_1_deduplicar(df_usuarios, df_interacciones):
    """
    Elimina duplicados usando criterios de identificación única:
    - usuarios: id_usuario (PK lógica)
    - interacciones: id_interaccion (PK lógica)
    Registra los duplicados encontrados en auditoría.
    """
    print("=" * 60)
    print("ACTIVIDAD 1: Eliminación de duplicados")
    print("=" * 60)
    
    # --- Usuarios: duplicados por id_usuario ---
    dup_usuarios = df_usuarios[df_usuarios.duplicated(subset=['id_usuario'], keep=False)].copy()
    if len(dup_usuarios) > 0:
        dup_usuarios.to_csv(AUDIT_DIR / "duplicados_usuarios.csv", index=False)
        print(f"  Usuarios duplicados encontrados: {len(dup_usuarios)} filas")
    
    df_usuarios_clean = df_usuarios.drop_duplicates(subset=['id_usuario'], keep='last').copy()
    print(f"  Usuarios: {len(df_usuarios)} → {len(df_usuarios_clean)}")
    
    # --- Interacciones: duplicados por id_interaccion ---
    dup_interacciones = df_interacciones[df_interacciones.duplicated(subset=['id_interaccion'], keep=False)].copy()
    if len(dup_interacciones) > 0:
        dup_interacciones.to_csv(AUDIT_DIR / "duplicados_interacciones.csv", index=False)
        print(f"  Interacciones duplicadas encontradas: {len(dup_interacciones)} filas")
    
    df_interacciones_clean = df_interacciones.drop_duplicates(subset=['id_interaccion'], keep='last').copy()
    print(f"  Interacciones: {len(df_interacciones)} → {len(df_interacciones_clean)}")
    
    # --- Verificar duplicados por alias (solo reporte, no eliminar automáticamente) ---
    alias_dup = df_usuarios_clean[df_usuarios_clean.duplicated(subset=['alias'], keep=False)]
    if len(alias_dup) > 0:
        alias_dup.to_csv(AUDIT_DIR / "alias_duplicados.csv", index=False)
        print(f"  Alias duplicados (revisar manualmente): {len(alias_dup)}")
    
    return df_usuarios_clean, df_interacciones_clean


# ============================================================
# ACTIVIDAD 2: NORMALIZACIÓN DE VALORES VACÍOS Y NULOS
# ============================================================
def actividad_2_normalizar_nulos(df_usuarios, df_interacciones):
    """
    Convierte cadenas vacías y valores basura a NaN/None de forma consistente.
    - Texto vacío → None
    - Espacios en blanco → None
    - 'nan', 'NULL', 'N/A' → None
    """
    print("\n" + "=" * 60)
    print("ACTIVIDAD 2: Normalización de vacíos y nulos")
    print("=" * 60)
    
    def limpiar_nulos(df):
        df = df.copy()
        # Reemplazar cadenas vacías y valores comunes de nulidad
        null_strings = ['', ' ', 'nan', 'NaN', 'NULL', 'null', 'N/A', 'NA', '-']
        for col in df.columns:
            if df[col].dtype == 'object':
                df[col] = df[col].replace(null_strings, np.nan)
                # Eliminar espacios en blanco residuales
                df[col] = df[col].apply(lambda x: x.strip() if isinstance(x, str) else x)
                # Volver a reemplazar vacíos después del strip
                df[col] = df[col].replace('', np.nan)
        return df
    
    df_usuarios = limpiar_nulos(df_usuarios)
    df_interacciones = limpiar_nulos(df_interacciones)
    
    # Reporte de nulos por columna
    reporte = {
        'usuarios_nulos': df_usuarios.isna().sum().to_dict(),
        'interacciones_nulos': df_interacciones.isna().sum().to_dict()
    }
    with open(AUDIT_DIR / "reporte_nulos.json", 'w', encoding='utf-8') as f:
        json.dump(reporte, f, ensure_ascii=False, indent=2)
    
    print(f"  Usuarios con nulos normalizados. Columnas afectadas: {df_usuarios.isna().any().sum()}")
    print(f"  Interacciones con nulos normalizados. Columnas afectadas: {df_interacciones.isna().any().sum()}")
    
    return df_usuarios, df_interacciones



# ============================================================
# ACTIVIDAD 3: ESTANDARIZACIÓN DE FECHAS, CATEGORÍAS Y FORMATOS
# ============================================================
def actividad_3_estandarizar(df_usuarios, df_interacciones):
    """
    - Fechas: conversión a datetime con formato correcto.
    - Categorías: minúsculas, sin espacios extra, excepto los dispositivos
      que se ajustan a las etiquetas admitidas por PostgreSQL.
    - Campos multivaluados: separación de etiquetas por '|'.
    """
    print("\n" + "=" * 60)
    print("ACTIVIDAD 3: Estandarización de fechas, categorías y formatos")
    print("=" * 60)
    
    # --- USUARIOS ---
    df_u = df_usuarios.copy()
    
    # Fechas en formato DD/MM/YYYY
    df_u['fecha_ingreso'] = pd.to_datetime(df_u['fecha_ingreso'], format='%d/%m/%Y', errors='coerce')
    df_u['ultima_actividad'] = pd.to_datetime(df_u['ultima_actividad'], format='%d/%m/%Y', errors='coerce')
    
    # Categorías: estandarizar a minúsculas y sin espacios
    cat_cols = ['pais', 'estado', 'ciudad', 'zona_horaria', 'rango_edad', 
                'especie_fursona', 'interes_principal', 'plataforma_principal', 'estatus']
    for col in cat_cols:
        if col in df_u.columns:
            df_u[col] = df_u[col].astype(str).str.lower().str.strip()
            df_u[col] = df_u[col].replace('nan', np.nan)
    
    # Booleanos: 'si'/'no' y '1'/'0'
    df_u['es_artista'] = df_u['es_artista'].map({'1': True, '0': False, 'si': True, 'no': False}).astype('boolean')
    df_u['consentimiento_datos'] = df_u['consentimiento_datos'].map({'si': True, 'no': False, '1': True, '0': False}).astype('boolean')
    
    # --- INTERACCIONES ---
    df_i = df_interacciones.copy()
    
    # Timestamp en ISO 8601 (UTC)
    df_i['timestamp'] = pd.to_datetime(df_i['timestamp'], errors='coerce', utc=True)
    
    # Categorías
    cat_cols_i = ['canal', 'tipo', 'tema', 'idioma', 'pais', 'estado', 'ciudad', 'dispositivo']
    for col in cat_cols_i:
        if col in df_i.columns:
            df_i[col] = df_i[col].astype(str).str.lower().str.strip()
            df_i[col] = df_i[col].replace('nan', np.nan)

    if 'dispositivo' in df_i.columns:
        df_i['dispositivo'] = df_i['dispositivo'].replace({
            'android': 'Android',
            'ios': 'iOS',
            'web': 'Web',
            'escritorio': 'Escritorio'
        })
    
    # Etiquetas: separar por '|' y limpiar espacios
    if 'etiquetas' in df_i.columns:
        def limpiar_etiquetas(val):
            if pd.isna(val) or val == '':
                return np.nan
            tags = [t.strip().lower() for t in str(val).split('|') if t.strip()]
            return '|'.join(tags) if tags else np.nan
        df_i['etiquetas'] = df_i['etiquetas'].apply(limpiar_etiquetas)
    
    print(f"  Fechas convertidas: fecha_ingreso, ultima_actividad, timestamp")
    print(f"  Categorías estandarizadas: {len(cat_cols) + len(cat_cols_i)} columnas")
    print(f"  Etiquetas multivaluadas normalizadas")
    
    return df_u, df_i


# ============================================================
# ACTIVIDAD 4: VALIDACIÓN DE TIPOS DE DATOS
# ============================================================
def actividad_4_validar_tipos(df_usuarios, df_interacciones):
    """
    Verificación estricta de tipos antes de inserción.
    Registra rechazos en archivos de auditoría.
    """
    print("\n" + "=" * 60)
    print("ACTIVIDAD 4: Validación de tipos de datos")
    print("=" * 60)
    
    # --- USUARIOS ---
    df_u = df_usuarios.copy()
    rechazos_u = []
    
    # Validar coordenadas
    for col in ['latitud', 'longitud']:
        if col in df_u.columns:
            original = df_u[col].copy()
            df_u[col] = pd.to_numeric(df_u[col], errors='coerce')
            mask_invalid = original.notna() & df_u[col].isna()
            if mask_invalid.any():
                rechazos_u.append(df_u[mask_invalid].assign(motivo=f'{col}_no_numerico'))
    
    # Validar enteros
    for col in ['mensajes_30d', 'reacciones_30d', 'eventos_asistidos', 'comisiones_compradas']:
        if col in df_u.columns:
            original = df_u[col].copy()
            df_u[col] = pd.to_numeric(df_u[col], errors='coerce').astype('Int64')
            mask_invalid = original.notna() & df_u[col].isna()
            if mask_invalid.any():
                rechazos_u.append(df_u[mask_invalid].assign(motivo=f'{col}_no_entero'))
    
    # Validar sentimiento en rango [-1, 1]
    if 'sentimiento_promedio' in df_u.columns:
        df_u['sentimiento_promedio'] = pd.to_numeric(df_u['sentimiento_promedio'], errors='coerce')
        mask_inv = df_u['sentimiento_promedio'].notna() & ~df_u['sentimiento_promedio'].between(-1, 1)
        if mask_inv.any():
            rechazos_u.append(df_u[mask_inv].assign(motivo='sentimiento_fuera_rango'))
            df_u.loc[mask_inv, 'sentimiento_promedio'] = np.nan
    
    # --- INTERACCIONES ---
    df_i = df_interacciones.copy()
    rechazos_i = []
    
    for col in ['sentimiento', 'longitud_texto', 'reacciones_recibidas']:
        if col in df_i.columns:
            original = df_i[col].copy()
            df_i[col] = pd.to_numeric(df_i[col], errors='coerce')
            if col == 'longitud_texto' or col == 'reacciones_recibidas':
                df_i[col] = df_i[col].astype('Int64')
            mask_invalid = original.notna() & df_i[col].isna()
            if mask_invalid.any():
                rechazos_i.append(df_i[mask_invalid].assign(motivo=f'{col}_no_numerico'))
    
    # Validar sentimiento en rango
    if 'sentimiento' in df_i.columns:
        mask_inv = df_i['sentimiento'].notna() & ~df_i['sentimiento'].between(-1, 1)
        if mask_inv.any():
            rechazos_i.append(df_i[mask_inv].assign(motivo='sentimiento_fuera_rango'))
            df_i.loc[mask_inv, 'sentimiento'] = np.nan
    
    # Guardar rechazos
    if rechazos_u:
        pd.concat(rechazos_u).to_csv(REJECTED_DIR / "usuarios_tipos_invalidos.csv", index=False)
    if rechazos_i:
        pd.concat(rechazos_i).to_csv(REJECTED_DIR / "interacciones_tipos_invalidos.csv", index=False)
    
    print(f"  Usuarios con tipos corregidos/rechazados: {len(rechazos_u)} lotes")
    print(f"  Interacciones con tipos corregidos/rechazados: {len(rechazos_i)} lotes")
    
    return df_u, df_i


# ============================================================
# ACTIVIDAD 5: VERIFICACIÓN DE REFERENCIAS (HUÉRFANOS)
# ============================================================
def actividad_5_verificar_referencias(df_usuarios, df_interacciones):
    """
    Asegura integridad lógica: toda interacción debe tener un id_usuario
    que exista en la tabla de usuarios. Las huérfanas se aíslan.
    """
    print("\n" + "=" * 60)
    print("ACTIVIDAD 5: Verificación de referencias (huérfanos)")
    print("=" * 60)
    
    usuarios_validos = set(df_usuarios['id_usuario'].dropna().unique())
    
    # Identificar huérfanas
    df_i = df_interacciones.copy()
    df_i['es_huerfano'] = ~df_i['id_usuario'].isin(usuarios_validos)
    
    huerfanas = df_i[df_i['es_huerfano']].copy()
    validas = df_i[~df_i['es_huerfano']].copy()
    
    # Guardar auditoría de huérfanas
    if len(huerfanas) > 0:
        huerfanas_audit = huerfanas[['id_interaccion', 'id_usuario', 'timestamp', 'texto']].copy()
        huerfanas_audit['id_usuario_reportado'] = huerfanas_audit['id_usuario']
        huerfanas_audit['fecha_deteccion'] = datetime.now()
        huerfanas_audit['resuelto'] = False
        huerfanas_audit.to_csv(AUDIT_DIR / "interacciones_huerfanas.csv", index=False)
    
    print(f"  Interacciones válidas (usuario existe): {len(validas)}")
    print(f"  Interacciones huérfanas (usuario NO existe): {len(huerfanas)}")
    print(f"  → Las huérfanas se aíslan en auditoría para revisión manual")
    
    # Retornar solo las válidas para carga, pero mantener las huérfanas para auditoría
    return df_usuarios, validas, huerfanas


# ============================================================
# ACTIVIDAD 6: ELIMINACIÓN DE DATOS GEOGRÁFICOS NO AUTORIZADOS
# ============================================================
def actividad_6_privacidad_geografica(df_usuarios):
    """
    Para usuarios con consentimiento_datos = False (o 'no'),
    elimina ciudad, coordenadas y toda información geográfica.
    """
    print("\n" + "=" * 60)
    print("ACTIVIDAD 6: Eliminación de datos geográficos no autorizados")
    print("=" * 60)
    
    df_u = df_usuarios.copy()
    
    # Identificar usuarios sin consentimiento
    sin_consentimiento = df_u['consentimiento_datos'] == False
    count_sin_consentimiento = sin_consentimiento.sum()
    
    if count_sin_consentimiento > 0:
        # Guardar copia de auditoría ANTES de eliminar (para trazabilidad)
        df_u[sin_consentimiento].to_csv(AUDIT_DIR / "usuarios_sin_consentimiento_original.csv", index=False)
        
        # Eliminar datos geográficos
        cols_geo = ['ciudad', 'latitud', 'longitud']
        for col in cols_geo:
            if col in df_u.columns:
                df_u.loc[sin_consentimiento, col] = np.nan
        
        # También eliminar pais y estado (son datos geográficos indirectos)
        for col in ['pais', 'estado']:
            if col in df_u.columns:
                df_u.loc[sin_consentimiento, col] = np.nan
    
    print(f"  Usuarios sin consentimiento: {count_sin_consentimiento}")
    print(f"  Datos geográficos eliminados: ciudad, latitud, longitud, pais, estado")
    
    return df_u


# ============================================================
# ACTIVIDAD 7: GENERACIÓN DE ARCHIVOS DEPURADOS
# ============================================================
def actividad_7_exportar_depurados(df_usuarios, df_interacciones_validas):
    """
    Exporta los datasets limpios a CSV para auditoría y carga.
    """
    print("\n" + "=" * 60)
    print("ACTIVIDAD 7: Generación de archivos depurados")
    print("=" * 60)
    
    # Exportar usuarios depurados
    usuarios_path = CLEAN_DIR / "usuarios_depurados.csv"
    df_usuarios.to_csv(usuarios_path, index=False, encoding='utf-8-sig')
    print(f"  ✓ {usuarios_path} ({len(df_usuarios)} filas)")
    
    # Exportar interacciones válidas depuradas
    interacciones_path = CLEAN_DIR / "interacciones_depuradas.csv"
    df_interacciones_validas.to_csv(interacciones_path, index=False, encoding='utf-8-sig')
    print(f"  ✓ {interacciones_path} ({len(df_interacciones_validas)} filas)")
    
    # Reporte resumen
    resumen = {
        'fecha_procesamiento': datetime.now().isoformat(),
        'usuarios_depurados': len(df_usuarios),
        'interacciones_depuradas': len(df_interacciones_validas),
        'archivos_generados': [str(usuarios_path), str(interacciones_path)]
    }
    with open(AUDIT_DIR / "resumen_procesamiento.json", 'w', encoding='utf-8') as f:
        json.dump(resumen, f, ensure_ascii=False, indent=2)
    
    return usuarios_path, interacciones_path


# ============================================================
# ACTIVIDAD 8: CARGA EN BASE DE DATOS (POSTGRESQL + NEO4J)
# ============================================================
def actividad_8_cargar_bd(usuarios_path, interacciones_path):
    print("\n" + "=" * 60)
    print("ACTIVIDAD 8: Carga en bases de datos")
    print("=" * 60)
    
    # Obtener cadena de conexión de PostgreSQL (DATABASE_URL con prioridad, POSTGRESQL_URI como fallback)
    pg_uri = os.getenv("DATABASE_URL") or os.getenv("POSTGRESQL_URI")
    if not pg_uri:
        raise RuntimeError("Falta configurar DATABASE_URL o POSTGRESQL_URI.")
    # Normalizar prefijo para SQLAlchemy + psycopg2
    if pg_uri.startswith("postgres://"):
        pg_uri = pg_uri.replace("postgres://", "postgresql+psycopg2://", 1)
    elif pg_uri.startswith("postgresql://") and not pg_uri.startswith("postgresql+"):
        pg_uri = pg_uri.replace("postgresql://", "postgresql+psycopg2://", 1)
    
    neo4j_uri = os.getenv("NEO4J_URI")
    neo4j_user = os.getenv("NEO4J_USER")
    neo4j_password = os.getenv("NEO4J_PASSWORD")
    neo4j_database = os.getenv("NEO4J_DATABASE")
    
    def convertir_nulos(d):
        """Convierte pd.NA, np.nan y NaN a None para PostgreSQL."""
        limpio = {}
        for k, v in d.items():
            if pd.isna(v):
                limpio[k] = None
            else:
                limpio[k] = v
        return limpio
    
    # ============================================================
    # 8.1 CARGA A POSTGRESQL (desde archivos depurados)
    # ============================================================
    try:
        from sqlalchemy import create_engine, text
        
        engine = create_engine(pg_uri, pool_pre_ping=True, pool_recycle=300)
        
        df_u = pd.read_csv(usuarios_path)
        df_i = pd.read_csv(interacciones_path)
        
        # Cargar usuarios (tabla usuario_comunidad — fuente de la verdad para analytics)
        with engine.begin() as conn:
            for _, row in df_u.iterrows():
                params = convertir_nulos(row.to_dict())
                cols_permitidas = {
                    "id_usuario", "alias", "fecha_ingreso", "zona_horaria", "rango_edad",
                    "especie_fursona", "interes_principal", "plataforma_principal",
                    "es_artista", "estatus", "consentimiento_datos"
                }
                params = {k: v for k, v in params.items() if k in cols_permitidas}
                conn.execute(text("""
                    INSERT INTO usuario_comunidad (id_usuario, alias, fecha_ingreso, zona_horaria,
                        rango_edad, especie_fursona, interes_principal, plataforma_principal,
                        es_artista, estatus, consentimiento_datos)
                    VALUES (:id_usuario, :alias, :fecha_ingreso, :zona_horaria,
                        :rango_edad, :especie_fursona, :interes_principal, :plataforma_principal,
                        :es_artista, :estatus, :consentimiento_datos)
                    ON CONFLICT (id_usuario) DO NOTHING
                """), params)
        
        print(f"  ✓ PostgreSQL: {len(df_u)} usuarios procesados en usuario_comunidad")
        
        # Cargar interacciones válidas (tabla interaccion_comunidad — fuente de la verdad para analytics)
        with engine.begin() as conn:
            for _, row in df_i.iterrows():
                params = convertir_nulos(row.to_dict())
                cols_permitidas = {
                    "id_interaccion", "id_usuario", "timestamp", "canal", "tipo", "texto",
                    "tema", "sentimiento", "idioma", "pais", "estado", "ciudad",
                    "dispositivo", "longitud_texto", "reacciones_recibidas"
                }
                params = {k: v for k, v in params.items() if k in cols_permitidas}
                conn.execute(text("""
                    INSERT INTO interaccion_comunidad (id_interaccion, id_usuario, timestamp,
                        canal, tipo, texto, tema, sentimiento, idioma, pais, estado, ciudad,
                        dispositivo, longitud_texto, reacciones_recibidas)
                    VALUES (:id_interaccion, :id_usuario, :timestamp,
                        :canal, :tipo, :texto, :tema, :sentimiento, :idioma, :pais, :estado, :ciudad,
                        :dispositivo, :longitud_texto, :reacciones_recibidas)
                    ON CONFLICT (id_interaccion) DO NOTHING
                """), params)
        
        print(f"  ✓ PostgreSQL: {len(df_i)} interacciones procesadas en interaccion_comunidad")
        
        # 8.1.1 Tabla de auditoría de interacciones huérfanas
        try:
            with engine.begin() as conn:
                conn.execute(text("""
                    CREATE TABLE IF NOT EXISTS interaccion_huerfana (
                        id_interaccion VARCHAR(20) PRIMARY KEY,
                        id_usuario_reportado VARCHAR(20),
                        fecha_deteccion TIMESTAMP,
                        resuelto BOOLEAN DEFAULT FALSE,
                        nota TEXT
                    )
                """))
                # Insertar huérfanas desde el CSV depurado (columna es_huerfano=True)
                df_h = df_i[df_i.get("es_huerfano", False)].copy()
                if not df_h.empty:
                    for _, row in df_h.iterrows():
                        conn.execute(text("""
                            INSERT INTO interaccion_huerfana (id_interaccion, id_usuario_reportado,
                                fecha_deteccion, resuelto, nota)
                            VALUES (:id_interaccion, :id_usuario, :fecha_deteccion, FALSE,
                                'Interacción huérfana detectada en actividad 5')
                            ON CONFLICT (id_interaccion) DO NOTHING
                        """), {
                            "id_interaccion": row["id_interaccion"],
                            "id_usuario": row.get("id_usuario"),
                            "fecha_deteccion": datetime.now(),
                        })
                    print(f"  ✓ Auditoría: {len(df_h)} interacciones huérfanas registradas")
                else:
                    print("  ✓ Auditoría: 0 interacciones huérfanas")
        except Exception as error:
            print(f"  ✗ Error tabla huérfanas ({type(error).__name__}): {error}")
        
        # 8.1.2 Vistas materializadas para análisis
        try:
            with engine.begin() as conn:
                # Vista materializada: interacciones por usuario (actividad)
                conn.execute(text("""
                    CREATE MATERIALIZED VIEW IF NOT EXISTS mv_interacciones_usuario AS
                    SELECT
                        i.id_usuario,
                        COUNT(*) AS total_interacciones,
                        AVG(i.sentimiento) AS sentimiento_promedio,
                        SUM(i.reacciones_recibidas) AS total_reacciones,
                        MAX(i.timestamp) AS ultima_interaccion
                    FROM interaccion_comunidad i
                    GROUP BY i.id_usuario
                """))
                # Refrescar vista para que contenga datos
                conn.execute(text("REFRESH MATERIALIZED VIEW mv_interacciones_usuario"))
                print("  ✓ Vista materializada creada/refrescada (mv_interacciones_usuario)")
        except Exception as error:
            print(f"  ✗ Error vista materializada ({type(error).__name__}): {error}")
        
    except Exception as error:
        print(
            f"  ✗ Error PostgreSQL ({type(error).__name__}). "
            "Revisa DATABASE_URL / POSTGRESQL_URI y la conectividad."
        )
        engine = None
    
    # Contadores (inicializados para evitar NameError si una sección falla)
    df_usuarios_pg = pd.DataFrame()
    df_interacciones_pg = pd.DataFrame()
    resultados_comunidad = []
    resultados_pagerank = []

    # ============================================================
    # 8.2 ETL POSTGRESQL → NEO4J (leer desde BD, no desde CSV)
    # ============================================================
    try:
        from neo4j import GraphDatabase
        
        if not all((neo4j_uri, neo4j_user, neo4j_password)):
            raise RuntimeError(
                "Faltan una o más variables de entorno de conexión a Neo4j."
            )
        
        driver = GraphDatabase.driver(
            neo4j_uri, auth=(neo4j_user, neo4j_password)
        )
        
        # Leer datos desde PostgreSQL (ETL: fuente de verdad es la BD)
        if engine is None:
            raise RuntimeError("No hay conexión a PostgreSQL para el ETL.")
        
        with engine.connect() as conn:
            df_usuarios_pg = pd.read_sql(
                text("SELECT id_usuario, alias, estatus, es_artista, interes_principal FROM usuario_comunidad"),
                conn
            )
            df_interacciones_pg = pd.read_sql(
                text("SELECT id_interaccion, id_usuario, timestamp, texto, sentimiento FROM interaccion_comunidad"),
                conn
            )
        
        print(f"  ETL: leídos {len(df_usuarios_pg)} usuarios y {len(df_interacciones_pg)} interacciones desde PostgreSQL")
        
        # Preparar datos para carga por lotes (UNWIND) — evita miles de round-trips a Aura
        usuarios_rows = [
            {
                "id_usuario": str(r["id_usuario"]),
                "alias": str(r["alias"]) if r["alias"] else None,
                "estatus": str(r["estatus"]) if r["estatus"] else None,
                "es_artista": bool(r["es_artista"]) if r["es_artista"] is not None else False,
                "interes_principal": str(r["interes_principal"]) if r["interes_principal"] else None,
            }
            for _, r in df_usuarios_pg.iterrows()
        ]
        interacciones_rows = [
            {
                "id_interaccion": str(r["id_interaccion"]),
                "id_usuario": str(r["id_usuario"]),
                "timestamp": str(r["timestamp"]),
                "texto": str(r["texto"]) if r["texto"] else None,
                "sentimiento": float(r["sentimiento"]) if r["sentimiento"] is not None else None,
            }
            for _, r in df_interacciones_pg.iterrows()
        ]
        
        # Limpiar base Neo4j para carga idempotente
        with driver.session(database=neo4j_database) as session:
            session.run("MATCH (n) DETACH DELETE n")
        
        # Crear nodos y aristas en Neo4j por lotes (UNWIND)
        with driver.session(database=neo4j_database) as session:
            # Crear usuarios
            session.run("""
                UNWIND $usuarios AS u
                MERGE (u_node:Usuario {id_usuario: u.id_usuario})
                SET u_node.alias = u.alias,
                    u_node.estatus = u.estatus,
                    u_node.es_artista = u.es_artista,
                    u_node.interes_principal = u.interes_principal
            """, usuarios=usuarios_rows)
            print(f"  ✓ Neo4j: {len(df_usuarios_pg)} nodos Usuario creados")
            
            # Crear interacciones
            session.run("""
                UNWIND $interacciones AS i
                MERGE (i_node:Interaccion {id_interaccion: i.id_interaccion})
                SET i_node.timestamp = i.timestamp,
                    i_node.texto = i.texto,
                    i_node.sentimiento = i.sentimiento
            """, interacciones=interacciones_rows)
            print(f"  ✓ Neo4j: {len(df_interacciones_pg)} nodos Interaccion creados")
            
            # Crear relaciones usuario -> interaccion
            session.run("""
                UNWIND $interacciones AS i
                MATCH (u:Usuario {id_usuario: i.id_usuario})
                MATCH (i_node:Interaccion {id_interaccion: i.id_interaccion})
                MERGE (u)-[:REALIZO]->(i_node)
            """, interacciones=interacciones_rows)
            print(f"  ✓ Neo4j: {len(df_interacciones_pg)} relaciones REALIZO creadas")
            
            # Crear relaciones entre usuarios que comparten el mismo interes_principal
            # (co-ocurrencia semántica) para habilitar algoritmos de comunidad sobre la red de usuarios.
            # Se agrupa por interes y solo se crean pares dentro de cada grupo (evita cartesiano completo).
            session.run("""
                MATCH (u:Usuario)
                WHERE u.interes_principal IS NOT NULL
                WITH u.interes_principal AS interes, collect(u) AS usuarios
                UNWIND range(0, size(usuarios)-1) AS i
                UNWIND range(i+1, size(usuarios)-1) AS j
                WITH usuarios[i].id_usuario AS id1, usuarios[j].id_usuario AS id2
                MATCH (u1:Usuario {id_usuario: id1})
                MATCH (u2:Usuario {id_usuario: id2})
                MERGE (u1)-[r:INTERACTUO_CON]-(u2)
                SET r.peso = 1
            """)
            
            print(f"  ✓ Neo4j: relaciones INTERACTUO_CON agregadas (por interes_principal compartido)")
        
        driver.close()
        print("  ✓ Neo4j: ETL PostgreSQL → Neo4j completado")
        
    except Exception as error:
        print(
            f"  ✗ Error Neo4j ETL ({type(error).__name__}). "
            "Revisa NEO4J_URI, NEO4J_USER, NEO4J_PASSWORD, NEO4J_DATABASE y la conectividad."
        )
        driver = None
    
    # ============================================================
    # 8.3 ALGORITMOS DE COMUNIDAD E INFLUENCIA (Louvain + PageRank)
    # Usa Neo4j GDS si está disponible; si no, networkx como fallback.
    # Los resultados se escriben de vuelta a PostgreSQL (comunidad_detectada, usuario_influyente).
    # ============================================================
    try:
        if engine is None:
            raise RuntimeError("No hay conexión a PostgreSQL para escribir resultados.")
        
        # Intentar leer comunidad y pagerank desde Neo4j (GDS)
        resultados_comunidad = []
        resultados_pagerank = []
        gds_disponible = False
        
        if driver is not None:
            try:
                gdriver = GraphDatabase.driver(
                    neo4j_uri, auth=(neo4j_user, neo4j_password)
                )
                with gdriver.session(database=neo4j_database) as session:
                    # Proyectar grafo para GDS
                    session.run("""
                        CALL gds.graph.project(
                            'comunidad-grafo',
                            'Usuario',
                            {
                                INTERACTUO_CON: {
                                    orientation: 'UNDIRECTED',
                                    properties: 'peso'
                                }
                            }
                        ) YIELD graphName RETURN graphName
                    """)
                    # Louvain
                    lou = session.run("""
                        CALL gds.louvain.write('comunidad-grafo', {
                            writeProperty: 'comunidad',
                            relationshipWeightProperty: 'peso'
                        }) YIELD communityCount RETURN communityCount
                    """).single()
                    # PageRank
                    pr = session.run("""
                        CALL gds.pageRank.write('comunidad-grafo', {
                            writeProperty: 'pagerank',
                            relationshipWeightProperty: 'peso'
                        }) YIELD nodeCount RETURN nodeCount
                    """).single()
                    # Leer resultados
                    resultados_comunidad = session.run("""
                        MATCH (u:Usuario) WHERE u.comunidad IS NOT NULL
                        RETURN u.id_usuario AS id_usuario, u.comunidad AS id_comunidad
                    """).data()
                    resultados_pagerank = session.run("""
                        MATCH (u:Usuario) WHERE u.pagerank IS NOT NULL
                        RETURN u.id_usuario AS id_usuario, u.pagerank AS score_centralidad
                    """).data()
                gdriver.close()
                gds_disponible = True
                print(f"  ✓ GDS Neo4j: Louvain={len(resultados_comunidad)} comunidades, PageRank={len(resultados_pagerank)} scores")
            except Exception as gds_error:
                print(f"  ⚠ GDS Neo4j no disponible ({type(gds_error).__name__}); se usará networkx como fallback")
        
        # Fallback: ejecutar Louvain y PageRank con networkx sobre el grafo de Neo4j
        if not gds_disponible and HAS_NETWORKX:
            gdriver = GraphDatabase.driver(
                neo4j_uri, auth=(neo4j_user, neo4j_password)
            )
            with gdriver.session(database=neo4j_database) as session:
                # Leer aristas con peso desde Neo4j
                aristas = session.run("""
                    MATCH (u1:Usuario)-[r:INTERACTUO_CON]-(u2:Usuario)
                    RETURN u1.id_usuario AS src, u2.id_usuario AS dst, coalesce(r.peso, 1) AS peso
                """).data()
            gdriver.close()
            
            G = nx.Graph()
            for a in aristas:
                G.add_edge(a["src"], a["dst"], weight=a["peso"])
            
            # Louvain (comunidades)
            particiones = nx_community.louvain_communities(G, weight="weight", seed=42)
            comunidad_map = {}
            for idx, com in enumerate(particiones):
                for nodo in com:
                    comunidad_map[nodo] = idx
            resultados_comunidad = [
                {"id_usuario": u, "id_comunidad": c} for u, c in comunidad_map.items()
            ]
            print(f"  ✓ networkx Louvain: {len(particiones)} comunidades detectadas")
            
            # PageRank
            pr = nx.pagerank(G, weight="weight")
            resultados_pagerank = [
                {"id_usuario": u, "score_centralidad": s} for u, s in pr.items()
            ]
            print(f"  ✓ networkx PageRank: {len(pr)} scores calculados")
        
        elif not gds_disponible:
            print("  ⚠ No se pudo ejecutar Louvain/PageRank (GDS no disponible y networkx no instalado)")
        
        # Escribir resultados de vuelta a PostgreSQL (DELETE + INSERT para ser idempotente sin depender de PK)
        with engine.begin() as conn:
            # Asegurar que la tabla exista (no falla si ya existe)
            conn.execute(text("""
                CREATE TABLE IF NOT EXISTS comunidad_detectada (
                    id_usuario VARCHAR(20) PRIMARY KEY,
                    id_comunidad INTEGER NOT NULL,
                    densidad NUMERIC,
                    fecha_calculo TIMESTAMP NOT NULL
                )
            """))
            conn.execute(text("DELETE FROM comunidad_detectada"))
            for r in resultados_comunidad:
                conn.execute(text("""
                    INSERT INTO comunidad_detectada (id_usuario, id_comunidad, densidad, fecha_calculo)
                    VALUES (:id_usuario, :id_comunidad, NULL, :fecha_calculo)
                """), {
                    "id_usuario": str(r["id_usuario"]),
                    "id_comunidad": int(r["id_comunidad"]),
                    "fecha_calculo": datetime.now(),
                })
            print(f"  ✓ PostgreSQL: {len(resultados_comunidad)} comunidades escritas en comunidad_detectada")
            
            # Tabla usuario_influyente (PageRank)
            conn.execute(text("""
                CREATE TABLE IF NOT EXISTS usuario_influyente (
                    id_usuario VARCHAR(20) PRIMARY KEY,
                    score_centralidad NUMERIC,
                    algoritmo VARCHAR(30) NOT NULL,
                    fecha_calculo TIMESTAMP NOT NULL
                )
            """))
            conn.execute(text("DELETE FROM usuario_influyente"))
            for r in resultados_pagerank:
                conn.execute(text("""
                    INSERT INTO usuario_influyente (id_usuario, score_centralidad, algoritmo, fecha_calculo)
                    VALUES (:id_usuario, :score_centralidad, 'PageRank', :fecha_calculo)
                """), {
                    "id_usuario": str(r["id_usuario"]),
                    "score_centralidad": float(r["score_centralidad"]) if r["score_centralidad"] is not None else None,
                    "fecha_calculo": datetime.now(),
                })
            print(f"  ✓ PostgreSQL: {len(resultados_pagerank)} usuarios influyentes (PageRank) escritos en usuario_influyente")
        
    except Exception as error:
        print(
            f"  ✗ Error escritura resultados a PostgreSQL ({type(error).__name__}): {error}. "
            "Revisa la conectividad y que las tablas comunidad_detectada/usuario_influyente existan."
        )

    # Contadores para el resultado (0 si la sección correspondiente falló)
    return {
        "usuarios_cargados": len(df_usuarios_pg) if engine is not None else 0,
        "interacciones_cargadas": len(df_interacciones_pg) if engine is not None else 0,
        "comunidades_detectadas": len(resultados_comunidad),
        "usuarios_influentes": len(resultados_pagerank),
    }


# ============================================================
# FUNCIÓN PRINCIPAL (PIPELINE SECUENCIAL)
# ============================================================
def main():
    print("=" * 60)
    print("PIPELINE DE PROCESAMIENTO REPRODUCIBLE")
    print(f"Inicio: {datetime.now().isoformat()}")
    print("=" * 60)
    
    # Cargar datos originales
    print("\nCargando archivos originales...")
    df_usuarios = pd.read_csv(CSV_USUARIOS, encoding='utf-8-sig')
    df_interacciones = pd.read_csv(CSV_INTERACCIONES, encoding='utf-8-sig')
    print(f"  Usuarios: {len(df_usuarios)} filas, {len(df_usuarios.columns)} columnas")
    print(f"  Interacciones: {len(df_interacciones)} filas, {len(df_interacciones.columns)} columnas")
    
    # Ejecutar actividades en orden
    df_usuarios, df_interacciones = actividad_1_deduplicar(df_usuarios, df_interacciones)
    df_usuarios, df_interacciones = actividad_2_normalizar_nulos(df_usuarios, df_interacciones)
    df_usuarios, df_interacciones = actividad_3_estandarizar(df_usuarios, df_interacciones)
    df_usuarios, df_interacciones = actividad_4_validar_tipos(df_usuarios, df_interacciones)
    df_usuarios, df_interacciones_validas, df_huerfanas = actividad_5_verificar_referencias(df_usuarios, df_interacciones)
    df_usuarios = actividad_6_privacidad_geografica(df_usuarios)
    usuarios_path, interacciones_path = actividad_7_exportar_depurados(df_usuarios, df_interacciones_validas)
    actividad_8_cargar_bd(usuarios_path, interacciones_path)
    
    print("\n" + "=" * 60)
    print(f"PIPELINE COMPLETADO: {datetime.now().isoformat()}")
    print("=" * 60)
    print(f"\nArchivos depurados en: {CLEAN_DIR}")
    print(f"Archivos de auditoría en: {AUDIT_DIR}")
    print(f"Archivos rechazados en: {REJECTED_DIR}")


if __name__ == "__main__":
    main()