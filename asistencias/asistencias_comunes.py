import sys
import os
import re
import tempfile
import unicodedata
from datetime import date, datetime, time, timedelta
from pathlib import Path

from PyQt6.QtWidgets import QPushButton
from PyQt6.QtCore import Qt, QPointF, QSize
from PyQt6.QtGui import QPixmap, QPainter, QPen, QColor, QPolygonF, QIcon
from PyQt6.QtSvg import QSvgRenderer

# Importación del gestor de base de datos
try:
    from database import GestorBD
except ImportError:
    sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))
    from database import GestorBD


# ==================== CONSTANTES ====================
DIAS_CORTOS = ["Lun", "Mar", "Mié", "Jue", "Vie", "Sáb", "Dom"]
DIAS_LARGOS = ["lunes", "martes", "miércoles", "jueves", "viernes", "sábado", "domingo"]
MESES = ["ene", "feb", "mar", "abr", "may", "jun", "jul", "ago", "sep", "oct", "nov", "dic"]

# El módulo trabaja de lunes a viernes (0 = lunes ... 4 = viernes)
NUM_DIAS = 5

# Los trabajadores con estos estados laborales no aparecen en ninguna parte del módulo de asistencias.
# SQL_SOLO_ACTIVOS se usa en las consultas que tengan la tabla estados_laborales con el alias "el".
ESTADOS_EXCLUIDOS = ("Retirado", "Jubilado")
SQL_SOLO_ACTIVOS = "COALESCE(el.descripcion_estado, '') NOT IN (" + ", ".join(f"'{e}'" for e in ESTADOS_EXCLUIDOS) + ")"

# Horario que se usa cuando el trabajador no tiene uno propio ni existe el general en la base de datos
HORARIO_POR_DEFECTO = {
    "entrada": timedelta(hours=8),
    "salida": timedelta(hours=16),
    "tolerancia": 15,
    "horas_semana": 40.0,
    "dias": {0, 1, 2, 3, 4},
    "por_dia": {},  # Horas propias de algunos días: {0: (entrada, salida)}; los que no estén usan las generales
}

# Estados de la asistencia de un día: clave -> (texto, color)
ESTADOS_ASISTENCIA = {
    "puntual": ("Puntual", "#1b8a4b"),
    "tarde": ("Tarde", "#c77700"),
    "sin_registrar": ("Sin registrar", "#8a93a3"),
    "falta": ("Falta", "#d32f2f"),
    "no_laborable": ("No laborable", "#8a93a3"),
    "pendiente": ("Pendiente", "#8a93a3"),
    "sin_salida": ("Sin salida", "#c77700"),
}

# Colores de los tipos de novedad (los mismos de ventana_operativas.py): nombre -> (fondo, texto)
COLORES_TIPO = {
    "rojo": ("#fdecec", "#b71c1c"), "verde": ("#e6f4ea", "#1b6e3a"), "ambar": ("#fff3dc", "#8a5a00"),
    "azul": ("#e6f0ff", "#163e7a"), "morado": ("#efe9fb", "#4b2f8a"), "rosa": ("#fde8f1", "#9c2a5c"),
    "turquesa": ("#e0f5f2", "#0f6b5e"), "gris": ("#eceff3", "#4a5568"),
}

# Iconos opcionales (se buscan en la carpeta 'imagenes'; si no existen, simplemente no se muestran):
#   icono-entrada.svg  icono-salida.svg  icono-reloj.svg  icono-semana.svg  icono-lupa.svg (ya existe)
ICONOS = {
    "entrada": "iconoentrada", "salida": "iconosalida", "reloj": "iconoreloj",
    "semana": "iconosemana", "lupa": "iconolupa",
}


# ==================== ICONOS (rutas autocalculables) ====================
# Las imágenes viven en la carpeta 'imagenes' de la raíz del proyecto (junto a ventana_principal.py).
# La ruta se calcula a partir de la ubicación de este archivo, así funciona en cualquier computadora.
_DIRECTORIO = os.path.dirname(os.path.abspath(__file__))
CARPETAS_IMAGENES = [
    os.path.join(_DIRECTORIO, '..', 'imagenes'),
    os.path.join(_DIRECTORIO, 'imagenes'),
]
_cache_iconos = {}


