#!/usr/bin/env python3
"""Pré-Visualização: visualizador e editor de imagens no estilo do Preview do macOS.

- Miniaturas na barra lateral (as imagens da pasta, ou as que foram abertas juntas); ← → trocam de imagem.
- Zoom: ⌘+ ⌘− ⌘0 (tamanho real) ⌘9 (ajustar à janela); ⌃/⌘ + roda; clique duplo alterna; arrastar move.
- Girar (⌘L ⌘R) e espelhar; seleção retangular, Cortar (⌘K), Copiar (⌘C), Ajustar Tamanho, Ajustar Cor.
- Marcação (⇧⌘A): caneta, retângulo, elipse, linha, seta e texto, com cor e espessura; clicar seleciona,
  arrastar move, Delete apaga.
- Desfazer/Refazer (⌘Z ⇧⌘Z). As mudanças são gravadas ao trocar de imagem ou fechar, como no Mac; o original
  fica guardado e Arquivo ▸ Reverter para o Original volta a ele.
- Exportar (JPEG, PNG, HEIC, TIFF, WebP, AVIF) com qualidade; Inspetor (⌘I) com dimensões e EXIF.
- Apresentação de Slides (⇧⌘F); Apagar (⌘⌫) manda para a Lixeira; Novo da Área de Transferência (⌘N).
- PDF: cada PDF abre numa janela própria (pdfprevia.py: miniaturas, índice, busca, marcação, assinatura,
  operações de página), instalada em /usr/local/share/pomar/previa/.
"""
import hashlib
import math
import os
import shutil
import struct
import subprocess
import sys
from datetime import datetime

try:
    import marca                      # comum/marca.py: nomes da marca ativa (Pomar, ou o pacote instalado)
except ImportError:
    sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'comum'))
    import marca
from PyQt5.QtCore import (QEvent, QPoint, QPointF, QRect, QRectF, QSize, QSizeF, QStandardPaths, QTimer, QUrl, Qt,
                          pyqtSignal)
from PyQt5.QtGui import (QColor, QFont, QFontMetrics, QIcon, QImage, QImageReader, QImageWriter, QKeySequence,
                         QMovie, QPainter, QPainterPath, QPalette, QPen, QPixmap, QPolygonF, QTransform)
from PyQt5.QtWidgets import (QAction, QApplication, QCheckBox, QColorDialog, QComboBox, QDialog, QDialogButtonBox,
                             QFileDialog, QFormLayout, QFrame, QHBoxLayout, QInputDialog, QLabel, QLineEdit,
                             QListWidget, QListWidgetItem, QMainWindow, QMenu, QMessageBox, QPushButton, QSlider, QSpinBox,
                             QStyle, QStyledItemDelegate, QVBoxLayout, QWidget)

__version__ = '1.0.0'
AZUL = QColor(10, 132, 255)
VERMELHO = QColor(255, 59, 48)
GRAVAVEIS = {'jpg', 'jpeg', 'png', 'webp', 'tif', 'tiff', 'bmp', 'heic', 'heif', 'avif', 'jxl'}
EXPORTAR = [('JPEG', 'jpg', True), ('PNG', 'png', False), ('HEIC', 'heic', True), ('TIFF', 'tif', False),
            ('WebP', 'webp', True), ('AVIF', 'avif', True)]
CORES = [QColor(255, 59, 48), QColor(255, 149, 0), QColor(255, 204, 0), QColor(52, 199, 89), QColor(10, 132, 255),
         QColor(175, 82, 222), QColor(0, 0, 0), QColor(255, 255, 255)]


def modulo_pdf():
    """O módulo da janela de PDF (pdfprevia.py ao lado, ou o instalado); None se faltar o Poppler."""
    for p in (os.path.dirname(os.path.abspath(__file__)), '/usr/local/share/pomar/previa'):
        if os.path.isfile(os.path.join(p, 'pdfprevia.py')) and p not in sys.path:
            sys.path.insert(0, p)
    try:
        import pdfdoc
        if not pdfdoc.disponivel():
            return None
        import pdfprevia
        return pdfprevia
    except ImportError:
        return None


def e_pdf(caminho):
    if os.path.splitext(caminho)[1].lower() == '.pdf':
        return True
    try:
        with open(caminho, 'rb') as f:
            return f.read(5) == b'%PDF-'
    except OSError:
        return False


def formatos_leitura():
    return {bytes(f).decode().lower() for f in QImageReader.supportedImageFormats()}


def e_imagem(caminho):
    return os.path.splitext(caminho)[1][1:].lower() in formatos_leitura()


def pasta_cache():
    base = os.environ.get('XDG_CACHE_HOME') or os.path.expanduser('~/.cache')
    p = os.path.join(base, 'macbook-previa', 'originais')
    os.makedirs(p, exist_ok=True)
    return p


def tema_escuro():
    v = os.environ.get('MACBOOK_APARENCIA', '').strip()       # testes e capturas
    if v in ('claro', 'escuro'):
        return v == 'escuro'
    try:
        with open(os.path.expanduser('~/.config/macbook-aparencia')) as f:
            return f.read().strip() == 'escuro'
    except OSError:
        return QApplication.palette().color(QPalette.Window).lightness() < 128


def ler_imagem(caminho, tam=None):
    r = QImageReader(caminho)
    r.setAutoTransform(True)                 # respeita a orientação do EXIF (fotos de celular)
    if tam:
        s = r.size()
        if s.isValid() and (s.width() > tam or s.height() > tam):
            r.setScaledSize(s.scaled(tam, tam, Qt.KeepAspectRatio))
    img = r.read()
    if not img.isNull() and img.format() not in (QImage.Format_ARGB32, QImage.Format_RGB32,
                                                 QImage.Format_ARGB32_Premultiplied):
        img = img.convertToFormat(QImage.Format_ARGB32 if img.hasAlphaChannel() else QImage.Format_RGB32)
    return img


def tamanho_legivel(n):
    for u in ('bytes', 'KB', 'MB', 'GB'):
        if n < 1000 or u == 'GB':
            return f'{n:.0f} {u}' if u == 'bytes' else f'{n:.1f} {u}'.replace('.', ',')
        n /= 1000


# ---------------------------------------------------------------- EXIF (só o que o Inspetor mostra)
TAGS_EXIF = {0x010F: 'Fabricante', 0x0110: 'Modelo', 0x9003: 'Data da foto', 0x829A: 'Exposição', 0x829D: 'Abertura',
             0x8827: 'ISO', 0x920A: 'Distância focal', 0xA434: 'Lente', 0x0131: 'Software'}


def ler_exif(caminho):
    """EXIF de JPEG, sem bibliotecas: {nome: texto}."""
    try:
        with open(caminho, 'rb') as f:
            d = f.read(256 * 1024)
    except OSError:
        return {}
    if d[:2] != b'\xff\xd8':
        return {}
    i = 2
    while i + 4 < len(d):
        if d[i] != 0xFF:
            return {}
        marca, tam = d[i + 1], struct.unpack('>H', d[i + 2:i + 4])[0]
        if marca == 0xE1 and d[i + 4:i + 10] == b'Exif\x00\x00':
            return _tiff(d[i + 10:i + 2 + tam])
        i += 2 + tam
    return {}


def _tiff(t):
    if len(t) < 8:
        return {}
    e = '<' if t[:2] == b'II' else '>'
    out = {}

    def ler_ifd(pos, prof=0):
        if pos + 2 > len(t) or prof > 2:
            return
        n = struct.unpack(e + 'H', t[pos:pos + 2])[0]
        for k in range(n):
            p = pos + 2 + 12 * k
            if p + 12 > len(t):
                return
            tag, tipo, cont = struct.unpack(e + 'HHI', t[p:p + 8])
            val = t[p + 8:p + 12]
            off = struct.unpack(e + 'I', val)[0]
            if tag == 0x8769:                                   # sub-IFD do EXIF
                ler_ifd(off, prof + 1)
                continue
            if tag not in TAGS_EXIF:
                continue
            try:
                if tipo == 2:
                    raw = val[:cont] if cont <= 4 else t[off:off + cont]
                    v = raw.split(b'\x00')[0].decode('utf-8', 'replace').strip()
                elif tipo == 3:
                    v = struct.unpack(e + 'H', val[:2])[0]
                elif tipo == 4:
                    v = off
                elif tipo in (5, 10):
                    a, b = struct.unpack(e + ('II' if tipo == 5 else 'ii'), t[off:off + 8])
                    v = a / b if b else 0
                else:
                    continue
            except struct.error:
                continue
            nome = TAGS_EXIF[tag]
            if nome == 'Exposição' and isinstance(v, float) and v:
                v = f'1/{round(1 / v)} s' if v < 1 else f'{v:g} s'
            elif nome == 'Abertura' and isinstance(v, float):
                v = f'ƒ/{v:.1f}'.replace('.0', '')
            elif nome == 'Distância focal' and isinstance(v, float):
                v = f'{v:.0f} mm'
            elif nome == 'Data da foto' and isinstance(v, str) and len(v) >= 16:
                v = f'{v[8:10]}/{v[5:7]}/{v[0:4]} {v[11:16]}'
            out[nome] = str(v)
    try:
        ler_ifd(struct.unpack(e + 'I', t[4:8])[0])
    except struct.error:
        pass
    return out


