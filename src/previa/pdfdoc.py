"""Documento PDF da Pré-Visualização: o motor (sem janelas), para ser testado sozinho.

Motores invisíveis (pacotes do Ubuntu):
- python3-poppler-qt5: desenha as páginas em QImage, dá o texto com as caixas de cada palavra, busca, links, índice
  (outline), formulários e grava as marcações como anotações PDF de verdade (o texto continua selecionável);
- python3-pypdf (Python puro): operações de página (girar, apagar, reordenar, inserir de outro PDF, exportar).

Cada mudança estrutural grava uma "fotografia" do PDF numa pasta temporária; Desfazer volta à fotografia anterior.
As marcações levam um nome único (/NM): desfazer só tira aquela anotação, sem regravar o arquivo.
Todo acesso ao Poppler passa pela trava (o desenho das páginas roda numa thread).
"""
import getpass
import hashlib
import os
import shutil
import tempfile
import threading
import uuid

from PyQt5.QtCore import QPointF, QRectF, QSizeF
from PyQt5.QtGui import QColor, QFont

try:
    from popplerqt5 import Poppler
except ImportError:                       # sem python3-poppler-qt5 a Pré-Visualização segue só com imagens
    Poppler = None
try:
    import pypdf
except ImportError:
    pypdf = None

DESTAQUES = {'destacar': 'Highlight', 'sublinhar': 'Underline', 'tachar': 'StrikeOut'}


def disponivel():
    return Poppler is not None


def e_pdf(caminho):
    if os.path.splitext(caminho)[1].lower() == '.pdf':
        return True
    try:
        with open(caminho, 'rb') as f:
            return f.read(5) == b'%PDF-'
    except OSError:
        return False


def pasta_dados():
    base = os.environ.get('XDG_DATA_HOME') or os.path.expanduser('~/.local/share')
    p = os.path.join(base, 'macbook-previa')
    os.makedirs(p, exist_ok=True)
    return p


def caminho_original(caminho):
    """Cópia do PDF como era antes da primeira gravação (Arquivo ▸ Reverter para o Original)."""
    base = os.environ.get('XDG_CACHE_HOME') or os.path.expanduser('~/.cache')
    p = os.path.join(base, 'macbook-previa', 'originais')
    os.makedirs(p, exist_ok=True)
    h = hashlib.sha1(os.path.abspath(caminho).encode()).hexdigest()[:16]
    return os.path.join(p, h + '.pdf')


def autor():
    try:
        import pwd
        nome = pwd.getpwuid(os.getuid()).pw_gecos.split(',')[0]
        return nome or getpass.getuser()
    except Exception:
        return ''


def unir_retangulos(rets):
    r = QRectF()
    for x in rets:
        r = x if r.isNull() else r.united(x)
    return r


# ---------------------------------------------------------------- marcações (descrição → anotação do Poppler)
class Marca:
    """Descrição de uma marcação, em coordenadas da página em pontos (já girada, como aparece na tela).

    tipo: destacar | sublinhar | tachar (rets = uma caixa por linha), retangulo | oval (ret), linha | seta (pontos),
          caneta | assinatura (tracos = listas de pontos), caixa (ret + texto), nota (ret + texto)."""

    def __init__(self, tipo, pagina, cor=None, esp=2.0, ret=None, rets=None, pontos=None, tracos=None, texto='',
                 tam_fonte=14, preenchimento=None, nome=None):
        self.tipo, self.pagina = tipo, pagina
        self.cor = QColor(cor) if cor is not None else QColor(255, 59, 48)
        self.esp = esp
        self.ret = QRectF(ret) if ret is not None else QRectF()
        self.rets = [QRectF(r) for r in (rets or [])]
        self.pontos = [QPointF(p) for p in (pontos or [])]
        self.tracos = [[QPointF(p) for p in t] for t in (tracos or [])]
        self.texto = texto
        self.tam_fonte = tam_fonte
        self.preenchimento = QColor(preenchimento) if preenchimento is not None else None
        self.nome = nome or 'pomar-' + uuid.uuid4().hex[:12]

    def caixa(self):
        if self.tipo in DESTAQUES:
            return unir_retangulos(self.rets)
        if self.pontos:
            xs = [p.x() for p in self.pontos]
            ys = [p.y() for p in self.pontos]
            return QRectF(min(xs), min(ys), max(xs) - min(xs), max(ys) - min(ys)).adjusted(-4, -4, 4, 4)
        if self.tracos:
            ps = [p for t in self.tracos for p in t]
            xs = [p.x() for p in ps]
            ys = [p.y() for p in ps]
            return QRectF(min(xs), min(ys), max(xs) - min(xs), max(ys) - min(ys)).adjusted(-2, -2, 2, 2)
        return self.ret.normalized()


