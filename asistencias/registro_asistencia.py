import sys
import os
from datetime import timedelta

from PyQt6.QtWidgets import (
    QApplication, QDialog, QVBoxLayout, QHBoxLayout, QFormLayout, QFrame, QLineEdit, QComboBox,
    QListView, QPushButton, QLabel, QDateEdit, QTimeEdit, QCheckBox, QCompleter, QMessageBox
)
from PyQt6.QtCore import Qt, QDate, QTime
from PyQt6.QtGui import QPalette, QColor

try:
    from .asistencias_comunes import (
        ESTILO_VENTANA_MODAL, ESTILO_CALENDARIO, ESTILO_BOTON_CANCELAR, ESTILO_BOTON_GUARDAR, crear_icono_flecha,
        cargar_trabajadores_activos, resolver_trabajador, cargar_horarios, horario_de_defecto, horario_del_dia,
        ejecutar, escribir, columnas_de, preparar_base_de_datos, hora_sql, hora_12, a_fecha, a_timedelta, normalizar,
        DIAS_LARGOS
    )
except ImportError:
    from asistencias_comunes import (
        ESTILO_VENTANA_MODAL, ESTILO_CALENDARIO, ESTILO_BOTON_CANCELAR, ESTILO_BOTON_GUARDAR, crear_icono_flecha,
        cargar_trabajadores_activos, resolver_trabajador, cargar_horarios, horario_de_defecto, horario_del_dia,
        ejecutar, escribir, columnas_de, preparar_base_de_datos, hora_sql, hora_12, a_fecha, a_timedelta, normalizar,
        DIAS_LARGOS
    )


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


def qtime_a_timedelta(t):
    return timedelta(hours=t.hour(), minutes=t.minute())


