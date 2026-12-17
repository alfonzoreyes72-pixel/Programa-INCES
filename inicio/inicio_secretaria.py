import sys
import os
import re
import unicodedata
import importlib
from datetime import date, datetime, time, timedelta

from PyQt6.QtWidgets import (
    QApplication, QWidget, QVBoxLayout, QHBoxLayout, QGridLayout, QFrame,
    QLineEdit, QPushButton, QLabel, QScrollArea, QSizePolicy, QDialog,
    QCompleter, QGraphicsDropShadowEffect
)
from PyQt6.QtCore import Qt, QRectF, QSize, QEvent, pyqtSignal
from PyQt6.QtGui import QPainter, QColor, QFont, QPen, QIcon, QPixmap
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

try:
    from asistencias.asistencias_comunes import (
        cargar_trabajadores_activos, resolver_trabajador, cargar_horarios,
        horario_de_defecto, ejecutar, escribir, columnas_de, preparar_base_de_datos,
        hora_sql, hora_12, a_fecha, a_timedelta
    )
    _TIENE_ASISTENCIAS_COMUNES = True
except ImportError:
    try:
        from asistencias_comunes import (
            cargar_trabajadores_activos, resolver_trabajador, cargar_horarios,
            horario_de_defecto, ejecutar, escribir, columnas_de, preparar_base_de_datos,
            hora_sql, hora_12, a_fecha, a_timedelta
        )
        _TIENE_ASISTENCIAS_COMUNES = True
    except ImportError:
        _TIENE_ASISTENCIAS_COMUNES = False


# ==================== CONSTANTES ====================
DIAS_SEMANA = ["lunes", "martes", "miércoles", "jueves", "viernes", "sábado", "domingo"]
MESES_LARGOS = [
    "enero", "febrero", "marzo", "abril", "mayo", "junio",
    "julio", "agosto", "septiembre", "octubre", "noviembre", "diciembre"
]

COLOR_ASISTENTES = QColor("#38b747")
COLOR_INASISTENTES = QColor("#eb6b74")
COLOR_PERMISOS = QColor("#2c88e6")

# Paleta de las pastillas de tipo de novedad (misma que Novedades Operativas): nombre -> (fondo, texto)
COLORES_TIPO = {
    "rojo": ("#fdecec", "#b71c1c"),
    "verde": ("#e6f4ea", "#1b6e3a"),
    "ambar": ("#fff3dc", "#8a5a00"),
    "azul": ("#e6f0ff", "#163e7a"),
    "morado": ("#efe9fb", "#4b2f8a"),
    "rosa": ("#fde8f1", "#9c2a5c"),
    "turquesa": ("#e0f5f2", "#0f6b5e"),
    "gris": ("#eceff3", "#4a5568"),
}

ESTILO_SCROLL = """
    QScrollArea { border: none; background: transparent; }
    QScrollArea > QWidget { background: transparent; }
    QScrollArea > QWidget > QWidget { background: transparent; }
    QScrollBar:vertical { background: transparent; width: 7px; margin: 2px 0px 2px 0px; border: none; }
    QScrollBar::handle:vertical { background: #d3d8e0; border-radius: 3px; min-height: 28px; }
    QScrollBar::handle:vertical:hover { background: #aeb6c2; }
    QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height: 0px; background: none; border: none; }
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

# El botón "Registrar" mide 38 px de alto; con radio de 20 px Qt lo dibuja cuadrado, por eso usa 19 px
ESTILO_BOTON_REGISTRAR_RAPIDO = ESTILO_BOTON_ACCESO.replace("border-radius: 20px;", "border-radius: 19px;")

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
    QLineEdit:focus { border: 2px solid #0833a2; background-color: #ffffff; }
"""


# ==================== UTILIDADES ====================
def _clave_archivo(texto):
    return "".join(c for c in os.path.splitext(str(texto))[0].lower() if c.isalnum())


def cargar_icono_svg(candidatos, alto=18):
    """Busca un SVG en `imagenes/` probando varios nombres candidatos."""
    carpeta = os.path.join(_CARPETA_RAIZ, "imagenes")
    if not os.path.isdir(carpeta):
        return None

    claves_objetivo = {_clave_archivo(c) for c in candidatos}
    ruta_svg = None
    for nombre in os.listdir(carpeta):
        if nombre.lower().endswith(".svg") and _clave_archivo(nombre) in claves_objetivo:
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
    return "".join(c for c in texto if unicodedata.category(c) != "Mn").lower()


def formatear_cedula(valor):
    try:
        return f"{int(valor):,}".replace(",", ".")
    except (TypeError, ValueError):
        return str(valor or "")


def fecha_larga_es(d):
    return f"{DIAS_SEMANA[d.weekday()]} {d.day} de {MESES_LARGOS[d.month - 1]} de {d.year}"


def fecha_corta_es(valor):
    if isinstance(valor, datetime):
        d = valor.date()
    elif isinstance(valor, date):
        d = valor
    elif isinstance(valor, str):
        d = None
        for fmt in ("%Y-%m-%d", "%d/%m/%Y", "%Y/%m/%d"):
            try:
                d = datetime.strptime(valor.strip()[:10], fmt).date()
                break
            except ValueError:
                continue
        if d is None:
            return str(valor).strip()
    else:
        return ""
    return f"{d.day} de {MESES_LARGOS[d.month - 1]} de {d.year}"