def _clave_nombre(texto):
    return re.sub(r"[^a-z0-9]", "", os.path.splitext(str(texto))[0].lower())


def buscar_icono(clave):
    for carpeta in CARPETAS_IMAGENES:
        carpeta = os.path.abspath(carpeta)
        if not os.path.isdir(carpeta):
            continue
        for archivo in os.listdir(carpeta):
            if archivo.lower().endswith(".svg") and _clave_nombre(archivo) == clave:
                return os.path.join(carpeta, archivo)
    return None


def cargar_pixmap_svg(clave, alto):
    """Dibuja un SVG con el alto indicado (manteniendo su proporción) y nitidez para pantallas HD"""
    llave = (clave, alto)
    if llave in _cache_iconos:
        return _cache_iconos[llave]
    pixmap = None
    ruta = buscar_icono(clave)
    if ruta:
        renderer = QSvgRenderer(ruta)
        if renderer.isValid():
            tam = renderer.defaultSize()
            proporcion = tam.width() / tam.height() if tam.height() else 1
            escala = 2
            alto_px = int(alto * escala)
            ancho_px = max(1, int(round(alto_px * proporcion)))
            pixmap = QPixmap(ancho_px, alto_px)
            pixmap.fill(Qt.GlobalColor.transparent)
            painter = QPainter(pixmap)
            renderer.render(painter)
            painter.end()
            pixmap.setDevicePixelRatio(escala)
    _cache_iconos[llave] = pixmap
    return pixmap


def icono_para_boton(nombre, alto=16):
    """QIcon igual en estado normal y deshabilitado; None si el archivo todavía no existe"""
    pixmap = cargar_pixmap_svg(ICONOS[nombre], alto)
    if not pixmap:
        return None
    icono = QIcon()
    icono.addPixmap(pixmap, QIcon.Mode.Normal)
    icono.addPixmap(pixmap, QIcon.Mode.Disabled)
    return icono


def crear_boton(texto, icono, estilo, ancho_minimo, alto=36):
    """Botón con icono opcional (si el icono no existe, queda solo el texto)"""
    icono_boton = icono_para_boton(icono, 16) if icono else None
    boton = QPushButton((" " if icono_boton else "") + texto)
    if icono_boton:
        boton.setIcon(icono_boton)
        boton.setIconSize(QSize(16, 16))
    boton.setFixedHeight(alto)
    boton.setMinimumWidth(ancho_minimo)
    boton.setCursor(Qt.CursorShape.PointingHandCursor)
    # Si el radio es mayor que la mitad de la altura, Qt dibuja las esquinas cuadradas: se ajusta a la altura
    boton.setStyleSheet(estilo.replace("border-radius: 18px", f"border-radius: {alto // 2}px"))
    return boton


def crear_icono_flecha():
    """Dibuja la flecha de las listas desplegables y la guarda como imagen temporal"""
    ruta = Path(tempfile.gettempdir()) / "inces_flecha_abajo.png"
    pm = QPixmap(12, 12)
    pm.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pm)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    lapiz = QPen(QColor("#8a93a3"))
    lapiz.setWidthF(1.6)
    lapiz.setCapStyle(Qt.PenCapStyle.RoundCap)
    lapiz.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
    painter.setPen(lapiz)
    painter.drawPolyline(QPolygonF([QPointF(2.5, 4.2), QPointF(6.0, 7.8), QPointF(9.5, 4.2)]))
    painter.end()
    pm.save(str(ruta), "PNG")
    return ruta.as_posix()


# ==================== TEXTO Y FECHAS ====================
def normalizar(texto):
    """Minúsculas, sin tildes y sin espacios repetidos"""
    texto = unicodedata.normalize("NFD", " ".join(str(texto).split()))
    return "".join(c for c in texto if unicodedata.category(c) != "Mn").lower()


