import re
from datetime import timedelta

from PyQt6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QFrame, QLineEdit, QPushButton, QLabel, QComboBox,
    QListView, QTableWidget, QTableWidgetItem, QAbstractItemView, QHeaderView, QSizePolicy, QMessageBox
)
from PyQt6.QtCore import Qt
from PyQt6.QtGui import QBrush, QColor, QFont, QIcon

try:
    from .asistencias_comunes import *  # noqa: F401,F403
    from .grafico_barras import GraficoColumnas
    from .horario_laboral import VentanaHorarioLaboral
except ImportError:
    from asistencias_comunes import *  # noqa: F401,F403
    from grafico_barras import GraficoColumnas
    from horario_laboral import VentanaHorarioLaboral

ANCHO_DIA = 58
ANCHO_TOTAL = 110
ANCHO_META = 92
TEXTO_TODOS = "Departamentos"  # Opción del filtro que muestra a todos


def texto_semana(lunes):
    viernes = lunes + timedelta(days=NUM_DIAS - 1)
    if lunes.month == viernes.month:
        return f"Semana del {lunes.day} al {viernes.day} {MESES[viernes.month - 1]} {viernes.year}"
    return f"Semana del {lunes.day} {MESES[lunes.month - 1]} al {viernes.day} {MESES[viernes.month - 1]} {viernes.year}"


def texto_meta(segundos):
    """144000 -> '40 h'; 27000 -> '7 h 30 min'"""
    minutos = (segundos % 3600) // 60
    return f"{segundos // 3600} h" + (f" {minutos:02d} min" if minutos else "")


