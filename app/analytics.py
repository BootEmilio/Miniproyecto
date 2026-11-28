"""
Módulo de cálculo analítico y definiciones matemáticas para el Dashboard de Comunidad Virtual.
Proporciona métricas consistentes, agregaciones para visualizaciones (barras, dona, mapa de calor, tendencias)
y la documentación formal de cada indicador matemático.
"""

import math
from typing import Dict, Any, List
from sqlalchemy.orm import Session
from sqlalchemy import func, desc, text

from app.config import settings
from app.models import UsuarioComunidad, InteraccionComunidad

# Canales y temas canónicos para mantener una cuadrícula consistente en el mapa de calor
CANALES_CANONICOS = ["facebook", "instagram", "twitter/x", "telegram", "tiktok", "discord"]
TEMAS_CANONICOS = [
    "arte_comisiones",
    "videojuegos",
    "musica",
    "eventos_convenciones",
    "fursuits",
    "memes_humor",
    "reglas_moderacion",
    "seguridad_privacidad",
]

DEFINICIONES_MATEMATICAS = {
    "sentimiento_promedio": {
        "nombre": "Sentimiento Promedio",
        "simbolo": "\\bar{S}",
        "formula": "\\bar{S} = \\frac{1}{N} \\sum_{i=1}^{N} S_i",
        "descripcion": (
            "Media aritmética de la polaridad emocional de las interacciones. "
            "Cada valor S_i está acotado en el intervalo [-1.0, 1.0]. "
            "Se clasifica como Negativo (S < -0.1), Neutro (-0.1 <= S <= 0.1) o Positivo (S > 0.1)."
        ),
        "variables": {
            "N": "Total de interacciones analizadas",
            "S_i": "Puntaje de polaridad de la i-ésima interacción (-1.0 a +1.0)",
        },
        "rango": "[-1.0, +1.0]",
        "unidad": "Puntaje adimensional de polaridad",
    },
    "desviacion_estandar_sentimiento": {
        "nombre": "Desviación Estándar del Sentimiento",
        "simbolo": "\\sigma_S",
        "formula": "\\sigma_S = \\sqrt{\\frac{1}{N} \\sum_{i=1}^{N} (S_i - \\bar{S})^2}",
        "descripcion": (
            "Medida de dispersión estadística que cuantifica el grado de polarización o consenso "
            "en las opiniones de la comunidad. Valores cercanos a 0 indican consenso; valores altos indican polarización."
        ),
        "variables": {
            "N": "Total de interacciones",
            "S_i": "Sentimiento individual",
            "\\bar{S}": "Sentimiento promedio",
        },
        "rango": "[0.0, 1.0]",
        "unidad": "Dispersión adimensional",
    },
    "tasa_reacciones_promedio": {
        "nombre": "Tasa de Engagement (Reacciones por Interacción)",
        "simbolo": "\\bar{R}",
        "formula": "\\bar{R} = \\frac{1}{N} \\sum_{i=1}^{N} R_i",
        "descripcion": (
            "Promedio de reacciones secundarias (likes, reacciones, respuestas) recibidas por cada publicación. "
            "Refleja el dinamismo e interés del público hacia los contenidos compartidos."
        ),
        "variables": {
            "N": "Total de publicaciones / interacciones",
            "R_i": "Reacciones recibidas por la publicación i",
        },
        "rango": "[0, \\infty)",
        "unidad": "Reacciones / Interacción",
    },
    "tasa_usuarios_riesgo": {
        "nombre": "Tasa de Usuarios en Riesgo de Abandono",
        "simbolo": "\\%Riesgo",
        "formula": "\\%Riesgo = \\left( \\frac{N_{riesgo}}{N_{total}} \\right) \\times 100",
        "descripcion": (
            "Porcentaje de usuarios registrados cuyo estatus analítico es 'en_riesgo', "
            "identificados por descenso de participación o sentimiento persistentemente negativo."
        ),
        "variables": {
            "N_{riesgo}": "Usuarios clasificados con estatus 'en_riesgo'",
            "N_{total}": "Población total de usuarios registrados",
        },
        "rango": "[0%, 100%]",
        "unidad": "Porcentaje (%)",
    },
    "indice_salud_comunidad": {
        "nombre": "Índice Compuesto de Salud de la Comunidad",
        "simbolo": "I_S",
        "formula": (
            "I_S = w_s \\cdot \\left(\\frac{\\bar{S} + 1}{2} \\times 100\\right) + "
            "w_r \\cdot \\min\\left(100, \\frac{\\bar{R}}{R_{ref}} \\times 100\\right) + "
            "w_u \\cdot \\left(1 - \\frac{N_{riesgo}}{N_{total}}\\right) \\times 100"
        ),
        "descripcion": (
            "Métrica sintética multicriterio ponderada en escala 0 a 100. Integra: "
            "(1) Clima emocional positivo (40%), (2) Nivel de engagement vs meta de 5 reacc/interacción (30%), "
            "y (3) Tasa de retención poblacional libre de riesgo (30%)."
        ),
        "variables": {
            "w_s, w_r, w_u": "Ponderaciones fijas: 0.40, 0.30 y 0.30 respectivamente (suman 1.0)",
            "R_{ref}": "Referencia meta de 5.0 reacciones por interacción",
            "N_{riesgo}, N_{total}": "Conteo de usuarios en riesgo y total",
        },
        "rango": "[0.0, 100.0]",
        "unidad": "Puntos de Salud (Escala 0-100)",
    },
    "intensidad_mapa_calor": {
        "nombre": "Intensidad Normalizada para Mapa de Calor",
        "simbolo": "I_{norm}(c, t)",
        "formula": "I_{norm}(c, t) = \\frac{C_{c,t} - C_{min}}{C_{max} - C_{min}}",
        "descripcion": (
            "Escalamiento Min-Max para determinar la densidad térmica en el cruce de Canal (c) y Tema (t). "
            "Permite asignar el gradiente de color térmico exacto de forma visual y responsiva."
        ),
        "variables": {
            "C_{c,t}": "Conteo de interacciones en el canal c con tema t",
            "C_{min}, C_{max}": "Valores mínimo y máximo de conteo en la matriz actual",
        },
        "rango": "[0.0, 1.0]",
        "unidad": "Intensidad térmica adimensional",
    },
}


