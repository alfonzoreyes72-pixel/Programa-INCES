import sys
import os

from PyQt6.QtWidgets import (
    QApplication, QWidget, QVBoxLayout, QHBoxLayout, QPushButton, QStackedWidget, QButtonGroup, QMessageBox
)
from PyQt6.QtCore import Qt

_CARPETA_ACTUAL = os.path.dirname(os.path.abspath(__file__))
_CARPETA_RAIZ = os.path.abspath(os.path.join(_CARPETA_ACTUAL, ".."))
for _ruta in (_CARPETA_ACTUAL, _CARPETA_RAIZ):
    if _ruta not in sys.path:
        sys.path.insert(0, _ruta)

try:
    from .asistencias_comunes import (
        ESTILO_SEGMENTO, ESTILO_BOTON_AZUL, ESTILO_BOTON_SECUNDARIO, crear_boton, preparar_base_de_datos
    )
    from .asistencias_hoy import PestanaHoy
    from .asistencias_semana import PestanaSemana
    from .asistencias_historial import PestanaHistorial
    from .registro_asistencia import VentanaRegistroAsistencia
    from .horario_laboral import VentanaHorarioLaboral
except ImportError:
    from asistencias_comunes import (
        ESTILO_SEGMENTO, ESTILO_BOTON_AZUL, ESTILO_BOTON_SECUNDARIO, crear_boton, preparar_base_de_datos
    )
    from asistencias_hoy import PestanaHoy
    from asistencias_semana import PestanaSemana
    from asistencias_historial import PestanaHistorial
    from registro_asistencia import VentanaRegistroAsistencia
    from horario_laboral import VentanaHorarioLaboral


class VentanaAsistencias(QWidget):
    """
    Ventana de asistencias. Para guardar quién hizo cada registro, la ventana principal debe crearla así:
        VentanaAsistencias(id_usuario=self.id_usuario)
    """

    def __init__(self, parent=None, id_usuario=None):
        super().__init__(parent)
        self.id_usuario = id_usuario

        layout_principal = QVBoxLayout(self)
        layout_principal.setContentsMargins(20, 20, 20, 20)
        layout_principal.setSpacing(14)

        # ==================== PESTAÑAS Y BOTONES ====================
        fila_superior = QHBoxLayout()
        fila_superior.setSpacing(8)

        self.grupo_pestanas = QButtonGroup(self)
        self.grupo_pestanas.setExclusive(True)
        self.botones_pestanas = []
        for indice, nombre in enumerate(("Hoy", "Semana", "Historial")):
            boton = QPushButton(nombre)
            boton.setCheckable(True)
            boton.setFixedHeight(36)
            boton.setCursor(Qt.CursorShape.PointingHandCursor)
            boton.setStyleSheet(ESTILO_SEGMENTO)
            self.grupo_pestanas.addButton(boton, indice)
            self.botones_pestanas.append(boton)
            fila_superior.addWidget(boton)
        self.botones_pestanas[0].setChecked(True)
        self.grupo_pestanas.idClicked.connect(self.cambiar_pestana)

        fila_superior.addStretch()
        self.btn_horarios = crear_boton("Horarios", None, ESTILO_BOTON_SECUNDARIO, 120)
        self.btn_horarios.setToolTip("Ajustar la entrada, la salida y las horas por semana de cada trabajador")
        self.btn_horarios.clicked.connect(self.abrir_horarios)
        self.btn_registrar = crear_boton("＋  Registrar asistencia", None, ESTILO_BOTON_AZUL, 200)
        self.btn_registrar.setToolTip("Registrar a mano una asistencia (olvidos o días anteriores)")
        self.btn_registrar.clicked.connect(self.abrir_registro)
        fila_superior.addWidget(self.btn_horarios)
        fila_superior.addWidget(self.btn_registrar)
        layout_principal.addLayout(fila_superior)

        # ==================== CONTENIDO ====================
        self.pila = QStackedWidget()
        self.pila.setStyleSheet("QStackedWidget { background: transparent; }")
        self.pestana_hoy = PestanaHoy(id_usuario=id_usuario)
        self.pestana_semana = PestanaSemana()
        self.pestana_historial = PestanaHistorial(id_usuario=id_usuario)
        for pestana in (self.pestana_hoy, self.pestana_semana, self.pestana_historial):
            self.pila.addWidget(pestana)
        layout_principal.addWidget(self.pila, stretch=1)

        # Prepara la base de datos (hora de salida vacía, horarios, etc.) la primera vez
        preparar_base_de_datos()

    def cambiar_pestana(self, indice):
        self.pila.setCurrentIndex(indice)

    def pestana_actual(self):
        return self.pila.currentWidget()

    def abrir_registro(self):
        try:
            dialogo = VentanaRegistroAsistencia(self.window(), self.id_usuario)
        except Exception as e:
            QMessageBox.critical(self, "Error", f"No se pudo abrir la ventana de registro:\n{e}")
            return
        if dialogo.exec():
            self.actualizar_pestana_actual()

    def abrir_horarios(self):
        try:
            dialogo = VentanaHorarioLaboral(self.window())
        except Exception as e:
            QMessageBox.critical(self, "Error", f"No se pudo abrir la ventana de horarios:\n{e}")
            return
        dialogo.exec()
        if dialogo.hubo_cambios:
            self.actualizar_pestana_actual()

    def actualizar_pestana_actual(self):
        pestana = self.pestana_actual()
        pestana.cargar()

    def showEvent(self, event):
        super().showEvent(event)
        preparar_base_de_datos()


if __name__ == "__main__":
    app = QApplication(sys.argv)
    ventana = VentanaAsistencias()
    ventana.setStyleSheet("background-color: #bfbdbe;")
    ventana.resize(1100, 700)
    ventana.show()
    sys.exit(app.exec())

#También puedes ejecutarla desde la raíz del proyecto (`Programa inces PYQT6`) con `python -m asistencias.ventana_asistencias`, y con este ajuste funcionará tanto ejecutándola sola como importándola desde la ventana principal. ¿Te aparece algún otro error al abrirla o al cargar los datos de la base de datos?