import sys
import os
import unicodedata
from PyQt6.QtWidgets import (
    QApplication, QMainWindow, QWidget, QHBoxLayout, QVBoxLayout,
    QPushButton, QLabel, QGraphicsDropShadowEffect, QStackedWidget
)
from PyQt6.QtGui import QColor, QPixmap, QIcon
from PyQt6.QtCore import Qt, QTimer

from inicio.ventana_inicio import VentanaInicio
from inicio.inicio_recursos_humanos import VentanaInicioRecursosHumanos
from inicio.inicio_secretaria import VentanaInicioSecretaria
from inicio.inicio_admin import VentanaInicioAdmin
from perfil.ventana_perfil import VentanaPerfil
from usuarios.ventana_usuarios import VentanaUsuarios
from trabajadores.ventana_trabajadores import VentanaTrabajadores
from asistencias.ventana_asistencias import VentanaAsistencias
from votacion.ventana_votacion import VentanaVotacion
from operativas.ventana_operativas import VentanaOperativas
from reportes.ventana_reportes import VentanaReportes
from usuarios.ventana_privilegios import obtener_permisos
from usuarios.ventana_acceso import AvisoCuentaInhabilitada, MENSAJE_CUENTA_INHABILITADA
from database import GestorBD


def _normalizar_rol(texto):
    texto = unicodedata.normalize("NFD", str(texto or "").strip())
    return "".join(c for c in texto if unicodedata.category(c) != "Mn").lower()