def calcular_analitica_completa(db: Session) -> Dict[str, Any]:
    """
    Realiza los cálculos estadísticos completos sobre los datos reales de la base de datos.
    Esta función es consumida tanto por la API REST (/api/dashboard/analytics)
    como por el canal WebSocket para difusión en tiempo real ante mutaciones.
    """
    # 1. Conteos y estados de usuarios
    total_usuarios = db.query(UsuarioComunidad).count()
    usuarios_activos = (
        db.query(UsuarioComunidad)
        .filter(UsuarioComunidad.estatus.ilike("%activo%"))
        .filter(~UsuarioComunidad.estatus.ilike("%inactivo%"))
        .count()
    )
    usuarios_en_riesgo = (
        db.query(UsuarioComunidad)
        .filter(UsuarioComunidad.estatus.ilike("%riesgo%"))
        .count()
    )
    usuarios_inactivos = (
        db.query(UsuarioComunidad)
        .filter(UsuarioComunidad.estatus.ilike("%inactivo%"))
        .count()
    )

    tasa_riesgo_pct = (
        round((usuarios_en_riesgo / total_usuarios) * 100, 2)
        if total_usuarios > 0
        else 0.0
    )

    # 2. Análisis cuantitativo de interacciones
    total_interacciones = db.query(InteraccionComunidad).count()

    # Extracción de valores de sentimiento para cálculos matemáticos consistentes
    sentimientos_query = (
        db.query(InteraccionComunidad.sentimiento)
        .filter(InteraccionComunidad.sentimiento.isnot(None))
        .all()
    )
    sentimientos = [float(r[0]) for r in sentimientos_query]
    n_sent = len(sentimientos)

    if n_sent > 0:
        avg_sent = sum(sentimientos) / n_sent
        var_sent = sum((s - avg_sent) ** 2 for s in sentimientos) / n_sent
        std_sent = math.sqrt(var_sent)
        pos = sum(1 for s in sentimientos if s > 0.1)
        neu = sum(1 for s in sentimientos if -0.1 <= s <= 0.1)
        neg = sum(1 for s in sentimientos if s < -0.1)
    else:
        avg_sent = 0.0
        std_sent = 0.0
        pos = 0
        neu = 0
        neg = 0

    sentimiento_promedio = round(avg_sent, 3)
    desviacion_sentimiento = round(std_sent, 3)

    pct_pos = round((pos / n_sent) * 100, 1) if n_sent > 0 else 0.0
    pct_neu = round((neu / n_sent) * 100, 1) if n_sent > 0 else 0.0
    pct_neg = round((neg / n_sent) * 100, 1) if n_sent > 0 else 0.0

    # Reacciones totales y promedio
    sum_reacc = (
        db.query(func.sum(InteraccionComunidad.reacciones_recibidas)).scalar() or 0
    )
    reacciones_totales = int(sum_reacc)
    reacciones_promedio = (
        round(reacciones_totales / total_interacciones, 2)
        if total_interacciones > 0
        else 0.0
    )

    # Índice de salud de la comunidad (0 - 100)
    norm_sent = ((avg_sent + 1.0) / 2.0) * 100.0
    norm_reacc = min(100.0, (reacciones_promedio / 5.0) * 100.0)
    norm_retencion = (
        (1.0 - (usuarios_en_riesgo / total_usuarios if total_usuarios else 0.0))
        * 100.0
    )
    indice_salud = round(0.40 * norm_sent + 0.30 * norm_reacc + 0.30 * norm_retencion, 1)

    # 3. Datos para Gráfica de Barras por Temas
    temas_raw = (
        db.query(
            InteraccionComunidad.tema,
            func.count(InteraccionComunidad.id_interaccion).label("conteo"),
            func.avg(InteraccionComunidad.sentimiento).label("avg_sent"),
            func.sum(InteraccionComunidad.reacciones_recibidas).label("sum_reacc"),
        )
        .filter(InteraccionComunidad.tema.isnot(None))
        .group_by(InteraccionComunidad.tema)
        .order_by(desc("conteo"))
        .all()
    )

    top_temas = [
        {
            "tema": str(t[0] or "general"),
            "conteo": int(t[1]),
            "sentimiento_promedio": round(float(t[2] or 0.0), 3),
            "reacciones_totales": int(t[3] or 0),
            "porcentaje": (
                round((t[1] / total_interacciones) * 100, 1)
                if total_interacciones > 0
                else 0.0
            ),
        }
        for t in temas_raw
    ]

    # 4. Datos para Gráfica de Barras por Canales
    canales_raw = (
        db.query(
            InteraccionComunidad.canal,
            func.count(InteraccionComunidad.id_interaccion).label("conteo"),
            func.avg(InteraccionComunidad.sentimiento).label("avg_sent"),
            func.sum(InteraccionComunidad.reacciones_recibidas).label("sum_reacc"),
        )
        .filter(InteraccionComunidad.canal.isnot(None))
        .group_by(InteraccionComunidad.canal)
        .order_by(desc("conteo"))
        .all()
    )

    top_canales = [
        {
            "canal": str(c[0] or "otro"),
            "conteo": int(c[1]),
            "sentimiento_promedio": round(float(c[2] or 0.0), 3),
            "reacciones_totales": int(c[3] or 0),
            "porcentaje": (
                round((c[1] / total_interacciones) * 100, 1)
                if total_interacciones > 0
                else 0.0
            ),
        }
        for c in canales_raw
    ]

    # 5. Datos para Gráfica de Dona (Polaridad de Sentimiento)
    distribucion_polaridad = {
        "positivos": pos,
        "neutros": neu,
        "negativos": neg,
        "pct_positivos": pct_pos,
        "pct_neutros": pct_neu,
        "pct_negativos": pct_neg,
        "etiquetas": ["Positivo (> +0.1)", "Neutro (-0.1 a +0.1)", "Negativo (< -0.1)"],
        "valores": [pos, neu, neg],
        "porcentajes": [pct_pos, pct_neu, pct_neg],
    }

    # 6. Datos para Mapa de Calor (Matriz Canal vs Tema)
    # Extraer canales y temas dinámicos de la BD, manteniendo coherencia con canónicos
    db_canales = [c["canal"] for c in top_canales]
    lista_canales = [c for c in CANALES_CANONICOS if c in db_canales]
    for c in db_canales:
        if c not in lista_canales:
            lista_canales.append(c)

    db_temas = [t["tema"] for t in top_temas]
    lista_temas = [t for t in TEMAS_CANONICOS if t in db_temas]
    for t in db_temas:
        if t not in lista_temas:
            lista_temas.append(t)

    matrix_query = (
        db.query(
            InteraccionComunidad.canal,
            InteraccionComunidad.tema,
            func.count(InteraccionComunidad.id_interaccion).label("conteo"),
            func.avg(InteraccionComunidad.sentimiento).label("avg_sent"),
            func.sum(InteraccionComunidad.reacciones_recibidas).label("sum_reacc"),
        )
        .filter(
            InteraccionComunidad.canal.isnot(None),
            InteraccionComunidad.tema.isnot(None),
        )
        .group_by(InteraccionComunidad.canal, InteraccionComunidad.tema)
        .all()
    )

    # Indexar para acceso O(1)
    mapa_lookup = {
        (str(r[0]).lower(), str(r[1]).lower()): {
            "conteo": int(r[2]),
            "sentimiento_promedio": round(float(r[3] or 0.0), 3),
            "reacciones_totales": int(r[4] or 0),
        }
        for r in matrix_query
    }

    conteos_existentes = [v["conteo"] for v in mapa_lookup.values()] or [0]
    c_min = min(conteos_existentes) if conteos_existentes else 0
    c_max = max(conteos_existentes) if conteos_existentes else 1
    rango_c = (c_max - c_min) if (c_max - c_min) > 0 else 1

    celdas_mapa_calor = []
    for c in lista_canales:
        for t in lista_temas:
            cell_data = mapa_lookup.get((c.lower(), t.lower()), {
                "conteo": 0,
                "sentimiento_promedio": 0.0,
                "reacciones_totales": 0,
            })
            conteo = cell_data["conteo"]
            intensidad = round((conteo - c_min) / rango_c, 3) if conteo > 0 else 0.0
            celdas_mapa_calor.append({
                "canal": c,
                "tema": t,
                "conteo": conteo,
                "intensidad": intensidad,
                "sentimiento_promedio": cell_data["sentimiento_promedio"],
                "reacciones_totales": cell_data["reacciones_totales"],
            })

    mapa_calor = {
        "canales": lista_canales,
        "temas": lista_temas,
        "celdas": celdas_mapa_calor,
        "min_conteo": c_min,
        "max_conteo": c_max,
    }

    # 7. Tendencia Temporal (Evolución histórica)
    tendencia_raw = (
        db.query(
            func.substr(InteraccionComunidad.timestamp, 1, 10).label("fecha"),
            func.count(InteraccionComunidad.id_interaccion).label("conteo"),
            func.avg(InteraccionComunidad.sentimiento).label("avg_sent"),
            func.sum(InteraccionComunidad.reacciones_recibidas).label("sum_reacc"),
        )
        .filter(InteraccionComunidad.timestamp.isnot(None))
        .group_by("fecha")
        .order_by("fecha")
        .limit(20)
        .all()
    )

    tendencia_historica = [
        {
            "periodo": str(r[0]),
            "total_interacciones": int(r[1]),
            "sentimiento_promedio": round(float(r[2] or 0.0), 3),
            "reacciones_totales": int(r[3] or 0),
        }
        for r in tendencia_raw
    ]

    # 8. Información de la base de datos (Cloud vs Local) y resultados de ETL analítico
    is_cloud = "postgres" in settings.DATABASE_URL.lower()
    tipo_bd = "PostgreSQL (Cloud Nube)" if is_cloud else "SQLite (Local / Depurada)"

    # Comunidades detectadas (ETL Louvain / PageRank guardado en PostgreSQL)
    comunidades_count = 0
    try:
        comunidades_count = int(db.execute(text("SELECT COUNT(DISTINCT id_comunidad) FROM comunidad_detectada")).scalar() or 0)
    except Exception:
        comunidades_count = 0

    # Usuarios influyentes detectados (ETL PageRank guardado en PostgreSQL)
    influyentes_count = 0
    try:
        influyentes_count = int(db.execute(text("SELECT COUNT(*) FROM usuario_influyente")).scalar() or 0)
    except Exception:
        influyentes_count = 0

    db_info = {
        "tipo": tipo_bd,
        "es_cloud": is_cloud,
        "total_usuarios_maestro": total_usuarios,
        "total_interacciones_maestro": total_interacciones,
        "comunidades_detectadas": comunidades_count,
        "usuarios_influentes": influyentes_count,
        "fuente": "Datos reales depurados del maestro (sin simulación)",
    }

    return {
        "total_usuarios": total_usuarios,
        "usuarios_activos": usuarios_activos,
        "usuarios_en_riesgo": usuarios_en_riesgo,
        "usuarios_inactivos": usuarios_inactivos,
        "tasa_riesgo_pct": tasa_riesgo_pct,
        "total_interacciones": total_interacciones,
        "sentimiento_promedio": sentimiento_promedio,
        "desviacion_sentimiento": desviacion_sentimiento,
        "total_reacciones": reacciones_totales,
        "reacciones_promedio": reacciones_promedio,
        "indice_salud_comunidad": indice_salud,
        "distribucion_polaridad": distribucion_polaridad,
        "top_temas": top_temas,
        "top_canales": top_canales,
        "mapa_calor": mapa_calor,
        "tendencia_historica": tendencia_historica,
        "comunidades_detectadas": comunidades_count,
        "usuarios_influentes": influyentes_count,
        "definiciones_matematicas": DEFINICIONES_MATEMATICAS,
        "db_info": db_info,
    }
