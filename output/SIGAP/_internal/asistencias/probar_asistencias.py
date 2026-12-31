"""
Abre el módulo de asistencias SOLO, con datos ficticios, para probarlo sin tocar el programa real.

  - No usa database.py ni MySQL/XAMPP: se reemplaza por una base de datos en memoria.
  - Todo lo que se registre o se cambie aquí desaparece al cerrar la ventana.
  - Los datos se generan alrededor de la fecha de hoy, así que la semana actual siempre tiene información.

Uso (con este archivo en la carpeta del módulo, junto a ventana_asistencias.py):
    python probar_asistencias.py
"""
import os
import random
import re
import sqlite3
import sys
import types
from datetime import date, datetime, timedelta

_CARPETA = os.path.dirname(os.path.abspath(__file__))
if _CARPETA not in sys.path:
    sys.path.insert(0, _CARPETA)


# ==================== BASE DE DATOS FALSA (EN MEMORIA) ====================
def _traducir(sql):
    """Convierte lo poco de MySQL que usa el módulo a SQLite"""
    s = sql.strip()
    m = re.fullmatch(r"SHOW COLUMNS FROM (\w+)", s, re.I)
    if m:
        return f"SELECT name AS Field FROM pragma_table_info('{m.group(1)}')"
    s = s.replace("%s", "?")
    s = re.sub(r"\bNOW\(\)", "datetime('now','localtime')", s)
    s = re.sub(r"\bCURDATE\(\)", "date('now','localtime')", s)
    s = re.sub(r"\bCURTIME\(\)", "time('now','localtime')", s)
    s = re.sub(r"CONCAT\(([^()]*)\)", lambda x: "(" + " || ".join(a.strip() for a in x.group(1).split(",")) + ")", s)
    if "ON DUPLICATE KEY UPDATE" in s:
        s = s.replace("ON DUPLICATE KEY UPDATE", "ON CONFLICT(cedula_trabajador_fk) DO UPDATE SET")
        s = re.sub(r"VALUES\((\w+)\)", r"excluded.\1", s)
    return s


class _Cursor:
    def __init__(self, db, dictionary):
        self._db, self._dic, self._c = db, dictionary, None
        self.rowcount, self.lastrowid = -1, None

    def execute(self, sql, params=()):
        params = tuple(p.isoformat() if isinstance(p, date) else p for p in params)
        self._c = self._db.execute(_traducir(sql), params)
        self.rowcount, self.lastrowid = self._c.rowcount, self._c.lastrowid

    def _formato(self, fila):
        return dict(fila) if self._dic else tuple(fila)

    def fetchall(self):
        return [self._formato(f) for f in self._c.fetchall()]

    def fetchone(self):
        fila = self._c.fetchone()
        return None if fila is None else self._formato(fila)

    def close(self):
        if self._c is not None:
            self._c.close()


class _Conexion:
    def __init__(self):
        self.db = sqlite3.connect(":memory:")
        self.db.row_factory = sqlite3.Row

    def cursor(self, dictionary=False):
        return _Cursor(self.db, dictionary)

    def commit(self):
        self.db.commit()

    def rollback(self):
        self.db.rollback()


class GestorBD:
    """Reemplaza al GestorBD real: siempre devuelve la misma base en memoria, ya con datos de prueba"""
    _conexion = None

    def obtener_conexion(self):
        if GestorBD._conexion is None:
            GestorBD._conexion = _Conexion()
            _sembrar(GestorBD._conexion.db)
        return GestorBD._conexion


# Se instala antes de importar el módulo, para que nunca llegue a cargarse el database.py real
_falso = types.ModuleType("database")
_falso.GestorBD = GestorBD
sys.modules["database"] = _falso


