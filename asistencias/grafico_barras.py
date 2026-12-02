from PyQt6.QtWidgets import QWidget
from PyQt6.QtCore import Qt, QRectF, QSize
from PyQt6.QtGui import QPainter, QColor, QFont, QFontMetrics

COLOR_PISTA = QColor("#e9edf2")
COLOR_TEXTO = QColor("#333333")
COLOR_TEXTO_SUAVE = QColor("#777777")
COLOR_AZUL = QColor("#163e7a")
COLOR_VERDE = QColor("#1b8a4b")
COLOR_AMBAR = QColor("#c77700")


def _texto_horas(segundos):
    """29100 -> '8 h 05'"""
    segundos = max(0, int(segundos))
    return f"{segundos // 3600} h {(segundos % 3600) // 60:02d}"


class GraficoBarras(QWidget):
    """
    Barras horizontales, una por persona, comparadas con su meta.
    Los datos son tuplas (etiqueta, segundos trabajados, segundos de meta).
    Verde = meta cumplida, azul = buen avance, ámbar = avance bajo.
    """
    ALTO_FILA = 28

    def __init__(self, parent=None, mensaje_vacio="Sin datos para mostrar"):
        super().__init__(parent)
        self.items = []
        self.mensaje_vacio = mensaje_vacio
        self.setMinimumHeight(64)
        self.setStyleSheet("background: transparent;")

    def set_datos(self, items):
        self.items = list(items)
        self.setMinimumHeight(max(64, len(self.items) * self.ALTO_FILA + 6))
        self.update()

    def sizeHint(self):
        return QSize(320, max(64, len(self.items) * self.ALTO_FILA + 6))

    def paintEvent(self, evento):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        fuente = QFont(self.font())
        fuente.setPointSize(9)
        painter.setFont(fuente)

        if not self.items:
            painter.setPen(COLOR_TEXTO_SUAVE)
            painter.drawText(QRectF(0, 0, self.width(), self.height()), Qt.AlignmentFlag.AlignCenter, self.mensaje_vacio)
            painter.end()
            return

        ancho_etiqueta = min(140, int(self.width() * 0.32))
        ancho_valor = 62
        x_barra = ancho_etiqueta + 8
        ancho_barra = max(20, self.width() - x_barra - ancho_valor - 8)
        metrica = QFontMetrics(fuente)

        for i, (etiqueta, segundos, meta) in enumerate(self.items):
            y = i * self.ALTO_FILA
            painter.setPen(COLOR_TEXTO)
            texto = metrica.elidedText(str(etiqueta), Qt.TextElideMode.ElideRight, ancho_etiqueta)
            painter.drawText(QRectF(0, y, ancho_etiqueta, self.ALTO_FILA),
                             Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, texto)

            # Pista gris y barra rellena
            alto_barra = 10
            y_barra = y + (self.ALTO_FILA - alto_barra) / 2
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(COLOR_PISTA)
            painter.drawRoundedRect(QRectF(x_barra, y_barra, ancho_barra, alto_barra), 5, 5)

            proporcion = (segundos / meta) if meta > 0 else 0
            color = COLOR_VERDE if proporcion >= 1 else (COLOR_AZUL if proporcion >= 0.75 else COLOR_AMBAR)
            relleno = min(1.0, proporcion) * ancho_barra
            if relleno > 0:
                painter.setBrush(color)
                painter.drawRoundedRect(QRectF(x_barra, y_barra, max(relleno, 8), alto_barra), 5, 5)

            painter.setPen(COLOR_TEXTO_SUAVE)
            painter.drawText(QRectF(x_barra + ancho_barra + 6, y, ancho_valor, self.ALTO_FILA),
                             Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, _texto_horas(segundos))
        painter.end()


class GraficoColumnas(QWidget):
    """
    Columnas verticales (por ejemplo, presentes por día).
    Los datos son tuplas (etiqueta, valor) y se puede dar una función para escribir el valor sobre cada columna.
    """

    def __init__(self, parent=None, formato_valor=None, mensaje_vacio="Sin datos para mostrar"):
        super().__init__(parent)
        self.items = []
        self.formato_valor = formato_valor or (lambda v: str(int(v)))
        self.mensaje_vacio = mensaje_vacio
        self.setMinimumHeight(110)
        self.setStyleSheet("background: transparent;")

    def set_datos(self, items):
        self.items = list(items)
        self.update()

    def paintEvent(self, evento):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        fuente = QFont(self.font())
        fuente.setPointSize(9)
        painter.setFont(fuente)

        if not self.items or all(v <= 0 for _, v in self.items):
            painter.setPen(COLOR_TEXTO_SUAVE)
            painter.drawText(QRectF(0, 0, self.width(), self.height()), Qt.AlignmentFlag.AlignCenter, self.mensaje_vacio)
            painter.end()
            return

        alto_texto = 16
        alto_util = self.height() - 2 * alto_texto - 4
        maximo = max(v for _, v in self.items) or 1
        ancho_columna = self.width() / len(self.items)

        for i, (etiqueta, valor) in enumerate(self.items):
            x = i * ancho_columna
            alto_columna = max(2.0, (valor / maximo) * alto_util) if valor > 0 else 2.0
            y_base = self.height() - alto_texto - 2
            ancho_barra = ancho_columna * 0.55
            rect = QRectF(x + (ancho_columna - ancho_barra) / 2, y_base - alto_columna, ancho_barra, alto_columna)

            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(COLOR_AZUL if valor > 0 else COLOR_PISTA)
            painter.drawRoundedRect(rect, 4, 4)

            painter.setPen(COLOR_TEXTO)
            painter.drawText(QRectF(x, rect.top() - alto_texto - 1, ancho_columna, alto_texto),
                             Qt.AlignmentFlag.AlignCenter, self.formato_valor(valor) if valor > 0 else "")
            painter.setPen(COLOR_TEXTO_SUAVE)
            painter.drawText(QRectF(x, y_base + 2, ancho_columna, alto_texto), Qt.AlignmentFlag.AlignCenter, str(etiqueta))
        painter.end()