import sys
import os
import importlib
import unicodedata
from datetime import date, datetime

from PyQt6.QtWidgets import (
    QApplication, QWidget, QVBoxLayout, QHBoxLayout, QGridLayout, QFrame,
    QLineEdit, QPushButton, QLabel, QScrollArea, QSizePolicy, QCompleter
)
from PyQt6.QtCore import (
    Qt, QRectF, QSize, QTimer, pyqtSignal, QStringListModel
)
from PyQt6.QtGui import QPainter, QColor, QFont, QPen, QIcon, QPixmap, QFontMetrics
from PyQt6.QtSvg import QSvgRenderer

_CARPETA_ACTUAL = os.path.dirname(os.path.abspath(__file__))
_CARPETA_RAIZ = os.path.abspath(os.path.join(_CARPETA_ACTUAL, ".."))

for _ruta in (_CARPETA_ACTUAL, _CARPETA_RAIZ):
    if _ruta not in sys.path:
        sys.path.insert(0, _ruta)

try:
    from database import GestorBD
except ImportError:
    GestorBD = None


# ==================== CONSTANTES ====================

DIAS_SEMANA = [
    "lunes", "martes", "miércoles", "jueves",
    "viernes", "sábado", "domingo"
]

MESES_LARGOS = [
    "enero", "febrero", "marzo", "abril", "mayo", "junio",
    "julio", "agosto", "septiembre", "octubre", "noviembre", "diciembre"
]

COLOR_RETIRADO = QColor("#d32f2f")

ESTILO_SCROLL = """
    QScrollArea { border: none; background: transparent; }
    QScrollArea > QWidget { background: transparent; }
    QScrollArea > QWidget > QWidget { background: transparent; }
    QScrollBar:vertical {
        background: transparent;
        width: 7px;
        margin: 2px 0px 2px 0px;
        border: none;
    }
    QScrollBar::handle:vertical {
        background: #d3d8e0;
        border-radius: 3px;
        min-height: 28px;
    }
    QScrollBar::handle:vertical:hover {
        background: #aeb6c2;
    }
    QScrollBar::add-line:vertical,
    QScrollBar::sub-line:vertical {
        height: 0px;
        background: none;
        border: none;
    }
"""

ESTILO_BOTON_ACCESO = """
    QPushButton {
        background-color: #0833a2;
        color: #ffffff;
        border: 2px solid #0833a2;
        border-radius: 20px;
        padding: 0px 16px;
        font-size: 13px;
        font-weight: bold;
    }
    QPushButton:hover {
        background-color: #3150ff;
        border: 2px solid #3150ff;
        color: #ffffff;
    }
    QPushButton:pressed {
        background-color: #062578;
        border: 2px solid #062578;
    }
"""

ESTILO_BUSCADOR = """
    QLineEdit {
        background-color: #f4f6f9;
        border: 1.5px solid #dcdcdc;
        border-radius: 19px;
        padding-left: 16px;
        padding-right: 16px;
        color: #2c2c2c;
        font-size: 13px;
        font-weight: bold;
    }
    QLineEdit:focus {
        border: 2px solid #0833a2;
        background-color: #ffffff;
    }
"""


# ==================== UTILIDADES ====================

def _clave_archivo(texto):
    return "".join(
        c for c in os.path.splitext(str(texto))[0].lower()
        if c.isalnum()
    )


def cargar_icono_svg(candidatos, alto=18):
    """Busca un SVG en imagenes/ probando varios nombres candidatos."""
    carpeta = os.path.join(_CARPETA_RAIZ, "imagenes")

    if not os.path.isdir(carpeta):
        return None

    claves_objetivo = {_clave_archivo(c) for c in candidatos}
    ruta_svg = None

    for nombre in os.listdir(carpeta):
        if (
            nombre.lower().endswith(".svg")
            and _clave_archivo(nombre) in claves_objetivo
        ):
            ruta_svg = os.path.join(carpeta, nombre)
            break

    if not ruta_svg:
        return None

    renderer = QSvgRenderer(ruta_svg)

    if not renderer.isValid():
        return None

    tam = renderer.defaultSize()
    prop = tam.width() / tam.height() if tam.height() else 1

    escala = 2
    alto_px = int(alto * escala)
    ancho_px = max(1, int(round(alto_px * prop)))

    pm = QPixmap(ancho_px, alto_px)
    pm.fill(Qt.GlobalColor.transparent)

    painter = QPainter(pm)
    renderer.render(painter)
    painter.end()

    pm.setDevicePixelRatio(escala)

    return QIcon(pm)


def normalizar(texto):
    texto = unicodedata.normalize("NFD", " ".join(str(texto).split()))

    return "".join(
        c for c in texto
        if unicodedata.category(c) != "Mn"
    ).lower()


# Paleta de colores fijos para los estados laborales (el rojo queda reservado para "Retirado").
# Cada estado recibe un color la primera vez que aparece y se guarda en la base de datos
# (columna `color_grafico` de `estados_laborales`), así nunca vuelve a cambiar.
PALETA_ESTADOS = [
    "#4e79a7", "#59a14f", "#f28e2b", "#b07aa1", "#76b7b2",
    "#edc948", "#ff9da7", "#9c755f", "#8cd17d", "#7f7fd5",
]

_COLUMNA_COLOR_VERIFICADA = False


def _color_extra(indice):
    """Color adicional (cuando la paleta se agota): distribuye los tonos con el ángulo áureo."""
    tono = int((indice * 137.508) % 360)
    return QColor.fromHsv(tono, 150, 200).name()


def _es_color_valido(valor):
    texto = str(valor or "").strip()
    return len(texto) == 7 and texto.startswith("#") and QColor(texto).isValid()


def generar_colores_estados(nombres_estados):
    """
    Colores fijos sin base de datos (modo de prueba): rojo para 'Retirado' y, para los
    demás, los colores de la paleta en orden. El resultado siempre es el mismo.
    """
    mapa_colores = {}
    idx = 0
    for nombre in nombres_estados:
        if "retirad" in normalizar(nombre):
            mapa_colores[nombre] = COLOR_RETIRADO
        else:
            hex_color = PALETA_ESTADOS[idx] if idx < len(PALETA_ESTADOS) else _color_extra(idx)
            mapa_colores[nombre] = QColor(hex_color)
            idx += 1
    return mapa_colores


def asegurar_columna_color_estado(conexion):
    """Crea la columna `color_grafico` en estados_laborales (una sola vez por ejecución)."""
    global _COLUMNA_COLOR_VERIFICADA
    if _COLUMNA_COLOR_VERIFICADA:
        return True
    cur = None
    try:
        cur = conexion.cursor()
        cur.execute("SHOW COLUMNS FROM estados_laborales LIKE 'color_grafico'")
        if not cur.fetchone():
            cur.execute("ALTER TABLE estados_laborales ADD COLUMN color_grafico VARCHAR(7) NULL")
            conexion.commit()
        _COLUMNA_COLOR_VERIFICADA = True
        return True
    except Exception as error:
        print(f"No se pudo preparar la columna de colores de estados laborales: {error}")
        return False
    finally:
        if cur is not None:
            try:
                cur.close()
            except Exception:
                pass


