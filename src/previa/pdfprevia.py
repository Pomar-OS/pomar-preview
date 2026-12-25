"""Pré-Visualização ▸ PDF: a janela de PDF no estilo do Preview do macOS.

- Barra lateral (⌥⌘1–⌥⌘5): Miniaturas, Índice, Destaques e Notas, Marcadores; os resultados da busca aparecem nela.
- Rolagem contínua, Página Única ou Duas Páginas; zoom (⌘+ ⌘− ⌘0), Ajustar à Página (⌘9) e à Largura.
- Busca (⌘F) com todos os resultados marcados e listados; ⌘G e ⇧⌘G andam entre eles.
- Selecionar e copiar texto; links clicáveis; preencher formulários simples.
- Marcação (⇧⌘A): destacar, sublinhar e tachar texto, desenhar, retângulo, oval, linha, seta, caixa de texto, nota
  e Assinar (desenhada com o trackpad e guardada para reutilizar). Tudo vira anotação PDF de verdade.
- Páginas: girar (⌘L ⌘R), apagar, reordenar arrastando miniaturas, inserir de outro PDF ou em branco, combinar
  PDFs arrastando-os para a lateral, exportar as páginas escolhidas, Exportar como PDF…, Imprimir (⌘P).
- As mudanças são gravadas ao fechar (como no Mac); Reverter para o Original volta ao arquivo de antes.
O motor (Poppler e pypdf) fica em pdfdoc.py; as páginas são desenhadas numa thread, só as visíveis e no zoom certo.
"""
import collections
import json
import os
import shutil
import subprocess
import tempfile
import threading

from PyQt5.QtCore import (QEvent, QMimeData, QPoint, QPointF, QRect, QRectF, QSize, QSizeF, QThread, QTimer, QUrl, Qt,
                          pyqtSignal)
from PyQt5.QtGui import (QColor, QDesktopServices, QFont, QFontMetrics, QIcon, QImage, QKeySequence, QPainter,
                         QPainterPath, QPen, QPixmap, QPolygonF, QTransform)
from PyQt5.QtWidgets import (QAbstractItemView, QAbstractScrollArea, QAction, QActionGroup, QApplication, QCheckBox,
                             QColorDialog, QDialog, QFileDialog, QFormLayout, QFrame, QHBoxLayout, QInputDialog, QLabel,
                             QLineEdit, QListWidget, QListWidgetItem, QMainWindow, QMenu, QMessageBox, QPushButton,
                             QStackedWidget, QStyle, QStyledItemDelegate, QTextEdit, QTreeWidget, QTreeWidgetItem,
                             QVBoxLayout, QWidget)

import pdfdoc as D

AZUL = QColor(10, 132, 255)
CORES_DESTAQUE = [('Amarelo', QColor(255, 214, 10)), ('Verde', QColor(48, 209, 88)), ('Azul', QColor(100, 180, 255)),
                  ('Rosa', QColor(255, 105, 180)), ('Roxo', QColor(191, 90, 242))]
CORES = [QColor(255, 59, 48), QColor(255, 149, 0), QColor(255, 204, 0), QColor(52, 199, 89), QColor(10, 132, 255),
         QColor(175, 82, 222), QColor(0, 0, 0), QColor(255, 255, 255)]
VISTAS = ['miniaturas', 'indice', 'notas', 'marcadores', 'resultados']
NOMES_VISTA = {'miniaturas': 'Miniaturas', 'indice': 'Índice', 'notas': 'Destaques e Notas',
               'marcadores': 'Marcadores', 'resultados': 'Resultados da Busca'}
NOMES_TIPO = {'destacar': 'Destaque', 'sublinhar': 'Sublinhado', 'tachar': 'Tachado', 'caixa': 'Caixa de texto',
              'nota': 'Nota', 'retangulo': 'Retângulo', 'oval': 'Oval', 'linha': 'Linha', 'caneta': 'Desenho',
              'outra': 'Anotação'}
LIMITE_PIXELS = 12_000_000       # uma página renderizada não passa disso (memória e HD 3000)
JANELAS = []                     # janelas de PDF abertas (referências vivas)

pv = None                        # o módulo da Pré-Visualização (tema, símbolos), definido por abrir()


def tema_escuro():
    return pv.tema_escuro() if pv else False


def sem_pergunta():
    return bool(os.environ.get('MACBOOK_PREVIA_SEM_PERGUNTA'))


