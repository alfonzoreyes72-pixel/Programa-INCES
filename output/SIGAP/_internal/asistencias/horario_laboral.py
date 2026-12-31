import sys
import os
from datetime import timedelta

from PyQt6.QtWidgets import (
    QApplication, QDialog, QVBoxLayout, QHBoxLayout, QGridLayout, QFormLayout, QFrame, QLineEdit, QPushButton,
    QLabel, QTimeEdit, QSpinBox, QCheckBox, QCompleter, QMessageBox
)
from PyQt6.QtCore import Qt, QTime, QStringListModel
from PyQt6.QtGui import QPalette, QColor

try:
    from .asistencias_comunes import (
        ESTILO_VENTANA_MODAL, ESTILO_BOTON_CANCELAR, ESTILO_BOTON_GUARDAR, ESTILO_BOTON_FILA_AZUL, DIAS_LARGOS, NUM_DIAS,
        crear_icono_flecha, cargar_trabajadores_activos, cargar_horarios, horario_de_defecto, horario_del_dia,
        horas_por_dia_texto, escribir, preparar_base_de_datos, normalizar, hora_sql
    )
except ImportError:
    from asistencias_comunes import (
        ESTILO_VENTANA_MODAL, ESTILO_BOTON_CANCELAR, ESTILO_BOTON_GUARDAR, ESTILO_BOTON_FILA_AZUL, DIAS_LARGOS, NUM_DIAS,
        crear_icono_flecha, cargar_trabajadores_activos, cargar_horarios, horario_de_defecto, horario_del_dia,
        horas_por_dia_texto, escribir, preparar_base_de_datos, normalizar, hora_sql
    )

TEXTO_GENERAL = "Horario general (todos los que no tienen uno propio)"

ESTILO_DIA = """
    QPushButton {
        background-color: #ffffff; color: #777777; border: 1.5px solid #c9d0dc;
        border-radius: 15px; font-size: 12px; font-weight: bold;
    }
    QPushButton:hover { border: 1.5px solid #163e7a; }
    QPushButton:checked { background-color: #e6f0ff; color: #163e7a; border: 1.5px solid #163e7a; }
    QPushButton:disabled { color: #bbbbbb; background-color: #f0f0f0; border: 1.5px solid #e0e0e0; }
"""
ESTILO_ENCABEZADO = "font-size: 11px; font-weight: bold; color: #777777; background: transparent;"


def paleta_clara():
    p = QPalette()
    p.setColor(QPalette.ColorRole.Window, QColor("#bfbdbe"))
    p.setColor(QPalette.ColorRole.WindowText, QColor("#333333"))
    p.setColor(QPalette.ColorRole.Base, QColor("#ffffff"))
    p.setColor(QPalette.ColorRole.AlternateBase, QColor("#f4f6f9"))
    p.setColor(QPalette.ColorRole.Text, QColor("#333333"))
    p.setColor(QPalette.ColorRole.Button, QColor("#ffffff"))
    p.setColor(QPalette.ColorRole.ButtonText, QColor("#333333"))
    p.setColor(QPalette.ColorRole.Highlight, QColor("#e6f0ff"))
    p.setColor(QPalette.ColorRole.HighlightedText, QColor("#0833a2"))
    p.setColor(QPalette.ColorRole.PlaceholderText, QColor("#999999"))
    return p


