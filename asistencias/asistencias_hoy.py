import sys
import os
from datetime import timedelta

from PyQt6.QtWidgets import (
    QApplication, QWidget, QVBoxLayout, QHBoxLayout, QFrame, QLineEdit, QPushButton, QLabel,
    QComboBox, QListView, QScrollArea, QCompleter, QSizePolicy, QMessageBox
)
from PyQt6.QtCore import Qt, QTimer, QEvent, pyqtSignal
from PyQt6.QtGui import QIcon

try:
    from .asistencias_comunes import *  # noqa: F401,F403
    from .registro_asistencia import VentanaRegistroAsistencia
except ImportError:
    from asistencias_comunes import *  # noqa: F401,F403
    from registro_asistencia import VentanaRegistroAsistencia

MAX_FILAS = 200
PRIORIDAD = {"sin_registrar": 0, "falta": 1, "presente": 2, "novedad": 3, "no_laborable": 4, "completo": 5}


class TarjetaFiltro(QFrame):
    """Tarjeta superior con un número; al presionarla filtra la lista"""
    cliqueada = pyqtSignal(str)

    def __init__(self, titulo, descripcion, color, filtro, parent=None):
        super().__init__(parent)
        self.filtro, self.color, self.activa = filtro, color, False
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.aplicar_estilo()
        layout = QVBoxLayout(self)
        layout.setContentsMargins(15, 10, 15, 10)
        layout.setSpacing(3)
        lbl_titulo = QLabel(titulo)
        lbl_titulo.setStyleSheet("font-size: 12px; font-weight: bold; color: #333333; border: none; background: transparent;")
        self.lbl_valor = QLabel("0")
        self.lbl_valor.setStyleSheet(f"font-size: 22px; font-weight: bold; color: {color}; border: none; background: transparent;")
        lbl_desc = QLabel(descripcion)
        lbl_desc.setWordWrap(True)
        lbl_desc.setStyleSheet("font-size: 11px; color: #777777; border: none; background: transparent;")
        layout.addWidget(lbl_titulo)
        layout.addWidget(self.lbl_valor)
        layout.addWidget(lbl_desc)

    def aplicar_estilo(self):
        fondo, hover, borde = ("#eef4fd", "#e6f0ff", "2px solid #0833a2") if self.activa else ("#ffffff", "#f8fafc", "none")
        self.setStyleSheet(f"""
            TarjetaFiltro {{ background-color: {fondo}; border-radius: 15px; border: {borde}; border-left: 6px solid {self.color}; }}
            TarjetaFiltro:hover {{ background-color: {hover}; }}
        """)

    def set_activa(self, valor):
        if self.activa != valor:
            self.activa = valor
            self.aplicar_estilo()

    def mousePressEvent(self, event):
        self.cliqueada.emit(self.filtro)
        super().mousePressEvent(event)


def _columna(widget, estirable):
    if estirable:
        widget.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
    return widget