def criar_anotacao(marca, tam_pagina):
    """Monta a anotação do Poppler (coordenadas normalizadas 0..1 da página como aparece)."""
    W, H = tam_pagina.width(), tam_pagina.height()

    def n(p):
        return QPointF(p.x() / W, p.y() / H)

    def nr(r):
        r = r.normalized()
        return QRectF(r.x() / W, r.y() / H, r.width() / W, r.height() / H)
    P = Poppler
    t = marca.tipo
    if t in DESTAQUES:
        a = P.HighlightAnnotation()
        quads = []
        for r in marca.rets:
            q = P.HighlightAnnotation.Quad()
            r = r.normalized()
            q.points = [n(r.topLeft()), n(r.topRight()), n(r.bottomRight()), n(r.bottomLeft())]
            q.capStart = q.capEnd = False
            q.feather = 0.0
            quads.append(q)
        a.setHighlightQuads(quads)
        a.setHighlightType(getattr(P.HighlightAnnotation, DESTAQUES[t]))
        a.setBoundary(nr(marca.caixa()))
    elif t in ('retangulo', 'oval'):
        a = P.GeomAnnotation()
        a.setGeomType(P.GeomAnnotation.InscribedSquare if t == 'retangulo' else P.GeomAnnotation.InscribedCircle)
        if marca.preenchimento is not None:
            a.setGeomInnerColor(marca.preenchimento)
        a.setBoundary(nr(marca.ret))
    elif t in ('linha', 'seta'):
        a = P.LineAnnotation(P.LineAnnotation.StraightLine)
        a.setLinePoints([n(p) for p in marca.pontos[:2]])
        if t == 'seta':
            a.setLineEndStyle(P.LineAnnotation.OpenArrow)
        a.setBoundary(nr(marca.caixa()))
    elif t in ('caneta', 'assinatura'):
        a = P.InkAnnotation()
        a.setInkPaths([[n(p) for p in tr] for tr in marca.tracos if len(tr) > 1])
        a.setBoundary(nr(marca.caixa()))
    elif t == 'caixa':
        a = P.TextAnnotation(P.TextAnnotation.InPlace)
        f = QFont('Helvetica')
        f.setPointSizeF(marca.tam_fonte)
        a.setTextFont(f)
        a.setTextColor(marca.cor) if hasattr(a, 'setTextColor') else None
        a.setContents(marca.texto)
        a.setBoundary(nr(marca.ret))
    elif t == 'nota':
        a = P.TextAnnotation(P.TextAnnotation.Linked)
        a.setTextIcon('Note')
        a.setContents(marca.texto)
        a.setBoundary(nr(QRectF(marca.ret.topLeft(), QSizeF(20, 20))))
    else:
        raise ValueError(t)
    st = a.style()
    if t == 'caixa':                  # o Poppler pinta a cor do estilo como fundo da caixa: sem fundo (texto preto)
        st.setColor(QColor(255, 255, 255, 0))
    else:
        st.setColor(QColor(255, 204, 0) if t in DESTAQUES and not marca.cor.isValid() else marca.cor)
    if t not in DESTAQUES:
        st.setWidth(marca.esp if t != 'caixa' else 0.0)
    a.setStyle(st)
    a.setUniqueName(marca.nome)
    a.setAuthor(autor())
    return a


# ---------------------------------------------------------------- o documento
class ErroPDF(Exception):
    pass


