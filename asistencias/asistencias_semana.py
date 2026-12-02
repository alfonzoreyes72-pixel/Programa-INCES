import sys
import os
import re
from datetime import timedelta

from PyQt6.QtWidgets import (
    QApplication, QWidget, QVBoxLayout, QHBoxLayout, QFrame, QLineEdit, QPushButton, QLabel, QComboBox,
    QListView, QTableWidget, QTableWidgetItem, QAbstractItemView, QProgressBar, QMessageBox
)
from PyQt6.QtCore import Qt
from PyQt6.QtGui import QBrush, QColor, QFont

try:
    from .asistencias_comunes import *  # noqa: F401,F403
    from .grafico_barras import GraficoBarras, GraficoColumnas
except ImportError:
    from asistencias_comunes import *  # noqa: F401,F403
    from grafico_barras import GraficoBarras, GraficoColumnas


def texto_semana(lunes):
    domingo = lunes + timedelta(days=6)
    if lunes.month == domingo.month:
        return f"Semana del {lunes.day} al {domingo.day} {MESES[domingo.month - 1]} {domingo.year}"
    return f"Semana del {lunes.day} {MESES[lunes.month - 1]} al {domingo.day} {MESES[domingo.month - 1]} {domingo.year}"


def color_avance(proporcion):
    return "#1b8a4b" if proporcion >= 1 else ("#163e7a" if proporcion >= 0.75 else "#c77700")


def horas_texto_largo(segundos):
    segundos = max(0, int(segundos))
    return f"{segundos // 3600} h {(segundos % 3600) // 60:02d} min"