class PestanaSemana(QWidget):
    COLUMNAS = ["Trabajador"] + DIAS_CORTOS[:NUM_DIAS] + ["Total", "Meta"]
    COL_TOTAL = NUM_DIAS + 1
    COL_META = NUM_DIAS + 2

    def __init__(self, parent=None):
        super().__init__(parent)
        self.lunes = None
        self.hoy = None
        self.cedula_detalle = None  # Trabajador cuya tarjeta lateral está abierta
        self._fila_presionada = -1
        self.filas = []             # Una por trabajador, ya calculada
        self.visibles = []          # Las que se muestran según los filtros

        self.setStyleSheet("background: transparent;")
        layout_raiz = QHBoxLayout(self)
        layout_raiz.setContentsMargins(0, 0, 0, 0)
        layout_raiz.setSpacing(12)
        sin_fondo = "border: none; background: transparent;"

        contenedor = QWidget()
        contenedor.setStyleSheet("background: transparent;")
        # El contenido se adapta al espacio libre: así la tarjeta lateral nunca ensancha la ventana
        contenedor.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        layout = QVBoxLayout(contenedor)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(12)

        # ==================== BARRA DE SEMANA Y FILTROS ====================
        barra = QFrame()
        barra.setObjectName("barraSemana")
        barra.setStyleSheet("QFrame#barraSemana { background-color: #ffffff; border-radius: 20px; border: none; }")
        lb = QHBoxLayout(barra)
        lb.setContentsMargins(16, 8, 16, 8)
        lb.setSpacing(8)

        estilo_flecha = """
            QPushButton { background-color: #f4f6f9; color: #163e7a; border: 1px solid #dcdcdc; border-radius: 16px;
                          font-size: 15px; font-weight: bold; }
            QPushButton:hover { background-color: #e6f0ff; }
        """
        self.btn_anterior = QPushButton("‹")
        self.btn_anterior.setFixedSize(32, 32)
        self.btn_anterior.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_anterior.setStyleSheet(estilo_flecha)
        self.btn_anterior.clicked.connect(lambda: self.mover_semana(-1))
        self.lbl_semana = QLabel("")
        self.lbl_semana.setMinimumWidth(200)
        self.lbl_semana.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.lbl_semana.setStyleSheet(f"font-size: 13px; font-weight: bold; color: #2c2c2c; {sin_fondo}")
        self.btn_siguiente = QPushButton("›")
        self.btn_siguiente.setFixedSize(32, 32)
        self.btn_siguiente.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_siguiente.setStyleSheet(estilo_flecha)
        self.btn_siguiente.clicked.connect(lambda: self.mover_semana(1))
        self.btn_hoy = crear_boton("Esta semana", None, ESTILO_BOTON_SECUNDARIO, 106, 36)
        self.btn_hoy.clicked.connect(self.ir_a_esta_semana)

        self.txt_buscar = QLineEdit()
        self.txt_buscar.setPlaceholderText("Buscar trabajador...")
        self.txt_buscar.setFixedHeight(36)
        self.txt_buscar.setMinimumWidth(70)
        self.txt_buscar.setStyleSheet(ESTILO_BUSCADOR)
        pixmap_lupa = cargar_pixmap_svg(ICONOS["lupa"], 16)
        self.accion_lupa = None
        if pixmap_lupa:
            self.accion_lupa = self.txt_buscar.addAction(
                QIcon(pixmap_lupa),
                QLineEdit.ActionPosition.LeadingPosition
            )
        self.txt_buscar.textChanged.connect(self.al_escribir_busqueda)
        self._imagen_flecha = crear_icono_flecha()
        self.cmb_departamento = QComboBox()
        self.cmb_departamento.setView(QListView())
        self.cmb_departamento.setFixedSize(180, 36)
        self.cmb_departamento.setStyleSheet(ESTILO_CAMPO.replace("__CLASE__", "QComboBox").replace("__IMAGEN__", self._imagen_flecha))
        self.cmb_departamento.addItem(TEXTO_TODOS, None)
        self.cmb_departamento.currentIndexChanged.connect(lambda: self.aplicar_filtros())

        lb.addWidget(self.btn_anterior)
        lb.addWidget(self.lbl_semana)
        lb.addWidget(self.btn_siguiente)
        lb.addWidget(self.btn_hoy)
        lb.addWidget(self.txt_buscar, stretch=1)
        lb.addWidget(self.cmb_departamento)
        layout.addWidget(barra)

        # ==================== GRÁFICA ====================
        tarjeta = QFrame()
        tarjeta.setObjectName("tarjetaDias")
        tarjeta.setStyleSheet("QFrame#tarjetaDias { background-color: #ffffff; border-radius: 20px; border: none; }")
        lt = QVBoxLayout(tarjeta)
        lt.setContentsMargins(18, 12, 18, 12)
        lt.setSpacing(6)
        lbl_dias = QLabel("Presentes por día")
        lbl_dias.setStyleSheet(f"font-size: 13px; font-weight: bold; color: #2c2c2c; {sin_fondo}")
        self.grafico_dias = GraficoColumnas(mensaje_vacio="Sin asistencias esta semana")
        lt.addWidget(lbl_dias)
        lt.addWidget(self.grafico_dias, stretch=1)
        tarjeta.setMinimumHeight(170)
        tarjeta.setMaximumHeight(230)
        layout.addWidget(tarjeta)

        # ==================== TABLA ====================
        panel = QFrame()
        panel.setObjectName("panelTablaSemana")
        panel.setStyleSheet("QFrame#panelTablaSemana { background-color: #ffffff; border-radius: 20px; border: none; }")
        lp = QVBoxLayout(panel)
        lp.setContentsMargins(14, 14, 14, 14)
        self.tabla = QTableWidget()
        self.tabla.setColumnCount(len(self.COLUMNAS))
        self.tabla.setHorizontalHeaderLabels(self.COLUMNAS)
        self.tabla.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.tabla.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.tabla.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.tabla.setAlternatingRowColors(True)
        self.tabla.setShowGrid(False)
        self.tabla.setFrameShape(QFrame.Shape.NoFrame)
        self.tabla.verticalHeader().setVisible(False)
        self.tabla.verticalHeader().setDefaultSectionSize(36)
        encabezado = self.tabla.horizontalHeader()
        encabezado.setHighlightSections(False)
        # El nombre ocupa el espacio sobrante; las demás columnas tienen ancho fijo (sin medir el contenido)
        encabezado.setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        for c in range(1, len(self.COLUMNAS)):
            encabezado.setSectionResizeMode(c, QHeaderView.ResizeMode.Fixed)
        for c in range(1, NUM_DIAS + 1):
            self.tabla.setColumnWidth(c, ANCHO_DIA)
        self.tabla.setColumnWidth(self.COL_TOTAL, ANCHO_TOTAL)
        self.tabla.setColumnWidth(self.COL_META, ANCHO_META)
        self.tabla.setStyleSheet(ESTILO_TABLA)
        self.tabla.viewport().installEventFilter(self)
        self.tabla.itemSelectionChanged.connect(self.al_seleccionar)
        self.tabla.cellClicked.connect(self.al_clic_celda)
        lp.addWidget(self.tabla)

        self.lbl_vacio = QLabel("")
        self.lbl_vacio.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.lbl_vacio.setStyleSheet(f"font-size: 13px; font-weight: bold; color: #777777; padding: 6px; {sin_fondo}")
        lp.addWidget(self.lbl_vacio)
        layout.addWidget(panel, stretch=1)

        layout_raiz.addWidget(contenedor, stretch=1)

        # ==================== TARJETA LATERAL DE DETALLE ====================
        self.panel_detalle = self._crear_panel_detalle()
        layout_raiz.addWidget(self.panel_detalle)
        self.panel_detalle.hide()

    # ==================== PANEL LATERAL ====================
    def _crear_panel_detalle(self):
        sin_fondo = "border: none; background: transparent;"
        panel = QFrame()
        panel.setObjectName("panelDetalleSemana")
        panel.setFixedWidth(300)
        panel.setStyleSheet("QFrame#panelDetalleSemana { background-color: #ffffff; border-radius: 20px; border: none; }")
        layout = QVBoxLayout(panel)
        layout.setContentsMargins(18, 16, 18, 16)
        layout.setSpacing(8)

        fila = QHBoxLayout()
        fila.addStretch()
        cerrar = QPushButton("✕")
        cerrar.setFixedSize(28, 28)
        cerrar.setCursor(Qt.CursorShape.PointingHandCursor)
        cerrar.setStyleSheet("""
            QPushButton { background-color: #f4f6f9; color: #555555; border-radius: 14px; font-weight: bold; border: none; }
            QPushButton:hover { background-color: #e0dede; color: black; }
        """)
        cerrar.clicked.connect(self.cerrar_detalle)
        fila.addWidget(cerrar)
        layout.addLayout(fila)

        def etiqueta(estilo, ajustar=False):
            lbl = QLabel("")
            lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
            lbl.setWordWrap(ajustar)
            lbl.setStyleSheet(f"{estilo} {sin_fondo}")
            layout.addWidget(lbl)
            return lbl

        self.lbl_det_nombre = etiqueta("font-size: 15px; font-weight: bold; color: #163e7a;", True)
        self.lbl_det_cedula = etiqueta("font-size: 12px; color: #777777;")
        self.lbl_det_dep = etiqueta("font-size: 12px; color: #777777;")
        self.lbl_det_total = etiqueta("font-size: 13px; font-weight: bold; color: #2c2c2c;", True)

        self.grafico_detalle = GraficoColumnas(formato_valor=horas_corto, mensaje_vacio="Sin horas esta semana")
        self.grafico_detalle.setFixedHeight(130)
        layout.addWidget(self.grafico_detalle)

        self.lbl_det_dias = QLabel("")
        self.lbl_det_dias.setTextFormat(Qt.TextFormat.RichText)
        self.lbl_det_dias.setWordWrap(True)
        self.lbl_det_dias.setStyleSheet(f"font-size: 12px; color: #444444; {sin_fondo}")
        layout.addWidget(self.lbl_det_dias)
        layout.addStretch()

        self.btn_modificar_horario = crear_boton("Modificar horario", None, ESTILO_BOTON_AZUL, 0, 36)
        self.btn_modificar_horario.setToolTip("Abre el horario de este trabajador para cambiarlo")
        self.btn_modificar_horario.clicked.connect(self.modificar_horario)
        layout.addWidget(self.btn_modificar_horario)
        return panel

    def al_escribir_busqueda(self, texto_escrito):
        if self.accion_lupa is not None:
            self.accion_lupa.setVisible(not texto_escrito)
        self.aplicar_filtros()

    def eventFilter(self, obj, event):
        if obj is self.tabla.viewport() and event.type() == event.Type.MouseButtonPress:
            fila = self.tabla.rowAt(event.pos().y())
            self._fila_presionada = fila
            if (
                0 <= fila < len(self.visibles)
                and self.visibles[fila]["cedula"] == self.cedula_detalle
                and self.panel_detalle.isVisible()
            ):
                self.cerrar_detalle()
                return True
        return super().eventFilter(obj, event)

    def cerrar_detalle(self):
        self.cedula_detalle = None
        self.tabla.clearSelection()
        self.panel_detalle.hide()

    def al_clic_celda(self, fila, _columna):
        if (
            0 <= fila < len(self.visibles)
            and fila == self._fila_presionada
            and self.visibles[fila]["cedula"] == self.cedula_detalle
            and self.panel_detalle.isVisible()
        ):
            self.cerrar_detalle()

    def al_seleccionar(self):
        fila = self.tabla.currentRow()
        if 0 <= fila < len(self.visibles) and self.tabla.selectedItems():
            self.mostrar_detalle(fila)
        else:
            self.cedula_detalle = None
            self.panel_detalle.hide()

    def mostrar_detalle(self, fila):
        datos = self.visibles[fila]
        self.cedula_detalle = datos["cedula"]
        self.lbl_det_nombre.setText(datos["nombre"])
        self.lbl_det_cedula.setText(f"C.I. {formatear_cedula(datos['cedula'])}")
        self.lbl_det_dep.setText(datos["departamento"] or "Sin departamento")
        proporcion = datos["total"] / datos["meta"] if datos["meta"] else 0
        self.lbl_det_total.setText(f"{duracion_texto(datos['total'])} de {duracion_texto(datos['meta'])} ({int(proporcion * 100)} %)")
        self.grafico_detalle.set_datos([(DIAS_CORTOS[i], datos["dias_seg"][i]) for i in range(NUM_DIAS)])
        self.lbl_det_dias.setText("<br>".join(
            f"<b>{DIAS_CORTOS[i]} {(self.lunes + timedelta(days=i)).day}</b> &nbsp;{datos['detalle'][i]}"
            for i in range(NUM_DIAS)))
        self.panel_detalle.show()

    def modificar_horario(self):
        if self.cedula_detalle is None:
            return
        try:
            dialogo = VentanaHorarioLaboral(self.window(), cedula=self.cedula_detalle)
        except Exception as e:
            QMessageBox.critical(self, "Error", f"No se pudo abrir la ventana de horarios:\n{e}")
            return
        dialogo.exec()
        if dialogo.hubo_cambios:
            self.cargar()  # La tarjeta se mantiene abierta con los datos nuevos

    # ==================== NAVEGACIÓN ====================
    def mover_semana(self, delta):
        self.lunes = self.lunes + timedelta(days=7 * delta)
        self.cerrar_detalle()
        self.cargar()

    def ir_a_esta_semana(self):
        self.lunes = None
        self.cerrar_detalle()
        self.cargar()

    def showEvent(self, event):
        super().showEvent(event)
        self.cargar()

    # ==================== DATOS ====================
    def cargar(self):
        try:
            ahora = ahora_servidor()
            self.hoy = ahora.date()
            ahora_td = timedelta(hours=ahora.hour, minutes=ahora.minute, seconds=ahora.second)
            if self.lunes is None:
                self.lunes = lunes_de(self.hoy)
            viernes = self.lunes + timedelta(days=NUM_DIAS - 1)

            trabajadores = cargar_trabajadores_activos()
            general, propios = cargar_horarios()
            registros = {
                (r["cedula_trabajador_fk"], a_fecha(r["fecha"])): (a_timedelta(r["hora_entrada"]), a_timedelta(r["hora_salida"]))
                for r in ejecutar(
                    "SELECT cedula_trabajador_fk, fecha, hora_entrada, hora_salida FROM asistencias WHERE fecha BETWEEN %s AND %s",
                    (self.lunes, viernes))
            }
            color = "COALESCE(i.color, 'gris')" if "color" in columnas_de("incidencias") else "'gris'"
            novedades = ejecutar(f"""
                SELECT n.cedula_trabajador_fk, i.tipo_incidencia AS tipo, {color} AS color, n.fecha_inicio, n.fecha_fin
                FROM novedades_operativas n JOIN incidencias i ON n.id_incidencia_fk = i.id_incidencia
                WHERE n.fecha_inicio <= %s AND (n.fecha_fin IS NULL OR n.fecha_fin >= %s)
            """, (viernes, self.lunes))
        except Exception as e:
            self.lbl_vacio.setText(f"No se pudo leer la información: {e}")
            return

        novedades_por_trabajador = {}
        for n in novedades:
            novedades_por_trabajador.setdefault(n["cedula_trabajador_fk"], []).append(
                (a_fecha(n["fecha_inicio"]), a_fecha(n["fecha_fin"]), n["tipo"], n["color"]))

        self.filas = []
        for t in trabajadores:
            cedula = t["cedula"]
            horario = propios.get(cedula, general)
            celdas, dias_seg, detalle, tips, presentes = [], [], [], [], []
            total = 0

            for i in range(NUM_DIAS):
                fecha = self.lunes + timedelta(days=i)
                entrada, salida = registros.get((cedula, fecha), (None, None))
                segundos = 0
                if entrada is not None:
                    segundos = segundos_trabajados(entrada, salida, ahora_td if fecha == self.hoy else None)
                    estado = estado_asistencia(horario, entrada, fecha, self.hoy, ahora_td)
                    if salida is not None:
                        celda = (horas_corto(segundos), "#333333")
                        desc = f"{hora_12(entrada)} a {hora_12(salida)} · {duracion_texto(segundos)}"
                    elif fecha == self.hoy:
                        celda = ("en curso", "#163e7a")
                        desc = f"Entró a las {hora_12(entrada)} · en curso"
                    else:
                        celda = ("sin salida", "#c77700")
                        desc = f"Entró a las {hora_12(entrada)} · sin salida registrada"
                    desc += f" · <span style='color:{ESTADOS_ASISTENCIA[estado][1]};'>{ESTADOS_ASISTENCIA[estado][0]}</span>"
                else:
                    novedad = next((n for n in novedades_por_trabajador.get(cedula, [])
                                    if n[0] <= fecha and (n[1] is None or n[1] >= fecha)), None)
                    if novedad:
                        texto_tipo = COLORES_TIPO.get(novedad[3], COLORES_TIPO["gris"])[1]
                        celda = (novedad[2][:3] + ".", texto_tipo)
                        desc = f"<span style='color:{texto_tipo};'>{novedad[2]}</span>"
                    else:
                        estado = estado_asistencia(horario, None, fecha, self.hoy, ahora_td)
                        if estado == "no_laborable":
                            celda, desc = ("—", "#aaaaaa"), "No laborable"
                        elif estado == "falta":
                            celda, desc = ("F", "#d32f2f"), "<span style='color:#d32f2f;'>Falta</span>"
                        else:
                            celda, desc = ("", "#333333"), "Pendiente"
                celdas.append(celda)
                dias_seg.append(segundos)
                detalle.append(desc)
                tips.append(f"{DIAS_LARGOS[i].capitalize()}: {re.sub(r'<[^>]+>', '', desc)}")
                presentes.append(entrada is not None)
                total += segundos

            self.filas.append({
                "cedula": cedula, "nombre": t["nombre"], "departamento": t["departamento"],
                "celdas": celdas, "dias_seg": dias_seg, "detalle": detalle, "tips": tips, "presentes": presentes,
                "total": total, "meta": int(horario["horas_semana"] * 3600),
            })

        # Lista de departamentos para el filtro
        actual = self.cmb_departamento.currentData()
        self.cmb_departamento.blockSignals(True)
        self.cmb_departamento.clear()
        self.cmb_departamento.addItem(TEXTO_TODOS, None)
        for d in sorted({f["departamento"] for f in self.filas if f["departamento"]}):
            self.cmb_departamento.addItem(d, d)
        self.cmb_departamento.setCurrentIndex(max(0, self.cmb_departamento.findData(actual)))
        self.cmb_departamento.blockSignals(False)

        self.lbl_semana.setText(texto_semana(self.lunes))
        self.aplicar_filtros()

    # ==================== FILTROS, TABLA Y GRÁFICA ====================
    def aplicar_filtros(self):
        buscado = normalizar(self.txt_buscar.text())
        departamento = self.cmb_departamento.currentData()
        self.visibles = [
            f for f in self.filas
            if (not departamento or f["departamento"] == departamento)
            and (not buscado or buscado in normalizar(f["nombre"]) or buscado.replace(".", "") in str(f["cedula"]))
        ]
        self.tabla.blockSignals(True)
        self.llenar_tabla()
        self.tabla.blockSignals(False)

        # Si el trabajador de la tarjeta lateral sigue en la lista, la tarjeta se mantiene (con datos actualizados)
        fila = next((i for i, f in enumerate(self.visibles) if f["cedula"] == self.cedula_detalle), -1)
        if fila >= 0:
            self.tabla.selectRow(fila)
            self.mostrar_detalle(fila)
        else:
            self.cedula_detalle = None
            self.panel_detalle.hide()
        self.actualizar_grafica()

    def llenar_tabla(self):
        def celda(texto_celda, color=None, negrita=None, tip=None):
            item = QTableWidgetItem(texto_celda)
            item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
            if color:
                item.setForeground(QBrush(QColor(color)))
            if negrita:
                item.setFont(negrita)
            if tip:
                item.setToolTip(tip)
            return item

        self.tabla.setUpdatesEnabled(False)
        self.tabla.clearContents()
        self.tabla.setRowCount(len(self.visibles))
        negrita = QFont()
        negrita.setBold(True)

        for r, datos in enumerate(self.visibles):
            nombre = QTableWidgetItem(datos["nombre"])
            nombre.setFont(negrita)
            self.tabla.setItem(r, 0, nombre)
            for i, (texto_celda, color) in enumerate(datos["celdas"]):
                self.tabla.setItem(r, 1 + i, celda(texto_celda, color, tip=datos["tips"][i]))
            self.tabla.setItem(r, self.COL_TOTAL, celda(duracion_texto(datos["total"]), negrita=negrita))
            self.tabla.setItem(r, self.COL_META, celda(texto_meta(datos["meta"]), "#777777"))

        self.tabla.setUpdatesEnabled(True)
        self.lbl_vacio.setText("" if self.visibles else "No hay trabajadores con esos filtros.")

    def actualizar_grafica(self):
        self.grafico_dias.set_datos([
            (DIAS_CORTOS[i], sum(1 for f in self.visibles if f["presentes"][i])) for i in range(NUM_DIAS)
        ])