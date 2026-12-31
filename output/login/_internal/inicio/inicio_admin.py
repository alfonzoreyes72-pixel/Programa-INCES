import sys
import os
import importlib
import unicodedata
from datetime import date, datetime

from PyQt6.QtWidgets import (
    QApplication, QWidget, QVBoxLayout, QHBoxLayout, QGridLayout, QFrame,
    QLineEdit, QPushButton, QLabel, QScrollArea, QSizePolicy, QCompleter
)
from PyQt6.QtCore import Qt, QRectF, QSize, pyqtSignal, QStringListModel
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


# ==================== CONSTANTES ====================
DIAS_SEMANA = ["lunes", "martes", "miércoles", "jueves", "viernes", "sábado", "domingo"]
MESES_LARGOS = [
    "enero", "febrero", "marzo", "abril", "mayo", "junio",
    "julio", "agosto", "septiembre", "octubre", "noviembre", "diciembre"
]

COLOR_RETIRADO = QColor("#d32f2f")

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
    """Busca un SVG en `imagenes/` probando varios nombres candidatos (ej. 'icono-trabajadores' o 'iconotrabajadores')."""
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
    return f"{DIAS_SEMANA[d.weekday()]} {d.day} de {MESES_LARGOS[d.month - 1]} de {d.year}"


def etiqueta_dia_historial(fecha_item, hoy):
    if fecha_item == hoy:
        return "Hoy"
    return f"{fecha_item.day} de {MESES_LARGOS[fecha_item.month - 1]}"


def hora_ampm(dt):
    if not isinstance(dt, datetime):
        return ""
    h24, minuto = dt.hour, dt.minute
    sufijo = "AM" if h24 < 12 else "PM"
    h12 = h24 % 12 or 12
    return f"{h12}:{minuto:02d} {sufijo}"


def normalizar(texto):
    texto = unicodedata.normalize("NFD", " ".join(str(texto).split()))
    return "".join(c for c in texto if unicodedata.category(c) != "Mn").lower()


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


class GraficoPastelEstados(QWidget):
    """Gráfico de pastel / dona limpio con el total de trabajadores en el centro"""
    def __init__(self, parent=None):
        super().__init__(parent)
        self.segmentos = []  # [(nombre, cantidad, QColor)]
        self.setMinimumSize(190, 190)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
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
        rect_centro = rect.adjusted(grosor, grosor, -grosor, -grosor)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor("#ffffff"))
        painter.drawEllipse(rect_centro)

        fuente_num = QFont(self.font())
        fuente_num.setPointSize(16)
        fuente_num.setBold(True)
        painter.setFont(fuente_num)
        painter.setPen(QColor("#2c2c2c"))
        painter.drawText(rect_centro.adjusted(0, -8, 0, -4), Qt.AlignmentFlag.AlignCenter, str(total))

        fuente_sub = QFont(self.font())
        fuente_sub.setPointSize(8)
        painter.setFont(fuente_sub)
        painter.setPen(QColor("#777777"))
        painter.drawText(rect_centro.adjusted(0, 18, 0, 14), Qt.AlignmentFlag.AlignCenter, "Total")
        painter.end()