def asignar_colores_estados(conexion, filas_estados):
    """
    Devuelve {nombre_estado: QColor}. Los estados que ya tienen color guardado lo conservan;
    los nuevos reciben el primer color libre de la paleta y se guarda en la base de datos.
    'Retirado' siempre es rojo. Cada fila debe traer: id_estado, estado y color.
    """
    usados = {
        str(f.get("color")).strip().lower()
        for f in filas_estados if _es_color_valido(f.get("color"))
    }
    asignados = {}
    pendientes = sorted(
        (f for f in filas_estados
         if "retirad" not in normalizar(f["estado"]) and not _es_color_valido(f.get("color"))),
        key=lambda f: f["id_estado"]
    )

    contador_extra = 0
    for f in pendientes:
        libre = next((c for c in PALETA_ESTADOS if c.lower() not in usados), None)
        while libre is None:
            candidato = _color_extra(len(PALETA_ESTADOS) + contador_extra)
            contador_extra += 1
            if candidato.lower() not in usados:
                libre = candidato
        usados.add(libre.lower())
        asignados[f["id_estado"]] = libre

    if asignados:
        cur = None
        try:
            cur = conexion.cursor()
            for id_estado, hex_color in asignados.items():
                cur.execute(
                    "UPDATE estados_laborales SET color_grafico = %s WHERE id_estado_laboral = %s",
                    (hex_color, id_estado)
                )
            conexion.commit()
        except Exception as error:
            print(f"No se pudieron guardar los colores de los estados laborales: {error}")
        finally:
            if cur is not None:
                try:
                    cur.close()
                except Exception:
                    pass

    mapa_colores = {}
    for f in filas_estados:
        nombre = str(f["estado"]).strip()
        if "retirad" in normalizar(nombre):
            mapa_colores[nombre] = COLOR_RETIRADO
        elif f["id_estado"] in asignados:
            mapa_colores[nombre] = QColor(asignados[f["id_estado"]])
        else:
            mapa_colores[nombre] = QColor(str(f["color"]).strip())
    return mapa_colores


def fecha_larga_es(d):
    return (
        f"{DIAS_SEMANA[d.weekday()]} {d.day} "
        f"de {MESES_LARGOS[d.month - 1]} de {d.year}"
    )


def etiqueta_cumpleanos(dia, mes, hoy):
    if dia == hoy.day and mes == hoy.month:
        return "Hoy"

    return f"{dia} de {MESES_LARGOS[mes - 1]}"


def _anio_proximo_cumpleanos(dia, hoy):
    """Devuelve el año en que ocurre el próximo cumpleaños del mes actual."""
    if dia < hoy.day:
        return hoy.year + 1
    return hoy.year


def _parsear_fecha(valor):
    if isinstance(valor, datetime):
        return valor.date()

    if isinstance(valor, date):
        return valor

    if isinstance(valor, str):
        for fmt in ("%Y-%m-%d", "%d/%m/%Y", "%Y/%m/%d"):
            try:
                return datetime.strptime(valor.strip()[:10], fmt).date()
            except ValueError:
                continue

    return None


def _orden_cercania_mes(dia_cumple, dia_hoy):
    """Ordena los cumpleaños del mes actual desde el más cercano."""
    if dia_cumple == dia_hoy:
        return (0, 0)

    if dia_cumple > dia_hoy:
        return (1, dia_cumple - dia_hoy)

    return (2, dia_cumple)


# ==================== WIDGETS PERSONALIZADOS ====================

class TarjetaMetrica(QFrame):
    """Tarjeta superior informativa con borde izquierdo institucional."""

    def __init__(
        self, titulo, valor_inicial, subtitulo,
        color_acento="#0833a2", parent=None
    ):
        super().__init__(parent)

        self._subtitulo_completo = str(subtitulo)
        self._subtitulo_corto = None

        self.setObjectName("tarjetaMetrica")
        self.setStyleSheet(f"""
            QFrame#tarjetaMetrica {{
                background-color: #ffffff;
                border-radius: 16px;
                border: none;
                border-left: 5px solid {color_acento};
            }}
        """)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 12, 16, 12)
        layout.setSpacing(3)

        self.lbl_titulo = QLabel(titulo)
        self.lbl_titulo.setStyleSheet("""
            font-size: 12px;
            font-weight: bold;
            color: #555555;
            border: none;
            background: transparent;
        """)

        self.lbl_valor = QLabel(str(valor_inicial))
        self.lbl_valor.setStyleSheet(f"""
            font-size: 24px;
            font-weight: bold;
            color: {color_acento};
            border: none;
            background: transparent;
        """)

        self.lbl_sub = QLabel(self._subtitulo_completo)
        self.lbl_sub.setStyleSheet("""
            font-size: 11px;
            color: #777777;
            border: none;
            background: transparent;
        """)

        layout.addWidget(self.lbl_titulo)
        layout.addWidget(self.lbl_valor)
        layout.addWidget(self.lbl_sub)

    def _aplicar_ajuste_subtitulo(self):
        ancho_disponible = self.width() - 37
        if ancho_disponible <= 0:
            self.lbl_sub.setText(self._subtitulo_completo)
            return

        fm = QFontMetrics(self.lbl_sub.font())
        if (
            self._subtitulo_corto
            and fm.horizontalAdvance(self._subtitulo_completo) > ancho_disponible
        ):
            self.lbl_sub.setText(self._subtitulo_corto)
        else:
            self.lbl_sub.setText(self._subtitulo_completo)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._aplicar_ajuste_subtitulo()

    def actualizar(self, valor, subtitulo, subtitulo_corto=None):
        self.lbl_valor.setText(str(valor))
        self._subtitulo_completo = str(subtitulo)
        self._subtitulo_corto = (
            str(subtitulo_corto) if subtitulo_corto is not None else None
        )
        self._aplicar_ajuste_subtitulo()