class VentanaPrincipal(QMainWindow):
    def __init__(self, rol="Administrador", ventana_login=None, id_usuario=None):
        super().__init__()
        self.ventana_login = ventana_login
        self.cerrando_sesion = False
        self.estado_sesion_actualizado = False
        self.menu_expandido = True
        self.rol_usuario = rol
        self.id_usuario = id_usuario

        directorio = os.path.dirname(os.path.abspath(__file__))
        self.setWindowTitle("SIGAP-INCES")
        ruta_icono = os.path.join(directorio, 'imagenes', 'Logo SIGAP.png')
        if os.path.exists(ruta_icono):
            self.setWindowIcon(QIcon(ruta_icono))

        central_widget = QWidget()
        self.setCentralWidget(central_widget)

        main_layout = QHBoxLayout(central_widget)
        main_layout.setContentsMargins(0, 0, 0, 0)
        main_layout.setSpacing(0)

        # ==================== MENÚ LATERAL IZQUIERDO ====================
        self.sidebar = QWidget()
        self.sidebar.setStyleSheet("background-color: #163e7a;")
        self.sidebar.setFixedWidth(260)
        sidebar_layout = QVBoxLayout(self.sidebar)
        sidebar_layout.setContentsMargins(15, 20, 15, 20)
        sidebar_layout.setSpacing(12)

        header_menu_layout = QHBoxLayout()
        header_menu_layout.setSpacing(10)

        self.btn_toggle = QPushButton("☰")
        self.btn_toggle.setFixedSize(40, 40)
        self.btn_toggle.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_toggle.setStyleSheet("""
            QPushButton {
                background-color: transparent;
                color: white;
                font-size: 20px;
                font-weight: bold;
                border: none;
                border-radius: 8px;
            }
            QPushButton:hover {
                background-color: #3b6ba3;
            }
        """)
        self.btn_toggle.clicked.connect(self.toggle_sidebar)
        header_menu_layout.addWidget(self.btn_toggle)

        self.label_logo_sidebar = QLabel()
        ruta_logo = os.path.join(directorio, 'imagenes', 'INCES Sede Monagas.svg')
        if not os.path.exists(ruta_logo):
            ruta_logo = os.path.join(directorio, 'imagenes', 'logo inces.png')

        pixmap = QPixmap(ruta_logo)
        self.label_logo_sidebar.setPixmap(
            pixmap.scaled(140, 40, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation)
        )
        header_menu_layout.addWidget(self.label_logo_sidebar)

        sidebar_layout.addLayout(header_menu_layout)
        sidebar_layout.addSpacing(10)

        estilo_boton = """
            QPushButton {
                background-color: transparent;
                color: white;
                text-align: left;
                padding: 10px;
                border: none;
                font-size: 14px;
                font-weight: bold;
                icon-size: 22px;
            }
            QPushButton:hover {
                background-color: #3b6ba3;
                border-radius: 18px;
            }
            QPushButton:checked {
                background-color: #235299;
                border-radius: 18px;
            }
        """

        self.btn_inicio = QPushButton("  Inicio")
        self.btn_inicio.setStyleSheet(estilo_boton)
        self.btn_inicio.setIcon(QIcon(os.path.join(directorio, 'imagenes', 'icono-inicio.svg')))
        self.btn_inicio.setCheckable(True)
        self.btn_inicio.setChecked(True)
        sidebar_layout.addWidget(self.btn_inicio)
        self.btn_inicio.clicked.connect(lambda: self.cambiar_pagina(0, self.btn_inicio))

        self.btn_perfil = QPushButton("  Perfil")
        self.btn_perfil.setStyleSheet(estilo_boton)
        self.btn_perfil.setIcon(QIcon(os.path.join(directorio, 'imagenes', 'icono-perfil.svg')))
        self.btn_perfil.setCheckable(True)
        sidebar_layout.addWidget(self.btn_perfil)
        self.btn_perfil.clicked.connect(lambda: self.cambiar_pagina(1, self.btn_perfil))

        self.btn_usuarios = QPushButton("  Usuarios")
        self.btn_usuarios.setStyleSheet(estilo_boton)
        self.btn_usuarios.setIcon(QIcon(os.path.join(directorio, 'imagenes', 'icono-usuarios.svg')))
        self.btn_usuarios.setCheckable(True)
        sidebar_layout.addWidget(self.btn_usuarios)
        self.btn_usuarios.clicked.connect(lambda: self.cambiar_pagina(2, self.btn_usuarios))

        self.btn_trabajadores = QPushButton("  Trabajadores")
        self.btn_trabajadores.setStyleSheet(estilo_boton)
        self.btn_trabajadores.setIcon(QIcon(os.path.join(directorio, 'imagenes', 'icono-trabajadores.svg')))
        self.btn_trabajadores.setCheckable(True)
        sidebar_layout.addWidget(self.btn_trabajadores)
        self.btn_trabajadores.clicked.connect(lambda: self.cambiar_pagina(3, self.btn_trabajadores))

        self.btn_votacion = QPushButton("  Centros de Votación")
        self.btn_votacion.setStyleSheet(estilo_boton)
        self.btn_votacion.setIcon(QIcon(os.path.join(directorio, 'imagenes', 'icono-votacion.svg')))
        self.btn_votacion.setCheckable(True)
        sidebar_layout.addWidget(self.btn_votacion)
        self.btn_votacion.clicked.connect(lambda: self.cambiar_pagina(4, self.btn_votacion))

        self.btn_asistencias = QPushButton("  Asistencias")
        self.btn_asistencias.setStyleSheet(estilo_boton)
        self.btn_asistencias.setIcon(QIcon(os.path.join(directorio, 'imagenes', 'icono-asistencias.svg')))
        self.btn_asistencias.setCheckable(True)
        sidebar_layout.addWidget(self.btn_asistencias)
        self.btn_asistencias.clicked.connect(lambda: self.cambiar_pagina(5, self.btn_asistencias))

        self.btn_operativas = QPushButton("  Novedades Operativas")
        self.btn_operativas.setStyleSheet(estilo_boton)
        self.btn_operativas.setIcon(QIcon(os.path.join(directorio, 'imagenes', 'icono-operativas.svg')))
        self.btn_operativas.setCheckable(True)
        sidebar_layout.addWidget(self.btn_operativas)
        self.btn_operativas.clicked.connect(lambda: self.cambiar_pagina(6, self.btn_operativas))

        self.btn_reportes = QPushButton("  Reportes")
        self.btn_reportes.setStyleSheet(estilo_boton)
        self.btn_reportes.setIcon(QIcon(os.path.join(directorio, 'imagenes', 'icono-reportes.svg')))
        self.btn_reportes.setCheckable(True)
        sidebar_layout.addWidget(self.btn_reportes)
        self.btn_reportes.clicked.connect(lambda: self.cambiar_pagina(7, self.btn_reportes))

        self.permisos = obtener_permisos(self.id_usuario, self.rol_usuario)
        self.btn_usuarios.setVisible(self.permisos["usuarios"])
        self.btn_trabajadores.setVisible(self.permisos["trabajadores"])
        self.btn_votacion.setVisible(self.permisos["votacion"])
        self.btn_asistencias.setVisible(self.permisos["asistencias"])
        self.btn_operativas.setVisible(self.permisos["operativas"])
        self.btn_reportes.setVisible(self.permisos["reportes"])

        sidebar_layout.addStretch()

        self.btn_cerrar = QPushButton("  Cerrar sesión")
        self.btn_cerrar.setIcon(QIcon(os.path.join(directorio, 'imagenes', 'icono-cerrar-sesion.svg')))
        self.btn_cerrar.setStyleSheet("""
            QPushButton {
                background-color: white;
                color: #163e7a;
                border-radius: 18px;
                padding: 10px;
                font-size: 14px;
                font-weight: bold;
                icon-size: 22px;
            }
            QPushButton:hover {
                background-color: #d9d9d9;
            }
        """)

        efecto_sombra = QGraphicsDropShadowEffect(self)
        efecto_sombra.setBlurRadius(20)
        efecto_sombra.setXOffset(5)
        efecto_sombra.setYOffset(5)
        efecto_sombra.setColor(QColor(0, 0, 0, 70))
        self.btn_cerrar.setGraphicsEffect(efecto_sombra)

        self.btn_cerrar.clicked.connect(self.cerrar_sesion)
        sidebar_layout.addWidget(self.btn_cerrar)

        # ==================== ÁREA PRINCIPAL (DERECHA) ====================
        self.stacked_widget = QStackedWidget()
        self.stacked_widget.setStyleSheet("background-color: #bfbdbe;")

        self.pagina_inicio = self._crear_pagina_inicio()
        self.pagina_perfil = VentanaPerfil(id_usuario=self.id_usuario, permisos=self.permisos)
        self.pagina_perfil.cerrar_sesion_solicitado.connect(self.cerrar_sesion)
        self.pagina_usuarios = VentanaUsuarios(id_usuario_actual=self.id_usuario)
        self.pagina_trabajadores = VentanaTrabajadores()
        self.pagina_votacion = VentanaVotacion()
        self.pagina_asistencias = VentanaAsistencias()
        self.pagina_operativas = VentanaOperativas()
        self.pagina_reportes = VentanaReportes(rol=self.rol_usuario)

        self.stacked_widget.addWidget(self.pagina_inicio)
        self.stacked_widget.addWidget(self.pagina_perfil)
        self.stacked_widget.addWidget(self.pagina_usuarios)
        self.stacked_widget.addWidget(self.pagina_trabajadores)
        self.stacked_widget.addWidget(self.pagina_votacion)
        self.stacked_widget.addWidget(self.pagina_asistencias)
        self.stacked_widget.addWidget(self.pagina_operativas)
        self.stacked_widget.addWidget(self.pagina_reportes)

        # Mostrar Inicio por defecto al abrir la ventana principal
        self.stacked_widget.setCurrentIndex(0)

        main_layout.addWidget(self.sidebar)
        main_layout.addWidget(self.stacked_widget)

        # Asegurar estado en línea al abrir sesión con id_usuario válido
        self._conexion_vigilancia = None
        if self.id_usuario is not None:
            self._establecer_estado_linea(1)

        # Vigilancia ligera de la cuenta
        self.timer_cuenta = QTimer(self)
        self.timer_cuenta.timeout.connect(self.verificar_cuenta)
        if self.id_usuario is not None:
            self.timer_cuenta.start(4000)

    def _obtener_nombre_usuario(self):
        """Obtiene el nombre del usuario actual para mostrarlo en la bienvenida."""
        if self.id_usuario is None:
            return "Administrador"
        conexion = None
        cursor = None
        try:
            conexion = GestorBD().obtener_conexion()
            if not conexion:
                return "Administrador"
            cursor = conexion.cursor(dictionary=True)
            cursor.execute("SELECT nombre_usuario FROM usuarios WHERE id_usuario = %s", (self.id_usuario,))
            fila = cursor.fetchone()
            if fila and fila.get("nombre_usuario"):
                nombre = str(fila["nombre_usuario"]).strip()
                return nombre[:1].upper() + nombre[1:]
        except Exception:
            pass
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
        return "Administrador"

    def _crear_pagina_inicio(self):
        """Devuelve la vista de Inicio según el rol del usuario."""
        rol_norm = _normalizar_rol(self.rol_usuario)

        if "admin" in rol_norm:
            vista_admin = VentanaInicioAdmin(
                id_usuario=self.id_usuario,
                permisos=self.permisos,
                nombre_usuario=self._obtener_nombre_usuario(),
            )
            vista_admin.abrir_reportes_solicitado.connect(self.abrir_reportes_desde_inicio)
            vista_admin.buscar_trabajador_solicitado.connect(
                self.abrir_trabajador_desde_busqueda
            )
            return vista_admin

        if "recursos humanos" in rol_norm:
            vista_rrhh = VentanaInicioRecursosHumanos(
                id_usuario=self.id_usuario,
                permisos=self.permisos,
                nombre_usuario=self._obtener_nombre_usuario(),
                modo_prueba=False,
            )
            vista_rrhh.buscar_trabajador_solicitado.connect(
                self.abrir_trabajador_desde_busqueda
            )
            vista_rrhh.abrir_reportes_solicitado.connect(self.abrir_reportes_desde_inicio)
            return vista_rrhh

        if "secretar" in rol_norm:
            vista_secretaria = VentanaInicioSecretaria(
                id_usuario=self.id_usuario,
                permisos=self.permisos,
                nombre_usuario=self._obtener_nombre_usuario(),
                modo_prueba=False,
            )
            vista_secretaria.buscar_trabajador_solicitado.connect(
                lambda _texto: self.cambiar_pagina(3, self.btn_trabajadores)
            )
            vista_secretaria.abrir_reportes_solicitado.connect(self.abrir_reportes_desde_inicio)
            return vista_secretaria

        # Los demás roles mantienen el inicio predeterminado.
        return VentanaInicio()

    def abrir_reportes_desde_inicio(self):
        """Abre Reportes desde el botón de accesos directos, en el primer reporte que permite el rol."""
        if not self.permisos.get("reportes", False):
            return
        self.cambiar_pagina(7, self.btn_reportes)
        self.pagina_reportes.ir_al_primer_reporte()

    def abrir_trabajador_desde_busqueda(self, cedula):
        """Abre Trabajadores y solicita mostrar la ficha por cédula."""
        cedula = str(cedula or "").strip()
        if not cedula or not self.permisos.get("trabajadores", False):
            return

        self.cambiar_pagina(3, self.btn_trabajadores)
        # Se difiere la operación para permitir que QStackedWidget muestre
        # Trabajadores y ejecute su showEvent antes de aplicar la búsqueda.
        QTimer.singleShot(0, lambda c=cedula: self._ejecutar_apertura_trabajador(c))

    def _ejecutar_apertura_trabajador(self, cedula):
        """Ejecuta la apertura con control de errores para evitar cerrar la app."""
        try:
            metodo = getattr(self.pagina_trabajadores, "abrir_trabajador_por_cedula", None)
            if not callable(metodo):
                print(
                    "No se pudo abrir la ficha: falta el método "
                    "abrir_trabajador_por_cedula() en VentanaTrabajadores."
                )
                return
            metodo(str(cedula))
        except Exception as error:
            import traceback
            print(f"Error al abrir la ficha del trabajador {cedula}: {error}")
            traceback.print_exc()

    def _establecer_estado_linea(self, en_linea):
        """Actualiza en_linea (1 o 0) para el usuario actual de forma ligera."""
        if self.id_usuario is None:
            return
        try:
            conexion = self._obtener_conexion_vigilancia()
            if not conexion:
                return
            cursor = conexion.cursor()
            if en_linea:
                cursor.execute(
                    "UPDATE usuarios SET en_linea = 1, ultimo_acceso = NOW() WHERE id_usuario = %s",
                    (self.id_usuario,)
                )
            else:
                cursor.execute(
                    "UPDATE usuarios SET en_linea = 0 WHERE id_usuario = %s",
                    (self.id_usuario,)
                )
            conexion.commit()
            cursor.close()
        except Exception:
            self._cerrar_conexion_vigilancia()

    def toggle_sidebar(self):
        """Método para contraer o expandir el menú lateral de forma responsiva"""
        if self.menu_expandido:
            self.sidebar.setFixedWidth(75)
            self.label_logo_sidebar.hide()

            self.btn_inicio.setText("")
            self.btn_perfil.setText("")
            if self.btn_usuarios.isVisible(): self.btn_usuarios.setText("")
            if self.btn_trabajadores.isVisible(): self.btn_trabajadores.setText("")
            if self.btn_votacion.isVisible(): self.btn_votacion.setText("")
            if self.btn_asistencias.isVisible(): self.btn_asistencias.setText("")
            if self.btn_operativas.isVisible(): self.btn_operativas.setText("")
            if self.btn_reportes.isVisible(): self.btn_reportes.setText("")
            self.btn_cerrar.setText("")
            self.menu_expandido = False
        else:
            self.sidebar.setFixedWidth(260)
            self.label_logo_sidebar.show()

            self.btn_inicio.setText("  Inicio")
            self.btn_perfil.setText("  Perfil")
            if self.btn_usuarios.isVisible(): self.btn_usuarios.setText("  Usuarios")
            if self.btn_trabajadores.isVisible(): self.btn_trabajadores.setText("  Trabajadores")
            if self.btn_votacion.isVisible(): self.btn_votacion.setText("  Centros de Votación")
            if self.btn_asistencias.isVisible(): self.btn_asistencias.setText("  Asistencias")
            if self.btn_operativas.isVisible(): self.btn_operativas.setText("  Novedades Operativas")
            if self.btn_reportes.isVisible(): self.btn_reportes.setText("  Reportes")
            self.btn_cerrar.setText("  Cerrar sesión")
            self.menu_expandido = True

    def _obtener_conexion_vigilancia(self):
        """Reutiliza una sola conexión para la vigilancia, para no abrir una nueva cada vez"""
        try:
            if self._conexion_vigilancia is None or not self._conexion_vigilancia.is_connected():
                self._conexion_vigilancia = GestorBD().obtener_conexion()
        except Exception:
            self._conexion_vigilancia = None
        return self._conexion_vigilancia

    def _cerrar_conexion_vigilancia(self):
        try:
            if self._conexion_vigilancia is not None:
                self._conexion_vigilancia.close()
        except Exception:
            pass
        self._conexion_vigilancia = None

    def consultar_estado_cuenta(self):
        """Devuelve 'habilitada', 'bloqueada', 'eliminada' o None si no se pudo consultar"""
        try:
            conexion = self._obtener_conexion_vigilancia()
            if not conexion:
                return None
            cursor = conexion.cursor(dictionary=True)
            cursor.execute("SELECT bloqueado FROM usuarios WHERE id_usuario = %s", (self.id_usuario,))
            fila = cursor.fetchone()
            cursor.close()
            conexion.commit()
            if fila is None:
                return "eliminada"
            return "bloqueada" if fila["bloqueado"] else "habilitada"
        except Exception:
            self._cerrar_conexion_vigilancia()
            return None

    def verificar_cuenta(self):
        estado = self.consultar_estado_cuenta()
        if estado is None or estado == "habilitada":
            return

        self.timer_cuenta.stop()
        self._establecer_estado_linea(0)
        self.estado_sesion_actualizado = True

        if estado == "bloqueada":
            mensaje = MENSAJE_CUENTA_INHABILITADA
        else:
            mensaje = "Tu cuenta ya no existe en el sistema."

        aviso = AvisoCuentaInhabilitada(self, "Sesión finalizada", f"{mensaje} Tu sesión se cerrará ahora.")
        aviso.exec()
        self.cerrar_sesion()

    def cerrar_sesion(self):
        self.cerrando_sesion = True
        if not self.estado_sesion_actualizado:
            self._establecer_estado_linea(0)
            self.estado_sesion_actualizado = True
        self.close()

    def cambiar_pagina(self, indice, boton_activo):
        claves_por_indice = {
            2: "usuarios", 3: "trabajadores", 4: "votacion",
            5: "asistencias", 6: "operativas", 7: "reportes"
        }
        clave = claves_por_indice.get(indice)
        if clave and not self.permisos.get(clave, False):
            return

        self.stacked_widget.setCurrentIndex(indice)
        if indice == 0 and hasattr(self.pagina_inicio, "cargar_datos"):
            self.pagina_inicio.cargar_datos()

        botones = [
            self.btn_inicio,
            self.btn_perfil,
            self.btn_usuarios,
            self.btn_trabajadores,
            self.btn_votacion,
            self.btn_asistencias,
            self.btn_operativas,
            self.btn_reportes
        ]
        for btn in botones:
            btn.setChecked(btn == boton_activo)

    def closeEvent(self, event):
        self.timer_cuenta.stop()
        if not self.estado_sesion_actualizado:
            self._establecer_estado_linea(0)
            self.estado_sesion_actualizado = True
        self._cerrar_conexion_vigilancia()

        if self.cerrando_sesion:
            if self.ventana_login:
                self.ventana_login.limpiar_formulario()
                self.ventana_login.show()
            event.accept()
        else:
            event.accept()
            QApplication.quit()


if __name__ == '__main__':
    app = QApplication(sys.argv)
    ventana = VentanaPrincipal()
    ventana.showMaximized()
    sys.exit(app.exec())