# ---------------------------------------------------------------- ajustes de cor (numpy)
def ajustar_cor(img, exposicao=0, contraste=0, saturacao=0, temperatura=0, sepia=0):
    """Valores de -100 a 100 (sépia de 0 a 100). Devolve uma QImage nova."""
    import numpy as np
    src = img.convertToFormat(QImage.Format_ARGB32)
    w, h = src.width(), src.height()
    ptr = src.constBits()
    ptr.setsize(h * src.bytesPerLine())
    a = np.frombuffer(ptr, np.uint8).reshape(h, src.bytesPerLine())[:, :w * 4].reshape(h, w, 4).astype(np.float32)
    bgr = a[..., :3]
    if exposicao:
        bgr *= 2 ** (exposicao / 50)
    if contraste:
        k = 1 + contraste / 100
        bgr = (bgr - 128) * k + 128
    if saturacao:
        l = bgr[..., 0:1] * 0.114 + bgr[..., 1:2] * 0.587 + bgr[..., 2:3] * 0.299
        bgr = l + (bgr - l) * (1 + saturacao / 100)
    if temperatura:
        t = temperatura / 100 * 40
        bgr[..., 2] += t
        bgr[..., 0] -= t
    if sepia:
        b, g, r = bgr[..., 0], bgr[..., 1], bgr[..., 2]
        sr = r * .393 + g * .769 + b * .189
        sg = r * .349 + g * .686 + b * .168
        sb = r * .272 + g * .534 + b * .131
        f = sepia / 100
        bgr = np.stack([b * (1 - f) + sb * f, g * (1 - f) + sg * f, r * (1 - f) + sr * f], 2)
    out = np.concatenate([np.clip(bgr, 0, 255), a[..., 3:4]], 2).astype(np.uint8)
    out = np.ascontiguousarray(out)
    return QImage(out.data, w, h, 4 * w, QImage.Format_ARGB32).copy()


# ---------------------------------------------------------------- marcação
class Anotacao:
    def __init__(self, tipo, cor, esp, pontos=None, texto=''):
        self.tipo, self.cor, self.esp = tipo, QColor(cor), esp
        self.pontos = list(pontos or [])        # em coordenadas da imagem
        self.texto = texto

    def copia(self):
        return Anotacao(self.tipo, self.cor, self.esp, [QPointF(p) for p in self.pontos], self.texto)

    def fonte(self):
        f = QFont()
        f.setPixelSize(max(12, int(self.esp * 6)))
        f.setBold(True)
        return f

    def caixa(self):
        if self.tipo == 'texto' and self.pontos:
            fm = QFontMetrics(self.fonte())
            r = fm.boundingRect(QRect(0, 0, 4000, 4000), Qt.AlignLeft, self.texto)
            return QRectF(self.pontos[0], QSizeF(r.width() + 4, r.height() + 4))
        if not self.pontos:
            return QRectF()
        xs = [p.x() for p in self.pontos]
        ys = [p.y() for p in self.pontos]
        m = self.esp
        return QRectF(min(xs) - m, min(ys) - m, max(xs) - min(xs) + 2 * m, max(ys) - min(ys) + 2 * m)

    def mover(self, d):
        self.pontos = [p + d for p in self.pontos]

    def desenhar(self, p):
        caneta = QPen(self.cor, self.esp, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin)
        p.setPen(caneta)
        p.setBrush(Qt.NoBrush)
        if self.tipo == 'caneta' and len(self.pontos) > 1:
            cam = QPainterPath(self.pontos[0])
            for q in self.pontos[1:]:
                cam.lineTo(q)
            p.drawPath(cam)
        elif self.tipo in ('retangulo', 'elipse') and len(self.pontos) == 2:
            r = QRectF(self.pontos[0], self.pontos[1]).normalized()
            (p.drawRect if self.tipo == 'retangulo' else p.drawEllipse)(r)
        elif self.tipo in ('linha', 'seta') and len(self.pontos) == 2:
            a, b = self.pontos
            p.drawLine(a, b)
            if self.tipo == 'seta':
                ang = math.atan2(b.y() - a.y(), b.x() - a.x())
                t = 4 + self.esp * 3
                pts = [b, b - QPointF(t * math.cos(ang - 0.45), t * math.sin(ang - 0.45)),
                       b - QPointF(t * math.cos(ang + 0.45), t * math.sin(ang + 0.45))]
                p.setBrush(self.cor)
                p.drawPolygon(QPolygonF(pts))
        elif self.tipo == 'texto' and self.pontos:
            p.setFont(self.fonte())
            p.drawText(self.caixa(), Qt.AlignLeft | Qt.AlignTop, self.texto)


def achatar(img, anotacoes):
    """A imagem com as marcações gravadas nela."""
    if not anotacoes:
        return img
    out = img.convertToFormat(QImage.Format_ARGB32_Premultiplied if img.hasAlphaChannel() else QImage.Format_RGB32)
    p = QPainter(out)
    p.setRenderHint(QPainter.Antialiasing)
    p.setRenderHint(QPainter.TextAntialiasing)
    for a in anotacoes:
        a.desenhar(p)
    p.end()
    return out


# ---------------------------------------------------------------- documento
class Documento:
    """Uma imagem aberta: o conteúdo atual, as marcações e o histórico."""

    def __init__(self, caminho=None, img=None):
        self.caminho = caminho
        self.img = img if img is not None else (ler_imagem(caminho) if caminho else QImage())
        self.anot = []
        self.desfazer_pilha, self.refazer_pilha = [], []
        self.modificado = False
        self.marco = 0                       # tamanho do histórico no último salvamento
        self.animado = False
        if caminho and caminho.lower().endswith(('.gif', '.webp', '.apng', '.mng')):
            r = QImageReader(caminho)
            self.animado = r.supportsAnimation() and r.imageCount() > 1

    def _foto(self):
        return (self.img, [a.copia() for a in self.anot])

    def antes(self):
        self.desfazer_pilha.append(self._foto())
        del self.desfazer_pilha[:-40]
        self.refazer_pilha.clear()
        self.modificado = True

    def desfazer(self):
        if not self.desfazer_pilha:
            return False
        self.refazer_pilha.append(self._foto())
        self.img, self.anot = self.desfazer_pilha.pop()
        self.modificado = len(self.desfazer_pilha) != self.marco
        return True

    def refazer(self):
        if not self.refazer_pilha:
            return False
        self.desfazer_pilha.append(self._foto())
        self.img, self.anot = self.refazer_pilha.pop()
        self.modificado = len(self.desfazer_pilha) != self.marco
        return True

    def transformar(self, t):
        """Gira/espelha a imagem e as marcações juntas."""
        self.antes()
        w, h = self.img.width(), self.img.height()
        self.img = self.img.transformed(t, Qt.SmoothTransformation)
        r = t.mapRect(QRectF(0, 0, w, h))
        for a in self.anot:
            a.pontos = [t.map(p) - r.topLeft() for p in a.pontos]

    def girar(self, graus):
        self.transformar(QTransform().rotate(graus))

    def espelhar(self, horizontal=True):
        self.transformar(QTransform().scale(-1, 1) if horizontal else QTransform().scale(1, -1))

    def cortar(self, r):
        r = r.toRect().intersected(self.img.rect()) if isinstance(r, QRectF) else r.intersected(self.img.rect())
        if r.width() < 2 or r.height() < 2:
            return False
        self.antes()
        self.img = self.img.copy(r)
        for a in self.anot:
            a.mover(-QPointF(r.topLeft()))
        return True

    def redimensionar(self, w, h):
        self.antes()
        sx, sy = w / self.img.width(), h / self.img.height()
        self.img = self.img.scaled(w, h, Qt.IgnoreAspectRatio, Qt.SmoothTransformation)
        for a in self.anot:
            a.pontos = [QPointF(p.x() * sx, p.y() * sy) for p in a.pontos]
            a.esp = max(1, a.esp * (sx + sy) / 2)

    def final(self):
        return achatar(self.img, self.anot)

    def gravavel(self):
        return bool(self.caminho) and os.path.splitext(self.caminho)[1][1:].lower() in GRAVAVEIS and not self.animado

    def guardar_original(self):
        """Antes da 1ª gravação por cima, uma cópia do original (para Reverter)."""
        if not self.caminho or not os.path.exists(self.caminho):
            return
        dest = caminho_original(self.caminho)
        if not os.path.exists(dest):
            shutil.copy2(self.caminho, dest)

    def gravar(self):
        if not self.modificado or not self.gravavel():
            return False
        self.guardar_original()
        ext = os.path.splitext(self.caminho)[1][1:].lower()
        img = self.final()
        if ext in ('jpg', 'jpeg') and img.hasAlphaChannel():
            img = img.convertToFormat(QImage.Format_RGB32)
        w = QImageWriter(self.caminho)
        if ext in ('jpg', 'jpeg', 'webp', 'heic', 'heif', 'avif'):
            w.setQuality(95)
        ok = w.write(img)
        if ok:
            self.modificado = False
            self.marco = len(self.desfazer_pilha)
        return ok


def caminho_original(caminho):
    h = hashlib.sha1(os.path.abspath(caminho).encode()).hexdigest()[:20]
    return os.path.join(pasta_cache(), h + os.path.splitext(caminho)[1].lower())