# ---------------------------------------------------------------- símbolos próprios da janela de PDF
def simbolo(nome, cor, tam=18):
    px = QPixmap(tam, tam)
    px.fill(Qt.transparent)
    p = QPainter(px)
    p.setRenderHint(QPainter.Antialiasing)
    p.scale(tam / 24, tam / 24)
    p.setPen(QPen(cor, 1.8, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
    p.setBrush(Qt.NoBrush)
    conhecido = True
    if nome == 'cursor-texto':
        p.drawLine(QPointF(12, 4), QPointF(12, 20))
        p.drawLine(QPointF(9, 4), QPointF(15, 4))
        p.drawLine(QPointF(9, 20), QPointF(15, 20))
    elif nome == 'formas':
        p.drawRect(QRectF(3, 9, 11, 11))
        p.drawEllipse(QRectF(10, 3, 11, 11))
    elif nome == 'caixa':
        p.drawRect(QRectF(3, 5, 18, 14))
        f = QFont()
        f.setPixelSize(12)
        f.setBold(True)
        p.setFont(f)
        p.drawText(QRectF(3, 5, 18, 14), Qt.AlignCenter, 'T')
    elif nome == 'destaque':
        cam = QPainterPath()
        cam.moveTo(6, 15)
        cam.lineTo(14, 5)
        cam.lineTo(19, 9)
        cam.lineTo(11, 19)
        cam.closeSubpath()
        p.drawPath(cam)
        p.drawLine(QPointF(4, 21), QPointF(20, 21))
    elif nome == 'assinar':
        cam = QPainterPath()
        cam.moveTo(3, 15)
        cam.cubicTo(6, 4, 9, 4, 8, 12)
        cam.cubicTo(7, 18, 12, 9, 13, 13)
        cam.cubicTo(14, 16, 17, 10, 21, 12)
        p.drawPath(cam)
        p.drawLine(QPointF(3, 20), QPointF(21, 20))
    elif nome == 'nota':
        cam = QPainterPath()
        cam.moveTo(4, 4)
        cam.lineTo(20, 4)
        cam.lineTo(20, 15)
        cam.lineTo(15, 20)
        cam.lineTo(4, 20)
        cam.closeSubpath()
        p.drawPath(cam)
        p.drawLine(QPointF(8, 9), QPointF(16, 9))
        p.drawLine(QPointF(8, 13), QPointF(13, 13))
    elif nome == 'preenchimento':
        p.setBrush(cor)
        p.drawRoundedRect(QRectF(4, 4, 16, 16), 3, 3)
    elif nome == 'fonte':
        f = QFont()
        f.setPixelSize(14)
        p.setFont(f)
        p.drawText(QRectF(0, 0, 24, 24), Qt.AlignCenter, 'Aa')
    elif nome == 'lupa':
        p.drawEllipse(QRectF(4, 4, 12, 12))
        p.drawLine(QPointF(14.5, 14.5), QPointF(20, 20))
    elif nome == 'paginas':
        p.drawRect(QRectF(6, 3, 12, 16))
        p.drawLine(QPointF(3, 7), QPointF(3, 21))
        p.drawLine(QPointF(3, 21), QPointF(14, 21))
    else:
        conhecido = False
    p.end()
    if not conhecido and pv:
        return pv.simbolo(nome, cor, tam)
    return px


class Botao(QWidget):
    clicado = pyqtSignal()

    def __init__(self, nome, dica='', marcavel=False, menu=False):
        super().__init__()
        self.nome, self.marcavel, self.marcado, self.menu = nome, marcavel, False, menu
        self.cor_extra = None
        self.setFixedSize(40 if menu else 32, 28)
        self.setToolTip(dica)
        self.setAccessibleName(dica)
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
        cor = self.cor_extra if self.cor_extra is not None else texto
        nome = self.nome
        if nome in ('cor', 'preenchimento') and self.cor_extra is None:
            cor = texto
        p.drawPixmap(7, 5, simbolo(nome, cor if nome in ('cor', 'preenchimento', 'destaque') else texto, 18))
        if self.menu:                      # a setinha do menu, como no Mac
            p.setPen(QPen(texto, 1.3))
            p.drawLine(QPointF(29, 13), QPointF(31.5, 15.5))
            p.drawLine(QPointF(31.5, 15.5), QPointF(34, 13))

    def mouseReleaseEvent(self, e):
        if self.rect().contains(e.pos()) and self.isEnabled():
            if self.marcavel:
                self.marcado = not self.marcado
                self.update()
            self.clicado.emit()


class Faixa(QWidget):
    def paintEvent(self, e):
        p = QPainter(self)
        escuro = tema_escuro()
        p.fillRect(self.rect(), QColor(44, 44, 47) if escuro else QColor(242, 242, 244))
        p.setPen(QColor(0, 0, 0, 110) if escuro else QColor(0, 0, 0, 40))
        p.drawLine(0, self.height() - 1, self.width(), self.height() - 1)


# ---------------------------------------------------------------- páginas desenhadas numa thread
class Renderizador(QThread):
    """Fila de pedidos: primeiro as páginas visíveis (no zoom da vista), depois as miniaturas."""
    pronto = pyqtSignal(str, int, float, int, QImage)       # tipo, página, escala, versão, imagem

    def __init__(self, doc):
        super().__init__()
        self.doc = doc
        self.cv = threading.Condition()
        self.vista = collections.OrderedDict()   # página → (escala, versão)
        self.minis = collections.OrderedDict()
        self.parar = False

    def pedir_vista(self, pedidos):
        with self.cv:
            self.vista = collections.OrderedDict((i, (e, v)) for i, e, v in pedidos)
            self.cv.notify()

    def pedir_mini(self, i, escala, versao):
        with self.cv:
            self.minis[i] = (escala, versao)
            self.cv.notify()

    def encerrar(self):
        with self.cv:
            self.parar = True
            self.cv.notify()
        self.wait(3000)

    def run(self):
        while True:
            with self.cv:
                while not self.parar and not self.vista and not self.minis:
                    self.cv.wait()
                if self.parar:
                    return
                fila, tipo = (self.vista, 'vista') if self.vista else (self.minis, 'mini')
                i, (escala, versao) = fila.popitem(last=False)
            try:
                img = self.doc.renderizar(i, escala)
            except Exception:
                img = None
            if img is not None and not img.isNull():
                self.pronto.emit(tipo, i, escala, versao, img)


# ---------------------------------------------------------------- a área das páginas
class VistaPDF(QAbstractScrollArea):
    mudou_pagina = pyqtSignal(int)
    mudou_zoom = pyqtSignal()
    marcou = pyqtSignal(object)            # uma Marca nova (a janela grava no documento)
    mudou_anotacao = pyqtSignal()          # a janela atualiza título e lateral
    pedir_texto = pyqtSignal(str, int, object, object)   # 'caixa'|'nota'|'editar', página, ret, anotação
    selecionou_texto = pyqtSignal()

    def __init__(self, doc, render):
        super().__init__()
        self.doc, self.render = doc, render
        self.modo = 'continua'             # continua | unica | dupla
        self.base = max(1.0, QApplication.primaryScreen().logicalDotsPerInch() / 72.0) if QApplication.primaryScreen() else 1.333
        self.escala = self.base
        self.ajuste = 'largura'            # None | 'largura' | 'pagina'
        self.atual = 0
        self.rets = []                     # retângulos das páginas (pixels, no conteúdo)
        self.cache = {}                    # página → (escala, versão, QImage)
        self.vers = {}                     # página → versão (sobe quando a página muda)
        self.ferramenta = 'texto'          # texto | selecao | destacar | sublinhar | tachar | caneta | retangulo | oval
        #                                    linha | seta | caixa | nota | assinatura
        self.destaque_modo = False         # Destacar ligado: toda seleção de texto vira destaque
        self.cor = QColor(255, 59, 48)
        self.cor_destaque = CORES_DESTAQUE[0][1]
        self.tipo_destaque = 'destacar'
        self.preenchimento = None
        self.esp = 2.0
        self.tam_fonte = 14
        self.assinatura = None             # traços normalizados (0..1) da assinatura escolhida
        self.sel_ini = self.sel_fim = None # seleção de texto: (página, índice da palavra)
        self.sel_ret = None                # seleção retangular: (página, QRectF em pontos)
        self.resultados = []               # [(página, QRectF)]
        self.res_atual = -1
        self.desenhando = None             # marca em andamento
        self.arraste = None
        self._escolhida = self._nome_escolhida = None   # (página, anotação do Poppler, QRectF)
        self._links, self._anots, self._campos = {}, {}, {}
        self.editor_campo = None
        self.viewport().setMouseTracking(True)
        self.setFocusPolicy(Qt.StrongFocus)
        self.setFrameShape(QFrame.NoFrame)
        self.horizontalScrollBar().setSingleStep(20)
        self.verticalScrollBar().setSingleStep(20)
        self.verticalScrollBar().valueChanged.connect(self._rolou)
        self.horizontalScrollBar().valueChanged.connect(lambda _: self.viewport().update())
        render.pronto.connect(self._pronto)
        self._layout()

    @property
    def escolhida(self):
        return self._escolhida

    @escolhida.setter
    def escolhida(self, v):
        """(página, anotação, ret); o nome (/NM) é lido agora: depois de recarregar, a anotação velha já não vale."""
        self._escolhida = v
        self._nome_escolhida = v[1].uniqueName() if v else None

    # ---------- geometria
    def recarregou(self):
        """O documento mudou (página nova, girada, marcação): mantém as imagens velhas até chegarem as novas."""
        for i in range(self.doc.paginas()):
            self.vers[i] = self.vers.get(i, 0) + 1
        self.cache = {i: v for i, v in self.cache.items() if i < self.doc.paginas()}
        esc, nome_esc = self.escolhida, self._nome_escolhida
        self._links.clear()
        self._anots.clear()
        self._campos.clear()
        self.escolhida = None
        self.atual = min(self.atual, self.doc.paginas() - 1)
        self._layout()
        if esc and esc[0] < self.doc.paginas():       # a anotação escolhida continua escolhida (pelo /NM)
            nome = nome_esc
            if nome:
                self._escolher_por_nome(esc[0], nome)

    def _espaco(self):
        return 12

    def _layout(self):
        n = self.doc.paginas()
        vw = max(100, self.viewport().width())
        vh = max(100, self.viewport().height())
        if self.ajuste:
            idx = [self.atual] if self.modo != 'dupla' else self._par(self.atual)
            larg = sum(self.doc.tamanho(i).width() for i in idx) + (self._espaco() / max(self.escala, .01)) * (len(idx) - 1)
            alt = max(self.doc.tamanho(i).height() for i in idx)
            ew = (vw - 2 * self._espaco()) / max(1, larg)
            self.escala = ew if self.ajuste == 'largura' else min(ew, (vh - 2 * self._espaco()) / max(1, alt))
            self.escala = max(0.05, min(self.escala, 16))
        s, g = self.escala, self._espaco()
        self.rets = [QRectF() for _ in range(n)]
        y, larg_max = g, 0
        if self.modo == 'unica':
            visiveis = [self.atual]
        else:
            visiveis = range(n)
        if self.modo == 'dupla':
            for k in range(0, n, 2):
                par = [i for i in (k, k + 1) if i < n]
                w = sum(self.doc.tamanho(i).width() * s for i in par) + g * (len(par) - 1)
                h = max(self.doc.tamanho(i).height() * s for i in par)
                larg_max = max(larg_max, w)
                x = 0
                for i in par:
                    t = self.doc.tamanho(i) * s
                    self.rets[i] = QRectF(x, y + (h - t.height()) / 2, t.width(), t.height())
                    x += t.width() + g
                y += h + g
            linhas = [(k, k + 1) for k in range(0, n, 2)]
        else:
            for i in visiveis:
                t = self.doc.tamanho(i) * s
                self.rets[i] = QRectF(0, y, t.width(), t.height())
                larg_max = max(larg_max, t.width())
                y += t.height() + g
            linhas = [(i,) for i in visiveis]
        W = max(vw, larg_max + 2 * g)
        for lin in linhas:
            lin = [i for i in lin if i < n]
            esq = min(self.rets[i].left() for i in lin)
            dir_ = max(self.rets[i].right() for i in lin)
            dx = (W - (dir_ - esq)) / 2 - esq
            for i in lin:
                self.rets[i].translate(dx, 0)
        H = y
        if self.modo == 'unica':
            H = max(H, vh)
            r = self.rets[self.atual]
            if r.height() + 2 * g < vh:
                self.rets[self.atual].moveTop((vh - r.height()) / 2)
        self.tam = QSizeF(W, H)
        hb, vb = self.horizontalScrollBar(), self.verticalScrollBar()
        hb.setRange(0, max(0, int(W - vw)))
        hb.setPageStep(vw)
        vb.setRange(0, max(0, int(H - vh)))
        vb.setPageStep(vh)
        self.mudou_zoom.emit()
        self.viewport().update()

    def _par(self, i):
        k = i - i % 2
        return [j for j in (k, k + 1) if j < self.doc.paginas()]

    def deslocamento(self):
        return QPointF(self.horizontalScrollBar().value(), self.verticalScrollBar().value())

    def ret_tela(self, i):
        return self.rets[i].translated(-self.deslocamento())

    def para_tela(self, i, pt):
        r = self.ret_tela(i)
        return QPointF(r.left() + pt.x() * self.escala, r.top() + pt.y() * self.escala)

    def ret_pt_tela(self, i, r):
        return QRectF(self.para_tela(i, r.topLeft()), self.para_tela(i, r.bottomRight()))

    def pagina_em(self, pos, folga=False):
        """(página, ponto em pontos) sob a posição da viewport; folga=True aceita a página mais próxima."""
        p = QPointF(pos) + self.deslocamento()
        melhor, dist = None, 1e18
        for i, r in enumerate(self.rets):
            if r.isNull():
                continue
            if r.contains(p):
                return i, (p - r.topLeft()) / self.escala
            if folga:
                dy = 0 if r.top() <= p.y() <= r.bottom() else min(abs(p.y() - r.top()), abs(p.y() - r.bottom()))
                dx = 0 if r.left() <= p.x() <= r.right() else min(abs(p.x() - r.left()), abs(p.x() - r.right()))
                if dx + dy < dist:
                    melhor, dist = i, dx + dy
        if melhor is None:
            return None, None
        r = self.rets[melhor]
        q = (p - r.topLeft()) / self.escala
        t = self.doc.tamanho(melhor)
        return melhor, QPointF(max(0, min(t.width(), q.x())), max(0, min(t.height(), q.y())))

    def visiveis(self):
        vp = QRectF(self.viewport().rect()).translated(self.deslocamento())
        return [i for i, r in enumerate(self.rets) if not r.isNull() and r.intersects(vp)]

    def _rolou(self, _=None):
        vp = QRectF(self.viewport().rect()).translated(self.deslocamento())
        if self.modo != 'unica':
            alvo = vp.top() + vp.height() * 0.3
            novo = self.atual
            for i, r in enumerate(self.rets):
                if not r.isNull() and r.top() <= alvo:
                    novo = i
            if novo != self.atual:
                self.atual = novo
                self.mudou_pagina.emit(novo)
        self.viewport().update()

    # ---------- navegação e zoom
    def ir_para(self, i, topo=0.0):
        i = max(0, min(self.doc.paginas() - 1, i))
        if self.modo == 'unica':
            self.atual = i
            self._layout()
        r = self.rets[i]
        self.verticalScrollBar().setValue(int(r.top() - self._espaco() + topo * r.height()))
        if self.atual != i:
            self.atual = i
        self.mudou_pagina.emit(i)
        self.viewport().update()

    def mostrar_ret(self, i, ret):
        """Rola até um retângulo (pontos) da página i, se ele não estiver à vista."""
        if self.modo == 'unica' and self.atual != i:
            self.ir_para(i)
        r = self.rets[i]
        alvo = QRectF(r.left() + ret.left() * self.escala, r.top() + ret.top() * self.escala,
                      ret.width() * self.escala, ret.height() * self.escala)
        vp = QRectF(self.viewport().rect()).translated(self.deslocamento())
        if not vp.contains(alvo):
            self.verticalScrollBar().setValue(int(alvo.center().y() - vp.height() / 2))
            if alvo.left() < vp.left() or alvo.right() > vp.right():
                self.horizontalScrollBar().setValue(int(alvo.center().x() - vp.width() / 2))
        self.atual = i
        self.mudou_pagina.emit(i)

    def definir_modo(self, modo):
        atual = self.atual
        self.modo = modo
        self._layout()
        self.ir_para(atual)

    def definir_escala(self, s, centro=None):
        centro = QPointF(centro) if centro is not None else QPointF(self.viewport().width() / 2,
                                                                     self.viewport().height() / 2)
        i, pt = self.pagina_em(centro, folga=True)
        self.ajuste = None
        self.escala = max(0.1, min(8.0, s))
        self._layout()
        if i is not None:
            r = self.rets[i]
            self.horizontalScrollBar().setValue(int(r.left() + pt.x() * self.escala - centro.x()))
            self.verticalScrollBar().setValue(int(r.top() + pt.y() * self.escala - centro.y()))
        self.viewport().update()

    def zoom(self, fator, centro=None):
        self.definir_escala(self.escala * fator, centro)

    def tamanho_real(self):
        self.definir_escala(self.base)

    def ajustar(self, como):
        atual = self.atual
        self.ajuste = como
        self._layout()
        self.ir_para(atual)

    def porcentagem(self):
        return round(self.escala / self.base * 100)

    def resizeEvent(self, e):
        super().resizeEvent(e)
        atual = self.atual
        self._layout()
        if self.ajuste:
            self.ir_para(atual)

    # ---------- imagens das páginas
    def _pronto(self, tipo, i, escala, versao, img):
        if tipo != 'vista' or versao != self.vers.get(i, 0):
            return
        self.cache[i] = (escala, versao, img)
        self._podar()
        if i in self.visiveis():
            self.viewport().update()

    def _podar(self):
        vis = set(self.visiveis())
        perto = {j for i in vis for j in range(i - 2, i + 3)}
        total = sum(c[2].width() * c[2].height() * 4 for c in self.cache.values())
        if total > 220_000_000:
            for i in list(self.cache):
                if i not in perto:
                    del self.cache[i]

    def _escala_render(self, i):
        dpr = self.devicePixelRatioF()
        e = self.escala * dpr
        t = self.doc.tamanho(i)
        px = t.width() * t.height() * e * e
        if px > LIMITE_PIXELS:
            e *= (LIMITE_PIXELS / px) ** 0.5
        return e

    def _pedir(self):
        pedidos = []
        vis = self.visiveis()
        extra = []
        if vis:
            extra = [j for j in (vis[-1] + 1, vis[0] - 1) if 0 <= j < self.doc.paginas()]
        for i in vis + extra:
            e = self._escala_render(i)
            c = self.cache.get(i)
            v = self.vers.get(i, 0)
            if c is None or c[1] != v or abs(c[0] - e) / e > 0.02:
                pedidos.append((i, e, v))
        self.render.pedir_vista(pedidos)

    def paintEvent(self, e):
        p = QPainter(self.viewport())
        escuro = tema_escuro()
        p.fillRect(self.viewport().rect(), QColor(30, 30, 32) if escuro else QColor(222, 222, 226))
        p.setRenderHint(QPainter.SmoothPixmapTransform)
        for i in self.visiveis():
            r = self.ret_tela(i)
            p.fillRect(r.adjusted(-1, -1, 1, 2), QColor(0, 0, 0, 60 if escuro else 30))
            p.fillRect(r, Qt.white)
            c = self.cache.get(i)
            if c is not None:
                p.drawImage(r, c[2])
            self._sobreposicoes(p, i, r)
        self._pedir()

    def _sobreposicoes(self, p, i, r):
        p.save()
        p.setRenderHint(QPainter.Antialiasing)
        p.translate(r.topLeft())
        p.scale(self.escala, self.escala)
        # resultados da busca
        for k, (pg, rr) in enumerate(self.resultados):
            if pg == i:
                atual = k == self.res_atual
                p.fillRect(rr.adjusted(-1, -1, 1, 1), QColor(255, 204, 0, 170 if atual else 90))
                if atual:
                    p.setPen(QPen(QColor(255, 159, 10), 1.2 / self.escala * 1.5))
                    p.drawRect(rr.adjusted(-1, -1, 1, 1))
        # seleção de texto
        for rr in self.rets_selecao(i):
            p.fillRect(rr, QColor(10, 132, 255, 80))
        if self.sel_ret and self.sel_ret[0] == i:
            p.setPen(QPen(AZUL, 1.2 / self.escala, Qt.DashLine))
            p.setBrush(QColor(10, 132, 255, 30))
            p.drawRect(self.sel_ret[1])
        # anotação escolhida
        if self.escolhida and self.escolhida[0] == i:
            rr = self.escolhida[2].adjusted(-3, -3, 3, 3)
            p.setPen(QPen(AZUL, 1.4 / self.escala))
            p.setBrush(Qt.NoBrush)
            p.drawRect(rr)
            for c in (rr.topLeft(), rr.topRight(), rr.bottomLeft(), rr.bottomRight()):
                p.setBrush(Qt.white)
                p.drawEllipse(c, 3.5 / self.escala, 3.5 / self.escala)
        # marca em andamento
        m = self.desenhando
        if m is not None and m.pagina == i:
            desenhar_marca(p, m)
        p.restore()

    # ---------- texto
    def palavra_em(self, i, pt, exata=False):
        ws = self.doc.palavras(i)
        melhor, dist = None, 1e18
        for k, (_, r, _) in enumerate(ws):
            if r.contains(pt):
                return k
            if exata:
                continue
            dy = 0 if r.top() <= pt.y() <= r.bottom() else min(abs(pt.y() - r.top()), abs(pt.y() - r.bottom()))
            dx = 0 if r.left() <= pt.x() <= r.right() else min(abs(pt.x() - r.left()), abs(pt.x() - r.right()))
            d = dy * 4 + dx
            if d < dist:
                melhor, dist = k, d
        return melhor

    def faixa_selecao(self):
        """[(página, índice inicial, índice final)] da seleção de texto."""
        if not self.sel_ini or not self.sel_fim:
            return []
        a, b = sorted([self.sel_ini, self.sel_fim])
        out = []
        for i in range(a[0], b[0] + 1):
            n = len(self.doc.palavras(i))
            if not n:
                continue
            ini = a[1] if i == a[0] else 0
            fim = b[1] if i == b[0] else n - 1
            if ini is not None and fim is not None and ini <= fim:
                out.append((i, ini, fim))
        return out

    def rets_selecao(self, i):
        for pg, ini, fim in self.faixa_selecao():
            if pg == i:
                return D.linhas_de([w[1] for w in self.doc.palavras(i)[ini:fim + 1]])
        return []

    def texto_selecionado(self):
        partes = []
        for pg, ini, fim in self.faixa_selecao():
            partes.append(D.juntar_palavras(self.doc.palavras(pg)[ini:fim + 1]))
        return '\n'.join(partes)

    def selecionar_tudo(self):
        n = self.doc.paginas()
        ult = n - 1
        while ult > 0 and not self.doc.palavras(ult):
            ult -= 1
        self.sel_ini = (0, 0)
        self.sel_fim = (ult, max(0, len(self.doc.palavras(ult)) - 1))
        self.viewport().update()
        self.selecionou_texto.emit()

    def limpar_selecao(self):
        self.sel_ini = self.sel_fim = None
        self.sel_ret = None
        self.viewport().update()

    # ---------- dados por página (guardados até a próxima mudança)
    def links(self, i):
        if i not in self._links:
            self._links[i] = self.doc.links(i)
        return self._links[i]

    def anots(self, i):
        if i not in self._anots:
            self._anots[i] = self.doc.anotacoes(i)
        return self._anots[i]

    def campos(self, i):
        if i not in self._campos:
            self._campos[i] = self.doc.campos(i)
        return self._campos[i]

    def anot_em(self, i, pt):
        for a, tipo, r in reversed(self.anots(i)):
            if r.adjusted(-3, -3, 3, 3).contains(pt):
                return a, tipo, r
        return None

    # ---------- mouse
    def mousePressEvent(self, e):
        self.setFocus()
        if e.button() != Qt.LeftButton:
            return super().mousePressEvent(e)
        self._fechar_campo()
        i, pt = self.pagina_em(e.pos(), folga=self.ferramenta in ('texto', 'destacar', 'sublinhar', 'tachar'))
        if i is None:
            self.limpar_selecao()
            return
        f = self.ferramenta
        if f == 'texto' and not self.destaque_modo:
            for r, alvo in self.links(i):
                if r.contains(pt):
                    self.arraste = ('link', alvo, e.pos())
                    return
            for c, tipo, r in self.campos(i):
                if r.contains(pt):
                    self.editar_campo(i, c, tipo, r)
                    return
            hit = self.anot_em(i, pt)
            if hit and hit[1] not in ('destacar', 'sublinhar', 'tachar') or (hit and self.escolhida and
                                                                             self.escolhida[1] is hit[0]):
                self.escolhida = (i, hit[0], hit[2])
                self.arraste = ('mover', i, pt, QPointF(0, 0))
                self.limpar_selecao()
                return
            if hit:                               # clique num destaque: escolhe (Delete apaga), mas segue selecionando
                self.escolhida = (i, hit[0], hit[2])
            else:
                self.escolhida = None
        else:
            self.escolhida = None
        if f in ('texto', 'destacar', 'sublinhar', 'tachar'):
            k = self.palavra_em(i, pt)
            self.sel_ini = self.sel_fim = (i, k) if k is not None else None
            self.sel_ret = None
            self.arraste = ('texto', e.pos())
        elif f == 'selecao':
            self.limpar_selecao()
            self.sel_ret = (i, QRectF(pt, pt))
            self.arraste = ('ret', i, pt)
        elif f in ('retangulo', 'oval'):
            self.desenhando = D.Marca(f, i, cor=self.cor, esp=self.esp, ret=QRectF(pt, pt),
                                      preenchimento=self.preenchimento)
            self.arraste = ('forma', i, pt)
        elif f in ('linha', 'seta'):
            self.desenhando = D.Marca(f, i, cor=self.cor, esp=self.esp, pontos=[pt, pt])
            self.arraste = ('forma', i, pt)
        elif f == 'caneta':
            self.desenhando = D.Marca('caneta', i, cor=self.cor, esp=self.esp, tracos=[[pt]])
            self.arraste = ('caneta', i, pt)
        elif f == 'caixa':
            self.arraste = ('caixa', i, pt)
            self.desenhando = D.Marca('caixa', i, cor=self.cor, ret=QRectF(pt, pt))
        elif f == 'nota':
            self.pedir_texto.emit('nota', i, QRectF(pt - QPointF(10, 10), QSizeF(20, 20)), None)
        elif f == 'assinatura' and self.assinatura:
            self.colocar_assinatura(i, pt)
        self.viewport().update()

    def mouseMoveEvent(self, e):
        a = self.arraste
        if a is None:
            self._cursor(e.pos())
            return
        if a[0] == 'texto':
            i, pt = self.pagina_em(e.pos(), folga=True)
            if i is not None and self.sel_ini:
                k = self.palavra_em(i, pt)
                if k is not None:
                    self.sel_fim = (i, k)
            self._rolar_borda(e.pos())
        elif a[0] == 'ret':
            _, pt = self._pt_na(a[1], e.pos())
            self.sel_ret = (a[1], QRectF(a[2], pt).normalized())
        elif a[0] in ('forma', 'caixa'):
            _, pt = self._pt_na(a[1], e.pos())
            m = self.desenhando
            if m.tipo in ('linha', 'seta'):
                if e.modifiers() & Qt.ShiftModifier:
                    pt = _reta_45(a[2], pt)
                m.pontos = [a[2], pt]
            else:
                if e.modifiers() & Qt.ShiftModifier:
                    lado = max(abs(pt.x() - a[2].x()), abs(pt.y() - a[2].y()))
                    pt = QPointF(a[2].x() + (lado if pt.x() >= a[2].x() else -lado),
                                 a[2].y() + (lado if pt.y() >= a[2].y() else -lado))
                m.ret = QRectF(a[2], pt).normalized()
        elif a[0] == 'caneta':
            _, pt = self._pt_na(a[1], e.pos())
            self.desenhando.tracos[-1].append(pt)
        elif a[0] == 'mover':
            _, pt = self._pt_na(a[1], e.pos())
            d = pt - a[2]
            self.arraste = ('mover', a[1], a[2], d)
            i, anot, r0 = self.escolhida
            base = self._ret_original(anot, i)
            self.escolhida = (i, anot, base.translated(d))
        elif a[0] == 'link':
            if (e.pos() - a[2]).manhattanLength() > 6:      # virou seleção de texto
                i, pt = self.pagina_em(a[2], folga=True)
                k = self.palavra_em(i, pt)
                self.sel_ini = self.sel_fim = (i, k) if k is not None else None
                self.arraste = ('texto', a[2])
        self.viewport().update()

    def _ret_original(self, anot, i):
        for a, _, r in self.anots(i):
            if a is anot:
                return r
        return self.escolhida[2]

    def _pt_na(self, i, pos):
        r = self.ret_tela(i)
        q = (QPointF(pos) - r.topLeft()) / self.escala
        t = self.doc.tamanho(i)
        return i, QPointF(max(0, min(t.width(), q.x())), max(0, min(t.height(), q.y())))

    def _rolar_borda(self, pos):
        h = self.viewport().height()
        vb = self.verticalScrollBar()
        if pos.y() < 10:
            vb.setValue(vb.value() - 20)
        elif pos.y() > h - 10:
            vb.setValue(vb.value() + 20)

    def mouseReleaseEvent(self, e):
        a, self.arraste = self.arraste, None
        if a is None:
            return
        if a[0] == 'link':
            alvo = a[1]
            if alvo[0] == 'pagina':
                self.ir_para(alvo[1], alvo[2])
            elif alvo[0] == 'url':
                QDesktopServices.openUrl(QUrl(alvo[1]))
        elif a[0] == 'texto':
            if self.sel_ini == self.sel_fim and (QPointF(e.pos()) - QPointF(a[1])).manhattanLength() < 3:
                i, pt = self.pagina_em(e.pos())
                if i is None or self.palavra_em(i, pt, exata=True) is None:
                    self.limpar_selecao()
            if self.faixa_selecao():
                self.selecionou_texto.emit()
                if self.ferramenta in ('destacar', 'sublinhar', 'tachar') or self.destaque_modo:
                    self.destacar_selecao()
        elif a[0] == 'forma':
            m, self.desenhando = self.desenhando, None
            if m.caixa().width() > 3 or m.caixa().height() > 3:
                self.marcou.emit(m)
        elif a[0] == 'caneta':
            m, self.desenhando = self.desenhando, None
            if len(m.tracos[-1]) > 1:
                self.marcou.emit(m)
        elif a[0] == 'caixa':
            m, self.desenhando = self.desenhando, None
            r = m.ret if m.ret.width() > 20 else QRectF(m.ret.topLeft(), QSizeF(160, self.tam_fonte * 1.8))
            self.pedir_texto.emit('caixa', m.pagina, r, None)
        elif a[0] == 'mover':
            d = a[3]
            if d.manhattanLength() > 0.5 and self.escolhida:
                i, anot, _ = self.escolhida
                nome = self.doc.mover_anotacao(i, anot, d.x(), d.y())
                self.recarregou()
                self._escolher_por_nome(i, nome)
                self.mudou_anotacao.emit()
                self._escolher_por_nome(i, nome)
        self.viewport().update()

    def _escolher_por_nome(self, i, nome):
        for a, _, r in self.anots(i):
            if nome and a.uniqueName() == nome:
                self.escolhida = (i, a, r)
                return

    def mouseDoubleClickEvent(self, e):
        i, pt = self.pagina_em(e.pos())
        if i is None:
            return
        hit = self.anot_em(i, pt)
        if hit and hit[1] in ('caixa', 'nota'):
            self.pedir_texto.emit('editar', i, hit[2], hit[0])
            return
        if self.ferramenta == 'texto':            # duplo clique seleciona a palavra
            k = self.palavra_em(i, pt, exata=True)
            if k is not None:
                self.sel_ini = self.sel_fim = (i, k)
                self.selecionou_texto.emit()
                self.viewport().update()

    def _cursor(self, pos):
        i, pt = self.pagina_em(pos)
        c = Qt.ArrowCursor
        if i is not None:
            f = self.ferramenta
            if f == 'texto':
                if any(r.contains(pt) for r, _ in self.links(i)):
                    c = Qt.PointingHandCursor
                elif any(r.contains(pt) for _, t, r in self.campos(i) if t == 'texto'):
                    c = Qt.IBeamCursor
                elif any(r.contains(pt) for _, t, r in self.campos(i)):
                    c = Qt.PointingHandCursor
                elif (h := self.anot_em(i, pt)) and h[1] not in ('destacar', 'sublinhar', 'tachar'):
                    c = Qt.OpenHandCursor
                elif self.palavra_em(i, pt, exata=True) is not None:
                    c = Qt.IBeamCursor
            elif f in ('destacar', 'sublinhar', 'tachar'):
                c = Qt.IBeamCursor
            else:
                c = Qt.CrossCursor
        self.viewport().setCursor(c)

    def wheelEvent(self, e):
        if e.modifiers() & (Qt.ControlModifier | Qt.MetaModifier):
            d = e.angleDelta().y()
            if d:
                self.zoom(1.1 if d > 0 else 1 / 1.1, e.pos())
            return
        if self.modo == 'unica':                  # Página Única: passar do fim muda de página
            vb = self.verticalScrollBar()
            d = e.angleDelta().y()
            if d < 0 and vb.value() >= vb.maximum() and self.atual < self.doc.paginas() - 1:
                self.ir_para(self.atual + 1)
                return
            if d > 0 and vb.value() <= vb.minimum() and self.atual > 0:
                self.ir_para(self.atual - 1)
                self.verticalScrollBar().setValue(self.verticalScrollBar().maximum())
                return
        super().wheelEvent(e)

    def keyPressEvent(self, e):
        k = e.key()
        n = self.doc.paginas()
        if k in (Qt.Key_Delete, Qt.Key_Backspace) and self.escolhida and not e.modifiers():
            self.apagar_escolhida()
        elif k == Qt.Key_Escape:
            if self.escolhida:
                self.escolhida = None
            self.limpar_selecao()
            self.viewport().update()
        elif k in (Qt.Key_PageDown, Qt.Key_Space) and self.modo == 'unica':
            self.ir_para(min(n - 1, self.atual + 1))
        elif k == Qt.Key_PageUp and self.modo == 'unica':
            self.ir_para(max(0, self.atual - 1))
        elif k in (Qt.Key_Right, Qt.Key_Left) and not e.modifiers() and self.horizontalScrollBar().maximum() == 0:
            passo = 2 if self.modo == 'dupla' else 1
            self.ir_para(self.atual + (passo if k == Qt.Key_Right else -passo))
        elif k == Qt.Key_Home:
            self.ir_para(0)
        elif k == Qt.Key_End:
            self.ir_para(n - 1)
        else:
            super().keyPressEvent(e)

    def apagar_escolhida(self):
        if not self.escolhida:
            return
        i, anot, _ = self.escolhida
        self.doc.apagar_anotacao(i, anot)
        self.recarregou()
        self.mudou_anotacao.emit()

    # ---------- marcações a partir do texto e da assinatura
    def destacar_selecao(self, tipo=None, cor=None):
        tipo = tipo or self.tipo_destaque
        cor = QColor(cor or (self.cor_destaque if tipo == 'destacar' else self.cor))
        marcas = []
        for pg, ini, fim in self.faixa_selecao():
            rets = D.linhas_de([w[1] for w in self.doc.palavras(pg)[ini:fim + 1]])
            if rets:
                marcas.append(D.Marca(tipo, pg, cor=cor, rets=rets))
        self.limpar_selecao()
        for m in marcas:
            self.marcou.emit(m)
        return marcas

    def colocar_assinatura(self, i, centro, largura=150.0):
        tr = self.assinatura
        prop = tr.get('proporcao', 3.0)
        w, h = largura, largura / prop
        r = QRectF(centro.x() - w / 2, centro.y() - h / 2, w, h)
        tracos = [[QPointF(r.left() + x * w, r.top() + y * h) for x, y in t] for t in tr['tracos']]
        m = D.Marca('assinatura', i, cor=QColor(tr.get('cor', '#1c1c1e')), esp=1.6, tracos=tracos)
        self.marcou.emit(m)
        return m

    # ---------- formulários
    def editar_campo(self, i, campo, tipo, r):
        if tipo in ('caixa', 'radio'):
            self.doc.preencher(i, campo.id(), not campo.state())
            self.recarregou()
            self.mudou_anotacao.emit()
            return
        if tipo == 'lista':
            escolhas = list(campo.choices())
            if not escolhas:
                return
            m = QMenu(self)
            for c in escolhas:
                m.addAction(c).triggered.connect(lambda _=0, c=c: (self.doc.preencher(i, campo.id(), [escolhas.index(c)]),
                                                                    self.recarregou(), self.mudou_anotacao.emit()))
            m.exec_(self.viewport().mapToGlobal(self.ret_pt_tela(i, r).bottomLeft().toPoint()))
            return
        ed = QLineEdit(self.viewport())
        ed.setText(campo.text())
        ed.setFrame(False)
        ed.setStyleSheet('background: rgba(200,225,255,230); color: black; border: 1px solid #0a84ff;')
        ed.setGeometry(self.ret_pt_tela(i, r).toRect())
        ed.show()
        ed.setFocus()
        self.editor_campo = (ed, i, campo.id(), campo.text())
        ed.returnPressed.connect(self._fechar_campo)
        ed.editingFinished.connect(self._fechar_campo)

    def _fechar_campo(self):
        if not self.editor_campo:
            return
        ed, i, cid, antigo = self.editor_campo
        self.editor_campo = None
        novo = ed.text()
        ed.hide()
        ed.deleteLater()
        if novo != antigo:
            self.doc.preencher(i, cid, novo)
            self.recarregou()
            self.mudou_anotacao.emit()


def _reta_45(a, b):
    d = b - a
    if abs(d.x()) > 2 * abs(d.y()):
        return QPointF(b.x(), a.y())
    if abs(d.y()) > 2 * abs(d.x()):
        return QPointF(a.x(), b.y())
    s = max(abs(d.x()), abs(d.y()))
    return QPointF(a.x() + (s if d.x() > 0 else -s), a.y() + (s if d.y() > 0 else -s))


def desenhar_marca(p, m):
    """Prévia da marca enquanto é desenhada (depois quem desenha é o Poppler)."""
    pen = QPen(m.cor, max(0.5, m.esp), Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin)
    p.setPen(pen)
    p.setBrush(m.preenchimento if m.preenchimento is not None else Qt.NoBrush)
    if m.tipo == 'retangulo':
        p.drawRect(m.ret)
    elif m.tipo == 'oval':
        p.drawEllipse(m.ret)
    elif m.tipo in ('linha', 'seta'):
        a, b = m.pontos[0], m.pontos[-1]
        p.drawLine(a, b)
        if m.tipo == 'seta' and a != b:
            import math
            ang = math.atan2(b.y() - a.y(), b.x() - a.x())
            t = 8 + m.esp * 2
            for s in (-1, 1):
                p.drawLine(b, QPointF(b.x() - t * math.cos(ang + s * 0.45), b.y() - t * math.sin(ang + s * 0.45)))
    elif m.tipo in ('caneta', 'assinatura'):
        for t in m.tracos:
            if len(t) > 1:
                p.drawPolyline(QPolygonF(t))
    elif m.tipo == 'caixa':
        p.setPen(QPen(AZUL, 1, Qt.DashLine))
        p.setBrush(Qt.NoBrush)
        p.drawRect(m.ret)


# ---------------------------------------------------------------- lateral
class DelegadoPagina(QStyledItemDelegate):
    """Miniatura da página com o número embaixo; a escolhida ganha moldura cinza e número em azul, como no Mac."""

    def __init__(self, lista):
        super().__init__(lista)
        self.lista = lista

    def sizeHint(self, op, idx):
        t = idx.data(Qt.UserRole + 2) or QSizeF(595, 842)
        w = self.lista.viewport().width() - 40 if self.lista else 120
        h = min(180, w * t.height() / max(1, t.width()))
        return QSize(self.lista.viewport().width() if self.lista else 150, int(h + 34))

    def paint(self, p, op, idx):
        p.save()
        p.setRenderHint(QPainter.Antialiasing)
        p.setRenderHint(QPainter.SmoothPixmapTransform)
        r = QRectF(op.rect)
        t = idx.data(Qt.UserRole + 2) or QSizeF(595, 842)
        area = QRectF(r.left() + 20, r.top() + 8, r.width() - 40, r.height() - 34)
        s = QSizeF(t).scaled(area.size(), Qt.KeepAspectRatio)
        alvo = QRectF(area.center().x() - s.width() / 2, area.top(), s.width(), s.height())
        escolhida = bool(op.state & QStyle.State_Selected)
        if escolhida:
            cam = QPainterPath()
            cam.addRoundedRect(alvo.adjusted(-5, -5, 5, 5), 5, 5)
            p.fillPath(cam, QColor(128, 128, 128, 100))
        p.fillRect(alvo.adjusted(-0.5, -0.5, 0.5, 1.5), QColor(0, 0, 0, 50))
        p.fillRect(alvo, Qt.white)
        img = idx.data(Qt.DecorationRole)
        if isinstance(img, QImage) and not img.isNull():
            p.drawImage(alvo, img)
        f = QFont(op.font)
        f.setPixelSize(11)
        p.setFont(f)
        rot = idx.data(Qt.DisplayRole) or ''
        tr = QRectF(r.left(), alvo.bottom() + 6, r.width(), 16)
        if escolhida:
            w = QFontMetrics(f).horizontalAdvance(rot) + 14
            pill = QRectF(tr.center().x() - w / 2, tr.top(), w, tr.height())
            cam = QPainterPath()
            cam.addRoundedRect(pill, 5, 5)
            p.fillPath(cam, AZUL)
            p.setPen(Qt.white)
        else:
            p.setPen(QColor(220, 220, 225) if tema_escuro() else QColor(60, 60, 66))
        p.drawText(tr, Qt.AlignCenter, rot)
        p.restore()


class Miniaturas(QListWidget):
    """Miniaturas: arrastar reordena; soltar PDFs (ou imagens) aqui insere as páginas naquela posição."""
    mover = pyqtSignal(list, int)
    inserir = pyqtSignal(list, int)

    def __init__(self):
        super().__init__()
        self.setItemDelegate(DelegadoPagina(self))
        self.setSelectionMode(QAbstractItemView.ExtendedSelection)
        self.setDragDropMode(QAbstractItemView.DragDrop)
        self.setDefaultDropAction(Qt.MoveAction)
        self.setDragEnabled(True)
        self.setAcceptDrops(True)
        self.setDropIndicatorShown(True)
        self.setVerticalScrollMode(QAbstractItemView.ScrollPerPixel)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.setFrameShape(QFrame.NoFrame)

    def destino_em(self, pos):
        it = self.itemAt(pos)
        if it is None:
            return self.count()
        r = self.visualItemRect(it)
        k = self.row(it)
        return k + 1 if pos.y() > r.center().y() else k

    def dragEnterEvent(self, e):
        if e.source() is self or e.mimeData().hasUrls():
            e.acceptProposedAction()
        else:
            e.ignore()

    def dragMoveEvent(self, e):
        if e.source() is self or e.mimeData().hasUrls():
            super().dragMoveEvent(e)
            e.acceptProposedAction()
        else:
            e.ignore()

    def dropEvent(self, e):
        destino = self.destino_em(e.pos())
        if e.source() is self:
            sel = sorted(self.row(it) for it in self.selectedItems())
            e.setDropAction(Qt.IgnoreAction)       # quem reordena é o documento (a lista é refeita)
            e.accept()
            if sel:
                self.mover.emit(sel, destino)
            return
        cs = [u.toLocalFile() for u in e.mimeData().urls() if u.isLocalFile()]
        if cs:
            e.acceptProposedAction()
            self.inserir.emit(cs, destino)

    def mimeData(self, itens):
        """Arrastar miniaturas para fora (o app Arquivos, a mesa) leva um PDF com essas páginas."""
        md = super().mimeData(itens)
        f = getattr(self, 'exportar_arraste', None)
        if f:
            try:
                c = f(sorted(self.row(it) for it in itens))
                if c:
                    md.setUrls([QUrl.fromLocalFile(c)])
            except Exception:
                pass
        return md


class EditorNota(QTextEdit):
    """Editor amarelo de nota / caixa de texto: ⌘↩ ou clicar fora conclui; Esc cancela."""
    concluido = pyqtSignal(str)
    cancelado = pyqtSignal()

    def __init__(self, pai, texto, nota=True):
        super().__init__(pai)
        self.setPlainText(texto)
        self.setAcceptRichText(False)
        cor = '#fff3a8' if nota else 'rgba(255,255,255,235)'
        self.setStyleSheet(f'QTextEdit {{ background: {cor}; color: #1c1c1e; border: 1px solid #c9b43a;'
                           f' border-radius: 4px; padding: 4px; font-size: 13px; }}')
        self._feito = False

    def keyPressEvent(self, e):
        if e.key() == Qt.Key_Escape:
            self._feito = True
            self.cancelado.emit()
            return
        if e.key() in (Qt.Key_Return, Qt.Key_Enter) and e.modifiers() & (Qt.ControlModifier | Qt.MetaModifier):
            self.concluir()
            return
        super().keyPressEvent(e)

    def focusOutEvent(self, e):
        super().focusOutEvent(e)
        self.concluir()

    def concluir(self):
        if not self._feito:
            self._feito = True
            self.concluido.emit(self.toPlainText())


# ---------------------------------------------------------------- assinaturas
def arquivo_assinaturas():
    return os.path.join(D.pasta_dados(), 'assinaturas.json')


def ler_assinaturas():
    try:
        with open(arquivo_assinaturas()) as f:
            d = json.load(f)
        return [a for a in d if a.get('tracos')]
    except (OSError, ValueError):
        return []


def gravar_assinaturas(lista):
    tmp = arquivo_assinaturas() + '.tmp'
    with open(tmp, 'w') as f:
        json.dump(lista, f)
    os.replace(tmp, arquivo_assinaturas())


def normalizar_tracos(tracos):
    """Traços em pixels → caixa 0..1 com a proporção guardada (para colocar em qualquer tamanho)."""
    ps = [p for t in tracos for p in t]
    if not ps:
        return None
    x0, y0 = min(p.x() for p in ps), min(p.y() for p in ps)
    x1, y1 = max(p.x() for p in ps), max(p.y() for p in ps)
    w, h = max(1.0, x1 - x0), max(1.0, y1 - y0)
    return {'proporcao': w / h, 'cor': '#1c1c1e',
            'tracos': [[(round((p.x() - x0) / w, 4), round((p.y() - y0) / h, 4)) for p in t] for t in tracos if len(t) > 1]}


def pixmap_assinatura(a, w=150, h=40, cor=None):
    px = QPixmap(w, h)
    px.fill(Qt.transparent)
    p = QPainter(px)
    p.setRenderHint(QPainter.Antialiasing)
    prop = a.get('proporcao', 3)
    sw = min(w - 8, (h - 8) * prop)
    sh = sw / prop
    ox, oy = (w - sw) / 2, (h - sh) / 2
    p.setPen(QPen(cor or QColor(a.get('cor', '#1c1c1e')), 1.6, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
    for t in a['tracos']:
        p.drawPolyline(QPolygonF([QPointF(ox + x * sw, oy + y * sh) for x, y in t]))
    p.end()
    return px


class Prancheta(QWidget):
    """Onde se assina com o trackpad ou o mouse (no Mac: Assinar ▸ Trackpad)."""

    def __init__(self):
        super().__init__()
        self.tracos = []
        self.setMinimumSize(460, 180)
        self.setCursor(Qt.CrossCursor)

    def limpar(self):
        self.tracos = []
        self.update()

    def mousePressEvent(self, e):
        self.tracos.append([QPointF(e.pos())])

    def mouseMoveEvent(self, e):
        if self.tracos and e.buttons() & Qt.LeftButton:
            self.tracos[-1].append(QPointF(e.pos()))
            self.update()

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        escuro = tema_escuro()
        cam = QPainterPath()
        cam.addRoundedRect(QRectF(self.rect()).adjusted(1, 1, -1, -1), 10, 10)
        p.fillPath(cam, QColor(58, 58, 60) if escuro else QColor(255, 255, 255))
        p.setPen(QPen(QColor(128, 128, 128, 120), 1))
        y = self.height() - 40
        p.drawLine(30, y, self.width() - 30, y)
        p.setPen(QColor(150, 150, 155))
        f = QFont()
        f.setPixelSize(11)
        p.setFont(f)
        if not self.tracos:
            p.drawText(QRectF(0, y + 6, self.width(), 20), Qt.AlignCenter, 'Assine aqui com o trackpad ou o mouse')
        p.setPen(QPen(QColor(240, 240, 245) if escuro else QColor(28, 28, 30), 2.2, Qt.SolidLine, Qt.RoundCap,
                      Qt.RoundJoin))
        for t in self.tracos:
            if len(t) > 1:
                p.drawPolyline(QPolygonF(t))


class DialogoAssinatura(QDialog):
    def __init__(self, pai):
        super().__init__(pai)
        self.setWindowTitle('Criar Assinatura')
        v = QVBoxLayout(self)
        v.setContentsMargins(16, 14, 16, 14)
        t = QLabel('Assine com o dedo no trackpad (ou arraste com o mouse).')
        v.addWidget(t)
        self.prancheta = Prancheta()
        v.addWidget(self.prancheta, 1)
        h = QHBoxLayout()
        b = QPushButton('Limpar')
        b.clicked.connect(self.prancheta.limpar)
        h.addWidget(b)
        h.addStretch(1)
        c = QPushButton('Cancelar')
        c.clicked.connect(self.reject)
        h.addWidget(c)
        ok = QPushButton('Concluído')
        ok.setDefault(True)
        ok.clicked.connect(self.accept)
        h.addWidget(ok)
        v.addLayout(h)

    def assinatura(self):
        return normalizar_tracos(self.prancheta.tracos)


# ---------------------------------------------------------------- apresentação
class Apresentacao(QWidget):
    def __init__(self, janela):
        super().__init__(None, Qt.Window | Qt.FramelessWindowHint)
        self.j = janela
        self.i = janela.vista.atual
        self.img = None
        self.setCursor(Qt.BlankCursor)

    def iniciar(self):
        self.showFullScreen()
        self._carregar()

    def _carregar(self):
        t = self.j.doc.tamanho(self.i)
        s = min(self.width() / t.width(), self.height() / t.height()) * self.devicePixelRatioF()
        self.img = self.j.doc.renderizar(self.i, s)
        self.update()

    def paintEvent(self, e):
        p = QPainter(self)
        p.fillRect(self.rect(), Qt.black)
        if self.img is not None:
            s = QSizeF(self.img.size()) / self.devicePixelRatioF()
            p.drawImage(QRectF((self.width() - s.width()) / 2, (self.height() - s.height()) / 2, s.width(),
                               s.height()), self.img)

    def keyPressEvent(self, e):
        k = e.key()
        if k == Qt.Key_Escape:
            self.close()
        elif k in (Qt.Key_Right, Qt.Key_Down, Qt.Key_Space, Qt.Key_PageDown) and self.i < self.j.doc.paginas() - 1:
            self.i += 1
            self._carregar()
        elif k in (Qt.Key_Left, Qt.Key_Up, Qt.Key_PageUp) and self.i > 0:
            self.i -= 1
            self._carregar()

    def mousePressEvent(self, e):
        if self.i < self.j.doc.paginas() - 1:
            self.i += 1
            self._carregar()
        else:
            self.close()

    def closeEvent(self, e):
        self.j.vista.ir_para(self.i)
        super().closeEvent(e)


# ---------------------------------------------------------------- marcadores (guardados pelo app, como no Mac)
def arquivo_marcadores():
    return os.path.join(D.pasta_dados(), 'marcadores.json')


def ler_marcadores(caminho):
    try:
        with open(arquivo_marcadores()) as f:
            return json.load(f).get(os.path.abspath(caminho), [])
    except (OSError, ValueError):
        return []


def gravar_marcadores(caminho, lista):
    try:
        with open(arquivo_marcadores()) as f:
            tudo = json.load(f)
    except (OSError, ValueError):
        tudo = {}
    if lista:
        tudo[os.path.abspath(caminho)] = lista
    else:
        tudo.pop(os.path.abspath(caminho), None)
    tmp = arquivo_marcadores() + '.tmp'
    with open(tmp, 'w') as f:
        json.dump(tudo, f, ensure_ascii=False)
    os.replace(tmp, arquivo_marcadores())


def imagem_para_pdf(caminho, destino):
    """Uma imagem solta na lateral vira uma página (A4, ou do tamanho da imagem a 72 dpi se for pequena)."""
    from PyQt5.QtGui import QPageSize, QPdfWriter
    img = QImage(caminho)
    if img.isNull():
        return None
    w = QPdfWriter(destino)
    w.setResolution(72)
    tam = QSizeF(img.width(), img.height())
    if tam.width() > 842 or tam.height() > 842:
        tam.scale(QSizeF(595, 842) if tam.height() >= tam.width() else QSizeF(842, 595), Qt.KeepAspectRatio)
    w.setPageSize(QPageSize(tam, QPageSize.Point))
    from PyQt5.QtGui import QPageLayout
    from PyQt5.QtCore import QMarginsF
    w.setPageMargins(QMarginsF(0, 0, 0, 0), QPageLayout.Point)
    p = QPainter(w)
    p.drawImage(QRectF(0, 0, p.device().width(), p.device().height()), img)
    p.end()
    return destino


# ---------------------------------------------------------------- a janela
class JanelaPDF(QMainWindow):
    def __init__(self, caminho, abrir_outros=None, senha=None):
        super().__init__()
        self.abrir_outros = abrir_outros
        self.setAttribute(Qt.WA_DeleteOnClose)
        self.resize(1100, 800)
        self.setMinimumSize(640, 420)
        self.setAcceptDrops(True)
        self.doc = D.DocPDF(caminho, senha=senha)
        self.render = Renderizador(self.doc)
        self.render.start()
        self.minis = {}            # página → (versão, QImage)
        self.ver_mini = 0
        self.busca_termo = ''
        self.busca_prox = 0
        self.vista_lateral = 'miniaturas'
        self.marcadores = ler_marcadores(caminho)
        self.editor_nota = None
        self._estrutura_mudou = False
        self._notas_sujas = True
        self._montar()
        self._menus()
        self._estilo()
        self.atualizar_tudo()
        QTimer.singleShot(0, lambda: self.vista.ir_para(0))

    # ---------- montagem
    def _montar(self):
        central = QWidget()
        v = QVBoxLayout(central)
        v.setContentsMargins(0, 0, 0, 0)
        v.setSpacing(0)
        barra = Faixa()
        barra.setFixedHeight(46)
        h = QHBoxLayout(barra)
        h.setContentsMargins(10, 4, 10, 4)
        h.setSpacing(2)
        self.b_lateral = Botao('lateral', 'Barra Lateral', marcavel=False, menu=True)
        self.b_lateral.marcado = True
        self.b_lateral.clicado.connect(self._menu_lateral)
        h.addWidget(self.b_lateral)
        tit = QVBoxLayout()
        tit.setSpacing(0)
        self.t_nome = QLabel()
        self.t_nome.setObjectName('nome')
        self.t_pagina = QLabel()
        self.t_pagina.setObjectName('sub')
        tit.addWidget(self.t_nome)
        tit.addWidget(self.t_pagina)
        h.addSpacing(8)
        h.addLayout(tit)
        h.addStretch(1)
        self.l_zoom = QLabel()
        self.l_zoom.setObjectName('sub')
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
        h.addSpacing(8)
        self.busca = QLineEdit()
        self.busca.setObjectName('busca')
        self.busca.setPlaceholderText('Buscar')
        self.busca.setClearButtonEnabled(True)
        self.busca.setFixedWidth(190)
        self.busca.addAction(QIcon(simbolo('lupa', QColor(140, 140, 146), 16)), QLineEdit.LeadingPosition)
        self.busca.textChanged.connect(lambda _: self.tempo_busca.start())
        self.busca.returnPressed.connect(lambda: self.proximo_resultado(1))
        h.addWidget(self.busca)
        v.addWidget(barra)
        # barra de marcação
        self.marc = Faixa()
        self.marc.setFixedHeight(38)
        mh = QHBoxLayout(self.marc)
        mh.setContentsMargins(10, 3, 10, 3)
        mh.setSpacing(2)
        self.ferr = {}
        for k, dica, menu in (('cursor-texto', 'Seleção de Texto', False), ('selecao', 'Seleção Retangular', False),
                              ('caneta', 'Desenhar', False), ('formas', 'Formas', True), ('caixa', 'Texto', False),
                              ('destaque', 'Destacar', True), ('assinar', 'Assinar', True), ('nota', 'Nota', False)):
            b = Botao(k, dica, menu=menu)
            b.clicado.connect(lambda k=k: self._botao_marcacao(k))
            self.ferr[k] = b
            mh.addWidget(b)
        self.ferr['destaque'].cor_extra = QColor(CORES_DESTAQUE[0][1])
        mh.addSpacing(12)
        self.b_traco = Botao('traco', 'Estilo da Forma', menu=True)
        self.b_traco.clicado.connect(self._menu_traco)
        mh.addWidget(self.b_traco)
        self.b_cor = Botao('cor', 'Cor da Borda', menu=True)
        self.b_cor.cor_extra = QColor(255, 59, 48)
        self.b_cor.clicado.connect(lambda: self._menu_cor('borda'))
        mh.addWidget(self.b_cor)
        self.b_preench = Botao('preenchimento', 'Cor de Preenchimento', menu=True)
        self.b_preench.clicado.connect(lambda: self._menu_cor('preenchimento'))
        mh.addWidget(self.b_preench)
        self.b_fonte = Botao('fonte', 'Estilo do Texto', menu=True)
        self.b_fonte.clicado.connect(self._menu_fonte)
        mh.addWidget(self.b_fonte)
        mh.addStretch(1)
        self.marc.hide()
        v.addWidget(self.marc)
        corpo = QHBoxLayout()
        corpo.setSpacing(0)
        lado = QWidget()
        lado.setObjectName('lado')
        lado.setAttribute(Qt.WA_StyledBackground, True)
        lado.setFixedWidth(180)
        lv = QVBoxLayout(lado)
        lv.setContentsMargins(0, 6, 0, 0)
        lv.setSpacing(2)
        self.t_lateral = QLabel()
        self.t_lateral.setObjectName('cabeca')
        lv.addWidget(self.t_lateral)
        self.pilha = QStackedWidget()
        self.l_minis = Miniaturas()
        self.l_minis.setObjectName('lista')
        self.l_minis.currentRowChanged.connect(lambda r: self.vista.ir_para(r) if r >= 0 and r != self.vista.atual else None)
        self.l_minis.mover.connect(self.mover_paginas)
        self.l_minis.inserir.connect(self.inserir_arquivos)
        self.l_minis.exportar_arraste = self._exportar_arraste
        self.l_minis.verticalScrollBar().valueChanged.connect(lambda _: self.tempo_minis.start())
        self.l_indice = QTreeWidget()
        self.l_indice.setObjectName('lista')
        self.l_indice.setHeaderHidden(True)
        self.l_indice.setFrameShape(QFrame.NoFrame)
        self.l_indice.itemClicked.connect(lambda it, _c: self._ir_item(it))
        self.l_notas = QListWidget()
        self.l_resultados = QListWidget()
        self.l_marcadores = QListWidget()
        for l in (self.l_notas, self.l_resultados, self.l_marcadores):
            l.setObjectName('lista')
            l.setFrameShape(QFrame.NoFrame)
            l.setWordWrap(True)
            l.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
            l.itemClicked.connect(self._ir_item)
        self.l_resultados.currentRowChanged.connect(self._resultado_escolhido)
        for w in (self.l_minis, self.l_indice, self.l_notas, self.l_marcadores, self.l_resultados):
            self.pilha.addWidget(w)
        lv.addWidget(self.pilha, 1)
        self.lado = lado
        corpo.addWidget(lado)
        self.vista = VistaPDF(self.doc, self.render)
        self.vista.mudou_pagina.connect(self._pagina_mudou)
        self.vista.mudou_zoom.connect(lambda: self.l_zoom.setText(f'{self.vista.porcentagem()}%'))
        self.vista.marcou.connect(self.adicionar_marca)
        self.vista.mudou_anotacao.connect(self._mudou)
        self.vista.pedir_texto.connect(self.editar_texto)
        corpo.addWidget(self.vista, 1)
        v.addLayout(corpo, 1)
        self.setCentralWidget(central)
        self.render.pronto.connect(self._mini_pronta)
        self.tempo_minis = QTimer(self, singleShot=True, interval=60)
        self.tempo_minis.timeout.connect(self._pedir_minis)
        self.tempo_busca = QTimer(self, singleShot=True, interval=280)
        self.tempo_busca.timeout.connect(lambda: self.buscar(self.busca.text()))
        self.tempo_passo_busca = QTimer(self, interval=0)
        self.tempo_passo_busca.timeout.connect(self._passo_busca)
        self.mostrar_lateral('miniaturas')

    def _menus(self):
        def acao(menu, nome, atalho, f, marcavel=False):
            a = QAction(nome, self)
            if atalho:
                a.setShortcuts([QKeySequence(x) for x in (atalho if isinstance(atalho, (list, tuple)) else [atalho])])
            if marcavel:
                a.setCheckable(True)
            a.triggered.connect(lambda *_: f())
            menu.addAction(a)
            self.addAction(a)
            return a
        nome_app = 'Pré-Visualização'
        m = self.menuBar().addMenu('Arquivo')
        acao(m, 'Abrir…', 'Ctrl+O', self.escolher_abrir)
        m.addSeparator()
        acao(m, 'Fechar', 'Ctrl+W', self.close)
        acao(m, 'Salvar', 'Ctrl+S', self.salvar)
        acao(m, 'Exportar como PDF…', None, self.exportar_pdf)
        acao(m, 'Exportar Páginas Escolhidas…', None, self.exportar_escolhidas)
        self.a_reverter = acao(m, 'Reverter para o Original', None, self.reverter)
        m.addSeparator()
        acao(m, 'Imprimir…', 'Ctrl+P', self.imprimir)
        m.addSeparator()
        acao(m, f'Sair da {nome_app}', 'Ctrl+Q', self.sair)
        m = self.menuBar().addMenu('Editar')
        self.a_desfazer = acao(m, 'Desfazer', 'Ctrl+Z', self.desfazer)
        self.a_refazer = acao(m, 'Refazer', 'Ctrl+Shift+Z', self.refazer)
        m.addSeparator()
        acao(m, 'Copiar', ['Ctrl+C', 'Ctrl+Insert'], self.copiar)
        acao(m, 'Selecionar Tudo', 'Ctrl+A', self.vista.selecionar_tudo)
        acao(m, 'Apagar', None, self.apagar)
        m.addSeparator()
        ins = m.addMenu('Inserir')
        acao(ins, 'Página de Arquivo…', None, self.inserir_de_arquivo)
        acao(ins, 'Página em Branco', None, self.inserir_em_branco)
        m.addSeparator()
        acao(m, 'Buscar…', 'Ctrl+F', lambda: (self.busca.setFocus(), self.busca.selectAll()))
        acao(m, 'Buscar Próximo', 'Ctrl+G', lambda: self.proximo_resultado(1))
        acao(m, 'Buscar Anterior', 'Ctrl+Shift+G', lambda: self.proximo_resultado(-1))
        m = self.menuBar().addMenu('Visualizar')
        self.a_vistas = {}
        g = QActionGroup(self)
        for k, at in (('ocultar', 'Ctrl+Alt+1'), ('miniaturas', 'Ctrl+Alt+2'), ('indice', 'Ctrl+Alt+3'),
                      ('notas', 'Ctrl+Alt+4'), ('marcadores', 'Ctrl+Alt+5')):
            a = acao(m, 'Ocultar Barra Lateral' if k == 'ocultar' else NOMES_VISTA[k], at,
                     lambda k=k: self.mostrar_lateral(k), marcavel=True)
            g.addAction(a)
            self.a_vistas[k] = a
        m.addSeparator()
        self.a_modos = {}
        g = QActionGroup(self)
        for k, nome in (('continua', 'Rolagem Contínua'), ('unica', 'Página Única'), ('dupla', 'Duas Páginas')):
            a = acao(m, nome, None, lambda k=k: self.definir_modo(k), marcavel=True)
            g.addAction(a)
            self.a_modos[k] = a
        self.a_modos['continua'].setChecked(True)
        m.addSeparator()
        acao(m, 'Tamanho Real', 'Ctrl+0', self.vista.tamanho_real)
        acao(m, 'Ajustar à Página', 'Ctrl+9', lambda: self.vista.ajustar('pagina'))
        acao(m, 'Ajustar à Largura', 'Ctrl+Alt+9', lambda: self.vista.ajustar('largura'))
        acao(m, 'Ampliar', ['Ctrl++', 'Ctrl+=', 'Ctrl+Num++'], lambda: self.vista.zoom(1.25))
        acao(m, 'Reduzir', ['Ctrl+-', 'Ctrl+Num+-'], lambda: self.vista.zoom(0.8))
        m.addSeparator()
        acao(m, 'Mostrar Barra de Marcação', 'Ctrl+Shift+A',
             lambda: self.barra_marcacao(not self.marc.isVisible()))
        acao(m, 'Apresentação de Slides', 'Ctrl+Shift+F', self.apresentar)
        m = self.menuBar().addMenu('Ir')
        acao(m, 'Página Anterior', ['Alt+Up'], lambda: self.vista.ir_para(self.vista.atual - 1))
        acao(m, 'Próxima Página', ['Alt+Down'], lambda: self.vista.ir_para(self.vista.atual + 1))
        acao(m, 'Primeira Página', None, lambda: self.vista.ir_para(0))
        acao(m, 'Última Página', None, lambda: self.vista.ir_para(self.doc.paginas() - 1))
        acao(m, 'Ir para a Página…', 'Ctrl+Alt+G', self.ir_para_pagina)
        m = self.menuBar().addMenu('Ferramentas')
        acao(m, 'Girar para a Esquerda', 'Ctrl+L', lambda: self.girar(-90))
        acao(m, 'Girar para a Direita', 'Ctrl+R', lambda: self.girar(90))
        m.addSeparator()
        mm = m.addMenu('Anotar')
        for k, nome in (('destacar', 'Destacar Texto'), ('sublinhar', 'Sublinhar Texto'), ('tachar', 'Tachar Texto')):
            acao(mm, nome, None, lambda k=k: self.destacar(k))
        mm.addSeparator()
        for k, nome in (('retangulo', 'Retângulo'), ('oval', 'Oval'), ('linha', 'Linha'), ('seta', 'Seta'),
                        ('caixa', 'Texto'), ('nota', 'Nota'), ('caneta', 'Desenhar')):
            acao(mm, nome, None, lambda k=k: self.escolher_ferramenta(k))
        acao(m, 'Assinar…', None, lambda: self._menu_assinar())
        m.addSeparator()
        acao(m, 'Adicionar Marcador', 'Ctrl+D', self.alternar_marcador)
        m.addSeparator()
        acao(m, 'Mostrar Inspetor', 'Ctrl+I', self.mostrar_inspetor)
        m = self.menuBar().addMenu('Janela')
        acao(m, 'Minimizar', 'Ctrl+M', self.showMinimized)

    def _estilo(self):
        escuro = tema_escuro()
        lateral = '#252528' if escuro else '#e8e8ec'
        texto = '#f0f0f2' if escuro else '#1c1c1e'
        sub = '#a0a0a6' if escuro else '#6e6e73'
        campo = '#3a3a3d' if escuro else '#ffffff'
        borda = '#4a4a4e' if escuro else '#d0d0d6'
        self.setStyleSheet(f"""
            QWidget#lado {{ background: {lateral}; }}
            QListWidget#lista, QTreeWidget#lista {{ background: {lateral}; border: none; outline: none; color: {texto};
                font-size: 12px; }}
            QListWidget#lista::item {{ padding: 5px 8px; border-radius: 5px; }}
            QListWidget#lista::item:selected, QTreeWidget#lista::item:selected {{ background: rgba(128,128,128,0.35);
                color: {texto}; }}
            QLabel#cabeca {{ color: {sub}; font-size: 11px; font-weight: 600; padding: 2px 12px; }}
            QLabel#nome {{ color: {texto}; font-weight: 600; font-size: 13px; }}
            QLabel#sub {{ color: {sub}; font-size: 11px; padding-right: 6px; }}
            QLineEdit#busca {{ background: {campo}; color: {texto}; border: 1px solid {borda}; border-radius: 7px;
                padding: 3px 6px; font-size: 12px; }}
        """)
        self.vista.viewport().update()

    def changeEvent(self, e):
        if e.type() in (QEvent.PaletteChange, QEvent.ApplicationPaletteChange) and not getattr(self, '_estilando', 0):
            self._estilando = 1
            self._estilo()
            self._estilando = 0
        super().changeEvent(e)

    # ---------- estado
    def atualizar_tudo(self):
        self._titulo()
        self._encher_minis()
        self._encher_indice()
        self._encher_notas()
        self._encher_marcadores()
        self.a_reverter.setEnabled(os.path.exists(D.caminho_original(self.doc.caminho)))

    def _mudou(self):
        """Depois de qualquer mudança no documento."""
        self.vista.recarregou()
        self.ver_mini += 1
        if self.l_minis.count() != self.doc.paginas():
            self._encher_minis()
        else:
            for r in range(self.l_minis.count()):
                self.l_minis.item(r).setData(Qt.UserRole + 2, self.doc.tamanho(r))
                self.l_minis.item(r).setText(self.doc.rotulo(r))
            self.tempo_minis.start()
        self._notas_sujas = True              # só refaz a lista quando ela estiver à vista (PDFs longos)
        if self.lado.isVisible() and self.vista_lateral == 'notas':
            self._encher_notas()
        if self._estrutura_mudou:
            self._encher_indice()
        if self.busca_termo:
            self.buscar(self.busca_termo, forcar=True)
        self._titulo()

    def _titulo(self):
        nome = os.path.basename(self.doc.caminho)
        self.setWindowTitle(nome + (' — Editado' if self.doc.modificado() else ''))
        self.t_nome.setText(nome)
        n = self.doc.paginas()
        self.t_pagina.setText(f'Página {self.vista.atual + 1} de {n}' if n > 1 else '1 página')
        self.a_desfazer.setEnabled(bool(self.doc.hist))
        self.a_refazer.setEnabled(bool(self.doc.refeitos))

    def _pagina_mudou(self, i):
        self._titulo()
        if self.l_minis.currentRow() != i and 0 <= i < self.l_minis.count():
            self.l_minis.blockSignals(True)
            self.l_minis.setCurrentRow(i)
            self.l_minis.blockSignals(False)
            self.l_minis.scrollToItem(self.l_minis.item(i))

    # ---------- lateral
    def _menu_lateral(self):
        m = QMenu(self)
        for k in ('ocultar', 'miniaturas', 'indice', 'notas', 'marcadores'):
            m.addAction(self.a_vistas[k])
        m.addSeparator()
        for a in self.a_modos.values():
            m.addAction(a)
        m.exec_(self.b_lateral.mapToGlobal(QPoint(0, self.b_lateral.height())))

    def mostrar_lateral(self, k):
        av = getattr(self, 'a_vistas', {})
        if k == 'ocultar':
            self.lado.hide()
            av['ocultar'].setChecked(True)
            return
        self.lado.show()
        self.vista_lateral = k
        self.pilha.setCurrentIndex(VISTAS.index(k))
        self.t_lateral.setText(NOMES_VISTA[k].upper() if k != 'miniaturas' else '')
        self.t_lateral.setVisible(k != 'miniaturas')
        if k in av:
            av[k].setChecked(True)
        if k == 'miniaturas':
            self.tempo_minis.start()
        if k == 'notas' and getattr(self, '_notas_sujas', False):
            self._encher_notas()

    def _encher_minis(self):
        self.l_minis.blockSignals(True)
        self.l_minis.clear()
        for i in range(self.doc.paginas()):
            it = QListWidgetItem(self.doc.rotulo(i))
            it.setData(Qt.UserRole, i)
            it.setData(Qt.UserRole + 2, self.doc.tamanho(i))
            it.setFlags(it.flags() | Qt.ItemIsDragEnabled)
            m = self.minis.get(i)
            if m:
                it.setData(Qt.DecorationRole, m[1])
            self.l_minis.addItem(it)
        self.l_minis.setCurrentRow(max(0, min(self.vista.atual, self.doc.paginas() - 1)))
        self.l_minis.blockSignals(False)
        self.tempo_minis.start()

    def _pedir_minis(self):
        if not self.lado.isVisible() or self.vista_lateral != 'miniaturas':
            return
        vp = self.l_minis.viewport().rect().adjusted(0, -200, 0, 400)
        for r in range(self.l_minis.count()):
            if not vp.intersects(self.l_minis.visualItemRect(self.l_minis.item(r))):
                continue
            m = self.minis.get(r)
            if m is None or m[0] != self.ver_mini:
                t = self.doc.tamanho(r)
                self.render.pedir_mini(r, min(0.5, 280 / max(t.width(), t.height())), self.ver_mini)

    def _mini_pronta(self, tipo, i, escala, versao, img):
        if tipo != 'mini' or versao != self.ver_mini:
            return
        self.minis[i] = (versao, img)
        it = self.l_minis.item(i)
        if it is not None:
            it.setData(Qt.DecorationRole, img)

    def _encher_indice(self):
        self.l_indice.clear()

        def por(pai, itens):
            for tit, pag, topo, filhos in itens:
                it = QTreeWidgetItem([tit])
                it.setData(0, Qt.UserRole, (pag, topo))
                it.setToolTip(0, tit)
                (pai.addChild(it) if pai else self.l_indice.addTopLevelItem(it))
                por(it, filhos)
        por(None, self.doc.indice())
        self.l_indice.expandToDepth(0)
        if not self.l_indice.topLevelItemCount():
            it = QTreeWidgetItem(['Este documento não tem índice'])
            it.setFlags(Qt.NoItemFlags)
            self.l_indice.addTopLevelItem(it)

    def _encher_notas(self):
        self._notas_sujas = False
        self.l_notas.clear()
        for pg, tipo, txt, r in self.doc.todas_marcacoes():
            txt = ' '.join((txt or '').split())[:160]
            it = QListWidgetItem(f'{NOMES_TIPO.get(tipo, "Anotação")} · Página {pg + 1}' + (f'\n{txt}' if txt else ''))
            it.setData(Qt.UserRole, (pg, r))
            self.l_notas.addItem(it)
        if not self.l_notas.count():
            it = QListWidgetItem('Sem destaques nem notas')
            it.setFlags(Qt.NoItemFlags)
            self.l_notas.addItem(it)

    def _encher_marcadores(self):
        self.l_marcadores.clear()
        for pg, nome in self.marcadores:
            it = QListWidgetItem(f'{nome}\nPágina {pg + 1}')
            it.setData(Qt.UserRole, (pg, 0.0))
            self.l_marcadores.addItem(it)
        if not self.l_marcadores.count():
            it = QListWidgetItem('Sem marcadores. Use Ferramentas ▸ Adicionar Marcador (⌘D).')
            it.setFlags(Qt.NoItemFlags)
            self.l_marcadores.addItem(it)

    def _ir_item(self, it):
        d = it.data(0, Qt.UserRole) if isinstance(it, QTreeWidgetItem) else it.data(Qt.UserRole)
        if not d:
            return
        pg, alvo = d
        if pg is None or pg < 0:
            return
        if isinstance(alvo, QRectF):
            self.vista.mostrar_ret(pg, alvo)
        else:
            self.vista.ir_para(pg, alvo or 0.0)

    def alternar_marcador(self):
        i = self.vista.atual
        if any(pg == i for pg, _ in self.marcadores):
            self.marcadores = [m for m in self.marcadores if m[0] != i]
        else:
            nome = f'Página {self.doc.rotulo(i)}'
            ws = self.doc.palavras(i)
            if ws:
                nome = D.juntar_palavras(ws[:8]).split('\n')[0][:60] or nome
            self.marcadores.append([i, nome])
            self.marcadores.sort()
        gravar_marcadores(self.doc.caminho, self.marcadores)
        self._encher_marcadores()
        self.mostrar_lateral('marcadores')

    # ---------- busca
    def buscar(self, termo, forcar=False):
        termo = termo.strip()
        if termo == self.busca_termo and not forcar:
            return
        self.busca_termo = termo
        self.vista.resultados = []
        self.vista.res_atual = -1
        self.l_resultados.clear()
        self.tempo_passo_busca.stop()
        if not termo:
            if self.vista_lateral == 'resultados':
                self.mostrar_lateral('miniaturas')
            self.vista.viewport().update()
            return
        self.mostrar_lateral('resultados')
        self.t_lateral.setText('BUSCANDO…')
        self.busca_prox = 0
        self.tempo_passo_busca.start()

    def _passo_busca(self):
        """Algumas páginas por vez: a janela não trava em documentos longos."""
        fim = min(self.doc.paginas(), self.busca_prox + 15)
        for i in range(self.busca_prox, fim):
            for r in self.doc.buscar(self.busca_termo, i):
                self.vista.resultados.append((i, r))
                it = QListWidgetItem(f'Página {self.doc.rotulo(i)}\n{self.doc.trecho(i, r)[:120]}')
                it.setData(Qt.UserRole, (i, r))
                self.l_resultados.addItem(it)
        self.busca_prox = fim
        if fim >= self.doc.paginas():
            self.tempo_passo_busca.stop()
            n = len(self.vista.resultados)
            self.t_lateral.setText(f'{n} RESULTADO' + ('S' if n != 1 else '') if n else 'NENHUM RESULTADO')
            if n and self.vista.res_atual < 0:
                self.proximo_resultado(1)
        self.vista.viewport().update()

    def terminar_busca(self):
        while self.tempo_passo_busca.isActive():
            self._passo_busca()

    def proximo_resultado(self, d):
        if self.tempo_busca.isActive():
            self.tempo_busca.stop()
            self.buscar(self.busca.text())
        self.terminar_busca()
        n = len(self.vista.resultados)
        if not n:
            return
        self.vista.res_atual = (self.vista.res_atual + d) % n if self.vista.res_atual >= 0 else (0 if d > 0 else n - 1)
        self.l_resultados.blockSignals(True)
        self.l_resultados.setCurrentRow(self.vista.res_atual)
        self.l_resultados.blockSignals(False)
        pg, r = self.vista.resultados[self.vista.res_atual]
        self.vista.mostrar_ret(pg, r)
        self.vista.viewport().update()

    def _resultado_escolhido(self, row):
        if 0 <= row < len(self.vista.resultados):
            self.vista.res_atual = row
            pg, r = self.vista.resultados[row]
            self.vista.mostrar_ret(pg, r)
            self.vista.viewport().update()

    # ---------- marcação
    def barra_marcacao(self, v):
        self.marc.setVisible(v)
        self.b_marcacao.marcado = v
        self.b_marcacao.update()
        if not v:
            self.escolher_ferramenta('texto')

    def _botao_marcacao(self, k):
        b = self.ferr[k]
        if k == 'formas':
            m = QMenu(self)
            for f, nome in (('retangulo', 'Retângulo'), ('oval', 'Oval'), ('linha', 'Linha'), ('seta', 'Seta')):
                a = m.addAction(QIcon(simbolo({'oval': 'elipse'}.get(f, f), QColor(90, 90, 96), 18)), nome)
                a.triggered.connect(lambda _=0, f=f: self.escolher_ferramenta(f))
            m.exec_(b.mapToGlobal(QPoint(0, b.height())))
        elif k == 'destaque':
            self._menu_destaque()
        elif k == 'assinar':
            self._menu_assinar()
        else:
            ferr = {'cursor-texto': 'texto', 'selecao': 'selecao', 'caneta': 'caneta', 'caixa': 'caixa',
                    'nota': 'nota'}[k]
            self.escolher_ferramenta('texto' if self.vista.ferramenta == ferr and ferr != 'texto' else ferr)

    def escolher_ferramenta(self, f):
        v = self.vista
        if f in ('destacar', 'sublinhar', 'tachar'):
            v.tipo_destaque = f
        v.destaque_modo = False
        v.ferramenta = f
        botao = {'texto': 'cursor-texto', 'selecao': 'selecao', 'caneta': 'caneta', 'retangulo': 'formas',
                 'oval': 'formas', 'linha': 'formas', 'seta': 'formas', 'caixa': 'caixa', 'destacar': 'destaque',
                 'sublinhar': 'destaque', 'tachar': 'destaque', 'nota': 'nota', 'assinatura': 'assinar'}.get(f)
        for n, b in self.ferr.items():
            b.marcado = n == botao
            b.update()
        if f not in ('texto', 'destacar', 'sublinhar', 'tachar'):
            v.limpar_selecao()
        v.viewport().update()

    def destacar(self, tipo='destacar', cor=None):
        """Como no Mac: com texto escolhido, destaca já; sem texto, liga o modo de destacar."""
        if cor is not None and tipo == 'destacar':
            self.vista.cor_destaque = QColor(cor)
            self.ferr['destaque'].cor_extra = QColor(cor)
        self.vista.tipo_destaque = tipo
        if self.vista.faixa_selecao():
            return self.vista.destacar_selecao(tipo)
        self.escolher_ferramenta(tipo)
        return []

    def _menu_destaque(self):
        m = QMenu(self)
        for nome, cor in CORES_DESTAQUE:
            px = QPixmap(14, 14)
            px.fill(cor)
            m.addAction(QIcon(px), nome).triggered.connect(lambda _=0, c=cor: self.destacar('destacar', c))
        m.addSeparator()
        m.addAction('Sublinhar').triggered.connect(lambda: self.destacar('sublinhar'))
        m.addAction('Tachar').triggered.connect(lambda: self.destacar('tachar'))
        b = self.ferr['destaque']
        m.exec_(b.mapToGlobal(QPoint(0, b.height())))

    def _menu_assinar(self):
        m = QMenu(self)
        lista = ler_assinaturas()
        for k, a in enumerate(lista):
            act = m.addAction(QIcon(pixmap_assinatura(a, 150, 40)), '')
            act.triggered.connect(lambda _=0, a=a: self.usar_assinatura(a))
        if lista:
            m.addSeparator()
        m.addAction('Criar Assinatura…').triggered.connect(self.criar_assinatura)
        if lista:
            m.addAction('Apagar Assinaturas').triggered.connect(lambda: gravar_assinaturas([]))
        m.setStyleSheet('QMenu { icon-size: 150px 40px; }')
        b = self.ferr['assinar']
        if not self.marc.isVisible():
            self.barra_marcacao(True)
        m.exec_(b.mapToGlobal(QPoint(0, b.height())))

    def criar_assinatura(self, assinatura=None):
        if assinatura is None:
            dlg = DialogoAssinatura(self)
            if dlg.exec_() != QDialog.Accepted:
                return None
            assinatura = dlg.assinatura()
        if not assinatura or not assinatura.get('tracos'):
            return None
        lista = ler_assinaturas()
        lista.insert(0, assinatura)
        gravar_assinaturas(lista[:8])
        self.usar_assinatura(assinatura)
        return assinatura

    def usar_assinatura(self, a):
        self.vista.assinatura = a
        self.escolher_ferramenta('assinatura')

    def _menu_traco(self):
        m = QMenu(self)
        for n in (0.5, 1, 2, 3, 5, 8):
            a = m.addAction(f'{n:g} pt')
            a.setCheckable(True)
            a.setChecked(n == self.vista.esp)
            a.triggered.connect(lambda _=0, n=n: setattr(self.vista, 'esp', float(n)))
        m.exec_(self.b_traco.mapToGlobal(QPoint(0, self.b_traco.height())))

    def _menu_cor(self, qual):
        m = QMenu(self)
        if qual == 'preenchimento':
            m.addAction('Sem Preenchimento').triggered.connect(lambda: self.escolher_cor('preenchimento', None))
        for c in CORES:
            px = QPixmap(14, 14)
            px.fill(c)
            m.addAction(QIcon(px), '').triggered.connect(lambda _=0, c=c: self.escolher_cor(qual, c))
        m.addSeparator()
        m.addAction('Mostrar Cores…').triggered.connect(lambda: self.escolher_cor(qual, 'dialogo'))
        b = self.b_cor if qual == 'borda' else self.b_preench
        m.exec_(b.mapToGlobal(QPoint(0, b.height())))

    def escolher_cor(self, qual, cor):
        if cor == 'dialogo':
            cor = QColorDialog.getColor(self.vista.cor, self, 'Cores')
            if not cor.isValid():
                return
        if qual == 'borda':
            self.vista.cor = QColor(cor)
            self.b_cor.cor_extra = QColor(cor)
            self.b_cor.update()
        else:
            self.vista.preenchimento = QColor(cor) if cor is not None else None
            self.b_preench.cor_extra = QColor(cor) if cor is not None else None
            self.b_preench.update()

    def _menu_fonte(self):
        m = QMenu(self)
        for n in (9, 10, 12, 14, 18, 24, 36):
            a = m.addAction(f'{n} pt')
            a.setCheckable(True)
            a.setChecked(n == self.vista.tam_fonte)
            a.triggered.connect(lambda _=0, n=n: setattr(self.vista, 'tam_fonte', n))
        m.exec_(self.b_fonte.mapToGlobal(QPoint(0, self.b_fonte.height())))

    def adicionar_marca(self, marca):
        self.doc.adicionar_marca(marca)
        self._mudou()

    def editar_texto(self, tipo, i, ret, anot):
        """Abre o editor da caixa de texto ou da nota; ao concluir grava a anotação."""
        if self.editor_nota:
            self.editor_nota.concluir()
        texto = anot.contents() if anot is not None else ''
        nota = tipo == 'nota' or (anot is not None and D.tipo_legivel(anot) == 'nota')
        ed = EditorNota(self.vista.viewport(), texto, nota=nota)
        rt = self.vista.ret_pt_tela(i, ret)
        if nota:
            rt = QRectF(rt.right() + 4, rt.top(), 220, 120)
        else:
            rt = rt.adjusted(0, 0, 0, max(0, 40 - rt.height()))
        ed.setGeometry(rt.toRect())
        ed.show()
        ed.setFocus()
        self.editor_nota = ed

        def concluir(t):
            self.editor_nota = None
            ed.hide()
            ed.deleteLater()
            if anot is not None:
                if t != texto:
                    self.doc.editar_texto_anotacao(i, anot, t)
                    self._mudou()
            elif t.strip():
                self.adicionar_marca(D.Marca(tipo, i, cor=QColor(255, 214, 10) if tipo == 'nota' else self.vista.cor,
                                             ret=ret, texto=t, tam_fonte=self.vista.tam_fonte))
            if tipo in ('caixa', 'nota'):
                self.escolher_ferramenta('texto')
        ed.concluido.connect(concluir)
        ed.cancelado.connect(lambda: (setattr(self, 'editor_nota', None), ed.hide(), ed.deleteLater()))
        return ed

    # ---------- páginas
    def paginas_escolhidas(self):
        if self.lado.isVisible() and self.vista_lateral == 'miniaturas':
            sel = sorted(self.l_minis.row(it) for it in self.l_minis.selectedItems())
            if sel:
                return sel
        return [self.vista.atual]

    def _estrutura(self, f, ir=None):
        try:
            f()
        except D.ErroPDF as e:
            QMessageBox.warning(self, 'Pré-Visualização', str(e)) if not sem_pergunta() else None
            return False
        except Exception as e:           # PDF que o pypdf não entende: avisa e segue
            QMessageBox.warning(self, 'Pré-Visualização', f'Não foi possível mudar as páginas: {e}') \
                if not sem_pergunta() else None
            return False
        self.minis.clear()
        self._estrutura_mudou = True
        self._mudou()
        self._estrutura_mudou = False
        if ir is not None:
            self.vista.ir_para(ir)
            self.l_minis.setCurrentRow(min(ir, self.l_minis.count() - 1))
        return True

    def girar(self, graus, paginas=None):
        sel = paginas or self.paginas_escolhidas()
        ok = self._estrutura(lambda: self.doc.girar(sel, graus), ir=self.vista.atual)
        if ok and self.lado.isVisible():
            self.l_minis.clearSelection()
            for r in sel:
                self.l_minis.item(r).setSelected(True)
        return ok

    def apagar(self):
        if self.vista.escolhida:
            self.vista.apagar_escolhida()
            return
        self.apagar_paginas()

    def apagar_paginas(self, paginas=None):
        sel = paginas or self.paginas_escolhidas()
        if len(sel) >= self.doc.paginas():
            if not sem_pergunta():
                QMessageBox.information(self, 'Pré-Visualização', 'O PDF precisa de pelo menos uma página.')
            return False
        return self._estrutura(lambda: self.doc.apagar(sel), ir=max(0, min(sel) - 1 if min(sel) else 0))

    def mover_paginas(self, sel, destino):
        pos = len([i for i in range(destino) if i not in sel])
        return self._estrutura(lambda: self.doc.mover(sel, destino), ir=pos)

    def inserir_arquivos(self, caminhos, posicao):
        """PDFs (ou imagens) soltos na lateral entram naquela posição: assim se combinam PDFs, como no Mac."""
        def f():
            pos = posicao
            for c in caminhos:
                if D.e_pdf(c):
                    antes = self.doc.paginas()
                    self.doc.inserir(c, pos)
                    pos += self.doc.paginas() - antes
                else:
                    tmp = os.path.join(self.doc.tmp, f'img-{pos}.pdf')
                    if imagem_para_pdf(c, tmp):
                        self.doc.inserir(tmp, pos)
                        pos += 1
        return self._estrutura(f, ir=posicao)

    def inserir_de_arquivo(self, caminho=None):
        if caminho is None:
            caminho, _ = QFileDialog.getOpenFileName(self, 'Inserir Página de Arquivo', os.path.dirname(self.doc.caminho),
                                                     'PDF e imagens (*.pdf *.png *.jpg *.jpeg *.tif *.tiff *.webp)')
            if not caminho:
                return False
        return self.inserir_arquivos([caminho], self.vista.atual + 1)

    def inserir_em_branco(self):
        pos = self.vista.atual + 1
        return self._estrutura(lambda: self.doc.inserir_em_branco(pos), ir=pos)

    def _exportar_arraste(self, linhas):
        nome = os.path.splitext(os.path.basename(self.doc.caminho))[0]
        if len(linhas) == 1:
            nome += f' (página {linhas[0] + 1})'
        else:
            nome += f' (páginas {linhas[0] + 1}–{linhas[-1] + 1})'
        destino = os.path.join(self.doc.tmp, nome + '.pdf')
        return self.doc.exportar_paginas(linhas, destino)

    def exportar_escolhidas(self, destino=None):
        sel = self.paginas_escolhidas()
        if destino is None:
            base = os.path.splitext(self.doc.caminho)[0] + ' (páginas).pdf'
            destino, _ = QFileDialog.getSaveFileName(self, 'Exportar Páginas Escolhidas', base, 'PDF (*.pdf)')
            if not destino:
                return None
        return self.doc.exportar_paginas(sel, destino)

    def exportar_pdf(self, destino=None):
        if destino is None:
            destino, _ = QFileDialog.getSaveFileName(self, 'Exportar como PDF', self.doc.caminho, 'PDF (*.pdf)')
            if not destino:
                return None
        if not destino.lower().endswith('.pdf'):
            destino += '.pdf'
        return self.doc.exportar(destino)

    # ---------- imprimir
    def imprimir(self, impressora=None):
        """O diálogo de impressão do sistema; quem imprime é o CUPS (lp), que recebe o próprio PDF."""
        from PyQt5.QtPrintSupport import QPrintDialog, QPrinter
        pr = impressora or QPrinter(QPrinter.HighResolution)
        pr.setFromTo(1, self.doc.paginas())
        if impressora is None:
            dlg = QPrintDialog(pr, self)
            dlg.setOption(QPrintDialog.PrintPageRange, True)
            if dlg.exec_() != QDialog.Accepted:
                return None
        arq = self.doc.descarregar()
        if pr.outputFormat() == QPrinter.PdfFormat and pr.outputFileName():
            shutil.copyfile(arq, pr.outputFileName())
            return ['arquivo', pr.outputFileName()]
        cmd = ['lp']
        if pr.printerName():
            cmd += ['-d', pr.printerName()]
        if pr.copyCount() > 1:
            cmd += ['-n', str(pr.copyCount())]
        if pr.printRange() == QPrinter.PageRange:
            cmd += ['-P', f'{pr.fromPage()}-{pr.toPage()}']
        if pr.duplex() in (QPrinter.DuplexLongSide, QPrinter.DuplexAuto):
            cmd += ['-o', 'sides=two-sided-long-edge']
        elif pr.duplex() == QPrinter.DuplexShortSide:
            cmd += ['-o', 'sides=two-sided-short-edge']
        cmd.append(arq)
        try:
            subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        except OSError:
            QMessageBox.warning(self, 'Imprimir', 'Não foi possível falar com o serviço de impressão.')
            return None
        return cmd

    # ---------- editar
    def desfazer(self):
        if self.doc.desfazer():
            self.minis.clear()
            self._estrutura_mudou = True
            self._mudou()
            self._estrutura_mudou = False

    def refazer(self):
        if self.doc.refazer():
            self.minis.clear()
            self._estrutura_mudou = True
            self._mudou()
            self._estrutura_mudou = False

    def copiar(self):
        v = self.vista
        if v.sel_ret:
            i, r = v.sel_ret
            img = self.doc.renderizar(i, 2.0)
            if img is not None:
                QApplication.clipboard().setImage(img.copy(QRectF(r.x() * 2, r.y() * 2, r.width() * 2,
                                                                  r.height() * 2).toRect()))
                return 'imagem'
        t = v.texto_selecionado()
        if t:
            QApplication.clipboard().setText(t)
            return t
        return None

    def definir_modo(self, modo):
        self.vista.definir_modo(modo)
        self.a_modos[modo].setChecked(True)

    def ir_para_pagina(self, n=None):
        if n is None:
            n, ok = QInputDialog.getInt(self, 'Ir para a Página', 'Página:', self.vista.atual + 1, 1,
                                        self.doc.paginas())
            if not ok:
                return
        self.vista.ir_para(n - 1)

    def _resultado(self):
        pass

    # ---------- arquivo
    def salvar(self):
        try:
            self.doc.gravar()
        except (OSError, D.ErroPDF) as e:
            QMessageBox.warning(self, 'Salvar', f'Não foi possível salvar: {e}') if not sem_pergunta() else None
            return False
        self.vista.recarregou()
        self.a_reverter.setEnabled(os.path.exists(D.caminho_original(self.doc.caminho)))
        self._titulo()
        return True

    def reverter(self):
        o = D.caminho_original(self.doc.caminho)
        if not os.path.exists(o):
            return False
        shutil.copy2(o, self.doc.caminho)
        os.remove(o)
        caminho = self.doc.caminho
        self.render.encerrar()
        self.doc.fechar()
        self.doc = D.DocPDF(caminho)
        self.render = Renderizador(self.doc)
        self.render.pronto.connect(self._mini_pronta)
        self.render.start()
        self.vista.doc, self.vista.render = self.doc, self.render
        self.render.pronto.connect(self.vista._pronto)
        self.minis.clear()
        self.vista.recarregou()
        self.atualizar_tudo()
        return True

    def escolher_abrir(self):
        cs, _ = QFileDialog.getOpenFileNames(self, 'Abrir', os.path.dirname(self.doc.caminho),
                                             'PDF e imagens (*.pdf *.png *.jpg *.jpeg *.gif *.webp *.heic *.tif *.tiff)')
        if cs and self.abrir_outros:
            self.abrir_outros(cs)

    def mostrar_inspetor(self):
        dlg = QDialog(self, Qt.Tool)
        dlg.setWindowTitle('Inspetor')
        f = QFormLayout(dlg)
        f.setLabelAlignment(Qt.AlignRight)
        for k, v in info_pdf(self.doc).items():
            l = QLabel(str(v))
            l.setWordWrap(True)
            l.setTextInteractionFlags(Qt.TextSelectableByMouse)
            f.addRow(QLabel(k + ':'), l)
        dlg.setMinimumWidth(340)
        dlg.show()
        self._inspetor = dlg
        return dlg

    def apresentar(self):
        self._slides = Apresentacao(self)
        self._slides.iniciar()

    def sair(self):
        for j in list(JANELAS):
            j.close()
        QApplication.instance().closeAllWindows()

    # ---------- arrastar para a janela
    def dragEnterEvent(self, e):
        if e.mimeData().hasUrls():
            e.acceptProposedAction()

    def dropEvent(self, e):
        cs = [u.toLocalFile() for u in e.mimeData().urls() if u.isLocalFile()]
        if cs and self.abrir_outros:
            self.abrir_outros(cs)

    def closeEvent(self, e):
        if self.editor_nota:
            self.editor_nota.concluir()
        self.vista._fechar_campo()
        if self.doc.modificado():
            try:
                self.doc.gravar()
            except (OSError, D.ErroPDF) as erro:
                if not sem_pergunta():
                    r = QMessageBox.question(self, 'Pré-Visualização',
                                             f'Não foi possível salvar “{os.path.basename(self.doc.caminho)}” ({erro}).'
                                             ' Fechar mesmo assim?')
                    if r != QMessageBox.Yes:
                        e.ignore()
                        return
        self.render.encerrar()
        self.doc.fechar()
        if self in JANELAS:
            JANELAS.remove(self)
        super().closeEvent(e)


def info_pdf(doc):
    from datetime import datetime
    d = {'Nome': os.path.basename(doc.caminho)}
    with doc.trava:
        dd = doc.doc
        for k, rot in (('Title', 'Título'), ('Author', 'Autor'), ('Subject', 'Assunto'), ('Keywords', 'Palavras-chave'),
                       ('Creator', 'Criador'), ('Producer', 'Produtor')):
            v = dd.info(k)
            if v:
                d[rot] = v
        maj, mn = dd.getPdfVersion()
        d['Versão do PDF'] = f'{maj}.{mn}'
        d['Protegido'] = 'Sim' if dd.isEncrypted() else 'Não'
    d['Páginas'] = doc.paginas()
    t = doc.tamanho(0)
    d['Tamanho da página'] = f'{t.width() / 72 * 25.4:.0f} × {t.height() / 72 * 25.4:.0f} mm'
    if os.path.exists(doc.caminho):
        st = os.stat(doc.caminho)
        n = st.st_size
        for u in ('bytes', 'KB', 'MB', 'GB'):
            if n < 1000 or u == 'GB':
                d['Tamanho'] = f'{n:.0f} {u}' if u == 'bytes' else f'{n:.1f} {u}'.replace('.', ',')
                break
            n /= 1000
        d['Modificado'] = datetime.fromtimestamp(st.st_mtime).strftime('%d/%m/%Y %H:%M')
        d['Local'] = os.path.dirname(doc.caminho)
    return d


def abrir(caminho, modulo_previa, abrir_outros=None, pai=None):
    """Abre o PDF numa janela nova; pede a senha se o PDF for protegido. Devolve a janela (ou None)."""
    global pv
    pv = modulo_previa
    senha = None
    for _ in range(3):
        try:
            j = JanelaPDF(caminho, abrir_outros=abrir_outros, senha=senha)
            break
        except D.ErroPDF as e:
            if str(e) == 'senha' and not sem_pergunta():
                senha, ok = QInputDialog.getText(pai, 'Pré-Visualização',
                                                 f'“{os.path.basename(caminho)}” está protegido. Digite a senha:',
                                                 QLineEdit.Password)
                if ok:
                    continue
                return None
            if not sem_pergunta():
                QMessageBox.warning(pai, 'Pré-Visualização',
                                    f'Não foi possível abrir “{os.path.basename(caminho)}”.')
            return None
    else:
        return None
    JANELAS.append(j)
    j.show()
    return j