def formatear_cedula(valor):
    """31776780 -> 31.776.780"""
    try:
        return f"{int(valor):,}".replace(",", ".")
    except (TypeError, ValueError):
        return str(valor)


def texto(valor):
    return "" if valor is None else str(valor)


def a_fecha(valor):
    if valor is None:
        return None
    if isinstance(valor, datetime):
        return valor.date()
    if isinstance(valor, date):
        return valor
    try:
        return datetime.strptime(str(valor)[:10], "%Y-%m-%d").date()
    except ValueError:
        return None


def fecha_texto(valor):
    d = a_fecha(valor)
    return d.strftime("%d/%m/%Y") if d else ""


def fecha_larga(d):
    return f"{DIAS_LARGOS[d.weekday()]} {d.day} {MESES[d.month - 1]} {d.year}"


def a_timedelta(valor):
    """TIME de la base de datos (timedelta, time o texto) -> timedelta desde la medianoche; None si no hay"""
    if valor is None:
        return None
    if isinstance(valor, timedelta):
        return valor
    if isinstance(valor, (datetime, time)):
        return timedelta(hours=valor.hour, minutes=valor.minute, seconds=valor.second)
    try:
        partes = [int(p) for p in str(valor).split(":")]
        while len(partes) < 3:
            partes.append(0)
        return timedelta(hours=partes[0], minutes=partes[1], seconds=partes[2])
    except ValueError:
        return None


def hora_12(td):
    """timedelta -> '8:05 a. m.'"""
    if td is None:
        return ""
    segundos = int(td.total_seconds()) % 86400
    h24, minutos = segundos // 3600, (segundos % 3600) // 60
    return f"{h24 % 12 or 12}:{minutos:02d} {'a. m.' if h24 < 12 else 'p. m.'}"


def hora_sql(td):
    """timedelta -> '08:05:00'"""
    segundos = int(td.total_seconds()) % 86400
    return f"{segundos // 3600:02d}:{(segundos % 3600) // 60:02d}:{segundos % 60:02d}"


def duracion_texto(segundos):
    """3900 -> '1 h 05 min'"""
    segundos = max(0, int(segundos))
    return f"{segundos // 3600} h {(segundos % 3600) // 60:02d} min"


def horas_corto(segundos):
    """29100 -> '8:05' (horas:minutos)"""
    segundos = max(0, int(segundos))
    return f"{segundos // 3600}:{(segundos % 3600) // 60:02d}"


def lunes_de(d):
    return d - timedelta(days=d.weekday())


# ==================== BASE DE DATOS ====================
def ejecutar(sql, params=()):
    """Consulta que devuelve filas (diccionarios); si algo falla, lanza el error"""
    conexion = GestorBD().obtener_conexion()
    if not conexion:
        raise RuntimeError("No se pudo conectar con la base de datos.")
    cursor = conexion.cursor(dictionary=True)
    try:
        cursor.execute(sql, tuple(params))
        return cursor.fetchall()
    finally:
        cursor.close()


def ejecutar_seguro(sql, params=()):
    try:
        return ejecutar(sql, params)
    except Exception as e:
        print(f"Error de base de datos en asistencias: {e}")
        return []


def escribir(sql, params=()):
    """INSERT, UPDATE o DELETE con confirmación; devuelve (filas afectadas, último id)"""
    conexion = GestorBD().obtener_conexion()
    if not conexion:
        raise RuntimeError("No se pudo conectar con la base de datos.")
    cursor = conexion.cursor()
    try:
        cursor.execute(sql, tuple(params))
        conexion.commit()
        return cursor.rowcount, cursor.lastrowid
    except Exception:
        try:
            conexion.rollback()
        except Exception:
            pass
        raise
    finally:
        cursor.close()


_cache_columnas = {}


def columnas_de(tabla):
    """Columnas de una tabla (se consultan una sola vez; se renuevan al preparar la base de datos)"""
    if tabla not in _cache_columnas:
        _cache_columnas[tabla] = {f["Field"] for f in ejecutar(f"SHOW COLUMNS FROM {tabla}")}
    return _cache_columnas[tabla]


