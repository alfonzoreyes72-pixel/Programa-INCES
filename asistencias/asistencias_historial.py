import sys
import os
from datetime import timedelta

from PyQt6.QtWidgets import (
    QApplication, QWidget, QVBoxLayout, QHBoxLayout, QFrame, QLineEdit, QPushButton, QLabel, QComboBox,
    QListView, QDateEdit, QTableWidget, QTableWidgetItem, QAbstractItemView, QMessageBox
)
from PyQt6.QtCore import Qt, QDate, QTimer
from PyQt6.QtGui import QBrush, QColor, QIcon

try:
    from .asistencias_comunes import *  # noqa: F401,F403
    from .registro_asistencia import VentanaRegistroAsistencia
except ImportError:
    from asistencias_comunes import *  # noqa: F401,F403
    from registro_asistencia import VentanaRegistroAsistencia

LIMITE = 500
COLUMNAS = ["Fecha", "Trabajador", "Cédula", "Departamento", "Entrada", "Salida", "Horas", "Estado", "Observación"]


class PestanaHistorial(QWidget):
    def __init__(self, parent=None, id_usuario=None):
        super().__init__(parent)
        self.id_usuario = id_usuario
        self.datos_filas = []

        self.setStyleSheet("background: transparent;")
        layout_principal = QVBoxLayout(self)
        layout_principal.setContentsMargins(0, 0, 0, 0)
        layout_principal.setSpacing(0)
        sin_fondo = "border: none; background: transparent;"

        panel = QFrame()
        panel.setObjectName("panelHistorial")
        panel.setStyleSheet("QFrame#panelHistorial { background-color: #ffffff; border-radius: 20px; border: none; }")
        lp = QVBoxLayout(panel)
        lp.setContentsMargins(20, 16, 20, 16)
        lp.setSpacing(12)

        # ---------- Título y contador ----------
        fila_titulo = QHBoxLayout()
        lbl_titulo = QLabel("Historial de asistencias")
        lbl_titulo.setStyleSheet(f"font-size: 18px; font-weight: bold; color: #2c2c2c; {sin_fondo}")
        self.lbl_contador = QLabel("")
        self.lbl_contador.setStyleSheet(f"font-size: 13px; font-weight: bold; color: #777777; {sin_fondo}")
        fila_titulo.addWidget(lbl_titulo)
        fila_titulo.addStretch()
        fila_titulo.addWidget(self.lbl_contador)
        lp.addLayout(fila_titulo)

        # ---------- Filtros ----------
        fila_filtros = QHBoxLayout()
        fila_filtros.setSpacing(10)
        self._imagen_flecha = crear_icono_flecha()
        estilo_fecha = ESTILO_CAMPO.replace("__CLASE__", "QDateEdit").replace("__IMAGEN__", self._imagen_flecha)

        def crear_fecha(valor):
            control = QDateEdit()
            control.setCalendarPopup(True)
            control.setDisplayFormat("dd/MM/yyyy")
            control.setFixedSize(150, 36)
            control.setStyleSheet(estilo_fecha)
            control.calendarWidget().setStyleSheet(ESTILO_CALENDARIO)
            control.setDate(valor)
            return control

        hoy = QDate.currentDate()
        self.date_desde = crear_fecha(QDate(hoy.year(), hoy.month(), 1))
        self.date_hasta = crear_fecha(hoy)
        self.date_desde.dateChanged.connect(lambda: self.cargar())
        self.date_hasta.dateChanged.connect(lambda: self.cargar())

        self.txt_buscar = QLineEdit()
        self.txt_buscar.setPlaceholderText("Buscar por nombre o cédula...")
        self.txt_buscar.setFixedHeight(36)
        self.txt_buscar.setMinimumWidth(180)
        self.txt_buscar.setStyleSheet(ESTILO_BUSCADOR)
        pixmap_lupa = cargar_pixmap_svg(ICONOS["lupa"], 16)
        self.accion_lupa = None
        if pixmap_lupa:
            self.accion_lupa = self.txt_buscar.addAction(QIcon(pixmap_lupa), QLineEdit.ActionPosition.LeadingPosition)
        self.txt_buscar.textChanged.connect(self.al_escribir)

        # Se consulta un instante después de dejar de escribir
        self.temporizador = QTimer(self)
        self.temporizador.setSingleShot(True)
        self.temporizador.setInterval(300)
        self.temporizador.timeout.connect(self.cargar)

        self.cmb_departamento = QComboBox()
        self.cmb_departamento.setView(QListView())
        self.cmb_departamento.setFixedSize(200, 36)
        self.cmb_departamento.setStyleSheet(ESTILO_CAMPO.replace("__CLASE__", "QComboBox").replace("__IMAGEN__", self._imagen_flecha))
        self.cmb_departamento.addItem("Todos los departamentos", None)
        self.cmb_departamento.currentIndexChanged.connect(lambda: self.cargar())

        self.btn_corregir = crear_boton("Corregir", None, ESTILO_BOTON_AZUL, 120)
        self.btn_corregir.setEnabled(False)
        self.btn_corregir.setToolTip("Selecciona un registro para corregirlo")
        self.btn_corregir.clicked.connect(self.corregir)
        self.btn_exportar = crear_boton("Exportar", None, ESTILO_BOTON_SECUNDARIO, 110)
        self.btn_exportar.clicked.connect(self.exportar)

        fila_filtros.addWidget(self._etiquetado("Desde", self.date_desde))
        fila_filtros.addWidget(self._etiquetado("Hasta", self.date_hasta))
        fila_filtros.addWidget(self.txt_buscar, stretch=1)
        fila_filtros.addWidget(self.cmb_departamento)
        fila_filtros.addWidget(self.btn_corregir)
        fila_filtros.addWidget(self.btn_exportar)
        lp.addLayout(fila_filtros)

        # ---------- Tabla ----------
        self.tabla = QTableWidget()
        self.tabla.setColumnCount(len(COLUMNAS))
        self.tabla.setHorizontalHeaderLabels(COLUMNAS)
        self.tabla.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.tabla.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.tabla.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.tabla.setAlternatingRowColors(True)
        self.tabla.setShowGrid(False)
        self.tabla.setWordWrap(False)
        self.tabla.setTextElideMode(Qt.TextElideMode.ElideRight)
        self.tabla.setFrameShape(QFrame.Shape.NoFrame)
        self.tabla.setHorizontalScrollMode(QAbstractItemView.ScrollMode.ScrollPerPixel)
        self.tabla.setVerticalScrollMode(QAbstractItemView.ScrollMode.ScrollPerPixel)
        self.tabla.verticalHeader().setVisible(False)
        self.tabla.verticalHeader().setDefaultSectionSize(34)
        self.tabla.horizontalHeader().setStretchLastSection(True)
        self.tabla.horizontalHeader().setHighlightSections(False)
        self.tabla.setStyleSheet(ESTILO_TABLA)
        self.tabla.itemSelectionChanged.connect(self.al_seleccionar)
        self.tabla.itemDoubleClicked.connect(lambda _: self.corregir())
        lp.addWidget(self.tabla, stretch=1)

        self.lbl_vacio = QLabel("")
        self.lbl_vacio.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.lbl_vacio.setStyleSheet(f"font-size: 13px; font-weight: bold; color: #777777; padding: 6px; {sin_fondo}")
        lp.addWidget(self.lbl_vacio)

        layout_principal.addWidget(panel)

    def _etiquetado(self, etiqueta, control):
        contenedor = QWidget()
        contenedor.setStyleSheet("background: transparent;")
        layout = QVBoxLayout(contenedor)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(2)
        lbl = QLabel(etiqueta)
        lbl.setStyleSheet("font-size: 11px; font-weight: bold; color: #777777; border: none; background: transparent;")
        layout.addWidget(lbl)
        layout.addWidget(control)
        return contenedor

    def showEvent(self, event):
        super().showEvent(event)
        self.cargar_departamentos()
        self.cargar()

    def al_escribir(self, texto_escrito):
        if self.accion_lupa is not None:
            self.accion_lupa.setVisible(not texto_escrito)
        self.temporizador.start()

    # ==================== DATOS ====================
    def cargar_departamentos(self):
        actual = self.cmb_departamento.currentData()
        filas = ejecutar_seguro("SELECT id_departamento, nombre_departamento FROM departamentos ORDER BY nombre_departamento")
        self.cmb_departamento.blockSignals(True)
        self.cmb_departamento.clear()
        self.cmb_departamento.addItem("Todos los departamentos", None)
        for f in filas:
            self.cmb_departamento.addItem(f["nombre_departamento"], f["id_departamento"])
        self.cmb_departamento.setCurrentIndex(max(0, self.cmb_departamento.findData(actual)))
        self.cmb_departamento.blockSignals(False)

    def cargar(self):
        desde = self.date_desde.date().toPyDate()
        hasta = self.date_hasta.date().toPyDate()
        if desde > hasta:
            self.lbl_vacio.setText("La fecha «Desde» no puede ser posterior a «Hasta».")
            self.tabla.setRowCount(0)
            self.lbl_contador.setText("")
            return

        try:
            ahora = ahora_servidor()
            hoy = ahora.date()
            ahora_td = timedelta(hours=ahora.hour, minutes=ahora.minute, seconds=ahora.second)
            general, propios = cargar_horarios()
            observacion = "a.observacion" if "observacion" in columnas_de("asistencias") else "NULL"

            sql = f"""
                SELECT a.id_asistencia, a.fecha, a.hora_entrada, a.hora_salida, {observacion} AS observacion,
                       t.cedula_trabajador, CONCAT(t.nombres, ' ', t.apellidos) AS trabajador, d.nombre_departamento
                FROM asistencias a
                JOIN trabajadores t ON a.cedula_trabajador_fk = t.cedula_trabajador
                LEFT JOIN departamentos d ON t.id_departamento_fk = d.id_departamento
                WHERE a.fecha BETWEEN %s AND %s
            """
            params = [desde, hasta]
            id_departamento = self.cmb_departamento.currentData()
            if id_departamento is not None:
                sql += " AND t.id_departamento_fk = %s"
                params.append(id_departamento)
            buscado = self.txt_buscar.text().strip()
            if buscado:
                sql += (" AND (t.nombres LIKE %s OR t.apellidos LIKE %s OR CONCAT(t.nombres, ' ', t.apellidos) LIKE %s"
                        " OR CAST(t.cedula_trabajador AS CHAR) LIKE %s)")
                params += [f"%{buscado}%"] * 3 + [f"%{buscado.replace('.', '')}%"]
            sql += f" ORDER BY a.fecha DESC, t.apellidos, t.nombres LIMIT {LIMITE + 1}"
            filas = ejecutar(sql, params)
        except Exception as e:
            self.lbl_vacio.setText(f"No se pudo leer el historial: {e}")
            return

        excede = len(filas) > LIMITE
        filas = filas[:LIMITE]

        self.datos_filas = []
        for r in filas:
            fecha = a_fecha(r["fecha"])
            entrada, salida = a_timedelta(r["hora_entrada"]), a_timedelta(r["hora_salida"])
            horario = propios.get(r["cedula_trabajador"], general)
            estado = estado_asistencia(horario, entrada, fecha, hoy, ahora_td)
            if salida is None and fecha < hoy:
                estado = "sin_salida"
            segundos = segundos_trabajados(entrada, salida, ahora_td if fecha == hoy else None)
            horas = duracion_texto(segundos) if entrada is not None else ""
            if salida is None and fecha == hoy:
                horas += " (en curso)"
            self.datos_filas.append({
                "id_asistencia": r["id_asistencia"], "cedula": r["cedula_trabajador"], "trabajador": texto(r["trabajador"]),
                "fecha": fecha, "entrada": entrada, "salida": salida, "observacion": texto(r["observacion"]),
                "textos": [
                    fecha_texto(fecha), texto(r["trabajador"]), formatear_cedula(r["cedula_trabajador"]),
                    texto(r["nombre_departamento"]), hora_12(entrada), hora_12(salida) or "—", horas,
                    "● " + ESTADOS_ASISTENCIA[estado][0], texto(r["observacion"]),
                ],
                "color_estado": ESTADOS_ASISTENCIA[estado][1],
            })
        self.llenar_tabla()

        total = len(self.datos_filas)
        self.lbl_contador.setText(f"{total}{'+' if excede else ''} registro" + ("" if total == 1 else "s"))
        if excede:
            self.lbl_vacio.setText(f"Mostrando los primeros {LIMITE}. Acota las fechas o usa los filtros para ver los demás.")
        else:
            self.lbl_vacio.setText("" if total else "No hay asistencias registradas con esos filtros.")

    def llenar_tabla(self):
        self.tabla.setUpdatesEnabled(False)
        self.tabla.clearContents()
        self.tabla.setRowCount(len(self.datos_filas))
        for r, datos in enumerate(self.datos_filas):
            for c, contenido in enumerate(datos["textos"]):
                item = QTableWidgetItem(contenido)
                if c == 7:
                    item.setForeground(QBrush(QColor(datos["color_estado"])))
                self.tabla.setItem(r, c, item)
        self.tabla.resizeColumnsToContents()
        for c in range(len(COLUMNAS)):
            self.tabla.setColumnWidth(c, max(80, min(self.tabla.columnWidth(c) + 14, 280)))
        self.tabla.setUpdatesEnabled(True)
        self.btn_corregir.setEnabled(False)

    # ==================== ACCIONES ====================
    def al_seleccionar(self):
        self.btn_corregir.setEnabled(0 <= self.tabla.currentRow() < len(self.datos_filas) and bool(self.tabla.selectedItems()))

    def corregir(self):
        fila = self.tabla.currentRow()
        if not (0 <= fila < len(self.datos_filas)):
            return
        try:
            dialogo = VentanaRegistroAsistencia(self.window(), self.id_usuario, datos=self.datos_filas[fila])
        except Exception as e:
            QMessageBox.critical(self, "Error", f"No se pudo abrir la ventana de corrección:\n{e}")
            return
        if dialogo.exec():
            self.cargar()

    def exportar(self):
        QMessageBox.information(
            self, "Exportar",
            "El reporte de asistencias, en PDF o Excel, se genera desde la ventana de Reportes."
        )