def _formatear_hora_am_pm(valor):
    if isinstance(valor, datetime):
        h24, minuto = valor.hour, valor.minute
    elif isinstance(valor, time):
        h24, minuto = valor.hour, valor.minute
    elif isinstance(valor, timedelta):
        total_min = int(valor.total_seconds() // 60) % (24 * 60)
        h24, minuto = total_min // 60, total_min % 60
    elif isinstance(valor, str):
        texto = valor.strip()
        for fmt in ("%H:%M:%S", "%H:%M"):
            try:
                dt = datetime.strptime(texto[:8], fmt)
                h24, minuto = dt.hour, dt.minute
                break
            except ValueError:
                continue
        else:
            return texto
    else:
        return ""

    sufijo = "AM" if h24 < 12 else "PM"
    h12 = h24 % 12 or 12
    return f"{h12}:{minuto:02d} {sufijo}"


def _color_hex_valido(valor):
    if not valor:
        return None
    txt = str(valor).strip()
    if not txt.startswith("#"):
        txt = "#" + txt
    if re.fullmatch(r"#[0-9a-fA-F]{6}", txt) or re.fullmatch(r"#[0-9a-fA-F]{8}", txt):
        return txt.lower()
    return None


def _color_para_novedad(tipo_novedad, color_bd=None):
    hex_bd = _color_hex_valido(color_bd)
    if hex_bd:
        return hex_bd

    norm = normalizar(tipo_novedad)
    if "comision" in norm or "servicio" in norm:
        return "#7e22ce"  # Morado
    if "permiso" in norm:
        return "#ca8a04"  # Amarillo/ámbar legible
    if "reposo" in norm or "medico" in norm or "salud" in norm:
        return "#0833a2"
    if "vacacion" in norm:
        return "#0f766e"
    return "#3b6ba3"


def _hex_a_rgba(hex_color, alpha=0.14):
    qcol = QColor(hex_color)
    if not qcol.isValid():
        qcol = QColor("#3b6ba3")
    return f"rgba({qcol.red()}, {qcol.green()}, {qcol.blue()}, {alpha})"


# ==================== MODAL DE REVISION (ESTILO LIMPIO TIPO VENTANA ERROR) ====================
class ModalEstadoAsistencia(QDialog):
    """
    Ventana emergente limpia con estética basada en VentanaError,
    cerrable con Enter, Esc o clic en Aceptar.
    """
    def __init__(self, titulo, mensaje, parent=None):
        super().__init__(parent)
        self.setWindowTitle(titulo)
        self.setMinimumSize(390, 195)
        self.setMaximumWidth(480)
        self.setModal(True)
        self.setStyleSheet("background-color: #ffffff; border-radius: 16px;")
        self.setWindowFlags(
            (self.windowFlags() | Qt.WindowType.Dialog)
            & ~Qt.WindowType.WindowContextHelpButtonHint
        )

        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 22, 24, 22)
        layout.setSpacing(14)
        layout.setAlignment(Qt.AlignmentFlag.AlignCenter)

        self.etiqueta = QLabel(mensaje)
        self.etiqueta.setWordWrap(True)
        self.etiqueta.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.etiqueta.setStyleSheet("""
            QLabel {
                font-size: 15px;
                font-weight: bold;
                color: #000000;
                font-family: 'Arial', sans-serif;
                background: transparent;
                margin-bottom: 6px;
            }
        """)
        layout.addWidget(self.etiqueta)

        self.btn_aceptar = QPushButton("Aceptar")
        self.btn_aceptar.setFixedSize(160, 40)
        self.btn_aceptar.setDefault(True)
        self.btn_aceptar.setAutoDefault(True)
        self.btn_aceptar.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_aceptar.setStyleSheet("""
            QPushButton {
                background-color: #0833a2;
                color: #ffffff;
                border-radius: 20px;
                border: 2px solid #0833a2;
                padding: 5px;
                font-size: 15px;
                font-weight: bold;
            }
            QPushButton:hover {
                background-color: #3150ff;
                border: 2px solid #3150ff;
            }
        """)
        efecto_sombra = QGraphicsDropShadowEffect(self)
        efecto_sombra.setBlurRadius(20)
        efecto_sombra.setXOffset(5)
        efecto_sombra.setYOffset(5)
        efecto_sombra.setColor(QColor(0, 0, 0, 70))
        self.btn_aceptar.setGraphicsEffect(efecto_sombra)
        self.btn_aceptar.clicked.connect(self.accept)

        layout.addWidget(self.btn_aceptar, alignment=Qt.AlignmentFlag.AlignCenter)

    def keyPressEvent(self, event):
        if event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
            self.accept()
            return
        super().keyPressEvent(event)


# ==================== WIDGETS PERSONALIZADOS ====================
class TarjetaMetrica(QFrame):
    """Tarjeta superior informativa con borde izquierdo de acento institucional"""
    def __init__(self, titulo, valor_inicial, subtitulo, color_acento="#0833a2", parent=None):
        super().__init__(parent)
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
        self.lbl_titulo.setStyleSheet("font-size: 12px; font-weight: bold; color: #555555; border: none; background: transparent;")

        self.lbl_valor = QLabel(str(valor_inicial))
        self.lbl_valor.setStyleSheet(f"font-size: 24px; font-weight: bold; color: {color_acento}; border: none; background: transparent;")

        self.lbl_sub = QLabel(subtitulo)
        self.lbl_sub.setStyleSheet("font-size: 11px; color: #777777; border: none; background: transparent;")

        layout.addWidget(self.lbl_titulo)
        layout.addWidget(self.lbl_valor)
        layout.addWidget(self.lbl_sub)

    def actualizar(self, valor, subtitulo):
        self.lbl_valor.setText(str(valor))
        self.lbl_sub.setText(subtitulo)


class GraficoPastelAsistenciaDia(QWidget):
    """Gráfico de dona compacto con porcentaje de asistencia del día al centro"""
    def __init__(self, parent=None):
        super().__init__(parent)
        self.segmentos = []  # [(etiqueta, cantidad, QColor)]
        self.porcentaje_centro = 0
        self.setMinimumSize(156, 156)
        self.setMaximumHeight(168)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.setStyleSheet("background: transparent;")

    def set_datos(self, segmentos, porcentaje_centro=0):
        self.segmentos = list(segmentos)
        self.porcentaje_centro = int(porcentaje_centro)
        self.update()

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)

        total = sum(max(0, int(cant)) for _, cant, _ in self.segmentos)
        lado = min(self.width(), self.height()) - 12
        if lado < 56:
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
        rect_centro = rect.adjusted(grosor, grosor, -grosor, -grosor)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor("#ffffff"))
        painter.drawEllipse(rect_centro)

        fuente_num = QFont(self.font())
        fuente_num.setPointSize(14)
        fuente_num.setBold(True)
        painter.setFont(fuente_num)
        painter.setPen(QColor("#2c2c2c"))
        painter.drawText(rect_centro, Qt.AlignmentFlag.AlignCenter, f"{self.porcentaje_centro} %")
        painter.end()