def timedelta_a_qtime(td):
    segundos = int(td.total_seconds()) % 86400
    return QTime(segundos // 3600, (segundos % 3600) // 60)


class VentanaRegistroAsistencia(QDialog):
    """
    Ventana modal para registrar una asistencia a mano (olvidos, días anteriores) o corregir una existente.

    'datos' (solo al corregir): id_asistencia, cedula, trabajador, fecha, entrada, salida, observacion.
    """

    def __init__(self, parent=None, id_usuario=None, datos=None, modo_prueba=False):
        super().__init__(parent)

        # En modo prueba la ventana funciona completa pero NO escribe en la base de datos
        self.modo_prueba = modo_prueba
        self.id_usuario = id_usuario
        self.datos = datos
        self.es_correccion = bool(datos)
        self.cedula_resultado = None
        self.fecha_resultado = None

        if not modo_prueba:
            preparar_base_de_datos()
        self.trabajadores = [] if modo_prueba else cargar_trabajadores_activos()
        self.general, self.propios = ({}, {}) if modo_prueba else cargar_horarios()

        titulo = "Corregir asistencia" if self.es_correccion else "Registrar asistencia"
        self.setWindowTitle(titulo + (" (modo prueba)" if modo_prueba else ""))
        self.setFixedSize(520, 610)
        self.setPalette(paleta_clara())
        self.setStyleSheet(ESTILO_VENTANA_MODAL.replace("__FLECHA__", crear_icono_flecha()))

        layout_principal = QVBoxLayout(self)
        layout_principal.setContentsMargins(20, 20, 20, 20)
        layout_principal.setSpacing(15)

        lbl_titulo = QLabel(titulo)
        lbl_titulo.setStyleSheet("font-size: 18px; font-weight: bold; color: #2c2c2c; background: transparent;")
        layout_principal.addWidget(lbl_titulo)

        card = QFrame()
        card.setObjectName("cardContenedor")
        card.setStyleSheet("QFrame#cardContenedor { background-color: #ffffff; border-radius: 15px; }")
        layout_card = QVBoxLayout(card)
        layout_card.setContentsMargins(20, 18, 20, 18)
        layout_card.setSpacing(12)

        form = QFormLayout()
        form.setContentsMargins(0, 0, 0, 0)
        form.setSpacing(14)
        form.setLabelAlignment(Qt.AlignmentFlag.AlignLeft)

        # ---------- Trabajador (se busca escribiendo el nombre o la cédula) ----------
        if self.es_correccion:
            self.txt_trabajador = QLineEdit(str(datos.get("trabajador", "")))
            self.txt_trabajador.setReadOnly(True)
            self.txt_trabajador.setFixedHeight(36)
            self.txt_trabajador.setEnabled(False)
            form.addRow("Trabajador:", self.txt_trabajador)
        else:
            self.txt_trabajador = QLineEdit()
            self.txt_trabajador.setPlaceholderText("Escribe el nombre o la cédula")
            self.txt_trabajador.setFixedHeight(36)
            completador = QCompleter([t["texto"] for t in self.trabajadores], self)
            completador.setCaseSensitivity(Qt.CaseSensitivity.CaseInsensitive)
            completador.setFilterMode(Qt.MatchFlag.MatchContains)
            completador.popup().setStyleSheet("""
                QListView { background-color: #ffffff; color: #333333; border: 1px solid #dcdcdc; outline: none;
                            font-size: 13px; selection-background-color: #e6f0ff; selection-color: #0833a2; }
                QListView::item { min-height: 28px; padding-left: 8px; }
            """)
            completador.activated.connect(self.al_elegir_trabajador)
            self.txt_trabajador.setCompleter(completador)
            self.txt_trabajador.editingFinished.connect(lambda: self.al_elegir_trabajador(self.txt_trabajador.text()))
            form.addRow("Trabajador:", self.txt_trabajador)

        # ---------- Fecha ----------
        self.date_fecha = QDateEdit()
        self.date_fecha.setCalendarPopup(True)
        self.date_fecha.setFixedHeight(36)
        self.date_fecha.setMaximumDate(QDate.currentDate())
        self.date_fecha.setDate(QDate.currentDate())
        self.date_fecha.calendarWidget().setPalette(paleta_clara())
        self.date_fecha.calendarWidget().setStyleSheet(ESTILO_CALENDARIO)
        if self.es_correccion:
            self.date_fecha.setEnabled(False)  # Para cambiar el día se registra uno nuevo
        else:
            self.date_fecha.dateChanged.connect(self.al_cambiar_fecha)
        form.addRow("Fecha:", self.date_fecha)

        # ---------- Horas ----------
        self.time_entrada = QTimeEdit()
        self.time_entrada.setDisplayFormat("hh:mm AP")
        self.time_entrada.setFixedHeight(36)
        self.time_entrada.setTime(QTime(8, 0))
        form.addRow("Hora de entrada:", self.time_entrada)

        self.time_salida = QTimeEdit()
        self.time_salida.setDisplayFormat("hh:mm AP")
        self.time_salida.setFixedHeight(36)
        self.time_salida.setTime(QTime(16, 0))
        form.addRow("Hora de salida:", self.time_salida)

        self.chk_sin_salida = QCheckBox("Aún no ha salido")
        self.chk_sin_salida.setCursor(Qt.CursorShape.PointingHandCursor)
        self.chk_sin_salida.toggled.connect(lambda marcado: self.time_salida.setEnabled(not marcado))
        form.addRow("", self.chk_sin_salida)

        # ---------- Observación ----------
        self.txt_observacion = QLineEdit()
        self.txt_observacion.setPlaceholderText("Ej. Olvidó marcar la salida")
        self.txt_observacion.setMaxLength(255)
        self.txt_observacion.setFixedHeight(36)
        form.addRow("Observación:", self.txt_observacion)

        layout_card.addLayout(form)

        self.lbl_horario = QLabel("")
        self.lbl_horario.setWordWrap(True)
        self.lbl_horario.setStyleSheet("font-size: 11px; font-weight: normal; color: #777777; background: transparent;")
        layout_card.addWidget(self.lbl_horario)
        layout_card.addStretch()
        layout_principal.addWidget(card)

        # ---------- Botones ----------
        fila_botones = QHBoxLayout()
        fila_botones.addStretch()
        self.btn_cancelar = QPushButton("Cancelar")
        self.btn_cancelar.setFixedSize(100, 36)
        self.btn_cancelar.setAutoDefault(False)
        self.btn_cancelar.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_cancelar.setStyleSheet(ESTILO_BOTON_CANCELAR)
        self.btn_cancelar.clicked.connect(self.reject)
        self.btn_guardar = QPushButton("Guardar")
        self.btn_guardar.setFixedSize(100, 36)
        self.btn_guardar.setAutoDefault(False)
        self.btn_guardar.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_guardar.setStyleSheet(ESTILO_BOTON_GUARDAR)
        self.btn_guardar.clicked.connect(self.guardar)
        fila_botones.addWidget(self.btn_cancelar)
        fila_botones.addWidget(self.btn_guardar)
        layout_principal.addLayout(fila_botones)

        if self.es_correccion:
            self.precargar()

    # ==================== DATOS ====================
    def precargar(self):
        d = self.datos
        fecha = a_fecha(d.get("fecha"))
        if fecha:
            self.date_fecha.setMaximumDate(QDate(2100, 1, 1))
            self.date_fecha.setDate(QDate(fecha.year, fecha.month, fecha.day))
        entrada = a_timedelta(d.get("entrada"))
        salida = a_timedelta(d.get("salida"))
        if entrada is not None:
            self.time_entrada.setTime(timedelta_a_qtime(entrada))
        if salida is not None:
            self.time_salida.setTime(timedelta_a_qtime(salida))
        else:
            self.chk_sin_salida.setChecked(True)
        self.txt_observacion.setText(str(d.get("observacion") or ""))
        self.mostrar_horario(d.get("cedula"))

    def al_elegir_trabajador(self, escrito):
        """Al elegir un trabajador se proponen las horas de su horario"""
        cedula, _ = resolver_trabajador(escrito, self.trabajadores)
        if cedula is None:
            self.lbl_horario.setText("")
            return
        horario = self.propios.get(cedula, self.general or horario_de_defecto())
        entrada, salida = horario_del_dia(horario, self.date_fecha.date().dayOfWeek() - 1)
        self.time_entrada.setTime(timedelta_a_qtime(entrada))
        self.time_salida.setTime(timedelta_a_qtime(salida))
        self.mostrar_horario(cedula)

    def al_cambiar_fecha(self):
        """Al elegir otro día se proponen las horas de ese día de la semana (solo al registrar, no al corregir)"""
        if not self.es_correccion:
            self.al_elegir_trabajador(self.txt_trabajador.text())

    def mostrar_horario(self, cedula):
        horario = self.propios.get(cedula) or self.general
        if not horario:
            return
        propio = "propio" if cedula in self.propios else "general"
        dia = self.date_fecha.date().dayOfWeek() - 1  # 0 = lunes
        if dia not in horario["dias"]:
            self.lbl_horario.setText(f"Horario {propio}: ese día de la semana no es laborable para este trabajador.")
            return
        entrada, salida = horario_del_dia(horario, dia)
        self.lbl_horario.setText(
            f"Horario {propio} del {DIAS_LARGOS[dia]}: {hora_12(entrada)} a {hora_12(salida)} "
            f"(tolerancia de {horario['tolerancia']} min)."
        )

    # ==================== GUARDADO ====================
    def guardar(self):
        if self.es_correccion:
            cedula = self.datos.get("cedula")
        else:
            cedula, error = resolver_trabajador(self.txt_trabajador.text(), self.trabajadores)
            if cedula is None:
                QMessageBox.warning(self, "Trabajador", error or "Elige un trabajador de la lista.")
                return

        fecha = self.date_fecha.date().toPyDate()
        entrada = qtime_a_timedelta(self.time_entrada.time())
        sin_salida = self.chk_sin_salida.isChecked()
        salida = None if sin_salida else qtime_a_timedelta(self.time_salida.time())
        observacion = " ".join(self.txt_observacion.text().split())

        if salida is not None and salida <= entrada:
            QMessageBox.warning(self, "Horas", "La hora de salida debe ser posterior a la hora de entrada.")
            return

        # Modo prueba: se valida todo pero no se escribe en la base de datos
        if self.modo_prueba:
            QMessageBox.information(
                self, "Modo de prueba",
                "Las validaciones son correctas.\n\nModo de prueba: la asistencia NO se guardó en la base de datos."
            )
            self.cedula_resultado, self.fecha_resultado = cedula, fecha
            self.accept()
            return

        try:
            id_actual = self.datos.get("id_asistencia") if self.es_correccion else 0
            repetidas = ejecutar(
                "SELECT id_asistencia FROM asistencias WHERE cedula_trabajador_fk = %s AND fecha = %s AND id_asistencia <> %s",
                (cedula, fecha, id_actual or 0)
            )
            if repetidas:
                QMessageBox.warning(
                    self, "Asistencia existente",
                    "Este trabajador ya tiene una asistencia registrada ese día. Búscala en el historial y usa «Corregir»."
                )
                return

            existentes = columnas_de("asistencias")
            salida_sql = hora_sql(salida) if salida is not None else None

            if self.es_correccion:
                asignaciones = ["hora_entrada = %s", "hora_salida = %s"]
                valores = [hora_sql(entrada), salida_sql]
                if "observacion" in existentes:
                    asignaciones.append("observacion = %s")
                    valores.append(observacion or None)
                valores.append(id_actual)
                escribir(f"UPDATE asistencias SET {', '.join(asignaciones)} WHERE id_asistencia = %s", valores)
            else:
                columnas = ["cedula_trabajador_fk", "fecha", "hora_entrada", "hora_salida"]
                valores = [cedula, fecha, hora_sql(entrada), salida_sql]
                if "observacion" in existentes:
                    columnas.append("observacion")
                    valores.append(observacion or None)
                if "registrado_por" in existentes and self.id_usuario is not None:
                    columnas.append("registrado_por")
                    valores.append(self.id_usuario)
                marcas = ", ".join(["%s"] * len(columnas))
                escribir(f"INSERT INTO asistencias ({', '.join(columnas)}) VALUES ({marcas})", valores)
        except Exception as e:
            mensaje = f"Ocurrió un error al guardar:\n{e}"
            if "hora_salida" in str(e):
                mensaje += "\n\nLa columna hora_salida todavía no admite valores vacíos."
            QMessageBox.critical(self, "Error", mensaje)
            return

        self.cedula_resultado, self.fecha_resultado = cedula, fecha
        QMessageBox.information(self, "Éxito", "Asistencia corregida correctamente." if self.es_correccion
                                else "Asistencia registrada correctamente.")
        self.accept()


if __name__ == "__main__":
    # Al ejecutar este archivo solo se abre en modo prueba: se puede probar toda la ventana
    # sin leer ni escribir nada en la base de datos.
    app = QApplication(sys.argv)
    app.setStyle("Fusion")
    app.setPalette(paleta_clara())
    VentanaRegistroAsistencia(modo_prueba=True).exec()
    sys.exit(0)