import json
import os
import sys
import traceback
from datetime import datetime
import mysql.connector
from mysql.connector import Error


class GestorBD:
    _instancia = None

    CONFIG_POR_DEFECTO = {
        "host": "127.0.0.1",
        "port": 3306,
        "database": "inces",
        "user": "root",
        "password": "",
    }

    ultimo_error = ""  # Texto del último fallo de conexión (útil para diagnosticar el .exe)

    def __new__(cls):
        if cls._instancia is None:
            cls._instancia = super(GestorBD, cls).__new__(cls)
            cls._instancia.conexion = None
            cls._instancia.conectar()
        return cls._instancia

    def _cargar_config(self):
        """Lee config_bd.json si existe; si no, usa los valores por defecto de XAMPP."""
        config = dict(self.CONFIG_POR_DEFECTO)

        rutas_posibles = []
        if getattr(sys, "frozen", False):
            rutas_posibles.append(os.path.dirname(os.path.abspath(sys.executable)))
            meipass = getattr(sys, "_MEIPASS", None)
            if meipass:
                rutas_posibles.append(meipass)
        carpeta_archivo = os.path.dirname(os.path.abspath(__file__))
        rutas_posibles.extend([
            os.getcwd(),
            carpeta_archivo,
            os.path.abspath(os.path.join(carpeta_archivo, "..")),
        ])

        for carpeta in rutas_posibles:
            ruta_json = os.path.join(carpeta, "config_bd.json")
            if os.path.isfile(ruta_json):
                try:
                    with open(ruta_json, "r", encoding="utf-8") as archivo:
                        datos = json.load(archivo)
                    for clave in config:
                        if clave in datos and datos[clave] is not None:
                            config[clave] = datos[clave]
                    break
                except Exception as e:
                    print(f"No se pudo leer {ruta_json}, usando configuración por defecto: {e}")

        return config

    def _registrar_error(self, e):
        """Guarda el motivo del fallo en pantalla y en inces_errores.log (junto al .exe o al programa)"""
        self.ultimo_error = f"{type(e).__name__}: {e}"
        print(f"Error al conectar a la base de datos: {self.ultimo_error}")
        try:
            carpeta = (os.path.dirname(os.path.abspath(sys.executable)) if getattr(sys, "frozen", False)
                       else os.path.dirname(os.path.abspath(__file__)))
            with open(os.path.join(carpeta, "inces_errores.log"), "a", encoding="utf-8") as log:
                log.write(f"[{datetime.now():%Y-%m-%d %H:%M:%S}] {traceback.format_exc()}\n")
        except Exception:
            pass

    def _descartar_conexion(self):
        """Cierra y descarta una conexión dañada o bloqueada."""
        if self.conexion is not None:
            try:
                self.conexion.close()
            except Exception:
                pass
            self.conexion = None

    def conectar(self):
        """Establece la conexión única con MySQL (XAMPP u otro servidor)."""
        try:
            conectado = False
            if self.conexion is not None:
                try:
                    conectado = self.conexion.is_connected()
                except Error:
                    self._descartar_conexion()
                    conectado = False

            if not conectado:
                config = self._cargar_config()
                self.conexion = mysql.connector.connect(
                    host=config["host"],
                    port=int(config["port"]),
                    database=config["database"],
                    user=config["user"],
                    password=config["password"],
                    buffered=True,       # Evita "Unread result found" en todos los cursores
                    charset="utf8mb4",   # Soporta tildes y ñ sin problemas
                    connect_timeout=5,   # Evita que el programa se congele si MySQL está apagado
                    use_pure=True,       # Implementación en Python puro: la extensión en C falla dentro del .exe
                )
        except Exception as e:  # No solo Error: en el .exe también pueden faltar módulos de mysql.connector
            self._registrar_error(e)
            self.conexion = None

    def obtener_conexion(self):
        """Devuelve la conexión activa, limpiando resultados pendientes o reconectando si hace falta."""
        try:
            if self.conexion is None:
                self.conectar()
                return self.conexion

            if getattr(self.conexion, "unread_result", False):
                try:
                    self.conexion.consume_results()
                except Exception:
                    self._descartar_conexion()
                    self.conectar()
                    return self.conexion

            if not self.conexion.is_connected():
                self._descartar_conexion()
                self.conectar()
        except Error:
            self._descartar_conexion()
            self.conectar()

        return self.conexion

    def cerrar(self):
        """Cierra la conexión global."""
        self._descartar_conexion()