def ahora_servidor():
    """Fecha y hora del servidor de la base de datos (así todas las computadoras usan el mismo reloj)"""
    filas = ejecutar_seguro("SELECT NOW() AS ahora")
    if filas and isinstance(filas[0]["ahora"], datetime):
        return filas[0]["ahora"]
    return datetime.now()


_preparada = False


def preparar_base_de_datos():
    """
    Deja la base de datos lista para las asistencias (se hace una sola vez por sesión):
    - hora_salida puede quedar vacía mientras el trabajador no ha salido.
    - Columnas 'observacion' y 'registrado_por' en asistencias.
    - Un solo registro por trabajador y día.
    - Tabla de horarios por trabajador (con una fila general, con cédula vacía).
    """
    global _preparada
    if _preparada:
        return
    try:
        conexion = GestorBD().obtener_conexion()
        if not conexion:
            return
        cursor = conexion.cursor()

        cursor.execute("""
            SELECT IS_NULLABLE FROM information_schema.COLUMNS
            WHERE TABLE_SCHEMA = DATABASE() AND TABLE_NAME = 'asistencias' AND COLUMN_NAME = 'hora_salida'
        """)
        fila = cursor.fetchone()
        if fila and str(fila[0]).upper() == "NO":
            cursor.execute("ALTER TABLE asistencias MODIFY hora_salida TIME NULL")

        for columna, definicion in (("observacion", "VARCHAR(255) NULL"), ("registrado_por", "INT(11) NULL")):
            cursor.execute(f"SHOW COLUMNS FROM asistencias LIKE '{columna}'")
            if not cursor.fetchone():
                cursor.execute(f"ALTER TABLE asistencias ADD COLUMN {columna} {definicion}")

        cursor.execute("SHOW INDEX FROM asistencias WHERE Key_name = 'uq_asistencia'")
        if not cursor.fetchone():
            try:
                cursor.execute("ALTER TABLE asistencias ADD UNIQUE KEY uq_asistencia (cedula_trabajador_fk, fecha)")
            except Exception as e:
                print(f"No se pudo crear la restricción de un registro por día (¿hay repetidos?): {e}")

        cursor.execute("""
            CREATE TABLE IF NOT EXISTS horarios_trabajadores (
                id_horario INT(11) NOT NULL AUTO_INCREMENT PRIMARY KEY,
                cedula_trabajador_fk INT(11) NULL,
                hora_entrada TIME NOT NULL DEFAULT '08:00:00',
                hora_salida TIME NOT NULL DEFAULT '16:00:00',
                tolerancia_min INT(11) NOT NULL DEFAULT 15,
                horas_semana DECIMAL(5,2) NOT NULL DEFAULT 40.00,
                dias_laborables VARCHAR(20) NOT NULL DEFAULT '0,1,2,3,4',
                horas_por_dia VARCHAR(120) NULL,
                UNIQUE KEY uq_horario_trabajador (cedula_trabajador_fk),
                CONSTRAINT horarios_trabajadores_fk FOREIGN KEY (cedula_trabajador_fk)
                    REFERENCES trabajadores (cedula_trabajador) ON DELETE CASCADE ON UPDATE CASCADE
            ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_general_ci
        """)
        cursor.execute("SHOW COLUMNS FROM horarios_trabajadores LIKE 'horas_por_dia'")
        if not cursor.fetchone():
            cursor.execute("ALTER TABLE horarios_trabajadores ADD COLUMN horas_por_dia VARCHAR(120) NULL")

        cursor.execute("SELECT COUNT(*) FROM horarios_trabajadores WHERE cedula_trabajador_fk IS NULL")
        if cursor.fetchone()[0] == 0:
            cursor.execute("INSERT INTO horarios_trabajadores (cedula_trabajador_fk) VALUES (NULL)")

        conexion.commit()
        cursor.close()
        _cache_columnas.clear()
        _preparada = True
    except Exception as e:
        print(f"Error al preparar la base de datos de asistencias: {e}")