class GraficoPastelEstados(QWidget):
    """Gráfico de pastel con el total de trabajadores en el centro."""

    def __init__(self, parent=None):
        super().__init__(parent)

        self.segmentos = []
        self.setMinimumSize(190, 190)
        self.setSizePolicy(
            QSizePolicy.Policy.Expanding,
            QSizePolicy.Policy.Fixed
        )
        self.setStyleSheet("background: transparent;")

    def set_datos(self, segmentos):
        self.segmentos = list(segmentos)
        self.update()

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)

        total = sum(cant for _, cant, _ in self.segmentos)
        lado = min(self.width(), self.height()) - 14

        if lado < 60:
            painter.end()
            return

        x = (self.width() - lado) / 2.0
        y = (self.height() - lado) / 2.0
        rect = QRectF(x, y, lado, lado)

        if total <= 0:
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor("#e9edf2"))
            painter.drawEllipse(rect)

        else:
            angulo_inicio = 90 * 16

            for _, cantidad, color in self.segmentos:
                if cantidad <= 0:
                    continue

                span = -round((cantidad / total) * 360 * 16)

                painter.setPen(QPen(QColor("#ffffff"), 2))
                painter.setBrush(color)
                painter.drawPie(rect, angulo_inicio, span)

                angulo_inicio += span

        grosor = lado * 0.28
        rect_centro = rect.adjusted(
            grosor, grosor, -grosor, -grosor
        )

        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor("#ffffff"))
        painter.drawEllipse(rect_centro)

        fuente_num = QFont(self.font())
        fuente_num.setPointSize(16)
        fuente_num.setBold(True)

        painter.setFont(fuente_num)
        painter.setPen(QColor("#2c2c2c"))

        painter.drawText(
            rect_centro.adjusted(0, -8, 0, -4),
            Qt.AlignmentFlag.AlignCenter,
            str(total)
        )

        fuente_sub = QFont(self.font())
        fuente_sub.setPointSize(8)

        painter.setFont(fuente_sub)
        painter.setPen(QColor("#777777"))

        painter.drawText(
            rect_centro.adjusted(0, 18, 0, 14),
            Qt.AlignmentFlag.AlignCenter,
            "Total"
        )

        painter.end()


class FilaCumpleanero(QWidget):
    """Fila para mostrar un cumpleañero del mes."""

    def __init__(
        self, nombre, departamento, texto_fecha,
        es_hoy=False, mostrar_linea_inferior=True, parent=None
    ):
        super().__init__(parent)

        self.es_hoy = es_hoy
        self._resaltado_activo = False

        self.setStyleSheet("background: transparent;")

        vl = QVBoxLayout(self)
        vl.setContentsMargins(0, 0, 0, 0)
        vl.setSpacing(0)

        self.caja = QFrame()
        self.caja.setObjectName("cajaCumpleanero")

        hl = QHBoxLayout(self.caja)
        hl.setContentsMargins(12, 9, 12, 9)
        hl.setSpacing(10)

        col_izq = QVBoxLayout()
        col_izq.setContentsMargins(0, 0, 0, 0)
        col_izq.setSpacing(2)

        lbl_nombre = QLabel(nombre)
        lbl_nombre.setStyleSheet("""
            font-size: 13px;
            font-weight: bold;
            color: #2c2c2c;
            border: none;
            background: transparent;
        """)

        lbl_depto = QLabel(departamento or "Sin departamento")
        lbl_depto.setStyleSheet("""
            font-size: 11px;
            color: #777777;
            border: none;
            background: transparent;
        """)

        col_izq.addWidget(lbl_nombre)
        col_izq.addWidget(lbl_depto)

        lbl_fecha = QLabel(texto_fecha)
        lbl_fecha.setAlignment(
            Qt.AlignmentFlag.AlignRight |
            Qt.AlignmentFlag.AlignVCenter
        )

        if es_hoy:
            lbl_fecha.setStyleSheet("""
                font-size: 12px;
                font-weight: bold;
                color: #0833a2;
                border: none;
                background: transparent;
            """)
        else:
            lbl_fecha.setStyleSheet("""
                font-size: 12px;
                font-weight: bold;
                color: #777777;
                border: none;
                background: transparent;
            """)

        hl.addLayout(col_izq, stretch=1)
        hl.addWidget(lbl_fecha)

        vl.addWidget(self.caja)

        if mostrar_linea_inferior:
            envoltorio_linea = QWidget()
            envoltorio_linea.setStyleSheet("background: transparent;")

            ll = QHBoxLayout(envoltorio_linea)
            ll.setContentsMargins(16, 0, 16, 0)

            linea = QFrame()
            linea.setFixedHeight(1)
            linea.setStyleSheet("""
                background-color: #eceff3;
                border: none;
            """)

            ll.addWidget(linea)
            vl.addWidget(envoltorio_linea)

        self._aplicar_estilo_caja()

    def _aplicar_estilo_caja(self):
        if self.es_hoy and self._resaltado_activo:
            fondo = "#e6eefb"
        else:
            fondo = "transparent"

        self.caja.setStyleSheet(f"""
            QFrame#cajaCumpleanero {{
                background-color: {fondo};
                border-radius: 10px;
                border: none;
            }}
        """)

    def alternar_parpadeo(self, estado):
        if not self.es_hoy:
            return

        self._resaltado_activo = bool(estado)
        self._aplicar_estilo_caja()


# ==================== VENTANA PRINCIPAL DE INICIO ====================