# ---------------------------------------------------------------- símbolos da barra
def simbolo(nome, cor, tam=18):
    px = QPixmap(tam, tam)
    px.fill(Qt.transparent)
    p = QPainter(px)
    p.setRenderHint(QPainter.Antialiasing)
    p.scale(tam / 24, tam / 24)
    lp = QPen(cor, 1.8, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin)
    p.setPen(lp)
    p.setBrush(Qt.NoBrush)
    if nome == 'lateral':
        p.drawRoundedRect(QRectF(3, 5, 18, 14), 2.5, 2.5)
        p.drawLine(QPointF(9, 5), QPointF(9, 19))
    elif nome in ('zoom+', 'zoom-'):
        p.drawEllipse(QRectF(4, 4, 12, 12))
        p.drawLine(QPointF(14.5, 14.5), QPointF(20, 20))
        p.drawLine(QPointF(7, 10), QPointF(13, 10))
        if nome == 'zoom+':
            p.drawLine(QPointF(10, 7), QPointF(10, 13))
    elif nome == 'marcacao':
        p.drawEllipse(QRectF(3, 3, 18, 18))
        cam = QPainterPath()
        cam.moveTo(8, 16)
        cam.lineTo(9, 13)
        cam.lineTo(15, 7)
        cam.lineTo(17, 9)
        cam.lineTo(11, 15)
        cam.closeSubpath()
        p.drawPath(cam)
    elif nome in ('girar', 'girar-d'):
        if nome == 'girar-d':
            p.translate(24, 0)
            p.scale(-1, 1)
        p.drawRoundedRect(QRectF(8, 10, 12, 10), 1.5, 1.5)
        cam = QPainterPath()
        cam.moveTo(5, 13)
        cam.cubicTo(5, 7, 9, 4, 14, 5)
        p.drawPath(cam)
        p.drawLine(QPointF(5, 13), QPointF(2.5, 10.5))
        p.drawLine(QPointF(5, 13), QPointF(7.5, 10.5))
    elif nome == 'selecao':
        p.setPen(QPen(cor, 1.8, Qt.DashLine))
        p.drawRect(QRectF(4, 6, 16, 12))
    elif nome == 'caneta':
        cam = QPainterPath()
        cam.moveTo(3, 18)
        cam.cubicTo(7, 8, 11, 22, 15, 12)
        cam.cubicTo(17, 7, 19, 9, 21, 6)
        p.drawPath(cam)
    elif nome == 'retangulo':
        p.drawRect(QRectF(4, 6, 16, 12))
    elif nome == 'elipse':
        p.drawEllipse(QRectF(3, 6, 18, 12))
    elif nome == 'linha':
        p.drawLine(QPointF(4, 19), QPointF(20, 5))
    elif nome == 'seta':
        p.drawLine(QPointF(4, 19), QPointF(19, 6))
        p.setBrush(cor)
        p.drawPolygon(QPolygonF([QPointF(20, 4), QPointF(13, 6.5), QPointF(17.5, 11)]))
    elif nome == 'texto':
        f = QFont()
        f.setPixelSize(18)
        f.setBold(True)
        p.setFont(f)
        p.drawText(QRectF(0, 0, 24, 24), Qt.AlignCenter, 'A')
    elif nome == 'cortar':
        p.drawLine(QPointF(7, 3), QPointF(7, 17))
        p.drawLine(QPointF(7, 17), QPointF(21, 17))
        p.drawLine(QPointF(3, 7), QPointF(17, 7))
        p.drawLine(QPointF(17, 7), QPointF(17, 21))
    elif nome == 'cor':
        p.drawEllipse(QRectF(3, 3, 18, 18))
        p.setPen(Qt.NoPen)
        p.setBrush(cor)
        cam = QPainterPath()
        cam.moveTo(12, 3)
        cam.arcTo(QRectF(3, 3, 18, 18), 90, 180)
        p.drawPath(cam)
    elif nome == 'tamanho':
        p.drawRect(QRectF(3, 9, 12, 12))
        p.drawLine(QPointF(12, 12), QPointF(20, 4))
        p.drawLine(QPointF(14, 4), QPointF(20, 4))
        p.drawLine(QPointF(20, 4), QPointF(20, 10))
    elif nome == 'traco':
        for y, w in ((7, 1.2), (12, 2.4), (18, 4.0)):
            p.setPen(QPen(cor, w, Qt.SolidLine, Qt.RoundCap))
            p.drawLine(QPointF(4, y), QPointF(20, y))
    elif nome == 'info':
        p.drawEllipse(QRectF(3, 3, 18, 18))
        p.drawLine(QPointF(12, 11), QPointF(12, 17))
        p.setBrush(cor)
        p.setPen(Qt.NoPen)
        p.drawEllipse(QPointF(12, 7.5), 1.3, 1.3)
    p.end()
    return px


class Faixa(QWidget):
    """Barra pintada à mão: o Kvantum ignora o fundo vindo de folha de estilo."""

    def paintEvent(self, e):
        p = QPainter(self)
        escuro = tema_escuro()
        p.fillRect(self.rect(), QColor(44, 44, 47) if escuro else QColor(242, 242, 244))
        p.setPen(QColor(0, 0, 0, 110) if escuro else QColor(0, 0, 0, 40))
        p.drawLine(0, self.height() - 1, self.width(), self.height() - 1)


class DelegadoMiniatura(QStyledItemDelegate):
    """Miniatura centrada, com o nome embaixo; a escolhida ganha moldura azul como no Preview."""

    def sizeHint(self, op, idx):
        return QSize(150, 128)

    def paint(self, p, op, idx):
        p.save()
        p.setRenderHint(QPainter.Antialiasing)
        p.setRenderHint(QPainter.SmoothPixmapTransform)
        r = QRectF(op.rect)
        escolhida = bool(op.state & QStyle.State_Selected)
        icone = idx.data(Qt.DecorationRole)
        area = QRectF(r.left() + 15, r.top() + 8, r.width() - 30, 84)
        if isinstance(icone, QIcon) and not icone.isNull():
            px = icone.pixmap(240, 240)
            s = QSizeF(px.size()).scaled(area.size(), Qt.KeepAspectRatio)
            alvo = QRectF(area.center().x() - s.width() / 2, area.center().y() - s.height() / 2, s.width(), s.height())
        else:
            px, alvo = None, area.adjusted(20, 10, -20, -10)
        if escolhida:
            cam = QPainterPath()
            cam.addRoundedRect(alvo.adjusted(-4, -4, 4, 4), 6, 6)
            p.fillPath(cam, QColor(128, 128, 128, 90))
        if px:
            p.drawPixmap(alvo, px, QRectF(px.rect()))
        else:
            p.fillRect(alvo, QColor(128, 128, 128, 50))
        escuro = tema_escuro()
        f = QFont(op.font)
        f.setPixelSize(11)
        p.setFont(f)
        nome = QFontMetrics(f).elidedText(idx.data(Qt.DisplayRole) or '', Qt.ElideMiddle, int(r.width() - 16))
        tr = QRectF(r.left() + 8, r.top() + 100, r.width() - 16, 18)
        if escolhida:
            w = QFontMetrics(f).horizontalAdvance(nome) + 14
            pill = QRectF(tr.center().x() - w / 2, tr.top(), w, tr.height())
            cam = QPainterPath()
            cam.addRoundedRect(pill, 5, 5)
            p.fillPath(cam, AZUL)
            p.setPen(Qt.white)
        else:
            p.setPen(QColor(220, 220, 225) if escuro else QColor(60, 60, 66))
        p.drawText(tr, Qt.AlignCenter, nome)
        p.restore()


class Botao(QWidget):
    clicado = pyqtSignal()

    def __init__(self, nome, dica='', marcavel=False):
        super().__init__()
        self.nome, self.marcavel, self.marcado = nome, marcavel, False
        self.cor_extra = None
        self.setFixedSize(32, 28)
        self.setToolTip(dica)
        self.setCursor(Qt.PointingHandCursor)

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        texto = QColor(235, 235, 240) if tema_escuro() else QColor(60, 60, 66)
        if not self.isEnabled():
            p.setOpacity(0.35)
        if self.marcado:
            cam = QPainterPath()
            cam.addRoundedRect(QRectF(self.rect()).adjusted(1, 1, -1, -1), 6, 6)
            p.fillPath(cam, QColor(128, 128, 128, 80))
        cor = self.cor_extra if self.nome == 'cor' and self.cor_extra else texto
        if self.nome == 'cor':
            p.drawPixmap(7, 5, simbolo('cor', cor, 18))
        else:
            p.drawPixmap(7, 5, simbolo(self.nome, texto, 18))

    def mouseReleaseEvent(self, e):
        if self.rect().contains(e.pos()) and self.isEnabled():
            if self.marcavel:
                self.marcado = not self.marcado
                self.update()
            self.clicado.emit()