# ==================== HORARIOS ====================
def horario_de_defecto():
    """Copia del horario por defecto (8:00 a 16:00, 15 min de tolerancia, 40 h, de lunes a viernes)"""
    return {**HORARIO_POR_DEFECTO, "dias": set(HORARIO_POR_DEFECTO["dias"]), "por_dia": {}}


def horario_del_dia(horario, dia):
    """(entrada, salida) del día de la semana indicado (0 = lunes); si el día no tiene horas propias, las generales"""
    return horario.get("por_dia", {}).get(dia) or (horario["entrada"], horario["salida"])


def horas_de_meta(horario):
    """Meta semanal en horas: suma de las horas de cada día laborable (8 h x 5 días = 40 h)"""
    total = 0.0
    for dia in horario["dias"]:
        entrada, salida = horario_del_dia(horario, dia)
        total += max(0.0, (salida - entrada).total_seconds() / 3600)
    return total


def horas_por_dia_texto(por_dia):
    """{0: (8:00, 16:00), 4: (8:00, 12:00)} -> '0=08:00-16:00;4=08:00-12:00' (así se guarda en la base de datos)"""
    return ";".join(f"{d}={hora_sql(e)[:5]}-{hora_sql(s)[:5]}" for d, (e, s) in sorted(por_dia.items()))


def _leer_horas_por_dia(valor):
    resultado = {}
    for parte in str(valor or "").split(";"):
        try:
            dia, horas = parte.split("=")
            entrada, salida = horas.split("-")
            e, s = a_timedelta(entrada), a_timedelta(salida)
            if e is not None and s is not None and 0 <= int(dia) < NUM_DIAS:
                resultado[int(dia)] = (e, s)
        except ValueError:
            continue
    return resultado


def _horario_desde_fila(fila):
    dias = {int(x) for x in str(fila.get("dias_laborables") or "").split(",") if x.strip().isdigit()}
    dias = {d for d in dias if d < NUM_DIAS} or set(HORARIO_POR_DEFECTO["dias"])
    horario = {
        "entrada": a_timedelta(fila.get("hora_entrada")) or HORARIO_POR_DEFECTO["entrada"],
        "salida": a_timedelta(fila.get("hora_salida")) or HORARIO_POR_DEFECTO["salida"],
        "tolerancia": int(fila.get("tolerancia_min") or 0),
        "dias": dias,
        "por_dia": _leer_horas_por_dia(fila.get("horas_por_dia")),
    }
    horario["horas_semana"] = horas_de_meta(horario)  # se calcula, no se lee de la base de datos
    return horario


def cargar_horarios():
    """Devuelve (horario general, {cédula: horario propio})"""
    general = horario_de_defecto()
    propios = {}
    filas = ejecutar_seguro(
        "SELECT cedula_trabajador_fk, hora_entrada, hora_salida, tolerancia_min, horas_semana, dias_laborables, horas_por_dia "
        "FROM horarios_trabajadores"
    )
    for fila in filas:
        horario = _horario_desde_fila(fila)
        if fila["cedula_trabajador_fk"] is None:
            general = horario
        else:
            propios[fila["cedula_trabajador_fk"]] = horario
    return general, propios


def estado_asistencia(horario, entrada, fecha, hoy, ahora_td):
    """Puntual, tarde, sin registrar, falta, no laborable o pendiente, según el horario del trabajador"""
    hora_entrada, hora_salida = horario_del_dia(horario, fecha.weekday())
    if entrada is not None:
        limite = hora_entrada + timedelta(minutes=horario["tolerancia"])
        return "puntual" if entrada <= limite else "tarde"
    if fecha.weekday() not in horario["dias"]:
        return "no_laborable"
    if fecha > hoy:
        return "pendiente"
    if fecha == hoy and ahora_td < hora_salida:
        return "sin_registrar"
    return "falta"


def segundos_trabajados(entrada, salida, ahora_td=None):
    """Segundos entre la entrada y la salida; si no hay salida y se da la hora actual, hasta ahora"""
    if entrada is None:
        return 0
    fin = salida if salida is not None else ahora_td
    if fin is None or fin <= entrada:
        return 0
    return int((fin - entrada).total_seconds())