# ==================== VENTANA PRINCIPAL DE INICIO (ADMIN) ====================
class VentanaInicioAdmin(QWidget):
    """
    Pantalla de inicio para el rol Administrador, conectada al esquema `inces`.
    """
    buscar_trabajador_solicitado = pyqtSignal(str)
    abrir_reportes_solicitado = pyqtSignal()  # Compatibilidad con VentanaPrincipal

    def __init__(self, parent=None, id_usuario=None, nombre_usuario="Rolando", modo_prueba=False, permisos=None):
        super().__init__(parent)
        self.permisos = permisos if permisos is not None else {}
        self.id_usuario = id_usuario
        self.nombre_usuario = nombre_usuario
        self.modo_prueba = modo_prueba
        self._catalogo_trabajadores = []
        self._mapa_sugerencias_trabajadores = {}
        self._ultima_cedula_emitida = None

        self.setObjectName("vistaInicioAdmin")
        self.setStyleSheet("QWidget#vistaInicioAdmin { background: transparent; }")

        layout_raiz = QVBoxLayout(self)
        layout_raiz.setContentsMargins(0, 0, 0, 0)
        layout_raiz.setSpacing(0)

        # Scroll principal de toda la vista para ver el gráfico de estados sin recortes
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
        self._construir_accesos_directos()
        self._construir_seccion_inferior()

        self.layout_contenido.addStretch()
        self.scroll_principal.setWidget(contenedor)
        layout_raiz.addWidget(self.scroll_principal)

    # ==================== SECCIÓN 1: BIENVENIDA + BUSCADOR ====================
    def _construir_cabecera(self):
        tarjeta = QFrame()
        tarjeta.setObjectName("tarjetaBienvenida")
        tarjeta.setStyleSheet("QFrame#tarjetaBienvenida { background-color: #ffffff; border-radius: 20px; border: none; }")
        layout = QHBoxLayout(tarjeta)
        layout.setContentsMargins(22, 16, 22, 16)
        layout.setSpacing(16)

        izq = QVBoxLayout()
        izq.setSpacing(6)

        primer_nombre = (self.nombre_usuario or "Administrador").strip().split()[0]
        self.lbl_bienvenida = QLabel(f"¡Bienvenido, {primer_nombre}!")
        self.lbl_bienvenida.setStyleSheet("font-size: 22px; font-weight: bold; color: #2c2c2c; border: none; background: transparent;")

        fila_sub = QHBoxLayout()
        fila_sub.setSpacing(10)
        badge_rol = QLabel("Administrador")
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

        self.txt_buscar_trabajador = QLineEdit()
        self.txt_buscar_trabajador.setPlaceholderText("Buscar trabajador...")
        self.txt_buscar_trabajador.setFixedSize(270, 38)
        self.txt_buscar_trabajador.setStyleSheet(ESTILO_BUSCADOR)
        icono_lupa = cargar_icono_svg(["icono-lupa", "iconolupa"], 16)
        if icono_lupa:
            self.txt_buscar_trabajador.addAction(icono_lupa, QLineEdit.ActionPosition.LeadingPosition)
        # Autocompletado local: la consulta a MySQL se hace al cargar/mostrar Inicio,
        # no en cada pulsación. Cada sugerencia conserva la cédula como identificador único.
        self.modelo_sugerencias_trabajadores = QStringListModel(self)
        self.completer_trabajadores = QCompleter(self.modelo_sugerencias_trabajadores, self)
        self.completer_trabajadores.setCaseSensitivity(Qt.CaseSensitivity.CaseInsensitive)
        self.completer_trabajadores.setFilterMode(Qt.MatchFlag.MatchContains)
        self.completer_trabajadores.setCompletionMode(QCompleter.CompletionMode.PopupCompletion)
        self.txt_buscar_trabajador.setCompleter(self.completer_trabajadores)
        self.txt_buscar_trabajador.textEdited.connect(self._filtrar_sugerencias_trabajadores)
        self.completer_trabajadores.activated[str].connect(self._seleccionar_sugerencia_trabajador)
        self.txt_buscar_trabajador.returnPressed.connect(self._al_buscar_trabajador)

        layout.addLayout(izq, stretch=1)
        layout.addWidget(self.txt_buscar_trabajador, alignment=Qt.AlignmentFlag.AlignVCenter)
        self.txt_buscar_trabajador.setVisible(self._permitido("trabajadores"))
        self.layout_contenido.addWidget(tarjeta)

    # ==================== SECCIÓN 2: WIDGETS INFORMATIVOS ====================
    def _construir_tarjetas_metricas(self):
        fila = QHBoxLayout()
        fila.setSpacing(12)

        self.card_activos = TarjetaMetrica("Trabajadores activos", "0", "0 jubilados, 0 retirados", "#0833a2")
        self.card_asistencia = TarjetaMetrica("Asistencia de hoy", "0 %", "0 de 0 presentes", "#163e7a")
        self.card_novedades = TarjetaMetrica("Novedades en curso", "0", "vacaciones y reposos vigentes", "#3b6ba3")
        self.card_usuarios = TarjetaMetrica("Usuarios en línea", "0", "de 0 cuentas", "#4d7fc2")

        for tarjeta in (self.card_activos, self.card_asistencia, self.card_novedades, self.card_usuarios):
            fila.addWidget(tarjeta, stretch=1)

        self.layout_contenido.addLayout(fila)

    # ==================== SECCIÓN 3: ACCESOS DIRECTOS ====================
    def _construir_accesos_directos(self):
        tarjeta = QFrame()
        tarjeta.setObjectName("tarjetaAccesos")
        tarjeta.setStyleSheet("QFrame#tarjetaAccesos { background-color: #ffffff; border-radius: 20px; border: none; }")
        layout = QVBoxLayout(tarjeta)
        layout.setContentsMargins(20, 14, 20, 16)
        layout.setSpacing(10)

        lbl_titulo = QLabel("Accesos directos")
        lbl_titulo.setStyleSheet("font-size: 15px; font-weight: bold; color: #2c2c2c; border: none; background: transparent;")
        layout.addWidget(lbl_titulo)

        fila_botones = QHBoxLayout()
        fila_botones.setSpacing(12)

        botones_config = [
            ("Agregar trabajador", ["icono-trabajadores", "iconotrabajadores"], self._abrir_agregar_trabajador, "trabajadores"),
            ("Registrar asistencia", ["icono-asistencias", "iconoasistencias"], self._abrir_registrar_asistencia, "asistencias"),
            ("Nueva novedad", ["icono-operativas", "icononovedad", "iconooperativas"], self._abrir_nueva_novedad, "operativas"),
            ("Agregar centro", ["icono-votacion", "iconovotacion"], self._abrir_agregar_centro, "votacion"),
            ("Reportes", ["icono-reportes", "iconoreportes", "icono-reporte", "iconoreporte"], self._abrir_reportes, "reportes"),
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
            btn.clicked.connect(slot)
            fila_botones.addWidget(btn, stretch=1)

        layout.addLayout(fila_botones)
        if fila_botones.count() == 0:
            tarjeta.hide()
        self.layout_contenido.addWidget(tarjeta)

    # ==================== SECCIÓN 4: GRÁFICA DE ESTADOS + HISTORIAL ====================
    def _construir_seccion_inferior(self):
        fila = QHBoxLayout()
        fila.setSpacing(14)

        # --- Tarjeta Izquierda: Trabajadores por estado laboral (sin scroll propio) ---
        tarjeta_estados = QFrame()
        tarjeta_estados.setObjectName("tarjetaEstadosTrabajadores")
        tarjeta_estados.setStyleSheet(
            "QFrame#tarjetaEstadosTrabajadores { background-color: #ffffff; border-radius: 20px; border: none; }"
        )
        le = QVBoxLayout(tarjeta_estados)
        le.setContentsMargins(20, 16, 20, 18)
        le.setSpacing(12)

        lbl_titulo_estados = QLabel("Trabajadores")
        lbl_titulo_estados.setStyleSheet("font-size: 16px; font-weight: bold; color: #2c2c2c; border: none; background: transparent;")
        le.addWidget(lbl_titulo_estados)

        self.grafico_pastel = GraficoPastelEstados()
        le.addWidget(self.grafico_pastel, alignment=Qt.AlignmentFlag.AlignCenter)

        # Leyenda escalable en 2 columnas
        contenedor_leyenda = QWidget()
        contenedor_leyenda.setStyleSheet("background: transparent;")
        self.grid_leyenda = QGridLayout(contenedor_leyenda)
        self.grid_leyenda.setContentsMargins(6, 4, 6, 0)
        self.grid_leyenda.setHorizontalSpacing(18)
        self.grid_leyenda.setVerticalSpacing(8)
        self.grid_leyenda.setColumnStretch(0, 1)
        self.grid_leyenda.setColumnStretch(1, 1)
        le.addWidget(contenedor_leyenda)
        le.addStretch()

        # --- Tarjeta Derecha: Historial de ingresos / conexiones (con su propio scroll) ---
        tarjeta_historial = QFrame()
        tarjeta_historial.setObjectName("tarjetaHistorialConexiones")
        tarjeta_historial.setStyleSheet(
            "QFrame#tarjetaHistorialConexiones { background-color: #ffffff; border-radius: 20px; border: none; }"
        )
        tarjeta_historial.setMinimumHeight(340)
        lh = QVBoxLayout(tarjeta_historial)
        lh.setContentsMargins(20, 16, 14, 16)
        lh.setSpacing(10)

        lbl_titulo_hist = QLabel("Historial de ingresos")
        lbl_titulo_hist.setStyleSheet("font-size: 16px; font-weight: bold; color: #2c2c2c; border: none; background: transparent;")
        lh.addWidget(lbl_titulo_hist)

        self.scroll_historial = QScrollArea()
        self.scroll_historial.setWidgetResizable(True)
        self.scroll_historial.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.scroll_historial.setFrameShape(QFrame.Shape.NoFrame)
        self.scroll_historial.setStyleSheet(ESTILO_SCROLL)

        contenedor_hist = QWidget()
        contenedor_hist.setStyleSheet("background: transparent;")
        self.layout_historial = QVBoxLayout(contenedor_hist)
        # Margen derecho de 14px para que la barra de scroll nunca interfiera con las horas
        self.layout_historial.setContentsMargins(0, 0, 14, 0)
        self.layout_historial.setSpacing(0)
        self.layout_historial.addStretch()

        self.scroll_historial.setWidget(contenedor_hist)
        lh.addWidget(self.scroll_historial, stretch=1)

        fila.addWidget(tarjeta_estados, stretch=1)
        fila.addWidget(tarjeta_historial, stretch=1)
        self.layout_contenido.addLayout(fila)

    # ==================== RENDERIZADO DE LEYENDA Y LISTA ====================
    def _actualizar_leyenda_estados(self, segmentos):
        while self.grid_leyenda.count():
            item = self.grid_leyenda.takeAt(0)
            if item.widget():
                item.widget().deleteLater()

        if not segmentos:
            lbl = QLabel("Sin estados laborales registrados.")
            lbl.setStyleSheet("font-size: 12px; color: #777777; background: transparent;")
            self.grid_leyenda.addWidget(lbl, 0, 0, 1, 2)
            return

        total = sum(c for _, c, _ in segmentos) or 1
        for idx, (nombre, cantidad, color) in enumerate(segmentos):
            fila = idx // 2
            col = idx % 2

            item_w = QWidget()
            item_w.setStyleSheet("background: transparent;")
            hl = QHBoxLayout(item_w)
            hl.setContentsMargins(0, 0, 0, 0)
            hl.setSpacing(8)

            punto = QLabel()
            punto.setFixedSize(10, 10)
            punto.setStyleSheet(f"background-color: {color.name()}; border-radius: 5px; border: none;")

            porcentaje = round((cantidad / total) * 100)
            lbl_texto = QLabel(f"{nombre}: {cantidad} ({porcentaje} %)")
            lbl_texto.setStyleSheet("font-size: 12px; font-weight: bold; color: #333333; background: transparent;")

            hl.addWidget(punto)
            hl.addWidget(lbl_texto)
            hl.addStretch()
            self.grid_leyenda.addWidget(item_w, fila, col)

    def _crear_separador_fecha(self, texto_fecha):
        """Encabezado centrado con líneas grises finas que no llegan hasta los bordes"""
        contenedor = QWidget()
        contenedor.setStyleSheet("background: transparent;")
        hl = QHBoxLayout(contenedor)
        hl.setContentsMargins(16, 10, 16, 6)
        hl.setSpacing(10)

        linea_izq = QFrame()
        linea_izq.setFixedHeight(1)
        linea_izq.setStyleSheet("background-color: #e4e7ec; border: none;")

        lbl = QLabel(texto_fecha)
        lbl.setStyleSheet("font-size: 11px; font-weight: bold; color: #8a93a3; background: transparent;")

        linea_der = QFrame()
        linea_der.setFixedHeight(1)
        linea_der.setStyleSheet("background-color: #e4e7ec; border: none;")

        hl.addWidget(linea_izq, stretch=1)
        hl.addWidget(lbl)
        hl.addWidget(linea_der, stretch=1)
        return contenedor

    def _crear_fila_conexion(self, nombre_usuario, texto_hora, mostrar_linea_inferior=True):
        """Fila con usuario a la izquierda, hora AM/PM a la derecha y línea divisoria fina que no llega al borde"""
        bloque = QWidget()
        bloque.setStyleSheet("background: transparent;")
        vl = QVBoxLayout(bloque)
        vl.setContentsMargins(0, 0, 0, 0)
        vl.setSpacing(0)

        fila = QWidget()
        fila.setStyleSheet("background: transparent;")
        hl = QHBoxLayout(fila)
        hl.setContentsMargins(10, 8, 10, 8)
        hl.setSpacing(10)

        lbl_usuario = QLabel(nombre_usuario)
        lbl_usuario.setStyleSheet("font-size: 13px; font-weight: bold; color: #2c2c2c; background: transparent;")

        lbl_hora = QLabel(texto_hora)
        lbl_hora.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        lbl_hora.setStyleSheet("font-size: 12px; font-weight: bold; color: #777777; background: transparent;")

        hl.addWidget(lbl_usuario, stretch=1)
        hl.addWidget(lbl_hora)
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

    def _poblar_historial_conexiones(self, registros, hoy):
        while self.layout_historial.count() > 1:
            item = self.layout_historial.takeAt(0)
            if item.widget():
                item.widget().deleteLater()

        if not registros:
            lbl_vacio = QLabel("Aún no hay conexiones registradas.")
            lbl_vacio.setAlignment(Qt.AlignmentFlag.AlignCenter)
            lbl_vacio.setStyleSheet("font-size: 12px; color: #777777; padding: 24px; background: transparent;")
            self.layout_historial.insertWidget(0, lbl_vacio)
            return

        grupos = []
        mapa = {}
        for reg in registros:
            dt = reg["fecha_hora"]
            dia = dt.date()
            if dia not in mapa:
                mapa[dia] = []
                grupos.append((dia, mapa[dia]))
            mapa[dia].append(reg)

        pos = 0
        for dia, items in grupos:
            sep = self._crear_separador_fecha(etiqueta_dia_historial(dia, hoy))
            self.layout_historial.insertWidget(pos, sep)
            pos += 1
            for i, reg in enumerate(items):
                es_ultimo_del_grupo = (i == len(items) - 1)
                fila_w = self._crear_fila_conexion(
                    reg["usuario"],
                    hora_ampm(reg["fecha_hora"]),
                    mostrar_linea_inferior=not es_ultimo_del_grupo
                )
                self.layout_historial.insertWidget(pos, fila_w)
                pos += 1

    # ==================== CARGA DE DATOS ====================
    def showEvent(self, event):
        super().showEvent(event)
        self.cargar_datos()

    def cargar_datos(self):
        if self.modo_prueba or GestorBD is None:
            self._cargar_datos_prueba()
            return

        self._cargar_catalogo_trabajadores()
        conexion = None
        cursor = None
        try:
            conexion = GestorBD().obtener_conexion()
            if not conexion:
                return
            cursor = conexion.cursor(dictionary=True)

            # Fecha actual del servidor MySQL
            cursor.execute("SELECT NOW() AS ahora")
            fila_ahora = cursor.fetchone()
            ahora = fila_ahora["ahora"] if fila_ahora and isinstance(fila_ahora["ahora"], datetime) else datetime.now()
            hoy = ahora.date()
            self.lbl_fecha.setText(fecha_larga_es(hoy))

            # 1. Trabajadores por estado laboral (`estados_laborales` + `trabajadores`)
            asegurar_columna_color_estado(conexion)
            cursor.execute("""
                SELECT el.id_estado_laboral AS id_estado,
                       el.descripcion_estado AS estado,
                       el.color_grafico AS color,
                       COUNT(t.cedula_trabajador) AS cantidad
                FROM estados_laborales el
                LEFT JOIN trabajadores t ON t.id_estado_laboral_fk = el.id_estado_laboral
                GROUP BY el.id_estado_laboral, el.descripcion_estado, el.color_grafico
                ORDER BY cantidad DESC, el.descripcion_estado ASC
            """)
            filas_estados = cursor.fetchall()

            # Colores fijos: cada estado conserva el color guardado en la base de datos
            mapa_colores = asignar_colores_estados(conexion, filas_estados)

            segmentos = []
            total_trabajadores = 0
            retirados = 0
            jubilados = 0
            for f in filas_estados:
                nombre_est = str(f["estado"]).strip()
                norm_est = normalizar(nombre_est)
                cant = int(f["cantidad"] or 0)
                total_trabajadores += cant
                if "retirad" in norm_est:
                    retirados += cant
                if "jubilad" in norm_est:
                    jubilados += cant
                segmentos.append((nombre_est, cant, mapa_colores[nombre_est]))

            activos = max(0, total_trabajadores - jubilados - retirados)
            self.card_activos.actualizar(activos, f"{jubilados} jubilados, {retirados} retirados")
            self.grafico_pastel.set_datos(segmentos)
            self._actualizar_leyenda_estados(segmentos)

            # 2. Asistencia de hoy (solo trabajadores activos, excluyendo jubilados y retirados)
            cursor.execute("""
                SELECT COUNT(DISTINCT a.cedula_trabajador_fk) AS presentes
                FROM asistencias a
                JOIN trabajadores t ON a.cedula_trabajador_fk = t.cedula_trabajador
                LEFT JOIN estados_laborales el ON t.id_estado_laboral_fk = el.id_estado_laboral
                WHERE a.fecha = %s
                  AND LOWER(COALESCE(el.descripcion_estado, '')) NOT LIKE '%jubilad%'
                  AND LOWER(COALESCE(el.descripcion_estado, '')) NOT LIKE '%retirad%'
            """, (hoy,))
            presentes_hoy = int((cursor.fetchone() or {}).get("presentes") or 0)
            porc_asistencia = round((presentes_hoy / activos) * 100) if activos > 0 else 0
            self.card_asistencia.actualizar(f"{porc_asistencia} %", f"{presentes_hoy} de {activos} presentes")

            # 3. Novedades en curso: vacaciones y reposos vigentes.
            # Todas las novedades tienen fecha de fin obligatoria.
            cursor.execute("""
                SELECT COUNT(*) AS total_nov
                FROM novedades_operativas
                WHERE fecha_inicio <= %s
                  AND fecha_fin >= %s
            """, (hoy, hoy))
            row_nov = cursor.fetchone() or {}
            total_nov = int(row_nov.get("total_nov") or 0)
            self.card_novedades.actualizar(
                total_nov,
                "vacaciones y reposos vigentes"
            )

            # 4. Usuarios en línea y últimas conexiones (`usuarios.en_linea` y `usuarios.ultimo_acceso`)
            cursor.execute("""
                SELECT COUNT(*) AS total_u,
                       SUM(CASE WHEN en_linea = 1 AND bloqueado = 0 THEN 1 ELSE 0 END) AS en_linea_u
                FROM usuarios
            """)
            row_u = cursor.fetchone() or {}
            total_cuentas = int(row_u.get("total_u") or 0)
            en_linea_u = int(row_u.get("en_linea_u") or 0)
            self.card_usuarios.actualizar(en_linea_u, f"de {total_cuentas} cuentas")

            cursor.execute("""
                SELECT nombre_usuario, ultimo_acceso
                FROM usuarios
                WHERE ultimo_acceso IS NOT NULL
                ORDER BY ultimo_acceso DESC
                LIMIT 50
            """)
            conexiones = []
            for r in cursor.fetchall():
                if isinstance(r["ultimo_acceso"], datetime):
                    usuario_txt = str(r["nombre_usuario"]).strip()
                    conexiones.append({
                        "usuario": usuario_txt[:1].upper() + usuario_txt[1:],
                        "fecha_hora": r["ultimo_acceso"],
                    })

            self._poblar_historial_conexiones(conexiones, hoy)
        except Exception as e:
            print(f"Error al cargar el inicio de administrador: {e}")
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

    def _cargar_datos_prueba(self):
        hoy = date.today()
        self.lbl_fecha.setText(fecha_larga_es(hoy))
        self.card_activos.actualizar(6, "1 jubilados, 2 retirados")
        self.card_asistencia.actualizar("67 %", "4 de 6 presentes")
        self.card_novedades.actualizar(3, "vacaciones y reposos vigentes")
        self.card_usuarios.actualizar(1, "de 6 cuentas")

        estados_demo = [
            ("Trabajador fijo", 6),
            ("Jubilado", 1),
            ("Retirado", 2),
        ]
        mapa_colores = generar_colores_estados([nom for nom, _ in estados_demo])
        segmentos = [(nom, cant, mapa_colores[nom]) for nom, cant in estados_demo]
        self.grafico_pastel.set_datos(segmentos)
        self._actualizar_leyenda_estados(segmentos)

        ayer = date.fromordinal(hoy.toordinal() - 1)
        conexiones_demo = [
            {"usuario": "Ángel", "fecha_hora": datetime(hoy.year, hoy.month, hoy.day, 16, 20)},
            {"usuario": "Jesús", "fecha_hora": datetime(hoy.year, hoy.month, hoy.day, 8, 40)},
            {"usuario": "Rolando", "fecha_hora": datetime(hoy.year, hoy.month, hoy.day, 7, 0)},
            {"usuario": "Rolando", "fecha_hora": datetime(ayer.year, ayer.month, ayer.day, 20, 55)},
            {"usuario": "Jesús", "fecha_hora": datetime(ayer.year, ayer.month, ayer.day, 17, 0)},
        ]
        self._poblar_historial_conexiones(conexiones_demo, hoy)

    # ==================== BUSCADOR DE TRABAJADORES ====================
    @staticmethod
    def _normalizar_busqueda(texto):
        texto = unicodedata.normalize("NFD", str(texto or ""))
        return "".join(c for c in texto if unicodedata.category(c) != "Mn").casefold().strip()

    @staticmethod
    def _solo_digitos(texto):
        return "".join(c for c in str(texto or "") if c.isdigit())

    def _cargar_catalogo_trabajadores(self):
        """Carga nombres y cédulas una sola vez por actualización de Inicio."""
        if GestorBD is None or not self._permitido("trabajadores"):
            return
        conexion = None
        cursor = None
        try:
            conexion = GestorBD().obtener_conexion()
            if not conexion:
                return
            cursor = conexion.cursor(dictionary=True)
            cursor.execute("""
                SELECT cedula_trabajador AS cedula,
                       TRIM(CONCAT(COALESCE(nombres, ''), ' ', COALESCE(apellidos, ''))) AS nombre
                FROM trabajadores
                ORDER BY nombres ASC, apellidos ASC, cedula_trabajador ASC
            """)
            catalogo = []
            mapa = {}
            for fila in cursor.fetchall():
                cedula = str(fila.get("cedula", "")).strip()
                nombre = str(fila.get("nombre", "")).strip()
                if not cedula:
                    continue
                etiqueta = f"{nombre or 'Sin nombre'}  —  C.I. {cedula}"
                catalogo.append({
                    "cedula": cedula,
                    "nombre": nombre,
                    "etiqueta": etiqueta,
                    "nombre_norm": self._normalizar_busqueda(nombre),
                    "cedula_digitos": self._solo_digitos(cedula),
                })
                mapa[etiqueta] = cedula
            self._catalogo_trabajadores = catalogo
            self._mapa_sugerencias_trabajadores = mapa
            self.modelo_sugerencias_trabajadores.setStringList([x["etiqueta"] for x in catalogo])
        except Exception as e:
            print(f"Error al cargar sugerencias de trabajadores: {e}")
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

    def _coincidencias_busqueda(self, texto):
        consulta = self._normalizar_busqueda(texto)
        digitos = self._solo_digitos(texto)
        if not consulta:
            return []
        coincidencias = []
        for trabajador in self._catalogo_trabajadores:
            coincide_nombre = consulta in trabajador["nombre_norm"]
            coincide_cedula = bool(digitos) and digitos in trabajador["cedula_digitos"]
            if coincide_nombre or coincide_cedula:
                coincidencias.append(trabajador)
        return coincidencias

    def _filtrar_sugerencias_trabajadores(self, texto):
        # Una nueva edición habilita una nueva búsqueda, incluso si coincide
        # con la cédula que se emitió anteriormente.
        self._ultima_cedula_emitida = None
        coincidencias = self._coincidencias_busqueda(texto)
        etiquetas = [x["etiqueta"] for x in coincidencias]
        self.modelo_sugerencias_trabajadores.setStringList(etiquetas)
        if texto.strip() and etiquetas:
            self.completer_trabajadores.setCompletionPrefix("")
            self.completer_trabajadores.complete()

    def _emitir_busqueda_trabajador(self, cedula):
        if not self._permitido("trabajadores"):
            return
        cedula = str(cedula or "").strip()
        if not cedula or cedula == self._ultima_cedula_emitida:
            return
        self._ultima_cedula_emitida = cedula
        self.buscar_trabajador_solicitado.emit(cedula)

    def _seleccionar_sugerencia_trabajador(self, etiqueta):
        cedula = self._mapa_sugerencias_trabajadores.get(str(etiqueta))
        if cedula:
            self.txt_buscar_trabajador.setText(str(etiqueta))
            self._emitir_busqueda_trabajador(cedula)

    def _al_buscar_trabajador(self):
        texto = self.txt_buscar_trabajador.text().strip()
        if not texto:
            return

        # Si se eligió una sugerencia completa, se usa su cédula.
        cedula = self._mapa_sugerencias_trabajadores.get(texto)
        if cedula:
            self._emitir_busqueda_trabajador(cedula)
            return

        coincidencias = self._coincidencias_busqueda(texto)
        if coincidencias:
            # Una coincidencia: abre esa ficha. Varias: Enter abre la primera de la lista.
            self._emitir_busqueda_trabajador(coincidencias[0]["cedula"])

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

    def _permitido(self, clave):
        """True si el administrador no ha ocultado el módulo `clave` a este usuario."""
        return self.permisos.get(clave, True)

    def _abrir_reportes(self):
        """Pide a la ventana principal abrir el módulo de reportes."""
        if not self._permitido("reportes"):
            return
        self.abrir_reportes_solicitado.emit()

    def _abrir_agregar_trabajador(self):
        if not self._permitido("trabajadores"):
            return
        clase_modal = self._resolver_clase(
            ["trabajadores.registro_trabajadores", "trabajadores.registro_trabajadores_2"],
            ["RegistroTrabajadores", "VentanaRegistroTrabajador"],
        )
        if clase_modal is None:
            print("No se encontró la clase de registro de trabajadores en la carpeta 'trabajadores'.")
            return
        dialogo = clase_modal(parent=self.window())
        if dialogo.exec():
            self.cargar_datos()

    def _abrir_registrar_asistencia(self):
        if not self._permitido("asistencias"):
            return
        clase_modal = self._resolver_clase(
            ["asistencias.registro_asistencia", "asistencias.registro_asistencia_2"],
            ["VentanaRegistroAsistencia"],
        )
        if clase_modal is None:
            print("No se encontró VentanaRegistroAsistencia en la carpeta 'asistencias'.")
            return
        dialogo = clase_modal(
            parent=self.window(),
            id_usuario=self.id_usuario,
            modo_prueba=self.modo_prueba,
        )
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

    def _abrir_agregar_centro(self):
        if not self._permitido("votacion"):
            return
        clase_modal = self._resolver_clase(
            ["votacion.agregar_centro", "votacion.ventana_agregar_centro"],
            ["VentanaAgregarCentro"],
        )
        if clase_modal is None:
            print("No se encontró VentanaAgregarCentro en la carpeta 'votacion'.")
            return
        dialogo = clase_modal(parent=self.window(), modo_prueba=self.modo_prueba)
        if dialogo.exec():
            self.cargar_datos()


if __name__ == "__main__":
    app = QApplication(sys.argv)
    ventana = VentanaInicioAdmin(nombre_usuario="Rolando", modo_prueba=True)
    ventana.setStyleSheet("background-color: #bfbdbe;")
    ventana.resize(1100, 680)
    ventana.show()
    sys.exit(app.exec())