class FilaHoy(QFrame):
    """Fila de un trabajador: entrada, salida, horas, estado y el botón que corresponde"""
    registrar_solicitado = pyqtSignal(int)

    ANCHO_HORA = 100
    ANCHO_HORAS = 110
    ANCHO_ESTADO = 170
    ANCHO_ACCION = 140

    def __init__(self, datos, parent=None):
        super().__init__(parent)
        self.datos = datos
        self.setFixedHeight(62)
        self.setStyleSheet("""
            FilaHoy { background-color: #f4f6f9; border-radius: 10px; border: 1px solid #e2e6eb; }
            FilaHoy:hover { background-color: #eef2f7; }
        """)
        sin_fondo = "border: none; background: transparent;"
        estado = datos["estado"]
        apagada = datos["categoria"] in ("completo", "no_laborable")
        color_nombre = "#8a93a3" if apagada else "#333333"

        layout = QHBoxLayout(self)
        layout.setContentsMargins(15, 0, 15, 0)
        layout.setSpacing(16)

        col_nombre = QWidget()
        ln = QVBoxLayout(col_nombre)
        ln.setContentsMargins(0, 0, 0, 0)
        ln.setSpacing(2)
        lbl_nombre = QLabel(datos["nombre"])
        lbl_nombre.setTextFormat(Qt.TextFormat.PlainText)
        lbl_nombre.setStyleSheet(f"font-size: 13px; font-weight: bold; color: {color_nombre}; {sin_fondo}")
        lbl_dep = QLabel(datos["departamento"] or "Sin departamento")
        lbl_dep.setStyleSheet(f"font-size: 11px; color: #8a93a3; {sin_fondo}")
        ln.addStretch()
        ln.addWidget(lbl_nombre)
        ln.addWidget(lbl_dep)
        ln.addStretch()

        def hora(texto_hora, ancho):
            lbl = QLabel(texto_hora or "—")
            lbl.setFixedWidth(ancho)
            lbl.setStyleSheet(f"font-size: 12px; color: {color_nombre}; {sin_fondo}")
            return lbl

        # Estado: punto de color y texto, o pastilla con el tipo de novedad
        if datos["novedad"]:
            tipo, color = datos["novedad"]
            fondo, texto_color = COLORES_TIPO.get(color, COLORES_TIPO["gris"])
            col_estado = QLabel(tipo)
            col_estado.setTextFormat(Qt.TextFormat.PlainText)
            col_estado.setFixedHeight(26)
            col_estado.setAlignment(Qt.AlignmentFlag.AlignCenter)
            col_estado.setStyleSheet(
                f"font-size: 11px; font-weight: bold; color: {texto_color}; background-color: {fondo};"
                f"border: 1.5px solid {texto_color}; border-radius: 13px; padding: 0px 10px;"
            )
            contenedor = QWidget()
            contenedor.setFixedWidth(self.ANCHO_ESTADO)
            lc = QHBoxLayout(contenedor)
            lc.setContentsMargins(0, 0, 0, 0)
            lc.addWidget(col_estado)
            lc.addStretch()
            col_estado = contenedor
        else:
            texto_estado, color_punto = ESTADOS_ASISTENCIA[estado]
            col_estado = QLabel(f"<span style='color:{color_punto};'>●</span>&nbsp; {texto_estado}")
            col_estado.setTextFormat(Qt.TextFormat.RichText)
            col_estado.setFixedWidth(self.ANCHO_ESTADO)
            col_estado.setStyleSheet(f"font-size: 12px; font-weight: bold; color: {color_nombre}; {sin_fondo}")

        # Botón de acción según el momento del día
        col_accion = QWidget()
        col_accion.setFixedWidth(self.ANCHO_ACCION)
        la = QHBoxLayout(col_accion)
        la.setContentsMargins(0, 0, 0, 0)
        if datos["accion"]:
            es_entrada = datos["accion"] == "entrada"
            boton = QPushButton("Registrar entrada" if es_entrada else "Registrar salida")
            boton.setFixedHeight(28)
            boton.setCursor(Qt.CursorShape.PointingHandCursor)
            boton.setStyleSheet(ESTILO_BOTON_FILA_AZUL if es_entrada else ESTILO_BOTON_FILA)
            boton.clicked.connect(lambda: self.registrar_solicitado.emit(self.datos["cedula"]))
            la.addWidget(boton)

        layout.addWidget(_columna(col_nombre, True), stretch=1)
        layout.addWidget(hora(datos["entrada_texto"], self.ANCHO_HORA))
        layout.addWidget(hora(datos["salida_texto"], self.ANCHO_HORA))
        layout.addWidget(hora(datos["horas_texto"], self.ANCHO_HORAS))
        layout.addWidget(col_estado)
        layout.addWidget(col_accion)