# ==================== DATOS DE PRUEBA ====================
ESQUEMA = """
CREATE TABLE departamentos (id_departamento INTEGER PRIMARY KEY, nombre_departamento TEXT NOT NULL);
CREATE TABLE estados_laborales (id_estado_laboral INTEGER PRIMARY KEY, descripcion_estado TEXT NOT NULL);
CREATE TABLE trabajadores (
    cedula_trabajador INTEGER PRIMARY KEY, nombres TEXT NOT NULL, apellidos TEXT NOT NULL,
    id_departamento_fk INTEGER, id_estado_laboral_fk INTEGER);
CREATE TABLE asistencias (
    id_asistencia INTEGER PRIMARY KEY AUTOINCREMENT, cedula_trabajador_fk INTEGER NOT NULL, fecha TEXT NOT NULL,
    hora_entrada TEXT NOT NULL, hora_salida TEXT, observacion TEXT, registrado_por INTEGER,
    UNIQUE (cedula_trabajador_fk, fecha));
CREATE TABLE horarios_trabajadores (
    id_horario INTEGER PRIMARY KEY AUTOINCREMENT, cedula_trabajador_fk INTEGER UNIQUE,
    hora_entrada TEXT NOT NULL DEFAULT '08:00:00', hora_salida TEXT NOT NULL DEFAULT '16:00:00',
    tolerancia_min INTEGER NOT NULL DEFAULT 15, horas_semana REAL NOT NULL DEFAULT 40,
    dias_laborables TEXT NOT NULL DEFAULT '0,1,2,3,4', horas_por_dia TEXT);
CREATE TABLE incidencias (id_incidencia INTEGER PRIMARY KEY, tipo_incidencia TEXT NOT NULL, color TEXT NOT NULL DEFAULT 'gris');
CREATE TABLE novedades_operativas (
    id_novedad INTEGER PRIMARY KEY AUTOINCREMENT, cedula_trabajador_fk INTEGER NOT NULL, id_incidencia_fk INTEGER NOT NULL,
    fecha_inicio TEXT NOT NULL, fecha_fin TEXT, justificacion TEXT);
"""

DEPARTAMENTOS = [(1, "Recursos Humanos"), (2, "Administración"), (3, "Informática"), (4, "Mantenimiento")]
ESTADOS = [(2, "Trabajador fijo"), (3, "Retirado"), (4, "Contratado"), (5, "Jubilado"), (6, "Pasante")]
INCIDENCIAS = [(1, "Reposo", "rojo"), (2, "Vacaciones", "verde"), (3, "Permiso", "ambar"), (4, "Comisión", "azul")]

# cédula, nombres, apellidos, departamento, estado, (entrada, salida, días) propios; None = horario general
TRABAJADORES = [
    (12345678, "Ana", "Pérez", 1, 2, None),
    (15234567, "Luis", "Gómez", 2, 2, None),
    (18456789, "María", "Rodríguez", 3, 4, None),
    (20111222, "Carlos", "Mendoza", 4, 2, None),
    (21333444, "Elena", "Torres", 1, 6, None),
    (22555666, "José", "Ramírez", 2, 4, None),
    (14777888, "Rosa", "Silva", 3, 2, ((7, 30), (15, 30), (0, 1, 2, 3), 10)),   # 4 días: meta de 32 h
    (19888777, "Diego", "Salazar", 3, 6, ((9, 0), (15, 0), (0, 1, 2, 3, 4), 15)),  # 6 h x 5 días: meta de 30 h
    (17222333, "Julia", "Marín", 1, 2, ((8, 0), (16, 0), (0, 1, 2, 3, 4), 15)),  # Viernes sale a las 12:00: meta de 36 h
    (9999000, "Pedro", "Castillo", 4, 3, None),    # Retirado: no debe aparecer en ninguna parte
    (8111000, "Carmen", "Díaz", 2, 5, None),       # Jubilado: no debe aparecer en ninguna parte
]


def _hora(minutos):
    return f"{minutos // 60:02d}:{minutos % 60:02d}:00"


# Horas distintas según el día (día: (entrada, salida) en minutos desde la medianoche)
HORAS_POR_DIA = {17222333: {4: (8 * 60, 12 * 60)}}