class VentanaInicioRecursosHumanos(QWidget):

    buscar_trabajador_solicitado = pyqtSignal(str)
    abrir_reportes_solicitado = pyqtSignal()

    def __init__(
        self, parent=None, id_usuario=None,
        nombre_usuario="Rolando", modo_prueba=False, permisos=None
    ):
        super().__init__(parent)

        self.permisos = permisos if permisos is not None else {}
        self.id_usuario = id_usuario
        self.nombre_usuario = nombre_usuario
        self.modo_prueba = modo_prueba

        self._filas_hoy = []
        self._estado_parpadeo = False

        # Datos para el buscador de trabajadores.
        self._catalogo_trabajadores = []
        self._mapa_sugerencias = {}
        self._ultima_cedula_emitida = None

        self.timer_parpadeo = QTimer(self)
        self.timer_parpadeo.setInterval(850)
        self.timer_parpadeo.timeout.connect(
            self._tick_parpadeo_hoy
        )

        self.setObjectName("vistaInicioRRHH")
        self.setStyleSheet(
            "QWidget#vistaInicioRRHH { background: transparent; }"
        )

        layout_raiz = QVBoxLayout(self)
        layout_raiz.setContentsMargins(0, 0, 0, 0)
        layout_raiz.setSpacing(0)

        self.scroll_principal = QScrollArea()
        self.scroll_principal.setWidgetResizable(True)
        self.scroll_principal.setHorizontalScrollBarPolicy(
            Qt.ScrollBarPolicy.ScrollBarAlwaysOff
        )
        self.scroll_principal.setFrameShape(
            QFrame.Shape.NoFrame
        )
        self.scroll_principal.setStyleSheet(ESTILO_SCROLL)

        contenedor = QWidget()
        contenedor.setStyleSheet("background: transparent;")

        self.layout_contenido = QVBoxLayout(contenedor)
        self.layout_contenido.setContentsMargins(20, 20, 20, 24)
        self.layout_contenido.setSpacing(14)

        self._construir_cabecera()
        self._construir_tarjetas_metricas()
        self._construir_accesos_directos()
        self._construir_seccion_inferior()

        self.layout_contenido.addStretch()

        self.scroll_principal.setWidget(contenedor)
        layout_raiz.addWidget(self.scroll_principal)

        # Sin acceso a Trabajadores: se oculta el buscador y no se carga su catálogo.
        self.txt_buscar_trabajador.setVisible(self._permitido("trabajadores"))

        # Cargar el catálogo inicial para el autocompletado.
        self._cargar_catalogo_busqueda()

    # ==================== CABECERA Y BUSCADOR ====================

    def _construir_cabecera(self):
        tarjeta = QFrame()
        tarjeta.setObjectName("tarjetaBienvenida")

        tarjeta.setStyleSheet("""
            QFrame#tarjetaBienvenida {
                background-color: #ffffff;
                border-radius: 20px;
                border: none;
            }
        """)

        layout = QHBoxLayout(tarjeta)
        layout.setContentsMargins(22, 16, 22, 16)
        layout.setSpacing(16)

        izq = QVBoxLayout()
        izq.setSpacing(6)

        primer_nombre = (
            (self.nombre_usuario or "Recursos Humanos")
            .strip()
            .split()[0]
        )

        self.lbl_bienvenida = QLabel(
            f"¡Bienvenido, {primer_nombre}!"
        )

        self.lbl_bienvenida.setStyleSheet("""
            font-size: 22px;
            font-weight: bold;
            color: #2c2c2c;
            border: none;
            background: transparent;
        """)

        fila_sub = QHBoxLayout()
        fila_sub.setSpacing(10)

        badge_rol = QLabel("Recursos Humanos")
        badge_rol.setFixedHeight(24)
        badge_rol.setAlignment(Qt.AlignmentFlag.AlignCenter)

        badge_rol.setStyleSheet("""
            font-size: 11px;
            font-weight: bold;
            color: #0833a2;
            background-color: #e6f0ff;
            border: 1.5px solid #0833a2;
            border-radius: 12px;
            padding: 0px 12px;
        """)

        self.lbl_fecha = QLabel(fecha_larga_es(date.today()))
        self.lbl_fecha.setStyleSheet("""
            font-size: 12px;
            font-weight: bold;
            color: #777777;
            border: none;
            background: transparent;
        """)

        fila_sub.addWidget(badge_rol)
        fila_sub.addWidget(self.lbl_fecha)
        fila_sub.addStretch()

        izq.addWidget(self.lbl_bienvenida)
        izq.addLayout(fila_sub)

        self.txt_buscar_trabajador = QLineEdit()
        self.txt_buscar_trabajador.setPlaceholderText(
            "Buscar trabajador..."
        )
        self.txt_buscar_trabajador.setFixedSize(290, 38)
        self.txt_buscar_trabajador.setStyleSheet(
            ESTILO_BUSCADOR
        )

        icono_lupa = cargar_icono_svg(
            ["icono-lupa", "iconolupa"], 16
        )

        if icono_lupa:
            self.txt_buscar_trabajador.addAction(
                icono_lupa,
                QLineEdit.ActionPosition.LeadingPosition
            )

        # Autocompletado de nombres, apellidos y cédulas.
        self.modelo_sugerencias = QStringListModel(self)

        self.completador_trabajadores = QCompleter(
            self.modelo_sugerencias,
            self
        )

        self.completador_trabajadores.setCaseSensitivity(
            Qt.CaseSensitivity.CaseInsensitive
        )

        self.completador_trabajadores.setFilterMode(
            Qt.MatchFlag.MatchContains
        )

        self.completador_trabajadores.setCompletionMode(
            QCompleter.CompletionMode.PopupCompletion
        )

        self.txt_buscar_trabajador.setCompleter(
            self.completador_trabajadores
        )

        self.completador_trabajadores.activated[str].connect(
            self._seleccionar_sugerencia_trabajador
        )

        self.txt_buscar_trabajador.textEdited.connect(
            self._filtrar_sugerencias_trabajadores
        )

        self.txt_buscar_trabajador.returnPressed.connect(
            self._al_buscar_trabajador
        )

        layout.addLayout(izq, stretch=1)

        layout.addWidget(
            self.txt_buscar_trabajador,
            alignment=Qt.AlignmentFlag.AlignVCenter
        )

        self.layout_contenido.addWidget(tarjeta)

    # ==================== BUSCADOR DE TRABAJADORES ====================

    def _cargar_catalogo_busqueda(self):
        """
        Obtiene las cédulas, nombres y apellidos para alimentar
        el autocompletado del buscador.
        """
        if not self._permitido("trabajadores"):
            return

        if self.modo_prueba or GestorBD is None:
            self._catalogo_trabajadores = []
            self._actualizar_modelo_sugerencias()
            return

        conexion = None
        cursor = None

        try:
            conexion = GestorBD().obtener_conexion()

            if not conexion:
                return

            cursor = conexion.cursor(dictionary=True)

            cursor.execute("""
                SELECT
                    cedula_trabajador AS cedula,
                    nombres,
                    apellidos
                FROM trabajadores
                WHERE cedula_trabajador IS NOT NULL
                ORDER BY nombres ASC, apellidos ASC, cedula_trabajador ASC
            """)

            filas = cursor.fetchall()

            catalogo = []

            for fila in filas:
                cedula = str(
                    fila.get("cedula") or ""
                ).strip()

                nombres = str(
                    fila.get("nombres") or ""
                ).strip()

                apellidos = str(
                    fila.get("apellidos") or ""
                ).strip()

                nombre_completo = " ".join(
                    parte for parte in (nombres, apellidos)
                    if parte
                ).strip()

                if not cedula:
                    continue

                catalogo.append({
                    "cedula": cedula,
                    "nombre": nombre_completo,
                    "etiqueta": f"{nombre_completo or 'Sin nombre'}  —  C.I. {cedula}"
                })

            self._catalogo_trabajadores = catalogo
            self._actualizar_modelo_sugerencias()

        except Exception as e:
            print(
                "Error al cargar el catálogo del buscador "
                f"de Recursos Humanos: {e}"
            )

        finally:
            if cursor:
                try:
                    cursor.close()
                except Exception:
                    pass

            if conexion:
                try:
                    conexion.close()
                except Exception:
                    pass

    def _actualizar_modelo_sugerencias(self):
        """Actualiza las opciones mostradas por el autocompletado."""
        etiquetas = []
        self._mapa_sugerencias = {}

        for trabajador in self._catalogo_trabajadores:
            etiqueta = trabajador["etiqueta"]
            cedula = trabajador["cedula"]

            etiquetas.append(etiqueta)
            self._mapa_sugerencias[etiqueta] = cedula

        self.modelo_sugerencias.setStringList(etiquetas)

    def _filtrar_sugerencias_trabajadores(self, texto):
        """
        Permite buscar coincidencias por nombre, apellido o cédula.
        El filtro ignora tildes y diferencias entre mayúsculas
        y minúsculas.
        """
        texto_normalizado = normalizar(texto)

        self._ultima_cedula_emitida = None

        if not texto_normalizado:
            self._actualizar_modelo_sugerencias()
            return

        coincidencias = []

        for trabajador in self._catalogo_trabajadores:
            nombre = normalizar(trabajador["nombre"])
            cedula = normalizar(trabajador["cedula"])

            etiqueta = trabajador["etiqueta"]

            if (
                texto_normalizado in nombre
                or texto_normalizado in cedula
            ):
                coincidencias.append(etiqueta)

        self.modelo_sugerencias.setStringList(coincidencias)

        if coincidencias and self.txt_buscar_trabajador.hasFocus():
            self.completador_trabajadores.setCompletionPrefix("")
            self.completador_trabajadores.complete()

    def _obtener_cedula_por_texto(self, texto):
        """
        Resuelve el texto escrito a una cédula.
        Primero intenta coincidencia exacta y después parcial.
        """
        texto = str(texto or "").strip()

        if not texto:
            return None

        texto_normalizado = normalizar(texto)

        # Coincidencia exacta con la etiqueta completa.
        if texto in self._mapa_sugerencias:
            return self._mapa_sugerencias[texto]

        # Coincidencia exacta con una cédula.
        for trabajador in self._catalogo_trabajadores:
            if normalizar(trabajador["cedula"]) == texto_normalizado:
                return trabajador["cedula"]

        # Coincidencia exacta con el nombre completo.
        coincidencias_exactas = [
            trabajador
            for trabajador in self._catalogo_trabajadores
            if normalizar(trabajador["nombre"]) == texto_normalizado
        ]

        if coincidencias_exactas:
            return coincidencias_exactas[0]["cedula"]

        # Coincidencia parcial por nombre, apellido o cédula.
        coincidencias = [
            trabajador
            for trabajador in self._catalogo_trabajadores
            if (
                texto_normalizado in normalizar(trabajador["nombre"])
                or texto_normalizado in normalizar(trabajador["cedula"])
            )
        ]

        if coincidencias:
            return coincidencias[0]["cedula"]

        return None

    def _emitir_busqueda_trabajador(self, cedula):
        if not self._permitido("trabajadores"):
            return
        """Emite la cédula sin duplicar la misma búsqueda."""
        cedula = str(cedula or "").strip()

        if not cedula:
            return

        if cedula == self._ultima_cedula_emitida:
            return

        self._ultima_cedula_emitida = cedula

        self.buscar_trabajador_solicitado.emit(cedula)

    def _seleccionar_sugerencia_trabajador(self, texto):
        """Se ejecuta cuando el usuario selecciona una sugerencia."""
        cedula = self._obtener_cedula_por_texto(texto)

        if not cedula:
            return

        self.txt_buscar_trabajador.setText(texto)
        self._emitir_busqueda_trabajador(cedula)

    def _al_buscar_trabajador(self):
        """Se ejecuta al pulsar Enter en el buscador."""
        texto = self.txt_buscar_trabajador.text().strip()

        if not texto:
            return

        cedula = self._obtener_cedula_por_texto(texto)

        if not cedula:
            # Si el catálogo está vacío o desactualizado,
            # se intenta cargar nuevamente antes de abandonar.
            self._cargar_catalogo_busqueda()
            cedula = self._obtener_cedula_por_texto(texto)

        if not cedula:
            print(
                "No se encontró ningún trabajador que coincida "
                f"con la búsqueda: {texto}"
            )
            return

        self._emitir_busqueda_trabajador(cedula)

    # ==================== TARJETAS MÉTRICAS ====================

    def _construir_tarjetas_metricas(self):
        fila = QHBoxLayout()
        fila.setSpacing(12)

        self.card_activos = TarjetaMetrica(
            "Trabajadores activos",
            "0",
            "0 jubilados, 0 retirados",
            "#0833a2"
        )

        self.card_novedades = TarjetaMetrica(
            "Novedades en curso",
            "0",
            "vacaciones y reposos vigentes",
            "#163e7a"
        )

        self.card_foraneos = TarjetaMetrica(
            "Votantes foráneos",
            "0",
            "fuera de Maturín",
            "#3b6ba3"
        )

        self.card_cumpleanos = TarjetaMetrica(
            "Cumpleaños del mes",
            "0",
            "sin cumpleaños este mes",
            "#4d7fc2"
        )

        for tarjeta in (
            self.card_activos,
            self.card_novedades,
            self.card_foraneos,
            self.card_cumpleanos
        ):
            fila.addWidget(tarjeta, stretch=1)

        self.layout_contenido.addLayout(fila)

    # ==================== ACCESOS DIRECTOS ====================

    def _construir_accesos_directos(self):
        tarjeta = QFrame()
        tarjeta.setObjectName("tarjetaAccesos")

        tarjeta.setStyleSheet("""
            QFrame#tarjetaAccesos {
                background-color: #ffffff;
                border-radius: 20px;
                border: none;
            }
        """)

        layout = QVBoxLayout(tarjeta)
        layout.setContentsMargins(20, 14, 20, 16)
        layout.setSpacing(10)

        lbl_titulo = QLabel("Accesos directos")
        lbl_titulo.setStyleSheet("""
            font-size: 15px;
            font-weight: bold;
            color: #2c2c2c;
            border: none;
            background: transparent;
        """)

        layout.addWidget(lbl_titulo)

        fila_botones = QHBoxLayout()
        fila_botones.setSpacing(12)

        botones_config = [
            (
                "Agregar trabajador",
                ["icono-trabajadores", "iconotrabajadores"],
                self._abrir_agregar_trabajador,
                "trabajadores"
            ),
            (
                "Agregar centro",
                ["icono-votacion", "iconovotacion"],
                self._abrir_agregar_centro,
                "votacion"
            ),
            (
                "Nueva novedad",
                [
                    "icono-operativas",
                    "icononovedad",
                    "iconooperativas"
                ],
                self._abrir_nueva_novedad,
                "operativas"
            ),
            (
                "Reportes",
                [
                    "icono-reportes",
                    "iconoreportes",
                    "icono-reporte",
                    "iconoreporte"
                ],
                self._abrir_reportes,
                "reportes"
            ),
        ]

        for texto_btn, candidatos_icono, slot, clave_permiso in botones_config:
            # Si el administrador ocultó el módulo a este usuario, tampoco se crea su acceso directo
            if not self._permitido(clave_permiso):
                continue

            icono = cargar_icono_svg(candidatos_icono, 18)

            btn = QPushButton(
                (" " if icono else "") + texto_btn
            )

            if icono:
                btn.setIcon(icono)
                btn.setIconSize(QSize(18, 18))

            btn.setFixedHeight(40)
            btn.setCursor(
                Qt.CursorShape.PointingHandCursor
            )
            btn.setStyleSheet(ESTILO_BOTON_ACCESO)
            btn.clicked.connect(slot)

            fila_botones.addWidget(btn, stretch=1)

        layout.addLayout(fila_botones)
        if fila_botones.count() == 0:
            tarjeta.hide()
        self.layout_contenido.addWidget(tarjeta)

    # ==================== SECCIÓN INFERIOR ====================

    def _construir_seccion_inferior(self):
        fila = QHBoxLayout()
        fila.setSpacing(14)

        # Tarjeta izquierda: trabajadores por estado laboral.
        tarjeta_estados = QFrame()
        tarjeta_estados.setObjectName(
            "tarjetaEstadosTrabajadores"
        )

        tarjeta_estados.setStyleSheet("""
            QFrame#tarjetaEstadosTrabajadores {
                background-color: #ffffff;
                border-radius: 20px;
                border: none;
            }
        """)

        le = QVBoxLayout(tarjeta_estados)
        le.setContentsMargins(20, 16, 20, 18)
        le.setSpacing(12)

        lbl_titulo_estados = QLabel("Trabajadores")
        lbl_titulo_estados.setStyleSheet("""
            font-size: 16px;
            font-weight: bold;
            color: #2c2c2c;
            border: none;
            background: transparent;
        """)

        le.addWidget(lbl_titulo_estados)

        self.grafico_pastel = GraficoPastelEstados()

        le.addWidget(
            self.grafico_pastel,
            alignment=Qt.AlignmentFlag.AlignCenter
        )

        contenedor_leyenda = QWidget()
        contenedor_leyenda.setStyleSheet(
            "background: transparent;"
        )

        self.grid_leyenda = QGridLayout(contenedor_leyenda)
        self.grid_leyenda.setContentsMargins(6, 4, 6, 0)
        self.grid_leyenda.setHorizontalSpacing(18)
        self.grid_leyenda.setVerticalSpacing(8)
        self.grid_leyenda.setColumnStretch(0, 1)
        self.grid_leyenda.setColumnStretch(1, 1)

        le.addWidget(contenedor_leyenda)
        le.addStretch()

        # Tarjeta derecha: cumpleañeros del mes.
        tarjeta_cumple = QFrame()
        tarjeta_cumple.setObjectName(
            "tarjetaCumpleanerosMes"
        )

        tarjeta_cumple.setStyleSheet("""
            QFrame#tarjetaCumpleanerosMes {
                background-color: #ffffff;
                border-radius: 20px;
                border: none;
            }
        """)

        tarjeta_cumple.setMinimumHeight(340)

        lc = QVBoxLayout(tarjeta_cumple)
        lc.setContentsMargins(20, 16, 14, 16)
        lc.setSpacing(10)

        lbl_titulo_cumple = QLabel(
            "Cumpleañeros del mes"
        )

        lbl_titulo_cumple.setStyleSheet("""
            font-size: 16px;
            font-weight: bold;
            color: #2c2c2c;
            border: none;
            background: transparent;
        """)

        lc.addWidget(lbl_titulo_cumple)

        self.scroll_cumpleanos = QScrollArea()
        self.scroll_cumpleanos.setWidgetResizable(True)

        self.scroll_cumpleanos.setHorizontalScrollBarPolicy(
            Qt.ScrollBarPolicy.ScrollBarAlwaysOff
        )

        self.scroll_cumpleanos.setFrameShape(
            QFrame.Shape.NoFrame
        )

        self.scroll_cumpleanos.setStyleSheet(
            ESTILO_SCROLL
        )

        contenedor_cumple = QWidget()
        contenedor_cumple.setStyleSheet(
            "background: transparent;"
        )

        self.layout_cumpleanos = QVBoxLayout(
            contenedor_cumple
        )

        self.layout_cumpleanos.setContentsMargins(
            0, 0, 14, 0
        )

        self.layout_cumpleanos.setSpacing(0)
        self.layout_cumpleanos.addStretch()

        self.scroll_cumpleanos.setWidget(
            contenedor_cumple
        )

        lc.addWidget(
            self.scroll_cumpleanos,
            stretch=1
        )

        fila.addWidget(tarjeta_estados, stretch=1)
        fila.addWidget(tarjeta_cumple, stretch=1)

        self.layout_contenido.addLayout(fila)

    # ==================== LEYENDA Y CUMPLEAÑEROS ====================

    def _actualizar_leyenda_estados(self, segmentos):
        while self.grid_leyenda.count():
            item = self.grid_leyenda.takeAt(0)

            if item.widget():
                item.widget().deleteLater()

        if not segmentos:
            lbl = QLabel(
                "Sin estados laborales registrados."
            )

            lbl.setStyleSheet("""
                font-size: 12px;
                color: #777777;
                background: transparent;
            """)

            self.grid_leyenda.addWidget(
                lbl, 0, 0, 1, 2
            )

            return

        total = sum(c for _, c, _ in segmentos) or 1

        for idx, (nombre, cantidad, color) in enumerate(segmentos):
            fila = idx // 2
            col = idx % 2

            item_w = QWidget()
            item_w.setStyleSheet(
                "background: transparent;"
            )

            hl = QHBoxLayout(item_w)
            hl.setContentsMargins(0, 0, 0, 0)
            hl.setSpacing(8)

            punto = QLabel()
            punto.setFixedSize(10, 10)

            punto.setStyleSheet(f"""
                background-color: {color.name()};
                border-radius: 5px;
                border: none;
            """)

            porcentaje = round(
                (cantidad / total) * 100
            )

            lbl_texto = QLabel(
                f"{nombre}: {cantidad} ({porcentaje} %)"
            )

            lbl_texto.setStyleSheet("""
                font-size: 12px;
                font-weight: bold;
                color: #333333;
                background: transparent;
            """)

            hl.addWidget(punto)
            hl.addWidget(lbl_texto)
            hl.addStretch()

            self.grid_leyenda.addWidget(
                item_w, fila, col
            )

    def _tick_parpadeo_hoy(self):
        self._estado_parpadeo = not self._estado_parpadeo

        for fila in self._filas_hoy:
            fila.alternar_parpadeo(
                self._estado_parpadeo
            )

    def _poblar_cumpleaneros(
        self, cumpleaneros_ordenados, hoy
    ):
        self.timer_parpadeo.stop()
        self._filas_hoy = []
        self._estado_parpadeo = False

        while self.layout_cumpleanos.count() > 1:
            item = self.layout_cumpleanos.takeAt(0)

            if item.widget():
                item.widget().deleteLater()

        if not cumpleaneros_ordenados:
            self.card_cumpleanos.actualizar(
                0, "sin cumpleaños este mes"
            )

            lbl_vacio = QLabel(
                "No hay trabajadores que cumplan años este mes."
            )

            lbl_vacio.setAlignment(
                Qt.AlignmentFlag.AlignCenter
            )

            lbl_vacio.setStyleSheet("""
                font-size: 12px;
                color: #777777;
                padding: 24px;
                background: transparent;
            """)

            self.layout_cumpleanos.insertWidget(
                0, lbl_vacio
            )

            return

        primero = cumpleaneros_ordenados[0]

        if primero["dia"] == hoy.day:
            self.card_cumpleanos.actualizar(
                len(cumpleaneros_ordenados),
                "hoy hay cumpleaños"
            )
        else:
            mes_largo = MESES_LARGOS[hoy.month - 1]
            anio_prox = _anio_proximo_cumpleanos(primero["dia"], hoy)
            sub_completo = (
                f"el próximo: {primero['dia']} de {mes_largo} de {anio_prox}"
            )
            sub_corto = (
                f"el próximo: {primero['dia']} de {mes_largo}"
            )
            self.card_cumpleanos.actualizar(
                len(cumpleaneros_ordenados),
                sub_completo,
                subtitulo_corto=sub_corto
            )

        for idx, item in enumerate(cumpleaneros_ordenados):
            es_hoy = item["dia"] == hoy.day
            es_ultimo = (
                idx == len(cumpleaneros_ordenados) - 1
            )

            fila_w = FilaCumpleanero(
                nombre=item["nombre"],
                departamento=item["departamento"],
                texto_fecha=etiqueta_cumpleanos(
                    item["dia"], hoy.month, hoy
                ),
                es_hoy=es_hoy,
                mostrar_linea_inferior=not es_ultimo
            )

            self.layout_cumpleanos.insertWidget(
                idx, fila_w
            )

            if es_hoy:
                self._filas_hoy.append(fila_w)

        if self._filas_hoy:
            self._estado_parpadeo = True

            for fila in self._filas_hoy:
                fila.alternar_parpadeo(True)

            self.timer_parpadeo.start()

    # ==================== CARGA DE DATOS ====================

    def showEvent(self, event):
        super().showEvent(event)

        self.cargar_datos()

        # Actualiza el catálogo al volver a mostrar la pantalla.
        self._cargar_catalogo_busqueda()

    def hideEvent(self, event):
        self.timer_parpadeo.stop()
        super().hideEvent(event)

    def cargar_datos(self):
        if self.modo_prueba or GestorBD is None:
            self._cargar_datos_prueba()
            return

        conexion = None
        cursor = None

        try:
            conexion = GestorBD().obtener_conexion()

            if not conexion:
                return

            cursor = conexion.cursor(dictionary=True)

            # Fecha actual del servidor MySQL.
            cursor.execute("SELECT NOW() AS ahora")

            fila_ahora = cursor.fetchone()

            ahora = (
                fila_ahora["ahora"]
                if fila_ahora
                and isinstance(fila_ahora["ahora"], datetime)
                else datetime.now()
            )

            hoy = ahora.date()

            self.lbl_fecha.setText(
                fecha_larga_es(hoy)
            )

            # 1. Trabajadores por estado laboral.
            asegurar_columna_color_estado(conexion)
            cursor.execute("""
                SELECT
                    el.id_estado_laboral AS id_estado,
                    el.descripcion_estado AS estado,
                    el.color_grafico AS color,
                    COUNT(t.cedula_trabajador) AS cantidad
                FROM estados_laborales el
                LEFT JOIN trabajadores t
                    ON t.id_estado_laboral_fk = el.id_estado_laboral
                GROUP BY
                    el.id_estado_laboral,
                    el.descripcion_estado,
                    el.color_grafico
                ORDER BY
                    cantidad DESC,
                    el.descripcion_estado ASC
            """)

            filas_estados = cursor.fetchall()

            # Colores fijos: cada estado conserva el color guardado en la base de datos
            mapa_colores = asignar_colores_estados(
                conexion, filas_estados
            )

            segmentos = []
            total_trabajadores = 0
            retirados = 0
            jubilados = 0

            for f in filas_estados:
                nombre_est = str(
                    f["estado"]
                ).strip()

                norm_est = normalizar(nombre_est)
                cant = int(f["cantidad"] or 0)

                total_trabajadores += cant

                if "retirad" in norm_est:
                    retirados += cant

                if "jubilad" in norm_est:
                    jubilados += cant

                segmentos.append((
                    nombre_est,
                    cant,
                    mapa_colores[nombre_est]
                ))

            activos = max(
                0,
                total_trabajadores - jubilados - retirados
            )

            self.card_activos.actualizar(
                activos,
                f"{jubilados} jubilados, {retirados} retirados"
            )

            self.grafico_pastel.set_datos(segmentos)
            self._actualizar_leyenda_estados(segmentos)

            # 2. Novedades en curso.
            cursor.execute("""
                SELECT
                    COUNT(*) AS total_nov
                FROM novedades_operativas
                WHERE fecha_inicio <= %s
                  AND fecha_fin >= %s
            """, (hoy, hoy))

            row_nov = cursor.fetchone() or {}

            total_nov = int(
                row_nov.get("total_nov") or 0
            )

            self.card_novedades.actualizar(
                total_nov,
                "vacaciones y reposos vigentes"
            )

            # 3. Votantes foráneos.
            cursor.execute("""
                SELECT COUNT(*) AS total
                FROM trabajadores t
                LEFT JOIN estados_laborales el
                    ON t.id_estado_laboral_fk = el.id_estado_laboral
                JOIN centros_votacion cv
                    ON t.id_centro_votacion_fk = cv.id_centro_votacion
                JOIN parroquias p
                    ON cv.id_parroquia_fk = p.id_parroquia
                JOIN municipios m
                    ON p.id_municipio_fk = m.id_municipio
                WHERE LOWER(
                    COALESCE(el.descripcion_estado, '')
                ) NOT LIKE '%retirado%'
                  AND LOWER(m.nombre_municipio)
                    NOT LIKE '%maturín%'
                  AND LOWER(m.nombre_municipio)
                    NOT LIKE '%maturin%'
            """)

            total_foraneos = int(
                (cursor.fetchone() or {}).get("total") or 0
            )

            self.card_foraneos.actualizar(
                total_foraneos,
                "fuera de Maturín"
            )

            # 4. Cumpleañeros del mes.
            cursor.execute("""
                SELECT
                    CONCAT(t.nombres, ' ', t.apellidos) AS nombre,
                    t.fecha_nacimiento,
                    COALESCE(
                        d.nombre_departamento,
                        'Sin departamento'
                    ) AS departamento
                FROM trabajadores t
                LEFT JOIN estados_laborales el
                    ON t.id_estado_laboral_fk = el.id_estado_laboral
                LEFT JOIN departamentos d
                    ON t.id_departamento_fk = d.id_departamento
                WHERE t.fecha_nacimiento IS NOT NULL
                  AND MONTH(t.fecha_nacimiento) = %s
                  AND LOWER(
                      COALESCE(el.descripcion_estado, '')
                  ) NOT LIKE '%retirado%'
                  AND LOWER(
                      COALESCE(el.descripcion_estado, '')
                  ) NOT LIKE '%jubilado%'
            """, (hoy.month,))

            cumpleaneros = []

            for r in cursor.fetchall():
                fnac = _parsear_fecha(
                    r.get("fecha_nacimiento")
                )

                if fnac is None:
                    continue

                cumpleaneros.append({
                    "nombre": " ".join(
                        str(r.get("nombre") or "").split()
                    ),
                    "departamento": str(
                        r.get("departamento")
                        or "Sin departamento"
                    ).strip(),
                    "dia": fnac.day,
                })

            cumpleaneros.sort(
                key=lambda c: (
                    _orden_cercania_mes(
                        c["dia"], hoy.day
                    ),
                    normalizar(c["nombre"])
                )
            )

            self._poblar_cumpleaneros(
                cumpleaneros, hoy
            )

        except Exception as e:
            print(
                "Error al cargar el inicio de Recursos Humanos: "
                f"{e}"
            )

        finally:
            if cursor:
                try:
                    cursor.close()
                except Exception:
                    pass

            if conexion:
                try:
                    conexion.close()
                except Exception:
                    pass

    def _cargar_datos_prueba(self):
        hoy = date.today()

        self.lbl_fecha.setText(
            fecha_larga_es(hoy)
        )

        self.card_activos.actualizar(
            50, "3 jubilados, 2 retirados"
        )

        self.card_novedades.actualizar(
            3, "vacaciones y reposos vigentes"
        )

        self.card_foraneos.actualizar(
            8, "fuera de Maturín"
        )

        estados_demo = [
            ("Trabajador fijo", 38),
            ("Contratado", 12),
            ("Jubilado", 3),
            ("Retirado", 2),
        ]

        mapa_colores = generar_colores_estados(
            [nom for nom, _ in estados_demo]
        )

        segmentos = [
            (nom, cant, mapa_colores[nom])
            for nom, cant in estados_demo
        ]

        self.grafico_pastel.set_datos(segmentos)
        self._actualizar_leyenda_estados(segmentos)

        dia_cercano_1 = (
            min(28, hoy.day + 3)
            if hoy.day < 26
            else max(1, hoy.day - 4)
        )

        dia_cercano_2 = (
            min(28, hoy.day + 11)
            if hoy.day < 17
            else max(1, hoy.day - 2)
        )

        cumpleaneros_demo = [
            {
                "nombre": "José Rojas",
                "departamento": "Talento Humano",
                "dia": hoy.day
            },
            {
                "nombre": "María Fernanda López",
                "departamento": "Formación Técnica",
                "dia": dia_cercano_1
            },
            {
                "nombre": "Carlos Eduardo Mendoza",
                "departamento": "Administración y Finanzas",
                "dia": dia_cercano_2
            },
        ]

        cumpleaneros_demo.sort(
            key=lambda c: (
                _orden_cercania_mes(
                    c["dia"], hoy.day
                ),
                normalizar(c["nombre"])
            )
        )

        self._poblar_cumpleaneros(
            cumpleaneros_demo, hoy
        )

    # ==================== ACCIONES ====================

    def _resolver_clase(
        self, modulos_candidatos, clases_candidatas
    ):
        for mod_nombre in modulos_candidatos:
            try:
                modulo = importlib.import_module(
                    mod_nombre
                )
            except ImportError:
                continue

            for cls_nombre in clases_candidatas:
                if hasattr(modulo, cls_nombre):
                    return getattr(modulo, cls_nombre)

        return None

    def _abrir_agregar_trabajador(self):
        if not self._permitido("trabajadores"):
            return
        clase_modal = self._resolver_clase(
            [
                "trabajadores.registro_trabajadores",
                "trabajadores.registro_trabajadores_2"
            ],
            [
                "RegistroTrabajadores",
                "VentanaRegistroTrabajador"
            ]
        )

        if clase_modal is None:
            print(
                "No se encontró la clase de registro de "
                "trabajadores en la carpeta 'trabajadores'."
            )
            return

        dialogo = clase_modal(parent=self.window())

        if dialogo.exec():
            self.cargar_datos()
            self._cargar_catalogo_busqueda()

    def _abrir_agregar_centro(self):
        if not self._permitido("votacion"):
            return
        clase_modal = self._resolver_clase(
            [
                "votacion.agregar_centro",
                "votacion.ventana_agregar_centro"
            ],
            ["VentanaAgregarCentro"]
        )

        if clase_modal is None:
            print(
                "No se encontró VentanaAgregarCentro "
                "en la carpeta 'votacion'."
            )
            return

        dialogo = clase_modal(
            parent=self.window(),
            modo_prueba=self.modo_prueba
        )

        if dialogo.exec():
            self.cargar_datos()

    def _permitido(self, clave):
        """True si el administrador no ha ocultado el módulo `clave` a este usuario."""
        return self.permisos.get(clave, True)

    def _abrir_reportes(self):
        # Pide a la ventana principal abrir el módulo de reportes.
        if not self._permitido("reportes"):
            return
        self.abrir_reportes_solicitado.emit()

    def _abrir_nueva_novedad(self):
        if not self._permitido("operativas"):
            return
        clase_modal = self._resolver_clase(
            [
                "operativas.registro_operativas",
                "operativas.registro_operativas_2",
                "operativas.registro_novedad"
            ],
            [
                "VentanaRegistroOperativa",
                "VentanaRegistroNovedad"
            ]
        )

        if clase_modal is None:
            print(
                "No se encontró la ventana de registro de "
                "novedades en la carpeta 'operativas'."
            )
            return

        dialogo = clase_modal(
            parent=self.window(),
            modo_prueba=self.modo_prueba
        )

        if dialogo.exec():
            self.cargar_datos()


# ==================== EJECUCIÓN INDEPENDIENTE ====================

if __name__ == "__main__":
    app = QApplication(sys.argv)

    ventana = VentanaInicioRecursosHumanos(
        nombre_usuario="Rolando",
        modo_prueba=True
    )

    ventana.setStyleSheet(
        "background-color: #bfbdbe;"
    )

    ventana.resize(1100, 680)
    ventana.show()

    sys.exit(app.exec())