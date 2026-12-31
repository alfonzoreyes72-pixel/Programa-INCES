from PyQt6.QtWidgets import QWidget
from PyQt6.QtCore import Qt, QRectF
from PyQt6.QtGui import QPainter, QColor, QFont

COLOR_PISTA = QColor("#e9edf2")
COLOR_TEXTO = QColor("#333333")
COLOR_TEXTO_SUAVE = QColor("#777777")
COLOR_AZUL = QColor("#163e7a")

ANCHO_MAX_COLUMNA = 64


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
        y_base = self.height() - alto_texto - 2

        for i, (etiqueta, valor) in enumerate(self.items):
            x = i * ancho_columna
            alto_columna = max(2.0, (valor / maximo) * alto_util) if valor > 0 else 2.0
            ancho_barra = min(ancho_columna * 0.55, ANCHO_MAX_COLUMNA)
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