class PestanaHoy(QWidget):
    def __init__(self, parent=None, id_usuario=None):
        super().__init__(parent)
        self.id_usuario = id_usuario
        self.filas = []
        self.widgets_filas = []
        self.trabajadores = []
        self.filtro_tarjeta = None
        self.ultimo = None  # Última acción, para poder deshacerla
        self.ahora = None
        self.hoy = None
        self._ignorar_activacion_popup = False

        self.setStyleSheet("background: transparent;")
        layout_principal = QVBoxLayout(self)
        layout_principal.setContentsMargins(0, 0, 0, 0)
        layout_principal.setSpacing(14)
        sin_fondo = "border: none; background: transparent;"

        # ==================== TARJETAS ====================
        layout_tarjetas = QHBoxLayout()
        layout_tarjetas.setSpacing(12)
        self.tarjetas = {
            "presentes": TarjetaFiltro("Presentes ahora", "Entraron y aún no salen.", "#163e7a", "presentes"),
            "pendientes": TarjetaFiltro("Sin registrar", "Aún no registran su entrada.", "#c77700", "pendientes"),
            "salieron": TarjetaFiltro("Ya salieron", "Completaron su jornada.", "#3b6ba3", "salieron"),
            "novedad": TarjetaFiltro("Con novedad", "Reposo, vacaciones, permisos.", "#4d7fc2", "novedad"),
        }
        for tarjeta in self.tarjetas.values():
            tarjeta.cliqueada.connect(self.al_presionar_tarjeta)
            layout_tarjetas.addWidget(tarjeta)
        layout_principal.addLayout(layout_tarjetas)

        # ==================== REGISTRO RÁPIDO ====================
        rapido = QFrame()
        rapido.setObjectName("registroRapido")
        rapido.setStyleSheet("QFrame#registroRapido { background-color: #ffffff; border-radius: 20px; border: none; }")
        lr = QVBoxLayout(rapido)
        lr.setContentsMargins(20, 14, 20, 14)
        lr.setSpacing(8)

        fila_titulo = QHBoxLayout()
        lbl_rapido = QLabel("Registro rápido")
        lbl_rapido.setStyleSheet(f"font-size: 16px; font-weight: bold; color: #2c2c2c; {sin_fondo}")
        self.lbl_fecha = QLabel("")
        self.lbl_fecha.setStyleSheet(f"font-size: 12px; font-weight: bold; color: #777777; {sin_fondo}")
        fila_titulo.addWidget(lbl_rapido)
        fila_titulo.addStretch()
        fila_titulo.addWidget(self.lbl_fecha)
        lr.addLayout(fila_titulo)

        fila_rapido = QHBoxLayout()
        fila_rapido.setSpacing(10)
        self.txt_rapido = QLineEdit()
        self.txt_rapido.setPlaceholderText("Escribe el nombre o la cédula del trabajador y presiona Enter")
        self.txt_rapido.setFixedHeight(40)
        self.txt_rapido.setStyleSheet(ESTILO_BUSCADOR.replace("border-radius: 18px", "border-radius: 20px"))
        pixmap_lupa = cargar_pixmap_svg(ICONOS["lupa"], 16)
        if pixmap_lupa:
            self.txt_rapido.addAction(QIcon(pixmap_lupa), QLineEdit.ActionPosition.LeadingPosition)
        self.completador = QCompleter([], self)
        self.completador.setCaseSensitivity(Qt.CaseSensitivity.CaseInsensitive)
        self.completador.setFilterMode(Qt.MatchFlag.MatchContains)
        self.completador.popup().setStyleSheet("""
            QListView { background-color: #ffffff; color: #333333; border: 1px solid #dcdcdc; outline: none;
                        font-size: 13px; selection-background-color: #e6f0ff; selection-color: #0833a2; }
            QListView::item { min-height: 28px; padding-left: 8px; }
        """)
        self.txt_rapido.setCompleter(self.completador)
        self.txt_rapido.installEventFilter(self)
        self.completador.popup().installEventFilter(self)
        self.completador.activated.connect(self._al_activar_completador)
        self.txt_rapido.returnPressed.connect(self._al_presionar_enter_rapido)

        self.btn_registrar = crear_boton("Registrar", None, ESTILO_BOTON_AZUL, 130, 40)
        self.btn_registrar.clicked.connect(lambda: self.registrar_rapido(self.txt_rapido.text()))
        fila_rapido.addWidget(self.txt_rapido, stretch=1)
        fila_rapido.addWidget(self.btn_registrar)
        lr.addLayout(fila_rapido)

        fila_resultado = QHBoxLayout()
        self.lbl_resultado = QLabel("Si ya tiene la entrada de hoy, se registra la salida; si no, la entrada.")
        self.lbl_resultado.setTextFormat(Qt.TextFormat.RichText)
        self.lbl_resultado.setStyleSheet(f"font-size: 13px; color: #777777; {sin_fondo}")
        self.btn_deshacer = QPushButton("Deshacer")
        self.btn_deshacer.setFlat(True)
        self.btn_deshacer.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_deshacer.setStyleSheet(
            "QPushButton { color: #0833a2; font-size: 12px; font-weight: bold; border: none; background: transparent; text-decoration: underline; }"
        )
        self.btn_deshacer.clicked.connect(self.deshacer)
        self.btn_deshacer.hide()
        fila_resultado.addWidget(self.lbl_resultado)
        fila_resultado.addWidget(self.btn_deshacer)
        fila_resultado.addStretch()
        lr.addLayout(fila_resultado)
        layout_principal.addWidget(rapido)

        # ==================== LISTA ====================
        panel = QFrame()
        panel.setObjectName("panelHoy")
        panel.setStyleSheet("QFrame#panelHoy { background-color: #ffffff; border-radius: 20px; border: none; }")
        panel.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        lp = QVBoxLayout(panel)
        lp.setContentsMargins(20, 16, 20, 16)
        lp.setSpacing(12)

        fila_filtros = QHBoxLayout()
        fila_filtros.setSpacing(10)
        self.txt_buscar = QLineEdit()
        self.txt_buscar.setPlaceholderText("Filtrar la lista por nombre o cédula...")
        self.txt_buscar.setFixedHeight(36)
        self.txt_buscar.setMinimumWidth(200)
        self.txt_buscar.setStyleSheet(ESTILO_BUSCADOR)
        self.txt_buscar.textChanged.connect(lambda: self.aplicar_filtros())
        self._imagen_flecha = crear_icono_flecha()
        self.cmb_departamento = QComboBox()
        self.cmb_departamento.setView(QListView())
        self.cmb_departamento.setFixedSize(200, 36)
        self.cmb_departamento.setStyleSheet(ESTILO_CAMPO.replace("__CLASE__", "QComboBox").replace("__IMAGEN__", self._imagen_flecha))
        self.cmb_departamento.addItem("Todos los departamentos", None)
        self.cmb_departamento.currentIndexChanged.connect(lambda: self.aplicar_filtros())
        self.lbl_contador = QLabel("")
        self.lbl_contador.setStyleSheet(f"font-size: 13px; font-weight: bold; color: #777777; {sin_fondo}")
        fila_filtros.addWidget(self.txt_buscar, stretch=1)
        fila_filtros.addWidget(self.cmb_departamento)
        fila_filtros.addWidget(self.lbl_contador)
        lp.addLayout(fila_filtros)

        barra = QFrame()
        barra.setObjectName("barraEncabezados")
        barra.setFixedHeight(38)
        barra.setStyleSheet("QFrame#barraEncabezados { background-color: #e9edf2; border-radius: 10px; border: none; }")
        lb = QHBoxLayout(barra)
        lb.setContentsMargins(15, 0, 15, 0)
        lb.setSpacing(16)

        def encabezado(texto_enc, ancho=None):
            lbl = QLabel(texto_enc)
            lbl.setStyleSheet("font-size: 12px; font-weight: bold; color: #777777; background: transparent;")
            if ancho:
                lbl.setFixedWidth(ancho)
            return lbl

        lb.addWidget(_columna(encabezado("Trabajador"), True), stretch=1)
        lb.addWidget(encabezado("Entrada", FilaHoy.ANCHO_HORA))
        lb.addWidget(encabezado("Salida", FilaHoy.ANCHO_HORA))
        lb.addWidget(encabezado("Horas", FilaHoy.ANCHO_HORAS))
        lb.addWidget(encabezado("Estado", FilaHoy.ANCHO_ESTADO))
        lb.addWidget(encabezado("", FilaHoy.ANCHO_ACCION))
        lp.addWidget(barra)

        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.scroll.setFrameShape(QFrame.Shape.NoFrame)
        self.scroll.setStyleSheet(ESTILO_SCROLL)
        contenedor = QWidget()
        contenedor.setStyleSheet("background: transparent;")
        self.layout_filas = QVBoxLayout(contenedor)
        self.layout_filas.setContentsMargins(0, 0, 8, 0)
        self.layout_filas.setSpacing(8)
        self.lbl_vacio = QLabel("")
        self.lbl_vacio.setWordWrap(True)
        self.lbl_vacio.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.lbl_vacio.setStyleSheet(f"font-size: 13px; font-weight: bold; color: #777777; padding: 30px; {sin_fondo}")
        self.lbl_vacio.hide()
        self.layout_filas.addWidget(self.lbl_vacio)
        self.layout_filas.addStretch()
        self.scroll.setWidget(contenedor)
        lp.addWidget(self.scroll, stretch=1)
        layout_principal.addWidget(panel, stretch=1)

        # La lista se actualiza sola cada minuto mientras la pestaña está visible
        self.timer = QTimer(self)
        self.timer.setInterval(60000)
        self.timer.timeout.connect(self.refrescar_automatico)

    # ==================== VISIBILIDAD ====================
    def showEvent(self, event):
        super().showEvent(event)
        self.cargar()
        self.timer.start()

    def hideEvent(self, event):
        super().hideEvent(event)
        self.timer.stop()

    def refrescar_automatico(self):
        # No se reconstruye la lista mientras hay una ventana abierta encima
        if QApplication.activeModalWidget() is None and QApplication.activePopupWidget() is None:
            self.cargar()

    # ==================== DATOS ====================
    def cargar(self):
        try:
            self.ahora = ahora_servidor()
            self.hoy = self.ahora.date()
            ahora_td = timedelta(hours=self.ahora.hour, minutes=self.ahora.minute, seconds=self.ahora.second)

            self.trabajadores = cargar_trabajadores_activos()
            general, propios = cargar_horarios()

            registros = {
                r["cedula_trabajador_fk"]: r for r in ejecutar(
                    "SELECT id_asistencia, cedula_trabajador_fk, hora_entrada, hora_salida FROM asistencias WHERE fecha = %s",
                    (self.hoy,))
            }
            color = "COALESCE(i.color, 'gris')" if "color" in columnas_de("incidencias") else "'gris'"
            novedades = {
                n["cedula_trabajador_fk"]: (n["tipo"], n["color"]) for n in ejecutar(f"""
                    SELECT n.cedula_trabajador_fk, i.tipo_incidencia AS tipo, {color} AS color
                    FROM novedades_operativas n JOIN incidencias i ON n.id_incidencia_fk = i.id_incidencia
                    WHERE n.fecha_inicio <= %s AND (n.fecha_fin IS NULL OR n.fecha_fin >= %s)
                """, (self.hoy, self.hoy))
            }
        except Exception as e:
            self.lbl_resultado.setText(f"<span style='color:#d32f2f;'>No se pudo leer la información: {e}</span>")
            return

        self.lbl_fecha.setText(f"Hoy, {fecha_larga(self.hoy)} · hora del servidor {hora_12(ahora_td)}")

        filas = []
        for t in self.trabajadores:
            cedula = t["cedula"]
            horario = propios.get(cedula, general)
            registro = registros.get(cedula)
            entrada = a_timedelta(registro["hora_entrada"]) if registro else None
            salida = a_timedelta(registro["hora_salida"]) if registro else None
            novedad = novedades.get(cedula)

            estado = estado_asistencia(horario, entrada, self.hoy, self.hoy, ahora_td)
            if novedad and entrada is None:
                categoria, accion = "novedad", None
            elif entrada is not None and salida is None:
                categoria, accion = "presente", "salida"
            elif entrada is not None:
                categoria, accion = "completo", None
            elif estado == "no_laborable":
                categoria, accion = "no_laborable", "entrada"
            else:
                categoria, accion = estado, "entrada"

            segundos = segundos_trabajados(entrada, salida, ahora_td)
            horas = duracion_texto(segundos) if entrada is not None else ""
            if entrada is not None and salida is None:
                horas += " (en curso)"
            filas.append({
                "cedula": cedula, "nombre": t["nombre"], "departamento": t["departamento"],
                "entrada_texto": hora_12(entrada), "salida_texto": hora_12(salida), "horas_texto": horas,
                "estado": estado, "categoria": categoria, "accion": accion, "novedad": novedad if novedad and entrada is None else None,
            })

        filas.sort(key=lambda f: (PRIORIDAD[f["categoria"]], normalizar(f["nombre"])))
        self.filas = filas

        # Lista de nombres para el registro rápido y de departamentos para el filtro
        self.completador.setModel(self._modelo([t["texto"] for t in self.trabajadores]))
        actual = self.cmb_departamento.currentData()
        departamentos = sorted({f["departamento"] for f in filas if f["departamento"]})
        self.cmb_departamento.blockSignals(True)
        self.cmb_departamento.clear()
        self.cmb_departamento.addItem("Todos los departamentos", None)
        for d in departamentos:
            self.cmb_departamento.addItem(d, d)
        self.cmb_departamento.setCurrentIndex(max(0, self.cmb_departamento.findData(actual)))
        self.cmb_departamento.blockSignals(False)

        self.actualizar_tarjetas()
        self.aplicar_filtros()

    @staticmethod
    def _modelo(textos):
        from PyQt6.QtCore import QStringListModel
        return QStringListModel(textos)

    def actualizar_tarjetas(self):
        self.tarjetas["presentes"].lbl_valor.setText(str(sum(1 for f in self.filas if f["categoria"] == "presente")))
        self.tarjetas["pendientes"].lbl_valor.setText(
            str(sum(1 for f in self.filas if f["categoria"] in ("sin_registrar", "falta"))))
        self.tarjetas["salieron"].lbl_valor.setText(str(sum(1 for f in self.filas if f["categoria"] == "completo")))
        self.tarjetas["novedad"].lbl_valor.setText(str(sum(1 for f in self.filas if f["categoria"] == "novedad")))

    # ==================== FILTROS Y LISTA ====================
    def al_presionar_tarjeta(self, filtro):
        self.filtro_tarjeta = None if self.filtro_tarjeta == filtro else filtro
        for clave, tarjeta in self.tarjetas.items():
            tarjeta.set_activa(clave == self.filtro_tarjeta)
        self.aplicar_filtros()

    def aplicar_filtros(self):
        texto_buscado = normalizar(self.txt_buscar.text())
        digitos = "".join(c for c in self.txt_buscar.text() if c.isdigit())
        departamento = self.cmb_departamento.currentData()
        categorias = {
            "presentes": ("presente",), "pendientes": ("sin_registrar", "falta"),
            "salieron": ("completo",), "novedad": ("novedad",),
        }.get(self.filtro_tarjeta)

        resultado = []
        for f in self.filas:
            if categorias and f["categoria"] not in categorias:
                continue
            if departamento and f["departamento"] != departamento:
                continue
            if texto_buscado and texto_buscado not in normalizar(f["nombre"]) and not (digitos and digitos in str(f["cedula"])):
                continue
            resultado.append(f)
        self.dibujar_filas(resultado)

    def dibujar_filas(self, filas):
        for widget in self.widgets_filas:
            self.layout_filas.removeWidget(widget)
            widget.deleteLater()
        self.widgets_filas = []

        total = len(filas)
        self.lbl_contador.setText(f"{total} trabajador" + ("" if total == 1 else "es"))
        if total == 0:
            self.lbl_vacio.setText("No hay trabajadores registrados." if not self.filas else "No se encontraron trabajadores con esos filtros.")
            self.lbl_vacio.show()
            return
        self.lbl_vacio.hide()

        for datos in filas[:MAX_FILAS]:
            fila = FilaHoy(datos)
            fila.registrar_solicitado.connect(self.registrar_para)
            self.layout_filas.insertWidget(self.layout_filas.count() - 1, fila)
            self.widgets_filas.append(fila)
        if total > MAX_FILAS:
            aviso = QLabel(f"Mostrando los primeros {MAX_FILAS} de {total}. Usa los filtros para ver los demás.")
            aviso.setAlignment(Qt.AlignmentFlag.AlignCenter)
            aviso.setStyleSheet("font-size: 12px; color: #777777; border: none; background: transparent; padding: 8px;")
            self.layout_filas.insertWidget(self.layout_filas.count() - 1, aviso)
            self.widgets_filas.append(aviso)

    # ==================== REGISTRO ====================
    def _coincidencias_rapidas(self, escrito):
        texto_norm = normalizar(escrito)
        digitos = "".join(c for c in str(escrito or "") if c.isdigit())
        if not texto_norm and not digitos:
            return []

        coincidencias = []
        for t in self.trabajadores:
            nombre_norm = normalizar(t.get("nombre", ""))
            texto_item_norm = normalizar(t.get("texto", ""))
            cedula_str = str(t.get("cedula", ""))
            if (
                (texto_norm and (texto_norm in nombre_norm or texto_norm in texto_item_norm))
                or (digitos and digitos in cedula_str)
            ):
                coincidencias.append(t)
        return coincidencias

    def _texto_seleccionado_en_popup(self):
        popup = self.completador.popup()
        if popup is None or not popup.isVisible():
            return None

        indice = popup.currentIndex()
        if not indice.isValid():
            indice = self.completador.completionModel().index(0, 0)
        if not indice.isValid():
            return None

        texto = self.completador.completionModel().data(indice, Qt.ItemDataRole.DisplayRole)
        return str(texto) if texto else None

    def eventFilter(self, obj, event):
        if event.type() == QEvent.Type.KeyPress and event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
            popup = self.completador.popup()
            if obj is self.txt_rapido and popup is not None and popup.isVisible():
                texto_elegido = self._texto_seleccionado_en_popup()
                self._ignorar_activacion_popup = True
                popup.hide()
                if texto_elegido:
                    self.registrar_rapido(texto_elegido)
                else:
                    self.registrar_rapido(self.txt_rapido.text())
                return True
            if obj is popup and popup is not None and popup.isVisible():
                texto_elegido = self._texto_seleccionado_en_popup()
                self._ignorar_activacion_popup = True
                popup.hide()
                if texto_elegido:
                    self.registrar_rapido(texto_elegido)
                else:
                    self.registrar_rapido(self.txt_rapido.text())
                return True
        return super().eventFilter(obj, event)

    def _al_activar_completador(self, escrito):
        if self._ignorar_activacion_popup:
            self._ignorar_activacion_popup = False
            return
        self.registrar_rapido(escrito)

    def _al_presionar_enter_rapido(self):
        popup = self.completador.popup()
        if popup is not None and popup.isVisible():
            texto_elegido = self._texto_seleccionado_en_popup()
            self._ignorar_activacion_popup = True
            popup.hide()
            self.registrar_rapido(texto_elegido or self.txt_rapido.text())
            return
        self.registrar_rapido(self.txt_rapido.text())

    def registrar_rapido(self, escrito):
        cedula, error = resolver_trabajador(escrito, self.trabajadores)
        if cedula is None:
            coincidencias = self._coincidencias_rapidas(escrito)
            if coincidencias:
                cedula = coincidencias[0]["cedula"]
            else:
                self.mostrar_resultado(error, "#d32f2f")
                return
        if self.registrar_para(cedula):
            self.txt_rapido.clear()
            self.txt_rapido.setFocus()

    def registrar_para(self, cedula):
        """Registra la entrada o la salida de hoy, con la hora del servidor; devuelve True si se registró algo"""
        nombre = next((t["nombre"] for t in self.trabajadores if t["cedula"] == cedula), str(cedula))
        try:
            existente = ejecutar(
                "SELECT id_asistencia, hora_salida FROM asistencias WHERE cedula_trabajador_fk = %s AND fecha = CURDATE()",
                (cedula,))
            if not existente:
                columnas = ["cedula_trabajador_fk", "fecha", "hora_entrada"]
                marcas = ["%s", "CURDATE()", "CURTIME()"]
                valores = [cedula]
                if self.id_usuario is not None and "registrado_por" in columnas_de("asistencias"):
                    columnas.append("registrado_por")
                    marcas.append("%s")
                    valores.append(self.id_usuario)
                _, nuevo_id = escribir(
                    f"INSERT INTO asistencias ({', '.join(columnas)}) VALUES ({', '.join(marcas)})", valores)
                hora = a_timedelta(ejecutar("SELECT hora_entrada FROM asistencias WHERE id_asistencia = %s", (nuevo_id,))[0]["hora_entrada"])
                self.ultimo = {"tipo": "entrada", "id": nuevo_id}
                self.mostrar_resultado(f"✔ {nombre} — entrada registrada a las {hora_12(hora)}", "#1b6e3a", deshacer=True)
            elif existente[0]["hora_salida"] is None:
                id_asistencia = existente[0]["id_asistencia"]
                escribir("UPDATE asistencias SET hora_salida = CURTIME() WHERE id_asistencia = %s", (id_asistencia,))
                hora = a_timedelta(ejecutar("SELECT hora_salida FROM asistencias WHERE id_asistencia = %s", (id_asistencia,))[0]["hora_salida"])
                self.ultimo = {"tipo": "salida", "id": id_asistencia}
                self.mostrar_resultado(f"✔ {nombre} — salida registrada a las {hora_12(hora)}", "#1b6e3a", deshacer=True)
            else:
                self.mostrar_resultado(f"{nombre} ya registró su entrada y su salida de hoy.", "#c77700")
                return False
        except Exception as e:
            mensaje = f"No se pudo registrar: {e}"
            if "hora_salida" in str(e):
                mensaje += " (la columna hora_salida todavía no admite valores vacíos)"
            self.mostrar_resultado(mensaje, "#d32f2f")
            return False
        self.cargar()
        return True

    def deshacer(self):
        if not self.ultimo:
            return
        try:
            if self.ultimo["tipo"] == "entrada":
                escribir("DELETE FROM asistencias WHERE id_asistencia = %s", (self.ultimo["id"],))
            else:
                escribir("UPDATE asistencias SET hora_salida = NULL WHERE id_asistencia = %s", (self.ultimo["id"],))
        except Exception as e:
            QMessageBox.critical(self, "Error", f"No se pudo deshacer:\n{e}")
            return
        self.ultimo = None
        self.mostrar_resultado("Se deshizo el último registro.", "#777777")
        self.cargar()

    def mostrar_resultado(self, mensaje, color, deshacer=False):
        self.lbl_resultado.setText(mensaje)
        self.lbl_resultado.setStyleSheet(f"font-size: 13px; font-weight: bold; color: {color}; border: none; background: transparent;")
        self.btn_deshacer.setVisible(deshacer)