# ==================== TRABAJADORES ====================
def cargar_trabajadores_activos():
    """Trabajadores que no están retirados ni jubilados: [{'cedula', 'nombre', 'texto', 'departamento'}]"""
    filas = ejecutar_seguro(f"""
        SELECT t.cedula_trabajador, t.nombres, t.apellidos, d.nombre_departamento
        FROM trabajadores t
        LEFT JOIN departamentos d ON t.id_departamento_fk = d.id_departamento
        LEFT JOIN estados_laborales el ON t.id_estado_laboral_fk = el.id_estado_laboral
        WHERE {SQL_SOLO_ACTIVOS}
        ORDER BY t.nombres, t.apellidos
    """)
    resultado = []
    for f in filas:
        nombre = f"{f['nombres']} {f['apellidos']}".strip()
        resultado.append({
            "cedula": f["cedula_trabajador"], "nombre": nombre,
            "texto": f"{nombre} — C.I. {formatear_cedula(f['cedula_trabajador'])}",
            "departamento": texto(f["nombre_departamento"]),
        })
    return resultado


def resolver_trabajador(escrito, trabajadores):
    """
    A partir de lo que se escribió (nombre, cédula o la opción de la lista) devuelve (cédula, mensaje de error).
    Si hay varias coincidencias no adivina: pide elegir una.
    """
    clave = normalizar(escrito)
    if not clave:
        return None, "Escribe el nombre o la cédula del trabajador."

    for t in trabajadores:  # Opción exacta de la lista
        if normalizar(t["texto"]) == clave:
            return t["cedula"], None

    digitos = re.sub(r"\D", "", escrito)
    if digitos and digitos == re.sub(r"[.\s]", "", escrito.strip()):  # Solo números: cédula
        for t in trabajadores:
            if str(t["cedula"]) == digitos:
                return t["cedula"], None
        return None, "No hay ningún trabajador activo con esa cédula."

    coincidencias = [t for t in trabajadores if clave in normalizar(t["nombre"])]
    if len(coincidencias) == 1:
        return coincidencias[0]["cedula"], None
    if len(coincidencias) > 1:
        return None, f"Hay {len(coincidencias)} trabajadores con ese nombre: elige uno de la lista."
    return None, "No se encontró ningún trabajador activo con ese nombre."


# ==================== ESTILOS ====================
ESTILO_BOTON_AZUL = """
    QPushButton {
        background-color: #0833a2;
        color: white;
        border: 2px solid #0833a2;
        border-radius: 18px;
        padding: 0px 18px;
        font-size: 13px;
        font-weight: bold;
    }
    QPushButton:hover { background-color: #3150ff; border: 2px solid #3150ff; }
    QPushButton:disabled { background-color: #a9b8dc; border: 2px solid #a9b8dc; color: #ffffff; }
"""

ESTILO_BOTON_SECUNDARIO = """
    QPushButton {
        background-color: #ffffff;
        color: #163e7a;
        border: 2px solid #163e7a;
        border-radius: 18px;
        padding: 0px 16px;
        font-size: 13px;
        font-weight: bold;
    }
    QPushButton:hover { background-color: #eef2f7; }
    QPushButton:disabled { color: #a9b8dc; border: 2px solid #c9d3ea; background-color: #f4f6f9; }
"""

ESTILO_BOTON_CANCELAR = """
    QPushButton { background-color: #e0dede; color: #333333; border-radius: 18px; font-size: 13px; font-weight: bold; border: none; }
    QPushButton:hover { background-color: #d0d0d0; }
"""

ESTILO_BOTON_GUARDAR = """
    QPushButton { background-color: #163e7a; color: white; border-radius: 18px; font-size: 13px; font-weight: bold; border: none; }
    QPushButton:hover { background-color: #235299; }
"""

ESTILO_SEGMENTO = """
    QPushButton {
        background-color: #ffffff;
        color: #163e7a;
        border: 2px solid #163e7a;
        border-radius: 18px;
        padding: 0px 20px;
        font-size: 13px;
        font-weight: bold;
    }
    QPushButton:hover { background-color: #eef2f7; }
    QPushButton:checked { background-color: #163e7a; color: #ffffff; }
"""