def _sembrar(db):
    db.executescript(ESQUEMA)
    db.executemany("INSERT INTO departamentos VALUES (?, ?)", DEPARTAMENTOS)
    db.executemany("INSERT INTO estados_laborales VALUES (?, ?)", ESTADOS)
    db.executemany("INSERT INTO incidencias VALUES (?, ?, ?)", INCIDENCIAS)
    db.execute("INSERT INTO horarios_trabajadores (cedula_trabajador_fk) VALUES (NULL)")  # Horario general

    hoy = date.today()
    lunes = hoy - timedelta(days=hoy.weekday())
    ahora = datetime.now()
    minuto_actual = ahora.hour * 60 + ahora.minute

    # Novedades: Elena de vacaciones esta semana (lunes a jueves) y Luis en reposo desde hace 3 días
    novedades = [
        (21333444, 2, lunes, lunes + timedelta(days=3), "Vacaciones de prueba"),
        (15234567, 1, hoy - timedelta(days=3), hoy + timedelta(days=5), "Reposo de prueba"),
    ]
    db.executemany(
        "INSERT INTO novedades_operativas (cedula_trabajador_fk, id_incidencia_fk, fecha_inicio, fecha_fin, justificacion) "
        "VALUES (?, ?, ?, ?, ?)", [(c, i, a.isoformat(), b.isoformat(), j) for c, i, a, b, j in novedades])

    azar = random.Random(7)
    for cedula, nombres, apellidos, departamento, estado, propio in TRABAJADORES:
        db.execute("INSERT INTO trabajadores VALUES (?, ?, ?, ?, ?)", (cedula, nombres, apellidos, departamento, estado))
        if propio:
            (he, me), (hs, ms), dias, tolerancia = propio
            db.execute(
                "INSERT INTO horarios_trabajadores (cedula_trabajador_fk, hora_entrada, hora_salida, tolerancia_min, "
                "horas_semana, dias_laborables) VALUES (?, ?, ?, ?, ?, ?)",
                (cedula, _hora(he * 60 + me), _hora(hs * 60 + ms), tolerancia,
                 ((hs * 60 + ms) - (he * 60 + me)) / 60 * len(dias), ",".join(map(str, dias))))
            entrada_base, salida_base, dias_trabajo = he * 60 + me, hs * 60 + ms, dias
            especiales = HORAS_POR_DIA.get(cedula, {})
            if especiales:
                por_dia = {d: especiales.get(d, (entrada_base, salida_base)) for d in dias}
                db.execute("UPDATE horarios_trabajadores SET horas_por_dia = ?, horas_semana = ? WHERE cedula_trabajador_fk = ?",
                           (";".join(f"{d}={_hora(e)[:5]}-{_hora(s)[:5]}" for d, (e, s) in sorted(por_dia.items())),
                            sum(s - e for e, s in por_dia.values()) / 60, cedula))
        else:
            entrada_base, salida_base, dias_trabajo = 8 * 60, 16 * 60, (0, 1, 2, 3, 4)

        dia = lunes - timedelta(days=14)  # Dos semanas atrás hasta hoy
        while dia <= hoy:
            en_novedad = any(c == cedula and a <= dia <= b for c, _, a, b, _ in novedades)
            if dia.weekday() in dias_trabajo and not en_novedad and azar.random() < 0.88:
                base_e, base_s = HORAS_POR_DIA.get(cedula, {}).get(dia.weekday(), (entrada_base, salida_base))
                entrada = base_e + azar.choice([-10, -5, 0, 0, 3, 5, 10, 25, 45])
                salida = base_s + azar.randint(-5, 20)
                if dia == hoy:
                    if entrada > minuto_actual:
                        dia += timedelta(days=1)
                        continue
                    salida = None if minuto_actual < salida else salida
                elif azar.random() < 0.04:
                    salida = None  # Olvidó marcar la salida
                db.execute("INSERT INTO asistencias (cedula_trabajador_fk, fecha, hora_entrada, hora_salida) VALUES (?, ?, ?, ?)",
                           (cedula, dia.isoformat(), _hora(entrada), _hora(salida) if salida is not None else None))
            dia += timedelta(days=1)
    db.commit()


# ==================== VENTANA DE PRUEBA ====================
def main():
    from PyQt6.QtWidgets import QApplication, QWidget, QVBoxLayout, QLabel
    from PyQt6.QtCore import Qt

    app = QApplication(sys.argv)

    import asistencias_comunes
    asistencias_comunes._preparada = True  # La base en memoria ya viene lista: no hay nada que preparar

    from ventana_asistencias import VentanaAsistencias

    raiz = QWidget()
    raiz.setObjectName("raizPrueba")
    raiz.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
    raiz.setStyleSheet("QWidget#raizPrueba { background-color: #bfbdbe; }")
    raiz.setWindowTitle("Asistencias — MODO PRUEBA (datos ficticios)")
    layout = QVBoxLayout(raiz)
    layout.setContentsMargins(0, 10, 0, 0)
    aviso = QLabel("MODO PRUEBA · datos ficticios en memoria · nada de lo que hagas aquí se guarda ni toca la base de datos real")
    aviso.setAlignment(Qt.AlignmentFlag.AlignCenter)
    aviso.setFixedHeight(32)
    aviso.setStyleSheet(
        "background-color: #fff3dc; color: #8a5a00; font-size: 12px; font-weight: bold; "
        "border-radius: 16px; margin: 0px 20px;")
    layout.addWidget(aviso)
    layout.addWidget(VentanaAsistencias(id_usuario=None), stretch=1)
    raiz.resize(1100, 720)
    raiz.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()