# ---------------------------------------------------------------- a imagem na tela
class Vista(QWidget):
    """Mostra a imagem com zoom e deslocamento; seleção e marcação por cima."""
    mudou_zoom = pyqtSignal()
    editou = pyqtSignal()
    duplo = pyqtSignal()

    def __init__(self):
        super().__init__()
        self.doc = None
        self.ajustar = True
        self.escala = 1.0
        self.desl = QPointF(0, 0)
        self.ferramenta = None             # None (mover) | selecao | caneta | retangulo | elipse | linha | seta | texto
        self.cor = QColor(255, 59, 48)
        self.esp = 3
        self.sel = QRectF()                # seleção em coordenadas da imagem
        self.desenhando = None
        self.escolhida = None              # marcação selecionada
        self.arraste = None
        self.quadro = None                 # quadro atual de GIF animado
        self.filme = None
        self.setMouseTracking(True)
        self.setFocusPolicy(Qt.StrongFocus)
        self.setMinimumSize(200, 200)

    def definir(self, doc):
        self.doc = doc
        self.sel = QRectF()
        self.escolhida = None
        self.ajustar = True
        if self.filme:
            self.filme.stop()
            self.filme = None
        self.quadro = None
        if doc and doc.animado:
            self.filme = QMovie(doc.caminho)
            self.filme.frameChanged.connect(lambda _: (setattr(self, 'quadro', self.filme.currentImage()),
                                                       self.update()))
            self.filme.start()
        self._recalcular()
        self.update()

    # ---------- geometria
    def tam_img(self):
        return QSizeF(self.doc.img.size()) if self.doc and not self.doc.img.isNull() else QSizeF(1, 1)

    def escala_ajuste(self):
        s = self.tam_img()
        return min(1.0, (self.width() - 24) / s.width(), (self.height() - 24) / s.height())

    def _recalcular(self):
        if self.ajustar:
            self.escala = max(0.01, self.escala_ajuste())
        self._limitar()
        self.mudou_zoom.emit()

    def _limitar(self):
        s = self.tam_img() * self.escala
        W, H = self.width(), self.height()
        x = (W - s.width()) / 2 if s.width() <= W else max(W - s.width(), min(0, self.desl.x()))
        y = (H - s.height()) / 2 if s.height() <= H else max(H - s.height(), min(0, self.desl.y()))
        self.desl = QPointF(x, y)

    def para_img(self, p):
        return (QPointF(p) - self.desl) / self.escala

    def para_tela(self, p):
        return QPointF(p) * self.escala + self.desl

    def ret_tela(self, r):
        return QRectF(self.para_tela(r.topLeft()), self.para_tela(r.bottomRight()))

    def definir_escala(self, s, centro=None):
        centro = QPointF(centro) if centro is not None else QPointF(self.width() / 2, self.height() / 2)
        antes = self.para_img(centro)
        self.ajustar = False
        self.escala = max(0.02, min(16.0, s))
        self.desl = centro - antes * self.escala
        self._limitar()
        self.mudou_zoom.emit()
        self.update()

    def zoom(self, fator, centro=None):
        self.definir_escala(self.escala * fator, centro)

    def ajustar_janela(self):
        self.ajustar = True
        self._recalcular()
        self.update()

    def resizeEvent(self, e):
        self._recalcular()

    # ---------- desenho
    def paintEvent(self, e):
        p = QPainter(self)
        p.fillRect(self.rect(), QColor(30, 30, 32) if tema_escuro() else QColor(236, 236, 238))
        if not self.doc or self.doc.img.isNull():
            return
        p.setRenderHint(QPainter.SmoothPixmapTransform, self.escala < 2)
        alvo = QRectF(self.desl, self.tam_img() * self.escala)
        img = self.quadro if self.quadro is not None else self.doc.img
        if img.hasAlphaChannel():                       # xadrez por trás das transparências
            p.save()
            p.setClipRect(alvo)
            q = 8
            for yy in range(int(alvo.top()), int(alvo.bottom()) + q, q):
                for xx in range(int(alvo.left()), int(alvo.right()) + q, q):
                    if ((xx - int(alvo.left())) // q + (yy - int(alvo.top())) // q) % 2:
                        p.fillRect(xx, yy, q, q, QColor(204, 204, 204))
                    else:
                        p.fillRect(xx, yy, q, q, QColor(255, 255, 255))
            p.restore()
        p.drawImage(alvo, img)
        p.setRenderHint(QPainter.Antialiasing)
        p.save()
        p.translate(self.desl)
        p.scale(self.escala, self.escala)
        for a in self.doc.anot + ([self.desenhando] if self.desenhando else []):
            a.desenhar(p)
        p.restore()
        if self.escolhida is not None and self.escolhida in self.doc.anot:
            r = self.ret_tela(self.escolhida.caixa()).adjusted(-3, -3, 3, 3)
            p.setPen(QPen(AZUL, 1, Qt.DashLine))
            p.setBrush(Qt.NoBrush)
            p.drawRect(r)
        if not self.sel.isEmpty():
            r = self.ret_tela(self.sel)
            fora = QPainterPath()
            fora.addRect(QRectF(self.rect()))
            dentro = QPainterPath()
            dentro.addRect(r)
            p.fillPath(fora.subtracted(dentro), QColor(0, 0, 0, 90))
            p.setPen(QPen(QColor(255, 255, 255), 1, Qt.DashLine))
            p.drawRect(r)
            txt = f'{int(self.sel.width())} × {int(self.sel.height())}'
            f = QFont(self.font())
            f.setPixelSize(11)
            p.setFont(f)
            fm = QFontMetrics(f)
            caixa = QRectF(r.left(), r.top() - 20, fm.horizontalAdvance(txt) + 12, 18)
            if caixa.top() < 0:
                caixa.moveTop(r.top() + 4)
            cam = QPainterPath()
            cam.addRoundedRect(caixa, 4, 4)
            p.fillPath(cam, QColor(0, 0, 0, 160))
            p.setPen(Qt.white)
            p.drawText(caixa, Qt.AlignCenter, txt)

    # ---------- mouse
    def _anot_em(self, pi):
        for a in reversed(self.doc.anot):
            if a.caixa().adjusted(-4, -4, 4, 4).contains(pi):
                return a
        return None

    def mousePressEvent(self, e):
        if not self.doc or e.button() != Qt.LeftButton:
            return
        pi = self.para_img(e.pos())
        f = self.ferramenta
        alvo = self._anot_em(pi) if self.doc.anot else None
        if f in (None, 'selecao', 'texto') and alvo is not None:
            self.escolhida = alvo
            self.arraste = ('anot', pi, False)
            self.update()
            return
        self.escolhida = None
        if f == 'selecao':
            self.arraste = ('sel', pi)
            self.sel = QRectF(pi, QSizeF(0, 0))
        elif f in ('caneta', 'retangulo', 'elipse', 'linha', 'seta'):
            self.desenhando = Anotacao(f, self.cor, self.esp, [pi] if f == 'caneta' else [pi, pi])
        elif f == 'texto':
            texto, ok = QInputDialog.getText(self, 'Texto', 'Texto:')
            if ok and texto:
                self.doc.antes()
                self.doc.anot.append(Anotacao('texto', self.cor, self.esp, [pi], texto))
                self.editou.emit()
        else:
            self.sel = QRectF()
            self.arraste = ('mao', QPointF(e.pos()), QPointF(self.desl))
            self.setCursor(Qt.ClosedHandCursor)
        self.update()

    def mouseMoveEvent(self, e):
        if not self.doc:
            return
        pi = self.para_img(e.pos())
        if self.desenhando:
            if self.desenhando.tipo == 'caneta':
                self.desenhando.pontos.append(pi)
            else:
                self.desenhando.pontos[1] = pi
            self.update()
        elif self.arraste and self.arraste[0] == 'sel':
            s = self.tam_img()
            q = QPointF(max(0, min(s.width(), pi.x())), max(0, min(s.height(), pi.y())))
            self.sel = QRectF(self.arraste[1], q).normalized()
            self.update()
        elif self.arraste and self.arraste[0] == 'anot' and self.escolhida is not None:
            if not self.arraste[2]:
                self.doc.antes()
                self.arraste = ('anot', self.arraste[1], True)
            self.escolhida.mover(pi - self.arraste[1])
            self.arraste = ('anot', pi, True)
            self.update()
        elif self.arraste and self.arraste[0] == 'mao':
            self.desl = self.arraste[2] + (QPointF(e.pos()) - self.arraste[1])
            self._limitar()
            self.update()
        elif self.ferramenta is None:
            grande = self.tam_img().width() * self.escala > self.width() or \
                self.tam_img().height() * self.escala > self.height()
            self.setCursor(Qt.OpenHandCursor if grande else Qt.ArrowCursor)
        else:
            self.setCursor(Qt.CrossCursor)

    def mouseReleaseEvent(self, e):
        if self.desenhando:
            a = self.desenhando
            self.desenhando = None
            if a.caixa().width() > 2 or a.caixa().height() > 2:
                self.doc.antes()
                self.doc.anot.append(a)
                self.editou.emit()
        elif self.arraste and self.arraste[0] == 'sel' and (self.sel.width() < 3 or self.sel.height() < 3):
            self.sel = QRectF()
        elif self.arraste and self.arraste[0] == 'anot' and self.arraste[2]:
            self.editou.emit()
        if self.arraste and self.arraste[0] == 'mao':
            self.setCursor(Qt.OpenHandCursor)
        self.arraste = None
        self.update()

    def mouseDoubleClickEvent(self, e):
        if self.escolhida is not None and self.escolhida.tipo == 'texto':
            texto, ok = QInputDialog.getText(self, 'Texto', 'Texto:', QLineEdit.Normal, self.escolhida.texto)
            if ok and texto:
                self.doc.antes()
                self.escolhida.texto = texto
                self.editou.emit()
                self.update()
            return
        if self.ferramenta is None:
            if self.ajustar:
                self.definir_escala(1.0, e.pos())
            else:
                self.ajustar_janela()
            self.duplo.emit()

    def wheelEvent(self, e):
        if e.modifiers() & (Qt.ControlModifier | Qt.MetaModifier):
            d = e.angleDelta().y()
            self.zoom(1.0 + 0.0015 * d if abs(d) < 120 else (1.25 if d > 0 else 0.8), e.pos())
            return
        if e.pixelDelta().isNull():
            d = QPointF(e.angleDelta()) / 2
        else:
            d = QPointF(e.pixelDelta())
        self.desl += d
        self._limitar()
        self.update()

    def apagar_escolhida(self):
        if self.escolhida is not None and self.escolhida in self.doc.anot:
            self.doc.antes()
            self.doc.anot.remove(self.escolhida)
            self.escolhida = None
            self.editou.emit()
            self.update()
            return True
        return False


# ---------------------------------------------------------------- diálogos
class DialogoTamanho(QDialog):
    def __init__(self, pai, w, h):
        super().__init__(pai)
        self.setWindowTitle('Ajustar Tamanho')
        self.w0, self.h0 = w, h
        f = QFormLayout(self)
        self.larg = QSpinBox()
        self.alt = QSpinBox()
        for s, v in ((self.larg, w), (self.alt, h)):
            s.setRange(1, 30000)
            s.setValue(v)
            s.setSuffix(' px')
        self.prop = QCheckBox('Manter proporção')
        self.prop.setChecked(True)
        f.addRow('Largura:', self.larg)
        f.addRow('Altura:', self.alt)
        f.addRow('', self.prop)
        self.info = QLabel()
        f.addRow('Tamanho final:', self.info)
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.accepted.connect(self.accept)
        bb.rejected.connect(self.reject)
        f.addRow(bb)
        self._mudando = False
        self.larg.valueChanged.connect(lambda v: self._proporcao('l'))
        self.alt.valueChanged.connect(lambda v: self._proporcao('a'))
        self._info()

    def _proporcao(self, qual):
        if self._mudando:
            return
        self._mudando = True
        if self.prop.isChecked():
            if qual == 'l':
                self.alt.setValue(max(1, round(self.larg.value() * self.h0 / self.w0)))
            else:
                self.larg.setValue(max(1, round(self.alt.value() * self.w0 / self.h0)))
        self._mudando = False
        self._info()

    def _info(self):
        pct = self.larg.value() / self.w0 * 100
        self.info.setText(f'{self.larg.value()} × {self.alt.value()} ({pct:.0f}%)')


class DialogoCor(QDialog):
    """Ajustar Cor: exposição, contraste, saturação, temperatura e sépia, com prévia ao vivo."""

    CAMPOS = [('exposicao', 'Exposição', -100, 100), ('contraste', 'Contraste', -100, 100),
              ('saturacao', 'Saturação', -100, 100), ('temperatura', 'Temperatura', -100, 100),
              ('sepia', 'Sépia', 0, 100)]

    def __init__(self, pai, vista):
        super().__init__(pai)
        self.setWindowTitle('Ajustar Cor')
        self.vista = vista
        self.original = vista.doc.img
        self.miniatura = self.original.scaled(900, 900, Qt.KeepAspectRatio, Qt.SmoothTransformation) \
            if max(self.original.width(), self.original.height()) > 900 else self.original
        v = QVBoxLayout(self)
        f = QFormLayout()
        self.sl = {}
        for k, nome, a, b in self.CAMPOS:
            s = QSlider(Qt.Horizontal)
            s.setRange(a, b)
            s.setValue(0)
            s.setMinimumWidth(240)
            s.valueChanged.connect(lambda _=0: self.tempo.start())
            self.sl[k] = s
            f.addRow(nome + ':', s)
        v.addLayout(f)
        h = QHBoxLayout()
        zerar = QPushButton('Redefinir Tudo')
        zerar.clicked.connect(lambda: [s.setValue(0) for s in self.sl.values()])
        h.addWidget(zerar)
        h.addStretch(1)
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.accepted.connect(self.accept)
        bb.rejected.connect(self.reject)
        h.addWidget(bb)
        v.addLayout(h)
        self.tempo = QTimer(self, singleShot=True, interval=60)
        self.tempo.timeout.connect(self._previa)

    def valores(self):
        return {k: s.value() for k, s in self.sl.items()}

    def _previa(self):
        prev = ajustar_cor(self.miniatura, **self.valores())
        if prev.size() != self.original.size():
            prev = prev.scaled(self.original.size(), Qt.IgnoreAspectRatio, Qt.SmoothTransformation)
        self.vista.doc.img = prev
        self.vista.update()

    def done(self, r):
        self.vista.doc.img = self.original
        super().done(r)


class DialogoExportar(QDialog):
    def __init__(self, pai, caminho):
        super().__init__(pai)
        self.setWindowTitle('Exportar')
        f = QFormLayout(self)
        base = os.path.splitext(os.path.basename(caminho))[0] if caminho else 'Sem Título'
        self.nome = QLineEdit(base)
        self.pasta = os.path.dirname(caminho) if caminho else QStandardPaths.writableLocation(QStandardPaths.PicturesLocation)
        self.b_pasta = QPushButton(os.path.basename(self.pasta) or self.pasta)
        self.b_pasta.clicked.connect(self._escolher)
        self.formato = QComboBox()
        gravaveis = {bytes(x).decode().lower() for x in QImageWriter.supportedImageFormats()}
        for nome, ext, _ in EXPORTAR:
            if ext in gravaveis or (ext == 'tif' and 'tiff' in gravaveis):
                self.formato.addItem(nome, ext)
        self.qual = QSlider(Qt.Horizontal)
        self.qual.setRange(10, 100)
        self.qual.setValue(85)
        self.l_qual = QLabel('Qualidade:')
        f.addRow('Exportar Como:', self.nome)
        f.addRow('Onde:', self.b_pasta)
        f.addRow('Formato:', self.formato)
        f.addRow(self.l_qual, self.qual)
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.button(QDialogButtonBox.Ok).setText('Salvar')
        bb.accepted.connect(self.accept)
        bb.rejected.connect(self.reject)
        f.addRow(bb)
        self.formato.currentIndexChanged.connect(self._mudou)
        self._mudou()

    def _escolher(self):
        p = QFileDialog.getExistingDirectory(self, 'Onde', self.pasta)
        if p:
            self.pasta = p
            self.b_pasta.setText(os.path.basename(p) or p)

    def _mudou(self):
        ext = self.formato.currentData()
        perde = dict((e, q) for _, e, q in EXPORTAR).get(ext, False)
        self.qual.setVisible(perde)
        self.l_qual.setVisible(perde)

    def destino(self):
        return os.path.join(self.pasta, f'{self.nome.text().strip() or "Sem Título"}.{self.formato.currentData()}')


def exportar_imagem(img, destino, qualidade=85):
    ext = os.path.splitext(destino)[1][1:].lower()
    if ext in ('jpg', 'jpeg') and img.hasAlphaChannel():
        fundo = QImage(img.size(), QImage.Format_RGB32)
        fundo.fill(Qt.white)
        p = QPainter(fundo)
        p.drawImage(0, 0, img)
        p.end()
        img = fundo
    w = QImageWriter(destino, b'tiff' if ext == 'tif' else ext.encode())
    w.setQuality(qualidade)
    return w.write(img)


class Inspetor(QDialog):
    def __init__(self, pai):
        super().__init__(pai, Qt.Tool)
        self.setWindowTitle('Inspetor')
        self.f = QFormLayout(self)
        self.f.setLabelAlignment(Qt.AlignRight)
        self.f.setContentsMargins(16, 14, 16, 14)
        self.f.setVerticalSpacing(6)
        self.setMinimumWidth(320)

    def paintEvent(self, e):
        p = QPainter(self)
        p.fillRect(self.rect(), QColor(40, 40, 43) if tema_escuro() else QColor(246, 246, 248))

    def mostrar(self, doc):
        while self.f.rowCount():
            self.f.removeRow(0)
        if not doc:
            return
        info = info_imagem(doc)
        escuro = tema_escuro()
        rot = 'color: #9a9aa0;' if escuro else 'color: #6e6e73;'
        val = 'color: #f0f0f2;' if escuro else 'color: #1c1c1e;'
        for k, v in info.items():
            l = QLabel(str(v))
            l.setStyleSheet(val)
            l.setWordWrap(True)
            l.setTextInteractionFlags(Qt.TextSelectableByMouse)
            r = QLabel(k + ':')
            r.setStyleSheet(rot)
            self.f.addRow(r, l)
        self.info = info


def info_imagem(doc):
    d = {}
    c = doc.caminho
    d['Nome'] = os.path.basename(c) if c else 'Sem Título'
    if c:
        d['Tipo'] = (QImageReader(c).format().data().decode() or os.path.splitext(c)[1][1:]).upper()
    d['Dimensões'] = f'{doc.img.width()} × {doc.img.height()} pixels'
    if c and os.path.exists(c):
        st = os.stat(c)
        d['Tamanho'] = tamanho_legivel(st.st_size)
        d['Modificado'] = datetime.fromtimestamp(st.st_mtime).strftime('%d/%m/%Y %H:%M')
        d.update(ler_exif(c))
        d['Local'] = os.path.dirname(c)
    return d


# ---------------------------------------------------------------- apresentação de slides
class Slides(QWidget):
    def __init__(self, janela):
        super().__init__(None, Qt.Window | Qt.FramelessWindowHint)
        self.j = janela
        self.pausado = False
        self.img = QImage()
        self.tempo = QTimer(self, interval=int(float(os.environ.get('MACBOOK_PREVIA_SLIDE', '3')) * 1000))
        self.tempo.timeout.connect(self.proximo)
        self.setCursor(Qt.BlankCursor)

    def iniciar(self):
        self.img = self.j.vista.doc.final() if self.j.vista.doc else QImage()
        self.showFullScreen()
        self.tempo.start()

    def proximo(self):
        self.j.passo(1, ciclico=True)
        self.img = self.j.vista.doc.final() if self.j.vista.doc else QImage()
        self.update()

    def paintEvent(self, e):
        p = QPainter(self)
        p.fillRect(self.rect(), Qt.black)
        if not self.img.isNull():
            s = QSizeF(self.img.size()).scaled(QSizeF(self.size()), Qt.KeepAspectRatio)
            r = QRectF((self.width() - s.width()) / 2, (self.height() - s.height()) / 2, s.width(), s.height())
            p.setRenderHint(QPainter.SmoothPixmapTransform)
            p.drawImage(r, self.img)

    def keyPressEvent(self, e):
        k = e.key()
        if k == Qt.Key_Escape:
            self.tempo.stop()
            self.close()
        elif k == Qt.Key_Space:
            self.pausado = not self.pausado
            (self.tempo.stop if self.pausado else self.tempo.start)()
        elif k in (Qt.Key_Right, Qt.Key_Down):
            self.proximo()
        elif k in (Qt.Key_Left, Qt.Key_Up):
            self.j.passo(-1, ciclico=True)
            self.img = self.j.vista.doc.final()
            self.update()

    def mousePressEvent(self, e):
        self.tempo.stop()
        self.close()


# ---------------------------------------------------------------- janela
class Previa(QMainWindow):
    def __init__(self, caminhos=None):
        super().__init__()
        self.resize(1100, 760)
        self.setMinimumSize(560, 400)
        self.setAcceptDrops(True)
        self.lista = []           # caminhos na barra lateral
        self.i = -1
        self.docs = {}            # caminho → Documento (os já abertos nesta sessão)
        self.inspetor = None
        self.slides = None
        self._montar()
        if caminhos:
            self.abrir(caminhos)

    # ---------- montagem
    def _montar(self):
        central = QWidget()
        v = QVBoxLayout(central)
        v.setContentsMargins(0, 0, 0, 0)
        v.setSpacing(0)
        barra = Faixa()
        barra.setFixedHeight(42)
        h = QHBoxLayout(barra)
        h.setContentsMargins(10, 4, 10, 4)
        h.setSpacing(2)
        self.b_lateral = Botao('lateral', 'Mostrar/Ocultar Barra Lateral (⌥⌘2)', marcavel=True)
        self.b_lateral.marcado = True
        self.b_lateral.clicado.connect(lambda: self.lateral.setVisible(self.b_lateral.marcado))
        h.addWidget(self.b_lateral)
        self.t_nome = QLabel()
        self.t_nome.setObjectName('nome')
        h.addSpacing(8)
        h.addWidget(self.t_nome)
        h.addStretch(1)
        self.l_zoom = QLabel()
        self.l_zoom.setObjectName('zoom')
        h.addWidget(self.l_zoom)
        for nome, dica, f in (('zoom-', 'Reduzir (⌘−)', lambda: self.vista.zoom(0.8)),
                              ('zoom+', 'Ampliar (⌘+)', lambda: self.vista.zoom(1.25)),
                              ('info', 'Inspetor (⌘I)', self.mostrar_inspetor),
                              ('girar', 'Girar para a Esquerda (⌘L)', lambda: self.girar(-90))):
            b = Botao(nome, dica)
            b.clicado.connect(f)
            h.addWidget(b)
        self.b_marcacao = Botao('marcacao', 'Mostrar Barra de Marcação (⇧⌘A)', marcavel=True)
        self.b_marcacao.clicado.connect(lambda: self.barra_marcacao(self.b_marcacao.marcado))
        h.addWidget(self.b_marcacao)
        v.addWidget(barra)
        # barra de marcação
        self.marc = Faixa()
        self.marc.setFixedHeight(38)
        mh = QHBoxLayout(self.marc)
        mh.setContentsMargins(10, 3, 10, 3)
        mh.setSpacing(2)
        self.ferr = {}
        for k, dica in (('selecao', 'Seleção Retangular'), ('caneta', 'Desenhar'), ('retangulo', 'Retângulo'),
                        ('elipse', 'Elipse'), ('linha', 'Linha'), ('seta', 'Seta'), ('texto', 'Texto')):
            b = Botao(k, dica, marcavel=True)
            b.clicado.connect(lambda k=k: self.escolher_ferramenta(k))
            self.ferr[k] = b
            mh.addWidget(b)
        mh.addSpacing(10)
        for k, dica, f in (('cortar', 'Cortar (⌘K)', self.cortar), ('tamanho', 'Ajustar Tamanho…', self.ajustar_tamanho),
                           ('cor', 'Ajustar Cor…', self.ajustar_cor)):
            b = Botao(k, dica)
            b.clicado.connect(f)
            mh.addWidget(b)
            if k == 'cortar':
                self.b_cortar = b
        mh.addSpacing(10)
        self.b_traco = Botao('traco', 'Estilo da Forma (espessura)')
        self.b_traco.clicado.connect(self._menu_traco)
        mh.addWidget(self.b_traco)
        self.b_corlinha = Botao('cor', 'Cor da Linha')
        self.b_corlinha.cor_extra = QColor(255, 59, 48)
        self.b_corlinha.clicado.connect(self.escolher_cor)
        mh.addWidget(self.b_corlinha)
        mh.addStretch(1)
        self.marc.hide()
        v.addWidget(self.marc)
        corpo = QHBoxLayout()
        corpo.setSpacing(0)
        self.lateral = QListWidget()
        self.lateral.setObjectName('lateral')
        self.lateral.setItemDelegate(DelegadoMiniatura(self.lateral))
        self.lateral.setUniformItemSizes(True)
        self.lateral.setFixedWidth(166)
        self.lateral.setFrameShape(QFrame.NoFrame)
        self.lateral.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.lateral.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)   # rola pelo trackpad, como no Mac
        self.lateral.setVerticalScrollMode(QListWidget.ScrollPerPixel)
        self.lateral.viewport().setAutoFillBackground(False)
        self.lateral.setAutoFillBackground(False)
        self.lateral.currentRowChanged.connect(self._linha)
        self.lateral.verticalScrollBar().valueChanged.connect(lambda _: self.tempo_mini.start())
        corpo.addWidget(self.lateral)
        self.vista = Vista()
        self.vista.mudou_zoom.connect(self._zoom_mudou)
        self.vista.editou.connect(self._editado)
        corpo.addWidget(self.vista, 1)
        v.addLayout(corpo, 1)
        self.setCentralWidget(central)
        self.tempo_mini = QTimer(self, singleShot=True, interval=40)
        self.tempo_mini.timeout.connect(self._carregar_miniaturas)
        self._menus()
        self._estilo()

    def _menus(self):
        def acao(menu, nome, atalho, f, marcavel=False):
            a = QAction(nome, self)
            if atalho:
                a.setShortcuts([QKeySequence(x) for x in (atalho if isinstance(atalho, (list, tuple)) else [atalho])])
            if marcavel:
                a.setCheckable(True)
            a.triggered.connect(f)
            menu.addAction(a)
            self.addAction(a)
            return a
        m = self.menuBar().addMenu('Arquivo')
        acao(m, 'Novo da Área de Transferência', 'Ctrl+N', self.novo_da_area)
        acao(m, 'Abrir…', 'Ctrl+O', self.escolher_abrir)
        m.addSeparator()
        acao(m, 'Salvar', 'Ctrl+S', self.salvar)
        acao(m, 'Exportar…', 'Ctrl+Shift+S', self.exportar)
        self.a_reverter = acao(m, 'Reverter para o Original', None, self.reverter)
        m.addSeparator()
        acao(m, marca.texto('Mostrar {no:finder}'), 'Ctrl+Shift+R', self.mostrar_no_finder)
        acao(m, 'Mover para a Lixeira', ['Ctrl+Backspace', 'Ctrl+Delete'], self.apagar)
        m.addSeparator()
        acao(m, 'Fechar', 'Ctrl+W', self.close)
        acao(m, 'Sair da Pré-Visualização', 'Ctrl+Q', self.close)
        m = self.menuBar().addMenu('Editar')
        acao(m, 'Desfazer', 'Ctrl+Z', self.desfazer)
        acao(m, 'Refazer', 'Ctrl+Shift+Z', self.refazer)
        m.addSeparator()
        acao(m, 'Copiar', ['Ctrl+C', 'Ctrl+Insert'], self.copiar)
        acao(m, 'Selecionar Tudo', 'Ctrl+A', self.selecionar_tudo)
        acao(m, 'Apagar Seleção', None, lambda: self.vista.apagar_escolhida())
        m = self.menuBar().addMenu('Visualizar')
        acao(m, 'Tamanho Real', 'Ctrl+0', lambda: self.vista.definir_escala(1.0))
        acao(m, 'Ajustar à Janela', 'Ctrl+9', self.vista.ajustar_janela)
        acao(m, 'Ampliar', ['Ctrl++', 'Ctrl+=', 'Ctrl+Num++'], lambda: self.vista.zoom(1.25))  # Num: pinça do touchegg
        acao(m, 'Reduzir', ['Ctrl+-', 'Ctrl+Num+-'], lambda: self.vista.zoom(0.8))
        m.addSeparator()
        acao(m, 'Mostrar/Ocultar Barra Lateral', 'Ctrl+Alt+2',
             lambda: (setattr(self.b_lateral, 'marcado', not self.lateral.isVisible()),
                      self.lateral.setVisible(not self.lateral.isVisible()), self.b_lateral.update()))
        acao(m, 'Mostrar Barra de Marcação', 'Ctrl+Shift+A',
             lambda: (setattr(self.b_marcacao, 'marcado', not self.marc.isVisible()),
                      self.barra_marcacao(not self.marc.isVisible()), self.b_marcacao.update()))
        m.addSeparator()
        acao(m, 'Apresentação de Slides', 'Ctrl+Shift+F', self.apresentar)
        m = self.menuBar().addMenu('Ferramentas')
        acao(m, 'Girar para a Esquerda', 'Ctrl+L', lambda: self.girar(-90))
        acao(m, 'Girar para a Direita', 'Ctrl+R', lambda: self.girar(90))
        acao(m, 'Espelhar Horizontalmente', None, lambda: self.espelhar(True))
        acao(m, 'Espelhar Verticalmente', None, lambda: self.espelhar(False))
        m.addSeparator()
        acao(m, 'Cortar', 'Ctrl+K', self.cortar)
        acao(m, 'Ajustar Cor…', 'Ctrl+Alt+C', self.ajustar_cor)
        acao(m, 'Ajustar Tamanho…', None, self.ajustar_tamanho)
        m.addSeparator()
        acao(m, 'Mostrar Inspetor', 'Ctrl+I', self.mostrar_inspetor)
        m = self.menuBar().addMenu('Janela')
        acao(m, 'Minimizar', 'Ctrl+M', self.showMinimized)

    def _estilo(self):
        escuro = tema_escuro()
        barra = '#2c2c2f' if escuro else '#f2f2f4'
        lateral = '#252528' if escuro else '#e8e8ec'
        texto = '#f0f0f2' if escuro else '#1c1c1e'
        sub = '#a0a0a6' if escuro else '#6e6e73'
        self.setStyleSheet(f"""
            QListWidget#lateral {{ background: {lateral}; border: none; outline: none; }}
            QLabel#nome {{ color: {texto}; font-weight: 600; font-size: 13px; }}
            QLabel#zoom {{ color: {sub}; font-size: 11px; padding-right: 6px; }}
        """)
        self.vista.update()

    def changeEvent(self, e):
        if e.type() in (QEvent.PaletteChange, QEvent.ApplicationPaletteChange) and not getattr(self, '_estilando', 0):
            self._estilando = 1
            self._estilo()
            self._estilando = 0
        super().changeEvent(e)

    # ---------- abrir e navegar
    def abrir(self, caminhos):
        caminhos = [os.path.abspath(c) for c in caminhos if os.path.exists(c)]
        pdfs = [c for c in caminhos if os.path.isfile(c) and e_pdf(c)]
        if pdfs:                              # PDF: janela própria, como no Preview
            caminhos = [c for c in caminhos if c not in pdfs]
            m = modulo_pdf()
            abertos = [m.abrir(c, sys.modules[__name__], abrir_outros=self.abrir, pai=self) for c in pdfs] if m else []
            if not m:
                QMessageBox.warning(self, 'Pré-Visualização', 'Para abrir PDF falta o pacote python3-poppler-qt5.') \
                    if not os.environ.get('MACBOOK_PREVIA_SEM_PERGUNTA') else None
            if not caminhos:
                return 'pdf' if any(abertos) else False
        if len(caminhos) == 1 and os.path.isfile(caminhos[0]):
            if not e_imagem(caminhos[0]) and not QImageReader(caminhos[0]).canRead():
                return False
            pasta = os.path.dirname(caminhos[0])
            alvo = caminhos[0]
            lista = self._imagens_da_pasta(pasta)
            if alvo not in lista:
                lista.append(alvo)
        else:
            lista, alvo = [], None
            for c in caminhos:
                lista += self._imagens_da_pasta(c) if os.path.isdir(c) else ([c] if e_imagem(c) else [])
            alvo = lista[0] if lista else None
        if not lista:
            return False
        self.gravar_atual()
        self.lista = lista
        self.lateral.blockSignals(True)
        self.lateral.clear()
        for c in lista:
            it = QListWidgetItem(os.path.basename(c))
            it.setData(Qt.UserRole, c)
            it.setData(Qt.UserRole + 1, False)        # miniatura ainda não carregada
            it.setToolTip(c)
            self.lateral.addItem(it)
        self.lateral.blockSignals(False)
        self.lateral.setVisible(self.b_lateral.marcado and len(lista) > 1)
        self.mostrar(lista.index(alvo))
        QTimer.singleShot(0, self._carregar_miniaturas)
        if pdfs and not self.isVisible():     # imagens soltas numa janela de PDF: esta janela aparece
            self.show()
        return True

    def _imagens_da_pasta(self, pasta):
        try:
            nomes = os.listdir(pasta)
        except OSError:
            return []
        fmts = formatos_leitura()
        return [os.path.join(pasta, n) for n in sorted(nomes, key=lambda n: n.lower())
                if not n.startswith('.') and os.path.splitext(n)[1][1:].lower() in fmts]

    def _carregar_miniaturas(self):
        """Só as visíveis (e um pouco além): pastas com milhares de fotos abrem na hora."""
        vp = self.lateral.viewport().rect().adjusted(0, -300, 0, 600)
        feitas = 0
        for r in range(self.lateral.count()):
            it = self.lateral.item(r)
            if it.data(Qt.UserRole + 1):
                continue
            if not vp.intersects(self.lateral.visualItemRect(it)) and r != self.i:
                continue
            img = ler_imagem(it.data(Qt.UserRole), 240)
            it.setIcon(QIcon(QPixmap.fromImage(img)) if not img.isNull() else QIcon.fromTheme('image-x-generic'))
            it.setData(Qt.UserRole + 1, True)
            feitas += 1
            if feitas >= 12:
                self.tempo_mini.start()
                return

    def _linha(self, r):
        if 0 <= r < len(self.lista) and r != self.i:
            self.mostrar(r)

    def mostrar(self, i):
        self.gravar_atual()
        self.i = i
        c = self.lista[i]
        doc = self.docs.get(c)
        if doc is None:
            doc = Documento(c)
            self.docs[c] = doc
        self.vista.definir(doc)
        self.lateral.blockSignals(True)
        self.lateral.setCurrentRow(i)
        self.lateral.blockSignals(False)
        self._titulo()
        if self.inspetor and self.inspetor.isVisible():
            self.inspetor.mostrar(doc)
        if doc.img.isNull():
            self.t_nome.setText(os.path.basename(c) + ' — não foi possível abrir')
        self.a_reverter.setEnabled(os.path.exists(caminho_original(c)))

    def passo(self, d, ciclico=False):
        if not self.lista:
            return
        n = self.i + d
        if ciclico:
            n %= len(self.lista)
        if 0 <= n < len(self.lista):
            self.mostrar(n)

    def _titulo(self):
        doc = self.vista.doc
        if not doc:
            self.setWindowTitle('Pré-Visualização')
            return
        nome = os.path.basename(doc.caminho) if doc.caminho else 'Sem Título'
        self.setWindowTitle(nome + (' — Editado' if doc.modificado else ''))
        n = f'  ({self.i + 1} de {len(self.lista)})' if len(self.lista) > 1 else ''
        self.t_nome.setText(nome + n)

    def _zoom_mudou(self):
        self.l_zoom.setText(f'{round(self.vista.escala * 100)}%')

    def _editado(self):
        self._titulo()
        self.vista.update()

    def keyPressEvent(self, e):
        k = e.key()
        if k in (Qt.Key_Right, Qt.Key_Down) and not e.modifiers():
            self.passo(1)
        elif k in (Qt.Key_Left, Qt.Key_Up) and not e.modifiers():
            self.passo(-1)
        elif k in (Qt.Key_Delete, Qt.Key_Backspace) and not e.modifiers():
            self.vista.apagar_escolhida()
        elif k == Qt.Key_Escape:
            if not self.vista.sel.isEmpty():
                self.vista.sel = QRectF()
                self.vista.update()
            elif self.vista.ferramenta:
                self.escolher_ferramenta(None)
        else:
            super().keyPressEvent(e)

    # ---------- ferramentas
    def barra_marcacao(self, v):
        self.marc.setVisible(v)
        self.b_marcacao.marcado = v
        self.b_marcacao.update()
        if not v:
            self.escolher_ferramenta(None)

    def escolher_ferramenta(self, k):
        if k is not None and self.vista.ferramenta == k:
            k = None
        self.vista.ferramenta = k
        for n, b in self.ferr.items():
            b.marcado = n == k
            b.update()
        if k != 'selecao':
            self.vista.sel = QRectF() if k else self.vista.sel
        self.vista.setCursor(Qt.CrossCursor if k else Qt.ArrowCursor)
        self.vista.update()

    def _menu_traco(self):
        m = QMenu(self)
        for n in (1, 2, 3, 5, 8, 12):
            a = m.addAction(f'{n} pt')
            a.setCheckable(True)
            a.setChecked(n == self.vista.esp)
            a.triggered.connect(lambda _=0, n=n: self.escolher_espessura(n))
        m.exec_(self.b_traco.mapToGlobal(QPoint(0, self.b_traco.height())))

    def escolher_espessura(self, n):
        self.vista.esp = n
        self._estilo_escolhido()

    def _estilo_escolhido(self):
        a = self.vista.escolhida
        if a is not None:
            self.vista.doc.antes()
            a.esp = self.vista.esp
            a.cor = QColor(self.vista.cor)
            self._editado()

    def escolher_cor(self, cor=None):
        if cor is None:
            cor = QColorDialog.getColor(self.vista.cor, self, 'Cor')
            if not cor.isValid():
                return
        self.vista.cor = QColor(cor)
        self.b_corlinha.cor_extra = QColor(cor)
        self.b_corlinha.update()
        self._estilo_escolhido()

    def _pode_editar(self):
        d = self.vista.doc
        if not d or d.img.isNull():
            return False
        if d.animado:
            QMessageBox.information(self, 'Pré-Visualização', 'Imagens animadas não podem ser editadas.')
            return False
        return True

    def girar(self, graus):
        if self._pode_editar():
            self.vista.doc.girar(graus)
            self.vista.sel = QRectF()
            self.vista.ajustar_janela()
            self._editado()

    def espelhar(self, h):
        if self._pode_editar():
            self.vista.doc.espelhar(h)
            self._editado()

    def cortar(self):
        if not self._pode_editar():
            return
        if self.vista.sel.isEmpty():
            self.escolher_ferramenta('selecao')
            if not self.marc.isVisible():
                self.barra_marcacao(True)
            return
        if self.vista.doc.cortar(self.vista.sel):
            self.vista.sel = QRectF()
            self.vista.ajustar_janela()
            self._editado()

    def selecionar_tudo(self):
        if self.vista.doc:
            self.escolher_ferramenta('selecao') if self.vista.ferramenta != 'selecao' else None
            s = self.vista.tam_img()
            self.vista.sel = QRectF(0, 0, s.width(), s.height())
            self.vista.update()

    def ajustar_tamanho(self, dims=None):
        if not self._pode_editar():
            return
        d = self.vista.doc
        if dims is None:
            dlg = DialogoTamanho(self, d.img.width(), d.img.height())
            if dlg.exec_() != QDialog.Accepted:
                return
            dims = (dlg.larg.value(), dlg.alt.value())
        if dims != (d.img.width(), d.img.height()):
            d.redimensionar(*dims)
            self.vista.ajustar_janela()
            self._editado()

    def ajustar_cor(self, valores=None):
        if not self._pode_editar():
            return
        d = self.vista.doc
        if valores is None:
            dlg = DialogoCor(self, self.vista)
            if dlg.exec_() != QDialog.Accepted:
                self.vista.update()
                return
            valores = dlg.valores()
        if any(valores.values()):
            nova = ajustar_cor(d.img, **valores)
            d.antes()
            d.img = nova
            self._editado()

    def desfazer(self):
        if self.vista.doc and self.vista.doc.desfazer():
            self.vista.escolhida = None
            self.vista.ajustar_janela()
            self._editado()

    def refazer(self):
        if self.vista.doc and self.vista.doc.refazer():
            self.vista.ajustar_janela()
            self._editado()

    def copiar(self):
        d = self.vista.doc
        if not d:
            return
        img = d.final()
        if not self.vista.sel.isEmpty():
            img = img.copy(self.vista.sel.toRect())
        QApplication.clipboard().setImage(img)

    # ---------- arquivo
    def gravar_atual(self):
        d = self.vista.doc
        if d is None or not d.modificado:
            return True
        if d.gravavel():
            ok = d.gravar()
            if ok and self.i >= 0:
                it = self.lateral.item(self.i)
                if it:
                    it.setIcon(QIcon(QPixmap.fromImage(d.img.scaled(240, 240, Qt.KeepAspectRatio,
                                                                    Qt.SmoothTransformation))))
            self.a_reverter.setEnabled(bool(d.caminho) and os.path.exists(caminho_original(d.caminho)))
            return ok
        return False

    def salvar(self):
        d = self.vista.doc
        if not d:
            return
        if d.gravavel():
            d.modificado = True
            self.gravar_atual()
            self._titulo()
        else:
            self.exportar()

    def exportar(self, destino=None, qualidade=85):
        d = self.vista.doc
        if not d or d.img.isNull():
            return None
        if destino is None:
            dlg = DialogoExportar(self, d.caminho)
            if dlg.exec_() != QDialog.Accepted:
                return None
            destino, qualidade = dlg.destino(), dlg.qual.value()
            if os.path.exists(destino) and QMessageBox.question(
                    self, 'Exportar', f'“{os.path.basename(destino)}” já existe. Substituir?') != QMessageBox.Yes:
                return None
        if not exportar_imagem(d.final(), destino, qualidade):
            QMessageBox.warning(self, 'Exportar', 'Não foi possível exportar a imagem.')
            return None
        if d.caminho is None:               # "Sem Título" da Área de Transferência passa a ser o arquivo
            d.caminho = destino
            d.modificado = False
            self.lista = [destino]
            self._titulo()
        return destino

    def reverter(self):
        d = self.vista.doc
        if not d or not d.caminho:
            return
        o = caminho_original(d.caminho)
        if not os.path.exists(o):
            return
        shutil.copy2(o, d.caminho)
        os.remove(o)
        novo = Documento(d.caminho)
        self.docs[d.caminho] = novo
        self.vista.definir(novo)
        it = self.lateral.item(self.i)
        if it:
            it.setIcon(QIcon(QPixmap.fromImage(ler_imagem(d.caminho, 240))))
        self.a_reverter.setEnabled(False)
        self._titulo()

    def mover_para_lixeira(self, caminho):
        return subprocess.call(['kioclient5', 'move', caminho, 'trash:/'], stdout=subprocess.DEVNULL,
                               stderr=subprocess.DEVNULL)

    def apagar(self):
        d = self.vista.doc
        if not d or not d.caminho or self.i < 0:
            return
        d.modificado = False
        self.mover_para_lixeira(d.caminho)
        if os.path.exists(d.caminho):
            return
        self.docs.pop(d.caminho, None)
        del self.lista[self.i]
        self.lateral.blockSignals(True)
        self.lateral.takeItem(self.i)
        self.lateral.blockSignals(False)
        if not self.lista:
            self.vista.definir(None)
            self.i = -1
            self.close()
            return
        self.i = min(self.i, len(self.lista) - 1)
        alvo, self.i = self.i, -1
        self.mostrar(alvo)

    def mostrar_no_finder(self):
        d = self.vista.doc
        if d and d.caminho and shutil.which('arquivos'):
            subprocess.Popen(['arquivos', os.path.dirname(d.caminho)], stdout=subprocess.DEVNULL,
                             stderr=subprocess.DEVNULL)

    def novo_da_area(self):
        img = QApplication.clipboard().image()
        if img.isNull():
            QMessageBox.information(self, 'Pré-Visualização', 'A Área de Transferência não tem uma imagem.')
            return
        self.gravar_atual()
        doc = Documento(None, img.convertToFormat(QImage.Format_ARGB32))
        doc.modificado = True
        self.lista = []
        self.i = -1
        self.lateral.clear()
        self.lateral.hide()
        self.vista.definir(doc)
        self.setWindowTitle('Sem Título — Editado')
        self.t_nome.setText('Sem Título')

    def escolher_abrir(self):
        fmts = ' '.join('*.' + f for f in sorted(formatos_leitura()))
        cs, _ = QFileDialog.getOpenFileNames(self, 'Abrir', QStandardPaths.writableLocation(
            QStandardPaths.PicturesLocation), f'Imagens e PDF ({fmts} *.pdf);;PDF (*.pdf);;Imagens ({fmts})')
        if cs:
            self.abrir(cs)
        return bool(cs)

    def mostrar_inspetor(self):
        if self.inspetor is None:
            self.inspetor = Inspetor(self)
        self.inspetor.mostrar(self.vista.doc)
        self.inspetor.show()
        self.inspetor.raise_()

    def apresentar(self):
        if not self.vista.doc:
            return
        self.slides = Slides(self)
        self.slides.iniciar()

    def dragEnterEvent(self, e):
        if e.mimeData().hasUrls():
            e.acceptProposedAction()

    def dropEvent(self, e):
        cs = [u.toLocalFile() for u in e.mimeData().urls() if u.isLocalFile()]
        if cs:
            self.abrir(cs)

    def closeEvent(self, e):
        d = self.vista.doc
        if d and d.modificado and not d.gravavel() and d.caminho is None and not os.environ.get('MACBOOK_PREVIA_SEM_PERGUNTA'):
            r = QMessageBox.question(self, 'Pré-Visualização', 'Salvar a imagem “Sem Título”?',
                                     QMessageBox.Save | QMessageBox.Discard | QMessageBox.Cancel)
            if r == QMessageBox.Cancel or (r == QMessageBox.Save and not self.exportar()):
                e.ignore()
                return
        self.gravar_atual()
        super().closeEvent(e)