ESTILO_BOTON_FILA = """
    QPushButton {
        background-color: #ffffff;
        color: #163e7a;
        border: 1.5px solid #163e7a;
        border-radius: 14px;
        padding: 0px 10px;
        font-size: 12px;
        font-weight: bold;
    }
    QPushButton:hover { background-color: #eef2f7; }
"""

ESTILO_BOTON_FILA_AZUL = """
    QPushButton {
        background-color: #0833a2;
        color: #ffffff;
        border: 1.5px solid #0833a2;
        border-radius: 14px;
        padding: 0px 10px;
        font-size: 12px;
        font-weight: bold;
    }
    QPushButton:hover { background-color: #3150ff; border: 1.5px solid #3150ff; }
"""

# Campos con forma de píldora (listas desplegables y fechas de las ventanas principales)
ESTILO_CAMPO = """
    __CLASE__ {
        background-color: #f4f6f9;
        border: 1px solid #dcdcdc;
        border-radius: 18px;
        padding-left: 15px;
        padding-right: 30px;
        color: #333333;
        font-size: 13px;
        font-weight: bold;
    }
    __CLASE__:focus, __CLASE__:on { border: 2px solid #0833a2; }
    __CLASE__:disabled { background-color: #eceff3; color: #aaaaaa; }
    __CLASE__::drop-down {
        subcontrol-origin: padding;
        subcontrol-position: center right;
        width: 28px;
        border: none;
        background: transparent;
    }
    __CLASE__::down-arrow { image: url(__IMAGEN__); width: 12px; height: 12px; }
    QComboBox QAbstractItemView {
        background-color: #ffffff;
        color: #333333;
        border: 1px solid #dcdcdc;
        outline: none;
        selection-background-color: #e6f0ff;
        selection-color: #0833a2;
    }
    QComboBox QAbstractItemView::item { min-height: 28px; padding-left: 8px; color: #333333; background-color: #ffffff; }
    QComboBox QAbstractItemView::item:selected, QComboBox QAbstractItemView::item:hover {
        background-color: #e6f0ff;
        color: #0833a2;
    }
"""

ESTILO_BUSCADOR = """
    QLineEdit {
        background-color: #f4f6f9;
        border: 1px solid #dcdcdc;
        border-radius: 18px;
        padding-left: 15px;
        padding-right: 15px;
        color: black;
        font-size: 13px;
        font-weight: bold;
    }
    QLineEdit:focus { border: 2px solid #0833a2; }
"""

ESTILO_CALENDARIO = """
    QCalendarWidget QWidget { background-color: #ffffff; color: #333333; font-size: 13px; }
    QCalendarWidget QWidget#qt_calendar_navigationbar { background-color: #163e7a; border-top-left-radius: 8px; border-top-right-radius: 8px; }
    QCalendarWidget QToolButton { color: #ffffff; background-color: transparent; font-weight: bold; border: none; margin: 2px; padding: 4px; border-radius: 4px; }
    QCalendarWidget QToolButton:hover { background-color: #3b6ba3; }
    QCalendarWidget QTableView { selection-background-color: #0833a2; selection-color: #ffffff; border: 1px solid #e0dede; border-bottom-left-radius: 8px; border-bottom-right-radius: 8px; }
    QCalendarWidget QAbstractItemView:enabled { color: #333333; }
"""

ESTILO_SCROLL = """
    QScrollArea { border: none; background: transparent; }
    QScrollArea > QWidget { background: transparent; }
    QScrollArea > QWidget > QWidget { background: transparent; }
    QScrollBar:vertical { background: transparent; width: 8px; margin: 2px 0px 2px 0px; border: none; }
    QScrollBar::handle:vertical { background: #d3d8e0; border-radius: 4px; min-height: 30px; }
    QScrollBar::handle:vertical:hover { background: #aeb6c2; }
    QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height: 0px; background: none; border: none; }
"""