class DocPDF:
    def __init__(self, caminho, senha=None):
        if Poppler is None:
            raise ErroPDF('Falta o pacote python3-poppler-qt5.')
        self.caminho = os.path.abspath(caminho)
        self.trava = threading.RLock()
        self.tmp = tempfile.mkdtemp(prefix='macbook-previa-pdf-', dir=os.environ.get('XDG_RUNTIME_DIR') or None)
        self.n_foto = 0
        self.senha = senha
        self.hist, self.refeitos = [], []
        self.versao = 0             # sobe a cada mudança (a vista e a lateral redesenham)
        self.gravado_em = None      # última operação já gravada no disco (None: o arquivo como veio)
        self.trabalho = self.caminho
        self.doc = None
        self._velhos = []
        self._carregar(self.caminho)

    # ---------- carga e cópias de trabalho
    def _carregar(self, arquivo):
        with self.trava:
            d = Poppler.Document.load(arquivo)
            if d is None:
                raise ErroPDF('Não foi possível abrir o PDF.')
            if d.isLocked():
                if not self.senha or d.unlock(self.senha.encode(), self.senha.encode()) or d.isLocked():
                    raise ErroPDF('senha')
            for h in (Poppler.Document.Antialiasing, Poppler.Document.TextAntialiasing,
                      Poppler.Document.TextHinting):
                d.setRenderHint(h, True)
            # páginas e anotações do documento anterior ainda podem estar vivas (lateral, vista): o documento velho
            # fica guardado até fechar, senão o Poppler as destruiria por baixo (falha de segmentação)
            self._paginas = {}
            if self.doc is not None:
                self._velhos.append(self.doc)
                del self._velhos[:-25]
            self.doc = d
            self.trabalho = arquivo
            self._palavras = {}
            self._tamanhos = [QSizeF(d.page(i).pageSizeF()) for i in range(d.numPages())]

    def _novo_tmp(self):
        self.n_foto += 1
        return os.path.join(self.tmp, f'{self.n_foto:04d}.pdf')

    def descarregar(self, destino=None):
        """Grava o estado atual (com marcações e formulários) num arquivo novo e devolve o caminho."""
        destino = destino or self._novo_tmp()
        with self.trava:
            c = self.doc.pdfConverter()
            c.setOutputFileName(destino)
            c.setPDFOptions(c.pdfOptions() | Poppler.PDFConverter.WithChanges)
            if not c.convert():
                raise ErroPDF(f'Não foi possível gravar o PDF (erro {c.lastError()}).')
        return destino

    def fechar(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    # ---------- leitura
    def paginas(self):
        return len(self._tamanhos)

    def tamanho(self, i):
        return self._tamanhos[i]

    def pagina(self, i):
        with self.trava:
            p = self._paginas.get(i)
            if p is None:
                p = self._paginas[i] = self.doc.page(i)
            return p

    def renderizar(self, i, escala):
        """QImage da página i, com escala em pixels por ponto."""
        with self.trava:
            if not 0 <= i < self.paginas():
                return None
            return self.pagina(i).renderToImage(72.0 * escala, 72.0 * escala)

    def palavras(self, i):
        """[(texto, QRectF em pontos, espaço depois)] na ordem de leitura."""
        r = self._palavras.get(i)
        if r is None:
            with self.trava:
                r = [(b.text(), QRectF(b.boundingBox()), b.hasSpaceAfter()) for b in self.pagina(i).textList()]
            self._palavras[i] = r
        return r

    def texto_pagina(self, i):
        return juntar_palavras(self.palavras(i))

    def rotulo(self, i):
        with self.trava:
            return self.pagina(i).label() or str(i + 1)

    def links(self, i):
        """[(QRectF em pontos, ('pagina', n, topo) | ('url', url))]"""
        W, H = self.tamanho(i).width(), self.tamanho(i).height()
        res = []
        with self.trava:
            for l in self.pagina(i).links():
                a = l.linkArea().normalized()
                r = QRectF(a.x() * W, a.y() * H, a.width() * W, a.height() * H)
                if isinstance(l, Poppler.LinkGoto):
                    d = l.destination()
                    if d.pageNumber() > 0:
                        res.append((r, ('pagina', d.pageNumber() - 1, d.top() if d.isChangeTop() else 0.0)))
                elif isinstance(l, Poppler.LinkBrowse) and l.url():
                    res.append((r, ('url', l.url())))
        return res

    def indice(self):
        """Índice (outline) como [(título, página, topo 0..1, [filhos])]."""
        with self.trava:
            t = self.doc.toc()
            if t is None:
                return []

            def ler(no):
                out = []
                e = no.firstChildElement()
                while not e.isNull():
                    pag, topo = -1, 0.0
                    de = e.attribute('Destination')
                    nome = e.attribute('DestinationName')
                    d = None
                    if de:
                        d = Poppler.LinkDestination(de)
                    elif nome:
                        d = self.doc.linkDestination(nome)
                    if d is not None and d.pageNumber() > 0:
                        pag, topo = d.pageNumber() - 1, (d.top() if d.isChangeTop() else 0.0)
                    out.append((e.tagName(), pag, topo, ler(e)))
                    e = e.nextSiblingElement()
                return out
            return ler(t)

    def buscar(self, termo, i):
        """Retângulos (pontos) do termo na página i, sem diferenciar maiúsculas nem acentos."""
        if not termo:
            return []
        with self.trava:
            fl = Poppler.Page.SearchFlags(Poppler.Page.IgnoreCase)
            if hasattr(Poppler.Page, 'IgnoreDiacritics'):
                fl |= Poppler.Page.IgnoreDiacritics
            return [QRectF(r) for r in self.pagina(i).search(termo, fl)]

    def trecho(self, i, ret, margem=60):
        """Texto em volta de um resultado da busca, para a lista da lateral."""
        linha = [w for w in self.palavras(i) if abs(w[1].center().y() - ret.center().y()) < max(4, ret.height() / 2)]
        if not linha:
            return ''
        return juntar_palavras(linha).replace('\n', ' ')

    # ---------- anotações existentes
    def anotacoes(self, i):
        """[(anotação do Poppler, tipo legível, QRectF em pontos)] menos links e campos de formulário."""
        W, H = self.tamanho(i).width(), self.tamanho(i).height()
        res = []
        with self.trava:
            for a in self.pagina(i).annotations():
                st = a.subType()
                if st in (Poppler.Annotation.ALink, Poppler.Annotation.AWidget):
                    continue
                b = a.boundary().normalized()
                res.append((a, tipo_legivel(a), QRectF(b.x() * W, b.y() * H, b.width() * W, b.height() * H)))
        return res

    def todas_marcacoes(self):
        """Para a lateral Destaques e Notas: [(página, tipo, texto, QRectF)]."""
        out = []
        for i in range(self.paginas()):
            for a, tipo, r in self.anotacoes(i):
                if tipo in ('destacar', 'sublinhar', 'tachar'):
                    txt = juntar_palavras([w for w in self.palavras(i) if r.intersects(w[1])
                                           and _area(r.intersected(w[1])) > 0.4 * _area(w[1])])
                else:
                    txt = a.contents()
                out.append((i, tipo, txt, r))
        return out

    def _achar(self, i, nome):
        with self.trava:
            for a in self.pagina(i).annotations():
                if a.uniqueName() == nome:
                    return a
        return None

    # ---------- mudanças
    def modificado(self):
        return (self.hist[-1] if self.hist else None) is not self.gravado_em

    def _mudou(self, op):
        self.hist.append(op)
        self.refeitos.clear()
        self.versao += 1

    def _invalidar(self, i=None):
        if i is None:
            self._paginas.clear()
            self._palavras.clear()

    def adicionar_marca(self, marca):
        with self.trava:
            pg = self.pagina(marca.pagina)
            pg.addAnnotation(criar_anotacao(marca, self.tamanho(marca.pagina)))
        self._mudou(('marca', marca))
        return marca

    def _tirar_marca(self, marca):
        a = self._achar(marca.pagina, marca.nome)
        if a is not None:
            with self.trava:
                self.pagina(marca.pagina).removeAnnotation(a)

    def mudar_anotacao(self, i, anot, f):
        """Mudança numa anotação existente (mover, apagar, editar o texto): fotografia antes e depois."""
        antes = self.descarregar()
        nome = anot.uniqueName()
        with self.trava:
            f(self.pagina(i), anot)
        depois = self.descarregar()
        self._carregar(depois)
        self._mudou(('arquivo', antes, depois))
        return nome

    def apagar_anotacao(self, i, anot):
        return self.mudar_anotacao(i, anot, lambda pg, a: pg.removeAnnotation(a))

    def mover_anotacao(self, i, anot, dx, dy):
        W, H = self.tamanho(i).width(), self.tamanho(i).height()
        nx, ny = dx / W, dy / H

        def mover(pg, a):
            b = a.boundary()
            a.setBoundary(b.translated(nx, ny))
            if isinstance(a, Poppler.InkAnnotation):
                a.setInkPaths([[QPointF(p.x() + nx, p.y() + ny) for p in t] for t in a.inkPaths()])
            elif isinstance(a, Poppler.LineAnnotation):
                a.setLinePoints([QPointF(p.x() + nx, p.y() + ny) for p in a.linePoints()])
            elif isinstance(a, Poppler.HighlightAnnotation):
                qs = []
                for q in a.highlightQuads():
                    q.points = [QPointF(p.x() + nx, p.y() + ny) for p in q.points]
                    qs.append(q)
                a.setHighlightQuads(qs)
        return self.mudar_anotacao(i, anot, mover)

    def editar_texto_anotacao(self, i, anot, texto):
        return self.mudar_anotacao(i, anot, lambda pg, a: a.setContents(texto))

    # ---------- formulários
    def campos(self, i):
        """[(campo do Poppler, 'texto'|'caixa'|'radio'|'lista', QRectF em pontos)]"""
        W, H = self.tamanho(i).width(), self.tamanho(i).height()
        out = []
        with self.trava:
            for c in self.pagina(i).formFields():
                if not c.isVisible() or c.isReadOnly():
                    continue
                r = c.rect().normalized()
                r = QRectF(r.x() * W, r.y() * H, r.width() * W, r.height() * H)
                if isinstance(c, Poppler.FormFieldText):
                    out.append((c, 'texto', r))
                elif isinstance(c, Poppler.FormFieldButton) and c.buttonType() != Poppler.FormFieldButton.Push:
                    out.append((c, 'caixa' if c.buttonType() == Poppler.FormFieldButton.CheckBox else 'radio', r))
                elif isinstance(c, Poppler.FormFieldChoice):
                    out.append((c, 'lista', r))
        return out

    def preencher(self, i, campo_id, valor):
        with self.trava:
            for c in self.pagina(i).formFields():
                if c.id() != campo_id:
                    continue
                if isinstance(c, Poppler.FormFieldText):
                    antigo = c.text()
                    c.setText(valor)
                elif isinstance(c, Poppler.FormFieldButton):
                    antigo = c.state()
                    c.setState(bool(valor))
                elif isinstance(c, Poppler.FormFieldChoice):
                    antigo = list(c.currentChoices())
                    c.setCurrentChoices(valor if isinstance(valor, list) else [valor])
                else:
                    return False
                self._mudou(('form', i, campo_id, antigo, valor))
                return True
        return False

    def _definir_campo(self, i, campo_id, valor):
        with self.trava:
            for c in self.pagina(i).formFields():
                if c.id() == campo_id:
                    if isinstance(c, Poppler.FormFieldText):
                        c.setText(valor)
                    elif isinstance(c, Poppler.FormFieldButton):
                        c.setState(bool(valor))
                    elif isinstance(c, Poppler.FormFieldChoice):
                        c.setCurrentChoices(valor)

    # ---------- desfazer
    def desfazer(self):
        if not self.hist:
            return False
        op = self.hist.pop()
        if op[0] == 'marca':
            self._tirar_marca(op[1])
        elif op[0] == 'arquivo':
            self._carregar(op[1])
        elif op[0] == 'form':
            self._definir_campo(op[1], op[2], op[3])
        self.refeitos.append(op)
        self.versao += 1
        return True

    def refazer(self):
        if not self.refeitos:
            return False
        op = self.refeitos.pop()
        if op[0] == 'marca':
            m = op[1]
            with self.trava:
                self.pagina(m.pagina).addAnnotation(criar_anotacao(m, self.tamanho(m.pagina)))
        elif op[0] == 'arquivo':
            self._carregar(op[2])
        elif op[0] == 'form':
            self._definir_campo(op[1], op[2], op[4])
        self.hist.append(op)
        self.versao += 1
        return True

    # ---------- operações de página (pypdf)
    def _estrutural(self, f):
        if pypdf is None:
            raise ErroPDF('Falta o pacote python3-pypdf para mudar as páginas.')
        antes = self.descarregar()
        depois = self._novo_tmp()
        w = f(antes)
        with open(depois, 'wb') as s:
            w.write(s)
        self._carregar(depois)
        self._mudou(('arquivo', antes, depois))
        return True

    def girar(self, indices, graus):
        def f(src):
            w = pypdf.PdfWriter(clone_from=src)
            for i in indices:
                w.pages[i].rotate(graus)
            return w
        return self._estrutural(f)

    def reordenar(self, ordem):
        """ordem: lista com os índices antigos na ordem nova (pode faltar página: ela sai)."""
        if not ordem:
            raise ErroPDF('O PDF precisa de pelo menos uma página.')

        def f(src):
            w = pypdf.PdfWriter()
            w.append(src, pages=list(ordem))
            _copiar_info(src, w)
            return w
        return self._estrutural(f)

    def apagar(self, indices):
        fora = set(indices)
        return self.reordenar([i for i in range(self.paginas()) if i not in fora])

    def mover(self, indices, destino):
        """Move as páginas escolhidas para antes da posição destino (na numeração atual)."""
        sel = sorted(set(indices))
        resto = [i for i in range(self.paginas()) if i not in sel]
        pos = len([i for i in resto if i < destino])
        ordem = resto[:pos] + sel + resto[pos:]
        if ordem == list(range(self.paginas())):
            return False
        return self.reordenar(ordem)

    def inserir(self, outro, posicao, paginas=None):
        """Insere as páginas de outro PDF (todas, ou as da lista) antes de posicao."""
        def f(src):
            w = pypdf.PdfWriter(clone_from=src)
            r = pypdf.PdfReader(outro)
            if r.is_encrypted:
                raise ErroPDF('O PDF a inserir está protegido por senha.')
            idx = paginas if paginas is not None else range(len(r.pages))
            for k, i in enumerate(idx):
                w.insert_page(r.pages[i], posicao + k)
            return w
        return self._estrutural(f)

    def inserir_em_branco(self, posicao):
        ref = self.tamanho(max(0, min(posicao, self.paginas() - 1)))

        def f(src):
            w = pypdf.PdfWriter(clone_from=src)
            w.insert_blank_page(ref.width(), ref.height(), posicao)
            return w
        return self._estrutural(f)

    def exportar_paginas(self, indices, destino):
        if pypdf is None:
            raise ErroPDF('Falta o pacote python3-pypdf.')
        src = self.descarregar()
        w = pypdf.PdfWriter()
        w.append(src, pages=list(indices))
        tmp = destino + '.parcial'
        with open(tmp, 'wb') as s:
            w.write(s)
        os.replace(tmp, destino)
        return destino

    # ---------- gravar
    def exportar(self, destino):
        tmp = self.descarregar()
        shutil.copyfile(tmp, destino)
        return destino

    def gravar(self):
        """Grava no próprio arquivo, guardando antes o original (uma vez) para Reverter."""
        if not self.modificado():
            return True
        o = caminho_original(self.caminho)
        if not os.path.exists(o) and os.path.exists(self.caminho):
            shutil.copy2(self.caminho, o)
        tmp = self.descarregar()
        parcial = self.caminho + '.pomar-parcial'
        shutil.copyfile(tmp, parcial)
        try:
            shutil.copymode(self.caminho, parcial)
        except OSError:
            pass
        os.replace(parcial, self.caminho)
        self._carregar(tmp)
        self.gravado_em = self.hist[-1] if self.hist else None
        return True


def _copiar_info(src, w):
    try:
        r = pypdf.PdfReader(src)
        if r.metadata:
            w.add_metadata({k: v for k, v in r.metadata.items() if isinstance(v, str)})
    except Exception:
        pass


def _area(r):
    return max(0.0, r.width()) * max(0.0, r.height())


def tipo_legivel(a):
    P = Poppler
    st = a.subType()
    if st == P.Annotation.AHighlight:
        t = a.highlightType()
        return {P.HighlightAnnotation.Underline: 'sublinhar', P.HighlightAnnotation.StrikeOut: 'tachar'}.get(
            t, 'destacar')
    if st == P.Annotation.AText:
        return 'caixa' if a.textType() == P.TextAnnotation.InPlace else 'nota'
    if st == P.Annotation.AGeom:
        return 'retangulo' if a.geomType() == P.GeomAnnotation.InscribedSquare else 'oval'
    if st == P.Annotation.ALine:
        return 'linha'
    if st == P.Annotation.AInk:
        return 'caneta'
    return 'outra'


def juntar_palavras(palavras):
    """Junta as palavras com espaço ou quebra de linha, conforme a posição."""
    out = []
    ant = None
    for txt, r, espaco in palavras:
        if ant is not None:
            mesma = abs(r.center().y() - ant[1].center().y()) < max(r.height(), ant[1].height()) * 0.6 \
                and r.left() >= ant[1].left() - 1
            out.append((' ' if ant[2] else '') if mesma else '\n')
        out.append(txt)
        ant = (txt, r, espaco)
    return ''.join(out)


def linhas_de(palavras):
    """Agrupa caixas de palavras (QRectF) por linha: uma caixa por linha (para os destaques)."""
    linhas = []
    for r in palavras:
        for L in linhas:
            if abs(L.center().y() - r.center().y()) < max(L.height(), r.height()) * 0.6:
                L.setCoords(min(L.left(), r.left()), min(L.top(), r.top()), max(L.right(), r.right()),
                            max(L.bottom(), r.bottom()))
                break
        else:
            linhas.append(QRectF(r))
    return linhas