def a_qtime(td):
    segundos = int(td.total_seconds()) % 86400
    return QTime(segundos // 3600, (segundos % 3600) // 60)


def de_qtime(t):
    return timedelta(hours=t.hour(), minutes=t.minute())


def texto_horas(horas):
    """8 -> '8 h'; 7.5 -> '7 h 30 min'"""
    minutos = round(horas * 60)
    return f"{minutos // 60} h" + (f" {minutos % 60:02d} min" if minutos % 60 else "")


class VentanaHorarioLaboral(QDialog):
    """
    Ventana modal para ajustar el horario general o el de un trabajador: los días que trabaja (de lunes a viernes),
    la hora de entrada y de salida de CADA día, y la tolerancia de entrada.
    La meta semanal no se escribe: se calcula sumando las horas de los días que trabaja.

    Si se da 'cedula', la ventana se abre con el horario de ese trabajador ya cargado y listo para modificar.
    """

    def __init__(self, parent=None, modo_prueba=False, cedula=None):
        super().__init__(parent)

        # En modo prueba la ventana funciona completa pero NO escribe en la base de datos
        self.modo_prueba = modo_prueba
        self.hubo_cambios = False
        self.cedula_actual = None      # None = horario general
        self.seleccion_valida = True

        if not modo_prueba:
            preparar_base_de_datos()
        self.trabajadores = [] if modo_prueba else cargar_trabajadores_activos()
        self.general, self.propios = (horario_de_defecto(), {}) if modo_prueba else cargar_horarios()
        self.opciones = {}  # texto normalizado -> cédula (None = general)

        self.setWindowTitle("Horarios laborales" + (" (modo prueba)" if modo_prueba else ""))
        self.setFixedSize(560, 690)
        self.setPalette(paleta_clara())
        self.setStyleSheet(ESTILO_VENTANA_MODAL.replace("__FLECHA__", crear_icono_flecha()))

        layout_principal = QVBoxLayout(self)
        layout_principal.setContentsMargins(20, 20, 20, 20)
        layout_principal.setSpacing(15)

        lbl_titulo = QLabel("Horarios laborales")
        lbl_titulo.setStyleSheet("font-size: 18px; font-weight: bold; color: #2c2c2c; background: transparent;")
        layout_principal.addWidget(lbl_titulo)

        card = QFrame()
        card.setObjectName("cardContenedor")
        card.setStyleSheet("QFrame#cardContenedor { background-color: #ffffff; border-radius: 15px; }")
        layout_card = QVBoxLayout(card)
        layout_card.setContentsMargins(20, 16, 20, 16)
        layout_card.setSpacing(10)

        # ---------- A quién se aplica ----------
        layout_card.addWidget(QLabel("Aplicar a:"))
        self.txt_seleccion = QLineEdit()
        self.txt_seleccion.setFixedHeight(36)
        self.txt_seleccion.setPlaceholderText("Escribe el nombre o la cédula del trabajador")
        self.completador = QCompleter([], self)
        self.completador.setCaseSensitivity(Qt.CaseSensitivity.CaseInsensitive)
        self.completador.setFilterMode(Qt.MatchFlag.MatchContains)
        self.completador.popup().setStyleSheet("""
            QListView { background-color: #ffffff; color: #333333; border: 1px solid #dcdcdc; outline: none;
                        font-size: 13px; selection-background-color: #e6f0ff; selection-color: #0833a2; }
            QListView::item { min-height: 28px; padding-left: 8px; }
        """)
        self.txt_seleccion.setCompleter(self.completador)
        self.completador.activated.connect(self.al_elegir)
        self.txt_seleccion.editingFinished.connect(lambda: self.al_elegir(self.txt_seleccion.text()))
        layout_card.addWidget(self.txt_seleccion)

        self.lbl_aviso = QLabel("")
        self.lbl_aviso.setWordWrap(True)
        self.lbl_aviso.setStyleSheet("font-size: 11px; font-weight: normal; color: #777777; background: transparent;")
        layout_card.addWidget(self.lbl_aviso)

        self.chk_general = QCheckBox("Usar el horario general")
        self.chk_general.setCursor(Qt.CursorShape.PointingHandCursor)
        self.chk_general.toggled.connect(self.actualizar_estado_campos)
        layout_card.addWidget(self.chk_general)

        # ---------- Días y horas ----------
        layout_card.addWidget(QLabel("Días que trabaja y sus horas:"))

        def crear_hora():
            control = QTimeEdit()
            control.setDisplayFormat("hh:mm AP")
            control.setFixedSize(130, 34)
            control.timeChanged.connect(self.actualizar_resumen)
            return control

        # Atajo: poner las mismas horas en todos los días de un solo paso
        fila_todos = QHBoxLayout()
        fila_todos.setSpacing(8)
        lbl_todos = QLabel("Todos los días:")
        lbl_todos.setStyleSheet("font-size: 12px; font-weight: bold; color: #555555; background: transparent;")
        lbl_todos.setFixedWidth(96)
        self.time_todos_entrada = crear_hora()
        self.time_todos_salida = crear_hora()
        self.btn_aplicar = QPushButton("Aplicar")
        self.btn_aplicar.setFixedSize(80, 30)
        self.btn_aplicar.setAutoDefault(False)
        self.btn_aplicar.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_aplicar.setStyleSheet(ESTILO_BOTON_FILA_AZUL)
        self.btn_aplicar.setToolTip("Copia estas horas a todos los días")
        self.btn_aplicar.clicked.connect(self.aplicar_a_todos)
        fila_todos.addWidget(lbl_todos)
        fila_todos.addWidget(self.time_todos_entrada)
        fila_todos.addWidget(self.time_todos_salida)
        fila_todos.addWidget(self.btn_aplicar)
        fila_todos.addStretch()
        layout_card.addLayout(fila_todos)

        # Una fila por día: botón (marcado = trabaja ese día), entrada, salida y horas de la jornada
        grid = QGridLayout()
        grid.setHorizontalSpacing(8)
        grid.setVerticalSpacing(6)
        for columna, titulo in ((0, "Día"), (1, "Entrada"), (2, "Salida"), (3, "Jornada")):
            encabezado = QLabel(titulo)
            encabezado.setStyleSheet(ESTILO_ENCABEZADO)
            grid.addWidget(encabezado, 0, columna)
        self.botones_dias, self.edits_entrada, self.edits_salida, self.lbls_horas = [], [], [], []
        for i in range(NUM_DIAS):
            boton = QPushButton(DIAS_LARGOS[i].capitalize())
            boton.setCheckable(True)
            boton.setFixedSize(82, 30)
            boton.setAutoDefault(False)
            boton.setCursor(Qt.CursorShape.PointingHandCursor)
            boton.setStyleSheet(ESTILO_DIA)
            boton.toggled.connect(self.actualizar_estado_campos)
            entrada, salida = crear_hora(), crear_hora()
            lbl_horas = QLabel("—")
            lbl_horas.setStyleSheet("font-size: 12px; font-weight: bold; color: #777777; background: transparent;")
            self.botones_dias.append(boton)
            self.edits_entrada.append(entrada)
            self.edits_salida.append(salida)
            self.lbls_horas.append(lbl_horas)
            grid.addWidget(boton, i + 1, 0)
            grid.addWidget(entrada, i + 1, 1)
            grid.addWidget(salida, i + 1, 2)
            grid.addWidget(lbl_horas, i + 1, 3)
        grid.setColumnStretch(4, 1)
        layout_card.addLayout(grid)

        form = QFormLayout()
        form.setContentsMargins(0, 4, 0, 0)
        form.setLabelAlignment(Qt.AlignmentFlag.AlignLeft)
        self.spin_tolerancia = QSpinBox()
        self.spin_tolerancia.setRange(0, 120)
        self.spin_tolerancia.setSuffix(" min")
        self.spin_tolerancia.setFixedHeight(36)
        form.addRow("Tolerancia de entrada:", self.spin_tolerancia)
        layout_card.addLayout(form)

        self.lbl_resumen = QLabel("")
        self.lbl_resumen.setWordWrap(True)
        self.lbl_resumen.setStyleSheet("font-size: 12px; font-weight: bold; color: #163e7a; background: transparent;")
        layout_card.addWidget(self.lbl_resumen)

        layout_card.addStretch()
        layout_principal.addWidget(card)

        # ---------- Botones ----------
        fila_botones = QHBoxLayout()
        fila_botones.addStretch()
        self.btn_cerrar = QPushButton("Cerrar")
        self.btn_cerrar.setFixedSize(100, 36)
        self.btn_cerrar.setAutoDefault(False)
        self.btn_cerrar.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_cerrar.setStyleSheet(ESTILO_BOTON_CANCELAR)
        self.btn_cerrar.clicked.connect(self.accept)
        self.btn_guardar = QPushButton("Guardar")
        self.btn_guardar.setFixedSize(110, 36)
        self.btn_guardar.setAutoDefault(False)
        self.btn_guardar.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_guardar.setStyleSheet(ESTILO_BOTON_GUARDAR)
        self.btn_guardar.clicked.connect(self.guardar)
        fila_botones.addWidget(self.btn_cerrar)
        fila_botones.addWidget(self.btn_guardar)
        layout_principal.addLayout(fila_botones)

        self.refrescar_lista()
        self.txt_seleccion.setText(TEXTO_GENERAL)
        self.cargar_horario(None)
        if cedula is not None:
            self.abrir_para(cedula)

    def abrir_para(self, cedula):
        """Deja cargado el horario de un trabajador; si usaba el general, queda listo para darle uno propio"""
        trabajador = next((t for t in self.trabajadores if t["cedula"] == cedula), None)
        if trabajador is None:
            return
        self.txt_seleccion.setText(trabajador["texto"])
        self.cargar_horario(cedula)
        if cedula not in self.propios:
            self.chk_general.setChecked(False)
            self.lbl_aviso.setText("Este trabajador usa el horario general. Al guardar tendrá un horario propio.")

    # ==================== SELECCIÓN ====================
    def refrescar_lista(self):
        """Arma la lista de opciones; los trabajadores con horario propio se marcan"""
        textos = [TEXTO_GENERAL]
        self.opciones = {normalizar(TEXTO_GENERAL): None}
        for t in self.trabajadores:
            etiqueta = t["texto"] + ("  · horario propio" if t["cedula"] in self.propios else "")
            textos.append(etiqueta)
            self.opciones[normalizar(etiqueta)] = t["cedula"]
            self.opciones[normalizar(t["texto"])] = t["cedula"]
        self.completador.setModel(QStringListModel(textos, self.completador))

    def al_elegir(self, escrito):
        clave = normalizar(escrito)
        if not clave or clave in (normalizar("general"), normalizar(TEXTO_GENERAL)):
            self.elegir(None)
            return
        if clave in self.opciones:
            self.elegir(self.opciones[clave])
            return
        # Un nombre o una cédula escritos a medias: si coincide con uno solo, se usa
        coincidencias = [t for t in self.trabajadores
                         if clave in normalizar(t["nombre"]) or clave == str(t["cedula"])]
        if len(coincidencias) == 1:
            self.txt_seleccion.setText(coincidencias[0]["texto"])
            self.elegir(coincidencias[0]["cedula"])
        else:
            self.seleccion_valida = False
            self.lbl_aviso.setText("Elige un trabajador de la lista." if coincidencias else "No se encontró ese trabajador.")
            self.actualizar_estado_campos()

    def elegir(self, cedula):
        """Carga el horario de la selección, salvo que ya sea la que está abierta (así no se pierden cambios sin guardar)"""
        if self.seleccion_valida and cedula == self.cedula_actual:
            return
        self.cargar_horario(cedula)

    def cargar_horario(self, cedula):
        self.seleccion_valida = True
        self.cedula_actual = cedula
        horario = self.propios.get(cedula) if cedula is not None else self.general
        usa_general = cedula is not None and horario is None
        if horario is None:
            horario = self.general

        self.chk_general.blockSignals(True)
        self.chk_general.setChecked(usa_general)
        self.chk_general.setVisible(cedula is not None)
        self.chk_general.blockSignals(False)

        self.time_todos_entrada.setTime(a_qtime(horario["entrada"]))
        self.time_todos_salida.setTime(a_qtime(horario["salida"]))
        self.spin_tolerancia.setValue(int(horario["tolerancia"]))
        for i in range(NUM_DIAS):
            entrada, salida = horario_del_dia(horario, i)
            self.edits_entrada[i].setTime(a_qtime(entrada))
            self.edits_salida[i].setTime(a_qtime(salida))
            self.botones_dias[i].blockSignals(True)
            self.botones_dias[i].setChecked(i in horario["dias"])
            self.botones_dias[i].blockSignals(False)

        if cedula is None:
            self.lbl_aviso.setText("Este horario se aplica a todos los trabajadores que no tengan uno propio.")
        elif usa_general:
            self.lbl_aviso.setText("Este trabajador usa el horario general. Desmarca la casilla para darle uno propio.")
        else:
            self.lbl_aviso.setText("Este trabajador tiene un horario propio.")
        self.actualizar_estado_campos()

    def aplicar_a_todos(self):
        for i in range(NUM_DIAS):
            self.edits_entrada[i].setTime(self.time_todos_entrada.time())
            self.edits_salida[i].setTime(self.time_todos_salida.time())

    def actualizar_estado_campos(self, *_):
        """Si se usa el horario general (o la selección no es válida), los campos quedan bloqueados;
        las horas de un día solo se pueden cambiar si el día está marcado como laborable"""
        editable = self.seleccion_valida and not (self.cedula_actual is not None and self.chk_general.isChecked())
        for control in (self.spin_tolerancia, self.time_todos_entrada, self.time_todos_salida, self.btn_aplicar):
            control.setEnabled(editable)
        for i in range(NUM_DIAS):
            trabaja = editable and self.botones_dias[i].isChecked()
            self.botones_dias[i].setEnabled(editable)
            self.edits_entrada[i].setEnabled(trabaja)
            self.edits_salida[i].setEnabled(trabaja)
        self.btn_guardar.setEnabled(self.seleccion_valida)
        self.actualizar_resumen()

    def actualizar_resumen(self, *_):
        total, dias = 0.0, 0
        for i in range(NUM_DIAS):
            lbl = self.lbls_horas[i]
            if not self.botones_dias[i].isChecked():
                lbl.setText("No trabaja")
                lbl.setStyleSheet("font-size: 12px; font-weight: bold; color: #aaaaaa; background: transparent;")
                continue
            horas = (de_qtime(self.edits_salida[i].time()) - de_qtime(self.edits_entrada[i].time())).total_seconds() / 3600
            if horas <= 0:
                lbl.setText("Revisar")
                lbl.setStyleSheet("font-size: 12px; font-weight: bold; color: #d32f2f; background: transparent;")
                continue
            lbl.setText(texto_horas(horas))
            lbl.setStyleSheet("font-size: 12px; font-weight: bold; color: #163e7a; background: transparent;")
            total += horas
            dias += 1
        if dias == 0:
            self.lbl_resumen.setText("")
            return
        self.lbl_resumen.setText(f"Meta semanal: {texto_horas(total)} ({dias} día" + ("" if dias == 1 else "s") + ").")

    # ==================== GUARDADO ====================
    def guardar(self):
        if not self.seleccion_valida:
            return

        usar_general = self.cedula_actual is not None and self.chk_general.isChecked()
        if not usar_general:
            por_dia = {}
            for i in range(NUM_DIAS):
                if not self.botones_dias[i].isChecked():
                    continue
                entrada, salida = de_qtime(self.edits_entrada[i].time()), de_qtime(self.edits_salida[i].time())
                if salida <= entrada:
                    QMessageBox.warning(
                        self, "Horas", f"La hora de salida del {DIAS_LARGOS[i]} debe ser posterior a la hora de entrada.")
                    return
                por_dia[i] = (entrada, salida)
            if not por_dia:
                QMessageBox.warning(self, "Días laborables", "Marca al menos un día laborable.")
                return

        # Modo prueba: se valida todo pero no se escribe en la base de datos
        if self.modo_prueba:
            QMessageBox.information(
                self, "Modo de prueba",
                "Las validaciones son correctas.\n\nModo de prueba: el horario NO se guardó en la base de datos."
            )
            return

        try:
            if usar_general:
                escribir("DELETE FROM horarios_trabajadores WHERE cedula_trabajador_fk = %s", (self.cedula_actual,))
                self.propios.pop(self.cedula_actual, None)
            else:
                dias = sorted(por_dia)
                primera_entrada, primera_salida = por_dia[dias[0]]  # Horas "generales" del horario: las del primer día
                horas_semana = round(sum((s - e).total_seconds() for e, s in por_dia.values()) / 3600, 2)
                valores = (hora_sql(primera_entrada), hora_sql(primera_salida), self.spin_tolerancia.value(),
                           horas_semana, ",".join(str(d) for d in dias), horas_por_dia_texto(por_dia))
                if self.cedula_actual is None:
                    escribir(
                        "UPDATE horarios_trabajadores SET hora_entrada = %s, hora_salida = %s, tolerancia_min = %s, "
                        "horas_semana = %s, dias_laborables = %s, horas_por_dia = %s WHERE cedula_trabajador_fk IS NULL",
                        valores
                    )
                else:
                    escribir(
                        "INSERT INTO horarios_trabajadores (cedula_trabajador_fk, hora_entrada, hora_salida, "
                        "tolerancia_min, horas_semana, dias_laborables, horas_por_dia) VALUES (%s, %s, %s, %s, %s, %s, %s) "
                        "ON DUPLICATE KEY UPDATE hora_entrada = VALUES(hora_entrada), hora_salida = VALUES(hora_salida), "
                        "tolerancia_min = VALUES(tolerancia_min), horas_semana = VALUES(horas_semana), "
                        "dias_laborables = VALUES(dias_laborables), horas_por_dia = VALUES(horas_por_dia)",
                        (self.cedula_actual,) + valores
                    )
        except Exception as e:
            QMessageBox.critical(self, "Error", f"Ocurrió un error al guardar:\n{e}")
            return

        self.hubo_cambios = True
        self.general, self.propios = cargar_horarios()
        self.refrescar_lista()
        self.cargar_horario(self.cedula_actual)
        QMessageBox.information(self, "Éxito", "Horario guardado correctamente.")


if __name__ == "__main__":
    # Al ejecutar este archivo solo se abre en modo prueba: se puede probar toda la ventana
    # sin leer ni escribir nada en la base de datos.
    app = QApplication(sys.argv)
    app.setStyle("Fusion")
    app.setPalette(paleta_clara())
    VentanaHorarioLaboral(modo_prueba=True).exec()
    sys.exit(0)