class PestanaSemana(QWidget):
    COLUMNAS = ["Trabajador"] + DIAS_CORTOS + ["Total", "Meta", "Avance"]

    def __init__(self, parent=None):
        super().__init__(parent)
        self.lunes = None
        self.hoy = None
        self.filas = []        # Una por trabajador, ya calculada
        self.visibles = []     # Las que se muestran según los filtros

        self.setStyleSheet("background: transparent;")
        layout_raiz = QHBoxLayout(self)
        layout_raiz.setContentsMargins(0, 0, 0, 0)
        layout_raiz.setSpacing(12)
        sin_fondo = "border: none; background: transparent;"

        contenedor = QWidget()
        contenedor.setStyleSheet("background: transparent;")
        layout = QVBoxLayout(contenedor)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(12)

        # ==================== BARRA DE SEMANA Y FILTROS ====================
        barra = QFrame()
        barra.setObjectName("barraSemana")
        barra.setStyleSheet("QFrame#barraSemana { background-color: #ffffff; border-radius: 20px; border: none; }")
        lb = QHBoxLayout(barra)
        lb.setContentsMargins(16, 10, 16, 10)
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
        self.lbl_semana.setMinimumWidth(240)
        self.lbl_semana.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.lbl_semana.setStyleSheet(f"font-size: 14px; font-weight: bold; color: #2c2c2c; {sin_fondo}")
        self.btn_siguiente = QPushButton("›")
        self.btn_siguiente.setFixedSize(32, 32)
        self.btn_siguiente.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_siguiente.setStyleSheet(estilo_flecha)
        self.btn_siguiente.clicked.connect(lambda: self.mover_semana(1))
        self.btn_hoy = crear_boton("Esta semana", None, ESTILO_BOTON_SECUNDARIO, 120, 32)
        self.btn_hoy.clicked.connect(self.ir_a_esta_semana)

        self.txt_buscar = QLineEdit()
        self.txt_buscar.setPlaceholderText("Buscar trabajador...")
        self.txt_buscar.setFixedHeight(32)
        self.txt_buscar.setMinimumWidth(150)
        self.txt_buscar.setStyleSheet(ESTILO_BUSCADOR)
        self.txt_buscar.textChanged.connect(lambda: self.aplicar_filtros())
        self._imagen_flecha = crear_icono_flecha()
        self.cmb_departamento = QComboBox()
        self.cmb_departamento.setView(QListView())
        self.cmb_departamento.setFixedSize(190, 32)
        self.cmb_departamento.setStyleSheet(ESTILO_CAMPO.replace("__CLASE__", "QComboBox").replace("__IMAGEN__", self._imagen_flecha))
        self.cmb_departamento.addItem("Todos los departamentos", None)
        self.cmb_departamento.currentIndexChanged.connect(lambda: self.aplicar_filtros())
        self.btn_exportar = crear_boton("Exportar", None, ESTILO_BOTON_SECUNDARIO, 110, 32)
        self.btn_exportar.clicked.connect(self.exportar)

        lb.addWidget(self.btn_anterior)
        lb.addWidget(self.lbl_semana)
        lb.addWidget(self.btn_siguiente)
        lb.addWidget(self.btn_hoy)
        lb.addStretch()
        lb.addWidget(self.txt_buscar)
        lb.addWidget(self.cmb_departamento)
        lb.addWidget(self.btn_exportar)
        layout.addWidget(barra)

        # ==================== GRÁFICAS ====================
        fila_graficas = QHBoxLayout()
        fila_graficas.setSpacing(12)

        def tarjeta(titulo, nombre):
            frame = QFrame()
            frame.setObjectName(nombre)
            frame.setStyleSheet(f"QFrame#{nombre} {{ background-color: #ffffff; border-radius: 20px; border: none; }}")
            lt = QVBoxLayout(frame)
            lt.setContentsMargins(18, 12, 18, 12)
            lt.setSpacing(6)
            lbl = QLabel(titulo)
            lbl.setStyleSheet(f"font-size: 13px; font-weight: bold; color: #2c2c2c; {sin_fondo}")
            lt.addWidget(lbl)
            return frame, lt

        tarjeta_horas, lt_horas = tarjeta("Horas trabajadas por persona (las 8 con más horas)", "tarjetaHoras")
        self.grafico_horas = GraficoBarras(mensaje_vacio="Todavía no hay horas registradas esta semana")
        lt_horas.addWidget(self.grafico_horas)
        lt_horas.addStretch()
        tarjeta_dias, lt_dias = tarjeta("Presentes por día", "tarjetaDias")
        self.grafico_dias = GraficoColumnas(mensaje_vacio="Sin asistencias esta semana")
        lt_dias.addWidget(self.grafico_dias, stretch=1)
        tarjeta_horas.setMinimumHeight(190)
        tarjeta_horas.setMaximumHeight(250)
        tarjeta_dias.setMaximumHeight(250)
        fila_graficas.addWidget(tarjeta_horas, stretch=3)
        fila_graficas.addWidget(tarjeta_dias, stretch=2)
        layout.addLayout(fila_graficas)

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
        self.tabla.horizontalHeader().setStretchLastSection(False)
        self.tabla.horizontalHeader().setHighlightSections(False)
        self.tabla.setStyleSheet(ESTILO_TABLA)
        self.tabla.itemSelectionChanged.connect(self.al_seleccionar)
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
        panel.setFixedWidth(310)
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

        self.lbl_det_nombre = QLabel("")
        self.lbl_det_nombre.setWordWrap(True)
        self.lbl_det_nombre.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.lbl_det_nombre.setStyleSheet(f"font-size: 15px; font-weight: bold; color: #163e7a; {sin_fondo}")
        self.lbl_det_dep = QLabel("")
        self.lbl_det_dep.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.lbl_det_dep.setStyleSheet(f"font-size: 12px; color: #777777; {sin_fondo}")
        self.lbl_det_total = QLabel("")
        self.lbl_det_total.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.lbl_det_total.setStyleSheet(f"font-size: 13px; font-weight: bold; color: #2c2c2c; {sin_fondo}")
        layout.addWidget(self.lbl_det_nombre)
        layout.addWidget(self.lbl_det_dep)
        layout.addWidget(self.lbl_det_total)

        self.grafico_detalle = GraficoColumnas(formato_valor=horas_corto, mensaje_vacio="Sin horas esta semana")
        self.grafico_detalle.setFixedHeight(130)
        layout.addWidget(self.grafico_detalle)

        self.lbl_det_dias = QLabel("")
        self.lbl_det_dias.setTextFormat(Qt.TextFormat.RichText)
        self.lbl_det_dias.setWordWrap(True)
        self.lbl_det_dias.setStyleSheet(f"font-size: 12px; color: #444444; {sin_fondo}")
        layout.addWidget(self.lbl_det_dias)
        layout.addStretch()
        return panel

    def cerrar_detalle(self):
        self.tabla.clearSelection()
        self.panel_detalle.hide()

    def al_seleccionar(self):
        fila = self.tabla.currentRow()
        if fila < 0 or fila >= len(self.visibles) or not self.tabla.selectedItems():
            self.panel_detalle.hide()
            return
        datos = self.visibles[fila]
        self.lbl_det_nombre.setText(datos["nombre"])
        self.lbl_det_dep.setText(datos["departamento"] or "Sin departamento")
        proporcion = datos["total"] / datos["meta"] if datos["meta"] else 0
        self.lbl_det_total.setText(
            f"{horas_texto_largo(datos['total'])} de {horas_texto_largo(datos['meta'])} ({int(proporcion * 100)} %)")
        self.grafico_detalle.set_datos([(DIAS_CORTOS[i], datos["dias_seg"][i]) for i in range(7)])

        lineas = []
        for i in range(7):
            fecha = self.lunes + timedelta(days=i)
            lineas.append(f"<b>{DIAS_CORTOS[i]} {fecha.day}</b> &nbsp;{datos['detalle'][i]}")
        self.lbl_det_dias.setText("<br>".join(lineas))
        self.panel_detalle.show()

    # ==================== NAVEGACIÓN ====================
    def mover_semana(self, delta):
        self.lunes = self.lunes + timedelta(days=7 * delta)
        self.cerrar_detalle()
        self.cargar()

    def ir_a_esta_semana(self):
        self.lunes = None
        self.cerrar_detalle()
        self.cargar()

    def exportar(self):
        QMessageBox.information(
            self, "Exportar",
            "El reporte de asistencias, en PDF o Excel, se genera desde la ventana de Reportes."
        )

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
            domingo = self.lunes + timedelta(days=6)

            trabajadores = cargar_trabajadores_activos()
            general, propios = cargar_horarios()
            registros = {
                (r["cedula_trabajador_fk"], a_fecha(r["fecha"])): (a_timedelta(r["hora_entrada"]), a_timedelta(r["hora_salida"]))
                for r in ejecutar(
                    "SELECT cedula_trabajador_fk, fecha, hora_entrada, hora_salida FROM asistencias WHERE fecha BETWEEN %s AND %s",
                    (self.lunes, domingo))
            }
            color = "COALESCE(i.color, 'gris')" if "color" in columnas_de("incidencias") else "'gris'"
            novedades = ejecutar(f"""
                SELECT n.cedula_trabajador_fk, i.tipo_incidencia AS tipo, {color} AS color, n.fecha_inicio, n.fecha_fin
                FROM novedades_operativas n JOIN incidencias i ON n.id_incidencia_fk = i.id_incidencia
                WHERE n.fecha_inicio <= %s AND (n.fecha_fin IS NULL OR n.fecha_fin >= %s)
            """, (domingo, self.lunes))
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
            celdas, dias_seg, detalle, presentes = [], [], [], []
            total = 0

            for i in range(7):
                fecha = self.lunes + timedelta(days=i)
                entrada, salida = registros.get((cedula, fecha), (None, None))
                novedad = next((n for n in novedades_por_trabajador.get(cedula, [])
                                if n[0] <= fecha and (n[1] is None or n[1] >= fecha)), None)
                segundos = 0
                if entrada is not None:
                    segundos = segundos_trabajados(entrada, salida, ahora_td if fecha == self.hoy else None)
                    if salida is not None:
                        celda = (horas_corto(segundos), "#333333")
                        desc = f"{hora_12(entrada)} a {hora_12(salida)} · {horas_texto_largo(segundos)}"
                    elif fecha == self.hoy:
                        celda = ("en curso", "#163e7a")
                        desc = f"Entró a las {hora_12(entrada)} · en curso"
                    else:
                        celda = ("sin salida", "#c77700")
                        desc = f"Entró a las {hora_12(entrada)} · sin salida registrada"
                    estado = estado_asistencia(horario, entrada, fecha, self.hoy, ahora_td)
                    desc += f" · <span style='color:{ESTADOS_ASISTENCIA[estado][1]};'>{ESTADOS_ASISTENCIA[estado][0]}</span>"
                elif novedad:
                    fondo, texto_tipo = COLORES_TIPO.get(novedad[3], COLORES_TIPO["gris"])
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
                    if estado == "no_laborable":
                        celda = ("—", "#aaaaaa")
                celdas.append(celda)
                dias_seg.append(segundos)
                detalle.append(desc)
                presentes.append(entrada is not None)
                total += segundos

            self.filas.append({
                "cedula": cedula, "nombre": t["nombre"], "departamento": t["departamento"],
                "celdas": celdas, "dias_seg": dias_seg, "detalle": detalle, "presentes": presentes,
                "total": total, "meta": int(horario["horas_semana"] * 3600),
            })

        # Lista de departamentos para el filtro
        actual = self.cmb_departamento.currentData()
        self.cmb_departamento.blockSignals(True)
        self.cmb_departamento.clear()
        self.cmb_departamento.addItem("Todos los departamentos", None)
        for d in sorted({f["departamento"] for f in self.filas if f["departamento"]}):
            self.cmb_departamento.addItem(d, d)
        self.cmb_departamento.setCurrentIndex(max(0, self.cmb_departamento.findData(actual)))
        self.cmb_departamento.blockSignals(False)

        self.lbl_semana.setText(texto_semana(self.lunes))
        self.aplicar_filtros()

    # ==================== FILTROS, TABLA Y GRÁFICAS ====================
    def aplicar_filtros(self):
        buscado = normalizar(self.txt_buscar.text())
        departamento = self.cmb_departamento.currentData()
        self.visibles = [
            f for f in self.filas
            if (not departamento or f["departamento"] == departamento)
            and (not buscado or buscado in normalizar(f["nombre"]) or buscado.replace(".", "") in str(f["cedula"]))
        ]
        self.llenar_tabla()
        self.actualizar_graficas()

    def llenar_tabla(self):
        self.tabla.setUpdatesEnabled(False)
        self.tabla.clearContents()
        self.tabla.setRowCount(len(self.visibles))
        negrita = QFont()
        negrita.setBold(True)

        for r, datos in enumerate(self.visibles):
            item = QTableWidgetItem(datos["nombre"])
            item.setFont(negrita)
            self.tabla.setItem(r, 0, item)
            for i, (texto_celda, color) in enumerate(datos["celdas"]):
                celda = QTableWidgetItem(texto_celda)
                celda.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
                celda.setForeground(QBrush(QColor(color)))
                celda.setToolTip(DIAS_LARGOS[i].capitalize() + ": " + re.sub(r"<[^>]+>", "", datos["detalle"][i]))
                self.tabla.setItem(r, 1 + i, celda)

            total = QTableWidgetItem(horas_texto_largo(datos["total"]))
            total.setFont(negrita)
            total.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
            self.tabla.setItem(r, 8, total)
            minutos_meta = (datos["meta"] % 3600) // 60
            meta = QTableWidgetItem(f"{datos['meta'] // 3600} h" + (f" {minutos_meta:02d} min" if minutos_meta else ""))
            meta.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
            meta.setForeground(QBrush(QColor("#777777")))
            self.tabla.setItem(r, 9, meta)

            proporcion = datos["total"] / datos["meta"] if datos["meta"] else 0
            barra = QProgressBar()
            barra.setRange(0, 100)
            barra.setValue(min(100, int(proporcion * 100)))
            barra.setFormat(f"{int(proporcion * 100)} %")
            barra.setAlignment(Qt.AlignmentFlag.AlignCenter)
            barra.setFixedHeight(16)
            barra.setStyleSheet(f"""
                QProgressBar {{ border: none; background-color: #e9edf2; border-radius: 8px; font-size: 10px; color: #333333; margin: 0px 8px; }}
                QProgressBar::chunk {{ background-color: {color_avance(proporcion)}; border-radius: 8px; }}
            """)
            self.tabla.setCellWidget(r, 10, barra)

        self.tabla.resizeColumnsToContents()
        self.tabla.setColumnWidth(0, max(170, min(self.tabla.columnWidth(0), 260)))
        for c in range(1, 8):
            self.tabla.setColumnWidth(c, 62)
        self.tabla.setColumnWidth(8, 100)
        self.tabla.setColumnWidth(9, 80)
        self.tabla.setColumnWidth(10, 150)
        self.tabla.setUpdatesEnabled(True)
        self.lbl_vacio.setText("" if self.visibles else "No hay trabajadores con esos filtros.")

    def actualizar_graficas(self):
        con_horas = sorted((f for f in self.visibles if f["total"] > 0), key=lambda f: -f["total"])[:8]
        self.grafico_horas.set_datos([(f["nombre"], f["total"], f["meta"]) for f in con_horas])
        self.grafico_dias.set_datos([
            (DIAS_CORTOS[i], sum(1 for f in self.visibles if f["presentes"][i])) for i in range(7)
        ])