# ==================== VENTANA PRINCIPAL DE INICIO (SECRETARÍA) ====================
class VentanaInicioSecretaria(QWidget):
    """
    Pantalla de inicio para el rol Secretaría, conectada al esquema `inces`.
    """
    buscar_trabajador_solicitado = pyqtSignal(str)
    abrir_reportes_solicitado = pyqtSignal()

    ANCHO_COLUMNA_TIPO = 170  # Ancho mínimo de la columna central (pastilla del tipo de novedad)

    def __init__(self, parent=None, id_usuario=None, nombre_usuario="Rolando", modo_prueba=False, permisos=None):
        super().__init__(parent)
        self.permisos = permisos if permisos is not None else {}
        self.id_usuario = id_usuario
        self.nombre_usuario = nombre_usuario
        self.modo_prueba = modo_prueba
        self._trabajadores_rapidos = []
        self._horarios_general = None
        self._horarios_propios = {}

        self.setObjectName("vistaInicioSecretaria")
        self.setStyleSheet("QWidget#vistaInicioSecretaria { background: transparent; }")

        layout_raiz = QVBoxLayout(self)
        layout_raiz.setContentsMargins(0, 0, 0, 0)
        layout_raiz.setSpacing(0)

        self.scroll_principal = QScrollArea()
        self.scroll_principal.setWidgetResizable(True)
        self.scroll_principal.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.scroll_principal.setFrameShape(QFrame.Shape.NoFrame)
        self.scroll_principal.setStyleSheet(ESTILO_SCROLL)

        contenedor = QWidget()
        contenedor.setStyleSheet("background: transparent;")
        self.layout_contenido = QVBoxLayout(contenedor)
        self.layout_contenido.setContentsMargins(20, 20, 20, 24)
        self.layout_contenido.setSpacing(14)

        self._construir_cabecera()
        self._construir_tarjetas_metricas()
        self._construir_accesos_y_registro_rapido()
        self._construir_seccion_inferior()

        self.layout_contenido.addStretch()
        self.scroll_principal.setWidget(contenedor)
        layout_raiz.addWidget(self.scroll_principal)

    def eventFilter(self, obj, event):
        if obj is getattr(self, "txt_registro_rapido", None) and event.type() == QEvent.Type.KeyPress:
            if event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
                completador = self.txt_registro_rapido.completer()
                if completador and completador.popup().isVisible():
                    return False
                self._registrar_rapido()
                return True
        return super().eventFilter(obj, event)

    # ==================== SECCIÓN 1: BIENVENIDA + REVISAR ASISTENCIA ====================
    def _construir_cabecera(self):
        tarjeta = QFrame()
        tarjeta.setObjectName("tarjetaBienvenida")
        tarjeta.setStyleSheet("QFrame#tarjetaBienvenida { background-color: #ffffff; border-radius: 20px; border: none; }")
        layout = QHBoxLayout(tarjeta)
        layout.setContentsMargins(22, 16, 22, 16)
        layout.setSpacing(16)

        izq = QVBoxLayout()
        izq.setSpacing(6)

        primer_nombre = (self.nombre_usuario or "Secretaría").strip().split()[0]
        self.lbl_bienvenida = QLabel(f"¡Bienvenido, {primer_nombre}!")
        self.lbl_bienvenida.setStyleSheet("font-size: 22px; font-weight: bold; color: #2c2c2c; border: none; background: transparent;")

        fila_sub = QHBoxLayout()
        fila_sub.setSpacing(10)
        badge_rol = QLabel("Secretario/a")
        badge_rol.setFixedHeight(24)
        badge_rol.setAlignment(Qt.AlignmentFlag.AlignCenter)
        badge_rol.setStyleSheet("""
            font-size: 11px; font-weight: bold; color: #0833a2;
            background-color: #e6f0ff; border: 1.5px solid #0833a2;
            border-radius: 12px; padding: 0px 12px;
        """)
        self.lbl_fecha = QLabel(fecha_larga_es(date.today()))
        self.lbl_fecha.setStyleSheet("font-size: 12px; font-weight: bold; color: #777777; border: none; background: transparent;")
        fila_sub.addWidget(badge_rol)
        fila_sub.addWidget(self.lbl_fecha)
        fila_sub.addStretch()

        izq.addWidget(self.lbl_bienvenida)
        izq.addLayout(fila_sub)

        self.txt_revisar_asistencia = QLineEdit()
        self.txt_revisar_asistencia.setPlaceholderText("Revisar asistencia...")
        self.txt_revisar_asistencia.setFixedSize(280, 38)
        self.txt_revisar_asistencia.setStyleSheet(ESTILO_BUSCADOR)
        icono_lupa = cargar_icono_svg(["icono-lupa", "iconolupa"], 16)
        if icono_lupa:
            self.txt_revisar_asistencia.addAction(icono_lupa, QLineEdit.ActionPosition.LeadingPosition)
        self.txt_revisar_asistencia.returnPressed.connect(self._revisar_asistencia_trabajador)
        self.txt_revisar_asistencia.setVisible(self._permitido("asistencias"))

        layout.addLayout(izq, stretch=1)
        layout.addWidget(self.txt_revisar_asistencia, alignment=Qt.AlignmentFlag.AlignVCenter)
        self.layout_contenido.addWidget(tarjeta)

    # ==================== SECCIÓN 2: WIDGETS INFORMATIVOS ====================
    def _construir_tarjetas_metricas(self):
        fila = QHBoxLayout()
        fila.setSpacing(12)

        self.card_presentes = TarjetaMetrica("Presentes ahora", "0", "Entraron y aún no salen", "#0833a2")
        self.card_sin_registrar = TarjetaMetrica("Sin registrar", "0", "sin entrada hoy", "#b45309")
        self.card_ya_salieron = TarjetaMetrica("Ya salieron", "0", "jornada completa", "#163e7a")
        self.card_con_novedad = TarjetaMetrica("Con novedad", "0", "reposo o vacaciones", "#3b6ba3")

        for tarjeta in (self.card_presentes, self.card_sin_registrar, self.card_ya_salieron, self.card_con_novedad):
            fila.addWidget(tarjeta, stretch=1)

        self.layout_contenido.addLayout(fila)

    # ==================== SECCIÓN 3: ACCESOS DIRECTOS + REGISTRO RÁPIDO ====================
    def _construir_accesos_y_registro_rapido(self):
        tarjeta = QFrame()
        tarjeta.setObjectName("tarjetaAccesos")
        tarjeta.setStyleSheet("QFrame#tarjetaAccesos { background-color: #ffffff; border-radius: 20px; border: none; }")
        layout = QVBoxLayout(tarjeta)
        layout.setContentsMargins(20, 14, 20, 16)
        layout.setSpacing(12)

        lbl_titulo = QLabel("Accesos directos")
        lbl_titulo.setStyleSheet("font-size: 15px; font-weight: bold; color: #2c2c2c; border: none; background: transparent;")
        layout.addWidget(lbl_titulo)

        fila_botones = QHBoxLayout()
        fila_botones.setSpacing(12)

        botones_config = [
            (
                "Registrar asistencia",
                ["icono-asistencia", "iconoasistencia", "icono-asistencias", "iconoasistencias"],
                self._abrir_registrar_asistencia,
                "asistencias",
            ),
            (
                "Reportes",
                ["icono-reportes", "iconoreportes", "icono-reporte", "iconoreporte"],
                self._abrir_reportes,
                "reportes",
            ),
        ]
        for texto_btn, candidatos_icono, slot, clave_permiso in botones_config:
            # Si el administrador ocultó el módulo a este usuario, tampoco se crea su acceso directo
            if not self._permitido(clave_permiso):
                continue
            icono = cargar_icono_svg(candidatos_icono, 18)
            btn = QPushButton((" " if icono else "") + texto_btn)
            if icono:
                btn.setIcon(icono)
                btn.setIconSize(QSize(18, 18))
            btn.setFixedHeight(40)
            btn.setCursor(Qt.CursorShape.PointingHandCursor)
            btn.setStyleSheet(ESTILO_BOTON_ACCESO)
            btn.ensurePolished()
            btn.setFixedWidth(btn.sizeHint().width() + 12)  # Ancho justo: icono + texto
            btn.clicked.connect(slot)
            fila_botones.addWidget(btn)

        fila_botones.addStretch(1)  # El espacio libre queda a la derecha
        layout.addLayout(fila_botones)

        fila_rapido = QHBoxLayout()
        fila_rapido.setSpacing(10)

        self.txt_registro_rapido = QLineEdit()
        self.txt_registro_rapido.setPlaceholderText("Registro rápido: nombre o cédula y Enter")
        self.txt_registro_rapido.setFixedHeight(38)
        self.txt_registro_rapido.setStyleSheet(ESTILO_BUSCADOR)
        self.txt_registro_rapido.installEventFilter(self)

        self.completador_rapido = QCompleter([], self)
        self.completador_rapido.setCaseSensitivity(Qt.CaseSensitivity.CaseInsensitive)
        self.completador_rapido.setFilterMode(Qt.MatchFlag.MatchContains)
        self.completador_rapido.popup().setStyleSheet("""
            QListView {
                background-color: #ffffff; color: #333333; border: 1px solid #dcdcdc;
                outline: none; font-size: 13px; selection-background-color: #e6f0ff;
                selection-color: #0833a2;
            }
            QListView::item { min-height: 28px; padding-left: 8px; }
        """)
        self.completador_rapido.activated.connect(self._al_elegir_completador_rapido)
        self.txt_registro_rapido.setCompleter(self.completador_rapido)

        self.btn_registrar_rapido = QPushButton("Registrar")
        self.btn_registrar_rapido.setFixedSize(124, 38)
        self.btn_registrar_rapido.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_registrar_rapido.setStyleSheet(ESTILO_BOTON_REGISTRAR_RAPIDO)
        self.btn_registrar_rapido.clicked.connect(self._registrar_rapido)

        fila_rapido.addWidget(self.txt_registro_rapido, stretch=1)
        fila_rapido.addWidget(self.btn_registrar_rapido)
        # El registro rápido registra asistencias: solo se muestra con acceso a Asistencias
        self.txt_registro_rapido.setVisible(self._permitido("asistencias"))
        self.btn_registrar_rapido.setVisible(self._permitido("asistencias"))
        layout.addLayout(fila_rapido)

        self.lbl_estado_rapido = QLabel("")
        self.lbl_estado_rapido.setWordWrap(True)
        self.lbl_estado_rapido.setStyleSheet("font-size: 12px; font-weight: bold; color: #555555; background: transparent;")
        self.lbl_estado_rapido.hide()
        layout.addWidget(self.lbl_estado_rapido)

        if not self._permitido("asistencias") and not self._permitido("reportes"):
            tarjeta.hide()
        self.layout_contenido.addWidget(tarjeta)

    # ==================== SECCIÓN 4: ASISTENCIAS DEL DÍA + NOVEDADES ACTIVAS ====================
    def _construir_seccion_inferior(self):
        fila = QHBoxLayout()
        fila.setSpacing(14)

        # --- Tarjeta Izquierda: Asistencias del día (más angosta horizontalmente) ---
        tarjeta_asist = QFrame()
        tarjeta_asist.setObjectName("tarjetaAsistenciasDia")
        tarjeta_asist.setStyleSheet(
            "QFrame#tarjetaAsistenciasDia { background-color: #ffffff; border-radius: 20px; border: none; }"
        )
        tarjeta_asist.setMinimumHeight(340)
        la = QVBoxLayout(tarjeta_asist)
        la.setContentsMargins(18, 16, 18, 18)
        la.setSpacing(10)

        lbl_titulo_asist = QLabel("Asistencias del día")
        lbl_titulo_asist.setStyleSheet("font-size: 16px; font-weight: bold; color: #2c2c2c; border: none; background: transparent;")
        la.addWidget(lbl_titulo_asist)

        self.grafico_pastel = GraficoPastelAsistenciaDia()
        la.addWidget(self.grafico_pastel, alignment=Qt.AlignmentFlag.AlignCenter)

        contenedor_leyenda = QWidget()
        contenedor_leyenda.setStyleSheet("background: transparent;")
        self.grid_leyenda = QGridLayout(contenedor_leyenda)
        self.grid_leyenda.setContentsMargins(2, 2, 2, 0)
        self.grid_leyenda.setHorizontalSpacing(8)
        self.grid_leyenda.setVerticalSpacing(6)
        la.addWidget(contenedor_leyenda)
        la.addStretch()

        # --- Tarjeta Derecha: Novedades activas (más ancha horizontalmente) ---
        tarjeta_nov = QFrame()
        tarjeta_nov.setObjectName("tarjetaNovedadesActivas")
        tarjeta_nov.setStyleSheet(
            "QFrame#tarjetaNovedadesActivas { background-color: #ffffff; border-radius: 20px; border: none; }"
        )
        tarjeta_nov.setMinimumHeight(340)
        ln = QVBoxLayout(tarjeta_nov)
        ln.setContentsMargins(20, 16, 14, 16)
        ln.setSpacing(10)

        lbl_titulo_nov = QLabel("Novedades activas")
        lbl_titulo_nov.setStyleSheet("font-size: 16px; font-weight: bold; color: #2c2c2c; border: none; background: transparent;")
        ln.addWidget(lbl_titulo_nov)

        self.scroll_novedades = QScrollArea()
        self.scroll_novedades.setWidgetResizable(True)
        self.scroll_novedades.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.scroll_novedades.setFrameShape(QFrame.Shape.NoFrame)
        self.scroll_novedades.setStyleSheet(ESTILO_SCROLL)

        contenedor_nov = QWidget()
        contenedor_nov.setStyleSheet("background: transparent;")
        self.layout_novedades = QVBoxLayout(contenedor_nov)
        self.layout_novedades.setContentsMargins(0, 0, 12, 0)
        self.layout_novedades.setSpacing(0)
        self.layout_novedades.addStretch()

        self.scroll_novedades.setWidget(contenedor_nov)
        ln.addWidget(self.scroll_novedades, stretch=1)

        fila.addWidget(tarjeta_asist, stretch=4)
        fila.addWidget(tarjeta_nov, stretch=6)
        self.layout_contenido.addLayout(fila)

    # ==================== RENDERIZADO DE LEYENDA Y NOVEDADES ACTIVAS ====================
    def _actualizar_leyenda_asistencia(self, segmentos, porcentaje_centro):
        self.grafico_pastel.set_datos(segmentos, porcentaje_centro)

        while self.grid_leyenda.count():
            item = self.grid_leyenda.takeAt(0)
            if item.widget():
                item.widget().deleteLater()

        total = sum(max(0, int(c)) for _, c, _ in segmentos) or 1
        for idx, (nombre, cantidad, color) in enumerate(segmentos):
            fila_idx = idx // 2
            col_idx = idx % 2

            item_w = QWidget()
            item_w.setStyleSheet("background: transparent;")
            hl = QHBoxLayout(item_w)
            hl.setContentsMargins(0, 0, 0, 0)
            hl.setSpacing(6)

            punto = QLabel()
            punto.setFixedSize(9, 9)
            punto.setStyleSheet(f"background-color: {color.name()}; border-radius: 4px; border: none;")

            porc = round((cantidad / total) * 100)
            lbl_texto = QLabel(f"{nombre} {porc} % ({cantidad})")
            lbl_texto.setStyleSheet("font-size: 11px; font-weight: bold; color: #333333; background: transparent;")

            hl.addWidget(punto)
            hl.addWidget(lbl_texto)
            hl.addStretch()
            self.grid_leyenda.addWidget(item_w, fila_idx, col_idx)

    def _crear_fila_novedad_activa(self, item, mostrar_linea_inferior=True):
        bloque = QWidget()
        bloque.setStyleSheet("background: transparent;")
        vl = QVBoxLayout(bloque)
        vl.setContentsMargins(0, 0, 0, 0)
        vl.setSpacing(0)

        fila = QWidget()
        fila.setStyleSheet("background: transparent;")
        hl = QHBoxLayout(fila)
        hl.setContentsMargins(8, 9, 8, 9)
        hl.setSpacing(10)

        # 1. Izquierda: nombre en negrita y cédula debajo
        col_persona = QVBoxLayout()
        col_persona.setContentsMargins(0, 0, 0, 0)
        col_persona.setSpacing(2)

        lbl_nombre = QLabel(item.get("nombre") or "Sin nombre")
        lbl_nombre.setStyleSheet("font-size: 13px; font-weight: bold; color: #2c2c2c; background: transparent;")

        lbl_cedula = QLabel(formatear_cedula(item.get("cedula")))
        lbl_cedula.setStyleSheet("font-size: 11px; font-weight: bold; color: #777777; background: transparent;")

        col_persona.addWidget(lbl_nombre)
        col_persona.addWidget(lbl_cedula)

        # 2. Centro: pastilla del tipo de novedad (color tomado de la base de datos)
        tipo_txt = str(item.get("tipo_novedad") or "Novedad").strip()
        nombre_color = str(item.get("color_bd") or "").strip().lower()
        if nombre_color in COLORES_TIPO:
            fondo_pastilla, color_texto = COLORES_TIPO[nombre_color]
        else:
            color_texto = _color_para_novedad(tipo_txt, item.get("color_bd"))
            fondo_pastilla = _hex_a_rgba(color_texto, 0.14)

        lbl_tipo = QLabel(tipo_txt)
        lbl_tipo.setTextFormat(Qt.TextFormat.PlainText)
        lbl_tipo.setFixedHeight(28)
        lbl_tipo.setAlignment(Qt.AlignmentFlag.AlignCenter)
        lbl_tipo.setStyleSheet(
            f"font-size: 12px; font-weight: bold; color: {color_texto}; background-color: {fondo_pastilla};"
            f"border: 1.5px solid {color_texto}; border-radius: 14px; padding: 0px 14px;"
        )

        col_tipo = QWidget()
        col_tipo.setMinimumWidth(self.ANCHO_COLUMNA_TIPO)
        col_tipo.setStyleSheet("background: transparent;")
        layout_tipo = QHBoxLayout(col_tipo)
        layout_tipo.setContentsMargins(0, 0, 0, 0)
        layout_tipo.addWidget(lbl_tipo, alignment=Qt.AlignmentFlag.AlignCenter)

        # 3. Derecha: período, en una línea si cabe o en dos (inicio y fin) si el espacio es ajustado
        inicio_txt = fecha_corta_es(item.get("fecha_inicio"))
        fin_raw = item.get("fecha_fin")
        fin_txt = fecha_corta_es(fin_raw) if fin_raw else "Sin fecha de fin"

        periodo_corta = f"del {inicio_txt} a {fin_txt}" if fin_raw else f"desde {inicio_txt}"
        col_periodo = QVBoxLayout()
        col_periodo.setContentsMargins(0, 0, 0, 0)
        col_periodo.setSpacing(1)

        if len(periodo_corta) <= 34:
            lbl_periodo = QLabel(periodo_corta)
            lbl_periodo.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
            lbl_periodo.setStyleSheet("font-size: 11px; font-weight: bold; color: #666666; background: transparent;")
            col_periodo.addWidget(lbl_periodo)
        else:
            lbl_ini = QLabel(f"de {inicio_txt}")
            lbl_ini.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
            lbl_ini.setStyleSheet("font-size: 11px; font-weight: bold; color: #666666; background: transparent;")

            lbl_fin = QLabel(f"a {fin_txt}")
            lbl_fin.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
            lbl_fin.setStyleSheet("font-size: 11px; font-weight: bold; color: #666666; background: transparent;")

            col_periodo.addWidget(lbl_ini)
            col_periodo.addWidget(lbl_fin)

        # Los dos lados con el mismo stretch: la pastilla queda justo en el centro de la fila
        hl.addLayout(col_persona, stretch=1)
        hl.addWidget(col_tipo)
        hl.addLayout(col_periodo, stretch=1)
        vl.addWidget(fila)

        if mostrar_linea_inferior:
            envoltorio_linea = QWidget()
            envoltorio_linea.setStyleSheet("background: transparent;")
            ll = QHBoxLayout(envoltorio_linea)
            ll.setContentsMargins(16, 0, 16, 0)
            linea = QFrame()
            linea.setFixedHeight(1)
            linea.setStyleSheet("background-color: #eceff3; border: none;")
            ll.addWidget(linea)
            vl.addWidget(envoltorio_linea)

        return bloque

    def _poblar_novedades_activas(self, novedades):
        while self.layout_novedades.count() > 1:
            item = self.layout_novedades.takeAt(0)
            if item.widget():
                item.widget().deleteLater()

        if not novedades:
            lbl_vacio = QLabel("No hay novedades activas registradas para hoy.")
            lbl_vacio.setAlignment(Qt.AlignmentFlag.AlignCenter)
            lbl_vacio.setStyleSheet("font-size: 12px; color: #777777; padding: 24px; background: transparent;")
            self.layout_novedades.insertWidget(0, lbl_vacio)
            return

        for idx, item in enumerate(novedades):
            es_ultimo = (idx == len(novedades) - 1)
            fila_w = self._crear_fila_novedad_activa(item, mostrar_linea_inferior=not es_ultimo)
            self.layout_novedades.insertWidget(idx, fila_w)

    # ==================== CARGA DE DATOS ====================
    def showEvent(self, event):
        super().showEvent(event)
        self.cargar_datos()

    def _sincronizar_catalogo_rapido(self):
        """Carga únicamente trabajadores reales cuando la ventana está integrada."""
        if not self._permitido("asistencias"):
            return
        if self.modo_prueba:
            self._trabajadores_rapidos = [
                {"cedula": "12345678", "nombre": "José Rojas", "texto": "12345678 - José Rojas"},
                {"cedula": "23456789", "nombre": "María Fernanda López", "texto": "23456789 - María Fernanda López"},
                {"cedula": "31776780", "nombre": "Carlos Eduardo Mendoza", "texto": "31776780 - Carlos Eduardo Mendoza"},
            ]
        else:
            self._trabajadores_rapidos = []
            if _TIENE_ASISTENCIAS_COMUNES:
                try:
                    self._trabajadores_rapidos = cargar_trabajadores_activos() or []
                    self._horarios_general, self._horarios_propios = cargar_horarios()
                except Exception as e:
                    print(f"Error al cargar trabajadores para registro rápido: {e}")
            elif GestorBD is not None:
                try:
                    conexion = GestorBD().obtener_conexion()
                    cursor = conexion.cursor(dictionary=True)
                    cursor.execute("""
                        SELECT CAST(t.cedula_trabajador AS CHAR) AS cedula,
                               TRIM(CONCAT(COALESCE(t.nombres, ''), ' ',
                                           COALESCE(t.apellidos, ''))) AS nombre
                        FROM trabajadores t
                        LEFT JOIN estados_laborales el
                          ON t.id_estado_laboral_fk = el.id_estado_laboral
                        WHERE LOWER(COALESCE(el.descripcion_estado, '')) NOT LIKE '%retirad%'
                          AND LOWER(COALESCE(el.descripcion_estado, '')) NOT LIKE '%jubilad%'
                        ORDER BY nombre
                    """)
                    self._trabajadores_rapidos = []
                    for fila in cursor.fetchall() or []:
                        ced = str(fila.get("cedula") or "").strip()
                        nom = str(fila.get("nombre") or "").strip()
                        if ced:
                            self._trabajadores_rapidos.append({
                                "cedula": ced, "nombre": nom,
                                "texto": f"{ced} - {nom}"
                            })
                    cursor.close()
                    conexion.close()
                except Exception as e:
                    print(f"Error al consultar catálogo de trabajadores: {e}")

        self.completador_rapido.model().setStringList(
            [t.get("texto", f'{t.get("cedula", "")} - {t.get("nombre", "")}')
             for t in self._trabajadores_rapidos]
        )

    def cargar_datos(self):
        if self.modo_prueba:
            self._sincronizar_catalogo_rapido()
            self._cargar_datos_prueba()
            return

        if GestorBD is None:
            self._sincronizar_catalogo_rapido()
            self._limpiar_datos_sin_conexion("No está disponible el módulo database.GestorBD.")
            return

        conexion = None
        cursor = None
        try:
            conexion = GestorBD().obtener_conexion()
            if not conexion:
                self._sincronizar_catalogo_rapido()
                self._limpiar_datos_sin_conexion("No se pudo establecer conexión con la base de datos.")
                return

            cursor = conexion.cursor(dictionary=True)
            cursor.execute("SELECT CURRENT_DATE() AS hoy")
            fila_hoy = cursor.fetchone() or {}
            hoy = fila_hoy.get("hoy") or date.today()
            if isinstance(hoy, datetime):
                hoy = hoy.date()
            self.lbl_fecha.setText(fecha_larga_es(hoy))

            # Catálogo de personal activo: se excluyen tanto retirados como jubilados.
            cursor.execute("""
                SELECT CAST(t.cedula_trabajador AS CHAR) AS cedula,
                       TRIM(CONCAT(COALESCE(t.nombres, ''), ' ',
                                   COALESCE(t.apellidos, ''))) AS nombre
                FROM trabajadores t
                LEFT JOIN estados_laborales el
                  ON t.id_estado_laboral_fk = el.id_estado_laboral
                WHERE LOWER(COALESCE(el.descripcion_estado, '')) NOT LIKE '%retirad%'
                  AND LOWER(COALESCE(el.descripcion_estado, '')) NOT LIKE '%jubilad%'
                ORDER BY nombre
            """)
            activos_rows = cursor.fetchall() or []
            trabajadores = {}
            for fila in activos_rows:
                ced = str(fila.get("cedula") or "").strip()
                if ced:
                    trabajadores[ced] = str(fila.get("nombre") or "").strip()

            self._trabajadores_rapidos = [
                {"cedula": ced, "nombre": nom, "texto": f"{ced} - {nom}"}
                for ced, nom in trabajadores.items()
            ]
            self.completador_rapido.model().setStringList(
                [t["texto"] for t in self._trabajadores_rapidos]
            )
            cedulas_activas = set(trabajadores)
            total_activos = len(cedulas_activas)

            # Último registro de asistencia del día por trabajador.
            cursor.execute("""
                SELECT CAST(a.cedula_trabajador_fk AS CHAR) AS cedula,
                       a.hora_entrada, a.hora_salida
                FROM asistencias a
                INNER JOIN (
                    SELECT cedula_trabajador_fk, MAX(id_asistencia) AS id_ultima
                    FROM asistencias
                    WHERE fecha = %s
                    GROUP BY cedula_trabajador_fk
                ) ult ON ult.id_ultima = a.id_asistencia
            """, (hoy,))
            asistencias = cursor.fetchall() or []
            presentes_ahora, ya_salieron = set(), set()
            for fila in asistencias:
                ced = str(fila.get("cedula") or "").strip()
                if ced not in cedulas_activas:
                    continue
                if fila.get("hora_salida") is None:
                    presentes_ahora.add(ced)
                else:
                    ya_salieron.add(ced)

            # Novedades vigentes. Se mantiene la relación existente con incidencias.
            cursor.execute("""
                SELECT CAST(n.cedula_trabajador_fk AS CHAR) AS cedula,
                       TRIM(CONCAT(COALESCE(t.nombres, ''), ' ',
                                   COALESCE(t.apellidos, ''))) AS nombre,
                       COALESCE(i.tipo_incidencia, 'Novedad') AS tipo_novedad,
                       i.color AS color_bd,
                       n.fecha_inicio, n.fecha_fin
                FROM novedades_operativas n
                INNER JOIN trabajadores t
                  ON n.cedula_trabajador_fk = t.cedula_trabajador
                LEFT JOIN estados_laborales el
                  ON t.id_estado_laboral_fk = el.id_estado_laboral
                LEFT JOIN incidencias i
                  ON n.id_incidencia_fk = i.id_incidencia
                WHERE n.fecha_inicio <= %s
                  AND (n.fecha_fin IS NULL OR n.fecha_fin >= %s)
                  AND LOWER(COALESCE(el.descripcion_estado, '')) NOT LIKE '%retirad%'
                  AND LOWER(COALESCE(el.descripcion_estado, '')) NOT LIKE '%jubilad%'
                ORDER BY n.fecha_inicio DESC, nombre ASC
            """, (hoy, hoy))
            nov_rows_raw = cursor.fetchall() or []

            # Deduplicar trabajadores con más de una novedad activa: el gráfico
            # cuenta personas, mientras la lista conserva todos los registros.
            novedades_por_cedula = {}
            for fila in nov_rows_raw:
                ced = str(fila.get("cedula") or "").strip()
                if ced in cedulas_activas:
                    novedades_por_cedula.setdefault(ced, fila)
            nov_rows = nov_rows_raw
            con_novedad = set(novedades_por_cedula)

            # Categorías excluyentes del gráfico: novedad tiene prioridad,
            # luego presente ahora, luego ya salió y finalmente sin registrar.
            presentes_sin_novedad = presentes_ahora - con_novedad
            salieron_sin_novedad = (ya_salieron - presentes_ahora) - con_novedad
            registrados = presentes_ahora | ya_salieron
            sin_registrar = cedulas_activas - registrados - con_novedad

            cant_presentes = len(presentes_ahora - con_novedad)
            cant_ya_salieron = len(salieron_sin_novedad)
            cant_novedad = len(con_novedad)
            cant_sin_registrar = len(sin_registrar)

            self.card_presentes.actualizar(cant_presentes, "Entraron y aún no salen")
            self.card_sin_registrar.actualizar(cant_sin_registrar, "sin entrada ni novedad hoy")
            self.card_ya_salieron.actualizar(cant_ya_salieron, "jornada completa")
            self.card_con_novedad.actualizar(cant_novedad, "reposo, permiso u otra novedad")

            porcentaje_dia = round(
                ((len(presentes_ahora | ya_salieron | con_novedad)) / total_activos) * 100
            ) if total_activos else 0

            segmentos = [
                ("Presentes", len(presentes_sin_novedad), COLOR_ASISTENTES),
                ("Ya salieron", len(salieron_sin_novedad), QColor("#7b8794")),
                ("Con novedad", cant_novedad, COLOR_PERMISOS),
                ("Sin registrar", cant_sin_registrar, COLOR_INASISTENTES),
            ]
            self._actualizar_leyenda_asistencia(segmentos, porcentaje_dia)
            self._poblar_novedades_activas(nov_rows)

        except Exception as e:
            print(f"Error al cargar el inicio de Secretaría: {e}")
            self._limpiar_datos_sin_conexion(f"No se pudieron cargar los datos: {e}")
        finally:
            try:
                if cursor:
                    cursor.close()
            except Exception:
                pass
            try:
                if conexion:
                    conexion.close()
            except Exception:
                pass

    def _limpiar_datos_sin_conexion(self, mensaje):
        """Evita mostrar datos ficticios cuando la pantalla está integrada."""
        self._trabajadores_rapidos = []
        self.completador_rapido.model().setStringList([])
        self.card_presentes.actualizar("—", "sin conexión")
        self.card_sin_registrar.actualizar("—", "sin conexión")
        self.card_ya_salieron.actualizar("—", "sin conexión")
        self.card_con_novedad.actualizar("—", "sin conexión")
        self._actualizar_leyenda_asistencia([], 0)
        self._poblar_novedades_activas([])
        self._mostrar_aviso_rapido(mensaje, "#b45309")

    def _cargar_datos_prueba(self):
        hoy = date.today()
        self.lbl_fecha.setText(fecha_larga_es(hoy))

        self.card_presentes.actualizar(18, "Entraron y aún no salen")
        self.card_sin_registrar.actualizar(5, "sin entrada hoy")
        self.card_ya_salieron.actualizar(9, "jornada completa")
        self.card_con_novedad.actualizar(3, "reposo o vacaciones")

        segmentos = [
            ("Asistentes", 27, COLOR_ASISTENTES),
            ("Inasistentes", 5, COLOR_INASISTENTES),
            ("Permisos", 3, COLOR_PERMISOS),
        ]
        self._actualizar_leyenda_asistencia(segmentos, 77)

        novedades_demo = [
            {
                "nombre": "María Fernanda López",
                "cedula": "23456789",
                "tipo_novedad": "Comisión de servicio",
                "color_bd": "morado",
                "fecha_inicio": date(hoy.year, hoy.month, max(1, hoy.day - 2)),
                "fecha_fin": date(hoy.year, hoy.month, min(28, hoy.day + 5)),
            },
            {
                "nombre": "Carlos Eduardo Mendoza",
                "cedula": "31776780",
                "tipo_novedad": "Permiso",
                "color_bd": "ambar",
                "fecha_inicio": hoy,
                "fecha_fin": None,
            },
        ]
        self._poblar_novedades_activas(novedades_demo)

    # ==================== REVISAR ASISTENCIA (MODAL TIPO VENTANA ERROR) ====================
    def _revisar_asistencia_trabajador(self):
        if not self._permitido("asistencias"):
            return
        consulta = self.txt_revisar_asistencia.text().strip()
        if not consulta:
            return

        if self.modo_prueba or GestorBD is None:
            norm_q = normalizar(consulta)
            if "maria" in norm_q or "23456789" in norm_q:
                msg = "María Fernanda López (23.456.789) ya registró su entrada hoy a las 08:05 AM y aún no ha salido."
            elif "carlos" in norm_q or "31776780" in norm_q:
                msg = "Carlos Eduardo Mendoza (31.776.780) ya completó su jornada hoy (entrada 08:00 AM, salida 04:00 PM)."
            else:
                msg = f"No se ha registrado entrada hoy para «{consulta}»."
            modal = ModalEstadoAsistencia("Revisión de asistencia", msg, parent=self.window())
            modal.exec()
            self.txt_revisar_asistencia.clear()
            return

        try:
            conexion = GestorBD().obtener_conexion()
            if not conexion:
                return
            cursor = conexion.cursor(dictionary=True)

            cursor.execute("SELECT CURRENT_DATE() AS hoy")
            fila_hoy = cursor.fetchone()
            hoy = fila_hoy["hoy"] if fila_hoy and fila_hoy.get("hoy") else date.today()
            if isinstance(hoy, datetime):
                hoy = hoy.date()

            ced_limpia = consulta.replace(".", "").strip()
            patron = f"%{consulta}%"
            patron_ced = f"%{ced_limpia}%"

            cursor.execute("""
                SELECT t.cedula_trabajador AS cedula,
                       TRIM(CONCAT(COALESCE(t.nombres, ''), ' ', COALESCE(t.apellidos, ''))) AS nombre,
                       COALESCE(el.descripcion_estado, '') AS estado_laboral
                FROM trabajadores t
                LEFT JOIN estados_laborales el ON t.id_estado_laboral_fk = el.id_estado_laboral
                WHERE CAST(t.cedula_trabajador AS CHAR) = %s
                   OR CAST(t.cedula_trabajador AS CHAR) LIKE %s
                   OR LOWER(CONCAT(COALESCE(t.nombres, ''), ' ', COALESCE(t.apellidos, ''))) LIKE LOWER(%s)
                ORDER BY (CAST(t.cedula_trabajador AS CHAR) = %s) DESC, nombre ASC
                LIMIT 1
            """, (ced_limpia, patron_ced, patron, ced_limpia))
            trab = cursor.fetchone()

            if not trab:
                cursor.close()
                modal = ModalEstadoAsistencia(
                    "Revisión de asistencia",
                    f"No se encontró ningún trabajador que coincida con «{consulta}».",
                    parent=self.window(),
                )
                modal.exec()
                return

            cedula = trab["cedula"]
            nombre = trab["nombre"] or f"Cédula {cedula}"
            estado_lab = str(trab.get("estado_laboral") or "")

            if "retirad" in normalizar(estado_lab) or "jubilad" in normalizar(estado_lab):
                cursor.close()
                modal = ModalEstadoAsistencia(
                    "Revisión de asistencia",
                    f"{nombre} ({formatear_cedula(cedula)}) figura con estado «{estado_lab}».",
                    parent=self.window(),
                )
                modal.exec()
                return

            cursor.execute("""
                SELECT hora_entrada, hora_salida
                FROM asistencias
                WHERE cedula_trabajador_fk = %s AND fecha = %s
                ORDER BY id_asistencia DESC
                LIMIT 1
            """, (cedula, hoy))
            asist = cursor.fetchone()
            cursor.close()

            if not asist:
                mensaje = f"{nombre} ({formatear_cedula(cedula)}) aún no se ha presentado hoy."
            else:
                h_ent = _formatear_hora_am_pm(asist.get("hora_entrada"))
                if asist.get("hora_salida") is None:
                    mensaje = (
                        f"{nombre} ({formatear_cedula(cedula)}) ya registró su entrada hoy"
                        f"{f' a las {h_ent}' if h_ent else ''} y aún no ha salido."
                    )
                else:
                    h_sal = _formatear_hora_am_pm(asist.get("hora_salida"))
                    mensaje = (
                        f"{nombre} ({formatear_cedula(cedula)}) ya registró su asistencia hoy"
                        f"{f' (entrada {h_ent}' if h_ent else ''}"
                        f"{f', salida {h_sal}' if h_sal else ''})."
                    )

            modal = ModalEstadoAsistencia("Revisión de asistencia", mensaje, parent=self.window())
            modal.exec()
            self.txt_revisar_asistencia.clear()
        except Exception as e:
            modal = ModalEstadoAsistencia(
                "Error de consulta",
                f"No se pudo revisar la asistencia:\n{e}",
                parent=self.window(),
            )
            modal.exec()

    # ==================== REGISTRO RÁPIDO ====================
    def _al_elegir_completador_rapido(self, texto):
        self.txt_registro_rapido.setText(texto)
        self._registrar_rapido()

    def _mostrar_aviso_rapido(self, mensaje, color="#0833a2"):
        if not self._permitido("asistencias"):
            return
        self.lbl_estado_rapido.setStyleSheet(f"font-size: 12px; font-weight: bold; color: {color}; background: transparent;")
        self.lbl_estado_rapido.setText(mensaje)
        self.lbl_estado_rapido.show()

    def _registrar_rapido(self):
        if not self._permitido("asistencias"):
            return
        texto = self.txt_registro_rapido.text().strip()
        if not texto:
            self._mostrar_aviso_rapido("Escribe el nombre o la cédula del trabajador.", "#b45309")
            return

        if self.modo_prueba:
            coincidencias = [
                t for t in self._trabajadores_rapidos
                if texto.lower() in str(t.get("texto", "")).lower()
            ]
            if len(coincidencias) == 1:
                self._mostrar_aviso_rapido(
                    f"Registro rápido de prueba validado para {coincidencias[0].get('nombre')}.",
                    "#0833a2"
                )
            else:
                self._mostrar_aviso_rapido("Selecciona un trabajador de la lista.", "#d32f2f")
            self.txt_registro_rapido.clear()
            return

        ced_q = texto.replace(".", "").replace("-", "").strip()
        coincidencias = [
            t for t in self._trabajadores_rapidos
            if ced_q == str(t.get("cedula", "")).replace(".", "").strip()
            or normalizar(texto) == normalizar(t.get("nombre", ""))
            or normalizar(texto) == normalizar(t.get("texto", ""))
        ]
        if len(coincidencias) != 1:
            self._mostrar_aviso_rapido(
                "No se encontró un trabajador único. Selecciónalo de la lista.",
                "#d32f2f"
            )
            return

        trabajador = coincidencias[0]
        cedula = str(trabajador.get("cedula", "")).strip()
        nombre_trab = trabajador.get("nombre") or cedula

        conexion = None
        cursor = None
        try:
            if GestorBD is None:
                raise RuntimeError("No está disponible la conexión GestorBD.")
            conexion = GestorBD().obtener_conexion()
            if not conexion:
                raise RuntimeError("No se pudo conectar con la base de datos.")
            cursor = conexion.cursor(dictionary=True)
            cursor.execute("SELECT CURRENT_DATE() AS hoy, CURRENT_TIME() AS ahora")
            reloj = cursor.fetchone() or {}
            hoy = reloj.get("hoy") or date.today()
            ahora = reloj.get("ahora")
            if isinstance(ahora, timedelta):
                ahora_td = ahora
            elif isinstance(ahora, time):
                ahora_td = timedelta(hours=ahora.hour, minutes=ahora.minute, seconds=ahora.second)
            else:
                ahora_dt = datetime.now()
                ahora_td = timedelta(hours=ahora_dt.hour, minutes=ahora_dt.minute, seconds=ahora_dt.second)

            cursor.execute("""
                SELECT id_asistencia, hora_entrada, hora_salida
                FROM asistencias
                WHERE cedula_trabajador_fk = %s AND fecha = %s
                ORDER BY id_asistencia DESC
                LIMIT 1
            """, (cedula, hoy))
            fila = cursor.fetchone()

            if not fila:
                # Respetar las columnas reales de la tabla; registrado_por es opcional.
                cursor.execute("SHOW COLUMNS FROM asistencias")
                columnas_bd = {
                    str(col.get("Field") if isinstance(col, dict) else col[0]).lower()
                    for col in (cursor.fetchall() or [])
                }
                columnas = ["cedula_trabajador_fk", "fecha", "hora_entrada"]
                valores = [cedula, hoy, hora_sql(ahora_td)]
                if "registrado_por" in columnas_bd and self.id_usuario is not None:
                    columnas.append("registrado_por")
                    valores.append(self.id_usuario)
                marcas = ", ".join(["%s"] * len(columnas))
                cursor.execute(
                    f"INSERT INTO asistencias ({', '.join(columnas)}) VALUES ({marcas})",
                    valores
                )
                mensaje = f"Entrada registrada para {nombre_trab} ({_formatear_hora_am_pm(ahora_td)})."
            elif fila.get("hora_salida") is None:
                entrada_td = a_timedelta(fila.get("hora_entrada"))
                if entrada_td is not None and ahora_td <= entrada_td:
                    ahora_td = entrada_td + timedelta(minutes=1)
                cursor.execute(
                    "UPDATE asistencias SET hora_salida = %s WHERE id_asistencia = %s",
                    (hora_sql(ahora_td), fila["id_asistencia"])
                )
                mensaje = f"Salida registrada para {nombre_trab} ({_formatear_hora_am_pm(ahora_td)})."
            else:
                mensaje = f"{nombre_trab} ya registró su entrada y salida hoy."

            conexion.commit()
            self._mostrar_aviso_rapido(mensaje, "#15803d")
            self.txt_registro_rapido.clear()
            self.cargar_datos()
        except Exception as e:
            try:
                if conexion:
                    conexion.rollback()
            except Exception:
                pass
            self._mostrar_aviso_rapido(f"No se pudo registrar la asistencia: {e}", "#d32f2f")
        finally:
            try:
                if cursor:
                    cursor.close()
            except Exception:
                pass
            try:
                if conexion:
                    conexion.close()
            except Exception:
                pass

    # ==================== ACCIONES (VENTANAS MODALES DEL PROYECTO) ====================
    def _resolver_clase(self, modulos_candidatos, clases_candidatas):
        for mod_nombre in modulos_candidatos:
            try:
                modulo = importlib.import_module(mod_nombre)
            except ImportError:
                continue
            for cls_nombre in clases_candidatas:
                if hasattr(modulo, cls_nombre):
                    return getattr(modulo, cls_nombre)
        return None

    def _abrir_registrar_asistencia(self):
        if not self._permitido("asistencias"):
            return
        clase_modal = self._resolver_clase(
            ["asistencias.registro_asistencia_3", "registro_asistencia_3", "asistencias.registro_asistencia"],
            ["VentanaRegistroAsistencia"],
        )
        if clase_modal is None:
            print("No se encontró VentanaRegistroAsistencia.")
            return
        dialogo = clase_modal(parent=self.window(), id_usuario=self.id_usuario, modo_prueba=self.modo_prueba)
        if dialogo.exec():
            self.cargar_datos()

    def _abrir_nueva_novedad(self):
        if not self._permitido("operativas"):
            return
        clase_modal = self._resolver_clase(
            ["operativas.registro_operativas", "operativas.registro_operativas_2", "operativas.registro_novedad"],
            ["VentanaRegistroOperativa", "VentanaRegistroNovedad"],
        )
        if clase_modal is None:
            print("No se encontró la ventana de registro de novedades en la carpeta 'operativas'.")
            return
        dialogo = clase_modal(parent=self.window(), modo_prueba=self.modo_prueba)
        if dialogo.exec():
            self.cargar_datos()

    def _permitido(self, clave):
        """True si el administrador no ha ocultado el módulo `clave` a este usuario."""
        return self.permisos.get(clave, True)

    def _abrir_reportes(self):
        if not self._permitido("reportes"):
            return
        self.abrir_reportes_solicitado.emit()


if __name__ == "__main__":
    app = QApplication(sys.argv)
    ventana = VentanaInicioSecretaria(nombre_usuario="Rolando", modo_prueba=True)
    ventana.setStyleSheet("background-color: #bfbdbe;")
    ventana.resize(1100, 680)
    ventana.show()
    sys.exit(app.exec())