ESTILO_TABLA = """
    QTableWidget {
        background-color: #ffffff;
        alternate-background-color: #f8fafc;
        border: none;
        font-size: 12px;
        color: #333333;
        selection-background-color: #e6f0ff;
        selection-color: #163e7a;
        outline: none;
    }
    QTableWidget::item { padding-left: 8px; padding-right: 8px; border: none; }
    QHeaderView::section {
        background-color: #e9edf2;
        color: #777777;
        font-size: 12px;
        font-weight: bold;
        padding: 8px 10px;
        border: none;
        border-right: 1px solid #ffffff;
    }
    QTableCornerButton::section { background-color: #e9edf2; border: none; }
    QScrollBar:vertical { background: transparent; width: 8px; margin: 2px 0px 2px 0px; border: none; }
    QScrollBar::handle:vertical { background: #d3d8e0; border-radius: 4px; min-height: 30px; }
    QScrollBar::handle:vertical:hover { background: #aeb6c2; }
    QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height: 0px; background: none; border: none; }
    QScrollBar:horizontal { background: transparent; height: 8px; margin: 0px 2px 0px 2px; border: none; }
    QScrollBar::handle:horizontal { background: #d3d8e0; border-radius: 4px; min-width: 30px; }
    QScrollBar::handle:horizontal:hover { background: #aeb6c2; }
    QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal { width: 0px; background: none; border: none; }
"""

# Misma estética de inputs que la ventana de registro de trabajadores (para las ventanas modales)
ESTILO_VENTANA_MODAL = """
    QDialog { background-color: #bfbdbe; }
    QLabel { font-size: 13px; font-weight: bold; color: #2c2c2c; background: transparent; }
    QLineEdit {
        background-color: #ffffff; border: 1px solid #dcdcdc; border-radius: 8px;
        padding: 6px 10px; font-size: 13px; color: #333333;
    }
    QLineEdit:focus { border: 2px solid #0833a2; }
    QLineEdit:disabled { background-color: #f0f0f0; color: #999999; }
    QComboBox {
        background-color: #ffffff; border: 1px solid #dcdcdc; border-radius: 8px;
        padding: 6px 10px; font-size: 13px; color: #333333;
    }
    QComboBox:focus { border: 2px solid #0833a2; }
    QComboBox:disabled { background-color: #f0f0f0; color: #999999; }
    QComboBox::drop-down { subcontrol-origin: padding; subcontrol-position: center right; width: 28px; border: none; background: transparent; }
    QComboBox::down-arrow { image: url(__FLECHA__); width: 12px; height: 12px; }
    QComboBox QAbstractItemView {
        background-color: #ffffff; color: #333333; border: 1px solid #dcdcdc; outline: none;
        selection-background-color: #e6f0ff; selection-color: #0833a2;
    }
    QComboBox QAbstractItemView::item { min-height: 28px; padding-left: 8px; color: #333333; background-color: #ffffff; }
    QComboBox QAbstractItemView::item:selected, QComboBox QAbstractItemView::item:hover { background-color: #e6f0ff; color: #0833a2; }
    QDateEdit, QTimeEdit, QSpinBox, QDoubleSpinBox {
        background-color: #ffffff; border: 1px solid #dcdcdc; border-radius: 8px;
        padding-left: 10px; padding-right: 10px; color: #333333; font-size: 13px;
    }
    QDateEdit:focus, QTimeEdit:focus, QSpinBox:focus, QDoubleSpinBox:focus { border: 2px solid #0833a2; }
    QDateEdit:disabled, QTimeEdit:disabled, QSpinBox:disabled, QDoubleSpinBox:disabled { background-color: #f0f0f0; color: #999999; }
    QDateEdit::drop-down { subcontrol-origin: padding; subcontrol-position: center right; width: 28px; border: none; background: transparent; }
    QDateEdit::down-arrow { image: url(__FLECHA__); width: 12px; height: 12px; }
    QCheckBox { font-size: 13px; color: #333333; background: transparent; }
    QCheckBox:disabled { color: #aaaaaa; }
"""