def main():
    if '--version' in sys.argv:
        print(f'macbook-previa {__version__}')
        return
    for k, v in (('XDG_CURRENT_DESKTOP', 'KDE'), ('KDE_FULL_SESSION', 'true'), ('KDE_SESSION_VERSION', '5')):
        os.environ.setdefault(k, v)
    QApplication.setAttribute(Qt.AA_EnableHighDpiScaling, True)
    QImageReader.setAllocationLimit(1024) if hasattr(QImageReader, 'setAllocationLimit') else None
    app = QApplication(sys.argv)
    __import__('importlib.util').util.find_spec('macmenu') and __import__('macmenu').instalar(app)  # menu de texto do Mac
    app.setApplicationName('Pré-Visualização')
    app.setDesktopFileName('macbook-previa')
    app.setWindowIcon(QIcon.fromTheme('image-viewer'))
    args = [QUrl(a).toLocalFile() if a.startswith('file:') else a for a in sys.argv[1:] if not a.startswith('-')]
    j = Previa()
    r = j.abrir(args) if args else False
    if not r:
        if not j.escolher_abrir():
            return
        r = j.vista.doc is not None or 'pdf'
    if r == 'pdf' and j.vista.doc is None:      # só PDFs: a janela de imagens fica escondida
        app.setQuitOnLastWindowClosed(True)
        sys.exit(app.exec_())
    j.show()
    if shutil.which('wmctrl'):           # o KWin às vezes abre sem foco (prevenção de roubo de foco)
        QTimer.singleShot(250, lambda: subprocess.call(['wmctrl', '-ia', hex(int(j.winId()))],
                                                       stderr=subprocess.DEVNULL))
    sys.exit(app.exec_())


if __name__ == '__main__':
    main()
