#!/usr/bin/env python3
"""Testes do PDF na Pré-Visualização, sem tela, com PDFs gerados na hora (QPdfWriter, pypdf e um formulário
escrito à mão). Uso: python3 teste_pdf.py [caminho/do/previa]     SO=trecho filtra os casos."""
import json
import os
import shutil
import sys
import tempfile
import time
import traceback
from importlib.machinery import SourceFileLoader
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path

os.environ['QT_QPA_PLATFORM'] = 'offscreen'
os.environ['MACBOOK_PREVIA_SEM_PERGUNTA'] = '1'
BASE = Path(tempfile.mkdtemp(prefix='teste-pdf-'))
for k, sub in (('XDG_CACHE_HOME', 'cache'), ('XDG_DATA_HOME', 'dados'), ('XDG_CONFIG_HOME', 'config'),
               ('XDG_RUNTIME_DIR', 'run')):
    os.environ[k] = str(BASE / sub)
    (BASE / sub).mkdir(mode=0o700)
os.environ['HOME'] = str(BASE)
PRV = Path(sys.argv[1] if len(sys.argv) > 1 else Path(__file__).with_name('previa.py'))
casos = []


def caso(f):
    casos.append(f)
    return f


def pdf_texto(caminho, paginas=3, titulo='Título Olá'):
    """PDF de texto (uma página por vez, com QPainter): a palavra maçã, um link para fora e um para a última
    página, e um índice (outline), os dois feitos pelo pypdf."""
    from PyQt5.QtCore import QRectF
    from PyQt5.QtGui import QFont, QPageSize, QPainter, QPdfWriter
    w = QPdfWriter(str(caminho) + '.bruto')
    w.setPageSize(QPageSize(QPageSize.A4))
    w.setResolution(72)
    p = QPainter(w)
    for i in range(paginas):
        if i:
            w.newPage()
        f = QFont('DejaVu Sans')
        f.setPixelSize(26)
        f.setBold(True)
        p.setFont(f)
        p.drawText(QRectF(50, 30, 480, 40), 0, titulo if i == 0 else f'Capítulo {i + 1}')
        f.setPixelSize(12)
        f.setBold(False)
        p.setFont(f)
        p.drawText(QRectF(50, 90, 480, 20), 0, f'Texto de exemplo com a palavra maçã na página {i + 1} e um link.')
        for k in range(30):
            p.drawText(QRectF(50, 130 + k * 20, 480, 20), 0, f'linha de enchimento {k + 1}')
    p.end()
    import pypdf
    from pypdf.annotations import Link
    wr = pypdf.PdfWriter(clone_from=str(caminho) + '.bruto')
    n = len(wr.pages)
    c1 = wr.add_outline_item('Começo', 0)
    if n > 1:
        wr.add_outline_item('Meio', 1, parent=c1)
        wr.add_outline_item('Fim', n - 1)
    for i in range(n):        # "um link" fica perto de x=380..430, y(topo)=90..105 → PDF y = 842-105..842-90
        wr.add_annotation(page_number=i, annotation=Link(rect=(370, 737, 440, 752), url=f'https://example.org/{i}'))
    if n > 1:
        wr.add_annotation(page_number=0, annotation=Link(rect=(50, 20, 200, 40), target_page_index=n - 1))
    with open(caminho, 'wb') as f:
        wr.write(f)
    os.remove(str(caminho) + '.bruto')
    return n


def pdf_formulario(caminho):
    """PDF mínimo com um campo de texto e uma caixa de seleção (AcroForm), escrito à mão."""
    objs = []
    objs.append(b'<< /Type /Catalog /Pages 2 0 R /AcroForm << /Fields [4 0 R 5 0 R] /DA (/Helv 12 Tf 0 g) '
                b'/DR << /Font << /Helv 6 0 R >> >> >> >>')
    objs.append(b'<< /Type /Pages /Kids [3 0 R] /Count 1 >>')
    objs.append(b'<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] /Contents 9 0 R '
                b'/Resources << /Font << /Helv 6 0 R >> >> /Annots [4 0 R 5 0 R] >>')
    objs.append(b'<< /Type /Annot /Subtype /Widget /FT /Tx /T (nome) /V () /Rect [150 700 400 722] /P 3 0 R '
                b'/DA (/Helv 12 Tf 0 g) /F 4 /MK << /BG [1 1 1] /BC [0 0 0] >> >>')
    objs.append(b'<< /Type /Annot /Subtype /Widget /FT /Btn /T (aceito) /V /Off /AS /Off /Rect [150 650 166 666] '
                b'/P 3 0 R /F 4 /MK << /CA (4) >> /AP << /N << /Yes 7 0 R /Off 8 0 R >> >> >>')
    objs.append(b'<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>')
    sim = b'0 0 0 rg 3 3 10 10 re f'
    objs.append(b'<< /Type /XObject /Subtype /Form /BBox [0 0 16 16] /Length %d >>\nstream\n' % len(sim) + sim
                + b'\nendstream')
    objs.append(b'<< /Type /XObject /Subtype /Form /BBox [0 0 16 16] /Length 0 >>\nstream\n\nendstream')
    txt = b'BT /Helv 14 Tf 60 706 Td (Nome:) Tj 0 -50 Td (Aceito:) Tj ET 0 0 0 RG 150 650 16 16 re S'
    objs.append(b'<< /Length %d >>\nstream\n' % len(txt) + txt + b'\nendstream')
    out = bytearray(b'%PDF-1.7\n')
    offs = []
    for k, o in enumerate(objs, 1):
        offs.append(len(out))
        out += b'%d 0 obj\n' % k + o + b'\nendobj\n'
    xref = len(out)
    out += b'xref\n0 %d\n0000000000 65535 f \n' % (len(objs) + 1)
    for o in offs:
        out += b'%010d 00000 n \n' % o
    out += b'trailer\n<< /Size %d /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF\n' % (len(objs) + 1, xref)
    Path(caminho).write_bytes(bytes(out))


def main():
    from PyQt5.QtCore import QEvent, QPoint, QPointF, QRectF, Qt
    from PyQt5.QtGui import QColor, QImage, QMouseEvent
    from PyQt5.QtWidgets import QApplication
    app = QApplication(sys.argv)
    spec = spec_from_file_location('previa', PRV, loader=SourceFileLoader('previa', str(PRV)))
    pv = module_from_spec(spec)
    sys.modules['previa'] = pv
    spec.loader.exec_module(pv)
    pv.tema_escuro = lambda: False
    M = pv.modulo_pdf()
    assert M is not None, 'sem módulo de PDF (python3-poppler-qt5?)'
    import pdfdoc as D

    def esperar(cond, t=4.0):
        fim = time.time() + t
        while time.time() < fim:
            app.processEvents()
            if cond():
                return True
            time.sleep(0.01)
        return cond()

    def novo(nome='doc.pdf', paginas=3):
        c = BASE / nome
        pdf_texto(c, paginas)
        j = M.abrir(str(c), pv, abrir_outros=None)
        assert j is not None
        j.resize(1000, 760)
        j.show()
        esperar(lambda: j.vista.isVisible())
        app.processEvents()
        return c, j

    def fechar(j):
        j.close()
        app.processEvents()

    def clicar(w, pos, tipo=QEvent.MouseButtonPress, botoes=Qt.LeftButton, mods=Qt.NoModifier):
        ev = QMouseEvent(tipo, QPointF(pos), Qt.LeftButton, botoes, mods)
        QApplication.sendEvent(w, ev)

    def arrastar(v, i, a, b, passos=6):
        pa, pb = v.para_tela(i, a), v.para_tela(i, b)
        vp = v.viewport()
        v.mousePressEvent(QMouseEvent(QEvent.MouseButtonPress, pa, Qt.LeftButton, Qt.LeftButton, Qt.NoModifier))
        for k in range(1, passos + 1):
            p = pa + (pb - pa) * (k / passos)
            v.mouseMoveEvent(QMouseEvent(QEvent.MouseMove, p, Qt.NoButton, Qt.LeftButton, Qt.NoModifier))
        v.mouseReleaseEvent(QMouseEvent(QEvent.MouseButtonRelease, pb, Qt.LeftButton, Qt.NoButton, Qt.NoModifier))
        app.processEvents()

    @caso
    def abre_pela_previa_em_janela_propria():
        c = BASE / 'roteado.pdf'
        pdf_texto(c, 2)
        j = pv.Previa()
        r = j.abrir([str(c)])
        assert r == 'pdf', r
        assert not j.isVisible()
        jp = M.JANELAS[-1]
        assert jp.doc.paginas() == 2 and jp.windowTitle() == 'roteado.pdf', jp.windowTitle()
        assert pv.e_pdf(str(c)) and not pv.e_pdf(str(BASE))
        fechar(jp)
        j.close()

    @caso
    def miniaturas_indice_e_titulo():
        c, j = novo('a.pdf', 3)
        assert j.l_minis.count() == 3
        assert j.t_pagina.text() == 'Página 1 de 3', j.t_pagina.text()
        tops = [j.l_indice.topLevelItem(k).text(0) for k in range(j.l_indice.topLevelItemCount())]
        assert tops == ['Começo', 'Fim'], tops
        assert j.l_indice.topLevelItem(0).child(0).text(0) == 'Meio'
        j.mostrar_lateral('indice')
        j._ir_item(j.l_indice.topLevelItem(1))
        assert j.vista.atual == 2, j.vista.atual
        j.mostrar_lateral('miniaturas')
        assert esperar(lambda: all(j.minis.get(i) for i in range(3))), j.minis.keys()
        fechar(j)

    @caso
    def renderiza_so_as_visiveis_no_zoom_certo():
        c, j = novo('longo.pdf', 1)
        fechar(j)
        import pypdf
        w = pypdf.PdfWriter()
        for _ in range(30):
            w.append(str(c))
        w.write(str(BASE / 'trinta.pdf'))
        j = M.abrir(str(BASE / 'trinta.pdf'), pv)
        j.resize(1000, 760)
        j.show()
        v = j.vista
        assert esperar(lambda: 0 in v.cache), 'página 1 não desenhada'
        esperar(lambda: False, 0.4)
        assert all(i < 5 for i in v.cache), sorted(v.cache)
        e = v.cache[0][0]
        assert abs(e - v._escala_render(0)) / e < 0.03, (e, v._escala_render(0))
        v.zoom(1.5)
        assert esperar(lambda: abs(v.cache[v.atual][0] - v._escala_render(v.atual)) / v._escala_render(v.atual) < 0.03)
        v.ir_para(20)
        assert esperar(lambda: 20 in v.cache)
        assert j.t_pagina.text() == 'Página 21 de 30', j.t_pagina.text()
        fechar(j)

    @caso
    def modos_e_ajustes():
        c, j = novo('modos.pdf', 4)
        v = j.vista
        v.ajustar('largura')
        assert abs(v.rets[0].width() - (v.viewport().width() - 24)) < 2
        v.ajustar('pagina')
        assert v.rets[0].height() <= v.viewport().height() - 20
        j.definir_modo('dupla')
        assert abs(v.rets[0].top() - v.rets[1].top()) < 1 and v.rets[1].left() > v.rets[0].right()
        j.definir_modo('unica')
        v.ir_para(2)
        assert v.rets[0].isNull() and not v.rets[2].isNull()
        j.definir_modo('continua')
        v.tamanho_real()
        assert v.porcentagem() == 100
        v.zoom(2)
        assert v.porcentagem() == 200
        fechar(j)

    @caso
    def busca_marca_e_lista():
        c, j = novo('busca.pdf', 3)
        j.busca.setText('MACA')            # sem acento e em maiúsculas também acha
        j.buscar(j.busca.text())
        j.terminar_busca()
        assert len(j.vista.resultados) == 3, j.vista.resultados
        assert j.l_resultados.count() == 3 and 'maçã' in j.l_resultados.item(1).text()
        assert j.vista_lateral == 'resultados'
        j.proximo_resultado(1)
        assert j.vista.res_atual == 1 and j.vista.atual == 1, (j.vista.res_atual, j.vista.atual)
        j.proximo_resultado(-1)
        assert j.vista.res_atual == 0
        j.buscar('')
        assert not j.vista.resultados and j.vista_lateral == 'miniaturas'
        fechar(j)

    @caso
    def selecionar_e_copiar_texto():
        c, j = novo('sel.pdf', 2)
        v = j.vista
        ws = j.doc.palavras(0)
        a, b = ws[0][1], ws[1][1]
        arrastar(v, 0, a.center(), b.center())
        t = j.copiar()
        assert t == 'Título Olá', repr(t)
        assert QApplication.clipboard().text() == 'Título Olá'
        v.selecionar_tudo()
        assert 'Capítulo 2' in v.texto_selecionado()
        fechar(j)

    @caso
    def links_clicaveis():
        c, j = novo('links.pdf', 3)
        v = j.vista
        abertos = []
        M.QDesktopServices.openUrl = staticmethod(lambda u: abertos.append(u.toString()))
        ls = v.links(0)
        url = [r for r, a in ls if a[0] == 'url'][0]
        interno = [r for r, a in ls if a[0] == 'pagina'][0]
        for r in (url, interno):
            p = v.para_tela(0, r.center())
            v.mousePressEvent(QMouseEvent(QEvent.MouseButtonPress, p, Qt.LeftButton, Qt.LeftButton, Qt.NoModifier))
            v.mouseReleaseEvent(QMouseEvent(QEvent.MouseButtonRelease, p, Qt.LeftButton, Qt.NoButton, Qt.NoModifier))
        assert abertos == ['https://example.org/0'], abertos
        assert v.atual == 2, v.atual
        fechar(j)

    @caso
    def destacar_gravar_e_reler():
        c, j = novo('destaque.pdf', 2)
        v = j.vista
        ws = j.doc.palavras(0)
        arrastar(v, 0, ws[0][1].center(), ws[1][1].center())
        ms = j.destacar('destacar', QColor(48, 209, 88))
        assert len(ms) == 1 and ms[0].tipo == 'destacar'
        j.escolher_ferramenta('sublinhar')          # modo: a próxima seleção já sai sublinhada
        w2 = [w for w in ws if w[0] == 'exemplo'][0]
        arrastar(v, 0, w2[1].center(), w2[1].center() + QPointF(1, 0))
        tipos = sorted(t for _, t, _, _ in j.doc.todas_marcacoes())
        assert tipos == ['destacar', 'sublinhar'], tipos
        assert j.windowTitle().endswith('— Editado')
        j.mostrar_lateral('notas')
        assert j.l_notas.count() == 2 and 'Título' in j.l_notas.item(0).text(), j.l_notas.item(0).text()
        fechar(j)                                    # grava ao fechar, como no Mac
        d = D.DocPDF(str(c))
        ms = d.todas_marcacoes()
        assert sorted(t for _, t, _, _ in ms) == ['destacar', 'sublinhar']
        assert [x for _, t, x, _ in ms if t == 'destacar'][0] == 'Título Olá'
        assert d.palavras(0)[0][0] == 'Título'       # o texto continua lá e selecionável
        assert os.path.exists(D.caminho_original(str(c)))
        d.fechar()

    @caso
    def formas_caneta_texto_e_nota():
        c, j = novo('formas.pdf', 1)
        v = j.vista
        j.barra_marcacao(True)
        for f in ('retangulo', 'oval', 'linha', 'seta'):
            j.escolher_ferramenta(f)
            arrastar(v, 0, QPointF(100, 300), QPointF(220, 380))
        j.escolher_ferramenta('caneta')
        arrastar(v, 0, QPointF(100, 500), QPointF(300, 560), passos=12)
        j.escolher_ferramenta('caixa')
        arrastar(v, 0, QPointF(300, 600), QPointF(500, 640))
        ed = j.editor_nota
        assert ed is not None
        ed.setPlainText('Caixa de texto do teste')
        ed.concluir()
        j.escolher_ferramenta('nota')
        p = v.para_tela(0, QPointF(450, 100))
        v.mousePressEvent(QMouseEvent(QEvent.MouseButtonPress, p, Qt.LeftButton, Qt.LeftButton, Qt.NoModifier))
        j.editor_nota.setPlainText('Lembrar de revisar')
        j.editor_nota.concluir()
        tipos = [(t, x) for _, t, x, _ in j.doc.todas_marcacoes()]
        nomes = [t for t, _ in tipos]
        for f in ('retangulo', 'oval', 'linha', 'caneta', 'caixa', 'nota'):
            assert f in nomes, (f, tipos)
        assert nomes.count('linha') == 2              # linha e seta
        assert ('caixa', 'Caixa de texto do teste') in tipos and ('nota', 'Lembrar de revisar') in tipos
        j.salvar()
        d = D.DocPDF(str(c))
        assert len(d.todas_marcacoes()) == 7, d.todas_marcacoes()
        d.fechar()
        fechar(j)

    @caso
    def escolher_mover_apagar_e_editar_anotacao():
        c, j = novo('mover.pdf', 1)
        v = j.vista
        j.escolher_ferramenta('retangulo')
        arrastar(v, 0, QPointF(100, 300), QPointF(200, 360))
        j.escolher_ferramenta('texto')
        r0 = v.anots(0)[-1][2]
        arrastar(v, 0, r0.center(), r0.center() + QPointF(50, 40))
        r1 = [r for _, t, r in v.anots(0) if t == 'retangulo'][0]
        assert abs(r1.left() - r0.left() - 50) < 1.5 and abs(r1.top() - r0.top() - 40) < 1.5, (r0, r1)
        assert v.escolhida is not None
        v.apagar_escolhida()
        assert not [t for _, t, _ in v.anots(0) if t == 'retangulo']
        j.desfazer()
        assert [t for _, t, _ in v.anots(0) if t == 'retangulo']
        j.escolher_ferramenta('caixa')
        arrastar(v, 0, QPointF(300, 600), QPointF(500, 640))
        j.editor_nota.setPlainText('antes')
        j.editor_nota.concluir()
        j.escolher_ferramenta('texto')
        a, t, r = [x for x in v.anots(0) if x[1] == 'caixa'][0]
        p = v.para_tela(0, r.center())
        v.mouseDoubleClickEvent(QMouseEvent(QEvent.MouseButtonDblClick, p, Qt.LeftButton, Qt.LeftButton,
                                            Qt.NoModifier))
        assert j.editor_nota.toPlainText() == 'antes'
        j.editor_nota.setPlainText('depois')
        j.editor_nota.concluir()
        assert [x for _, t, x, _ in j.doc.todas_marcacoes() if t == 'caixa'] == ['depois']
        fechar(j)

    @caso
    def desfazer_e_refazer():
        c, j = novo('desfazer.pdf', 2)
        v = j.vista
        j.escolher_ferramenta('retangulo')
        arrastar(v, 0, QPointF(100, 300), QPointF(200, 360))
        j.girar(90, [1])
        assert j.doc.tamanho(1).width() > j.doc.tamanho(1).height()
        j.escolher_ferramenta('oval')
        arrastar(v, 0, QPointF(100, 500), QPointF(200, 560))
        assert sorted(t for _, t, _, _ in j.doc.todas_marcacoes()) == ['oval', 'retangulo']
        j.desfazer()
        assert [t for _, t, _, _ in j.doc.todas_marcacoes()] == ['retangulo']
        j.desfazer()
        assert j.doc.tamanho(1).width() < j.doc.tamanho(1).height()
        j.desfazer()
        assert not j.doc.todas_marcacoes() and not j.doc.modificado()
        assert not j.windowTitle().endswith('Editado')
        j.refazer()
        j.refazer()
        j.refazer()
        assert sorted(t for _, t, _, _ in j.doc.todas_marcacoes()) == ['oval', 'retangulo']
        assert j.doc.tamanho(1).width() > j.doc.tamanho(1).height()
        fechar(j)

    @caso
    def assinatura_criar_guardar_e_colocar():
        from PyQt5.QtCore import QPointF as P
        c, j = novo('assinar.pdf', 1)
        dlg = M.DialogoAssinatura(j)
        pr = dlg.prancheta
        pr.tracos = [[P(10, 50), P(40, 10), P(70, 60), P(120, 20)], [P(130, 40), P(180, 45)]]
        a = dlg.assinatura()
        assert a and abs(a['proporcao'] - 170 / 50) < 0.01, a
        j.criar_assinatura(a)
        salvas = json.loads(Path(M.arquivo_assinaturas()).read_text())
        assert len(salvas) == 1 and len(salvas[0]['tracos']) == 2
        assert j.vista.ferramenta == 'assinatura'
        v = j.vista
        p = v.para_tela(0, QPointF(300, 700))
        v.mousePressEvent(QMouseEvent(QEvent.MouseButtonPress, p, Qt.LeftButton, Qt.LeftButton, Qt.NoModifier))
        v.mouseReleaseEvent(QMouseEvent(QEvent.MouseButtonRelease, p, Qt.LeftButton, Qt.NoButton, Qt.NoModifier))
        anots = v.anots(0)
        assert [t for _, t, _ in anots] == ['caneta'], anots
        r = anots[0][2]
        assert abs(r.center().x() - 300) < 3 and abs(r.width() - 150) < 6, r
        assert not M.pixmap_assinatura(a).isNull()
        fechar(j)
        d = D.DocPDF(str(c))
        assert [t for _, t, _, _ in d.todas_marcacoes()] == ['caneta']
        d.fechar()

    @caso
    def operacoes_de_pagina():
        c, j = novo('paginas.pdf', 4)
        outro = BASE / 'outro.pdf'
        pdf_texto(outro, 2, titulo='Outro documento')
        primeiras = [j.doc.palavras(i)[0][0] for i in range(4)]
        assert primeiras == ['Título', 'Capítulo', 'Capítulo', 'Capítulo'], primeiras

        def cabecas():
            """O título de cada página (achado pela busca: vale também para página girada)."""
            nomes = ['Título Olá', 'Capítulo 2', 'Capítulo 3', 'Capítulo 4', 'Outro documento']
            return [next((n for n in nomes if j.doc.buscar(n, i)), '') for i in range(j.doc.paginas())]
        j.l_minis.setCurrentRow(3)
        j.l_minis.item(3).setSelected(True)
        j.girar(-90)
        assert j.doc.tamanho(3).width() > j.doc.tamanho(3).height()
        j.mover_paginas([3], 0)               # arrastar a miniatura da 4ª para o começo
        assert cabecas()[0] == 'Capítulo 4' and cabecas()[1] == 'Título Olá', cabecas()
        j.apagar_paginas([2])
        assert j.doc.paginas() == 3 and 'Capítulo 2' not in cabecas(), cabecas()
        j.inserir_arquivos([str(outro)], 1)   # soltar outro PDF na lateral: combina
        assert j.doc.paginas() == 5 and cabecas()[1] == 'Outro documento', cabecas()
        img = BASE / 'foto.png'
        q = QImage(400, 300, QImage.Format_RGB32)
        q.fill(QColor(200, 30, 30))
        q.save(str(img))
        j.inserir_arquivos([str(img)], 5)
        assert j.doc.paginas() == 6
        j.inserir_em_branco()
        assert j.doc.paginas() == 7
        assert j.l_minis.count() == 7
        sel = BASE / 'escolhidas.pdf'
        j.l_minis.clearSelection()
        for r in (0, 1):
            j.l_minis.item(r).setSelected(True)
        j.exportar_escolhidas(str(sel))
        e = D.DocPDF(str(sel))
        assert e.paginas() == 2 and e.palavras(1)[0][0] == 'Outro'
        e.fechar()
        arr = j._exportar_arraste([0])
        assert os.path.exists(arr) and 'página 1' in os.path.basename(arr)
        exp = j.exportar_pdf(str(BASE / 'exportado'))
        assert exp.endswith('exportado.pdf') and D.DocPDF(exp).paginas() == 7
        assert j.apagar_paginas(list(range(7))) is False        # não deixa o PDF sem páginas
        fechar(j)
        d = D.DocPDF(str(c))
        assert d.paginas() == 7
        d.fechar()

    @caso
    def miniaturas_arrastar_emite_mover():
        c, j = novo('arrastar.pdf', 3)
        pedidos = []
        j.l_minis.mover.disconnect()
        j.l_minis.mover.connect(lambda s, d: pedidos.append((s, d)))
        j.l_minis.inserir.disconnect()
        j.l_minis.inserir.connect(lambda cs, d: pedidos.append((cs, d)))
        from PyQt5.QtCore import QMimeData, QUrl
        from PyQt5.QtGui import QDropEvent
        j.l_minis.item(2).setSelected(True)
        r = j.l_minis.visualItemRect(j.l_minis.item(0))
        ev = QDropEvent(QPointF(r.center().x(), r.top() + 2), Qt.MoveAction, QMimeData(), Qt.LeftButton,
                        Qt.NoModifier)
        ev.source = lambda: j.l_minis
        j.l_minis.dropEvent(ev)
        md = QMimeData()
        md.setUrls([QUrl.fromLocalFile('/tmp/x.pdf')])
        ev2 = QDropEvent(QPointF(r.center().x(), r.bottom() - 2), Qt.CopyAction, md, Qt.LeftButton, Qt.NoModifier)
        ev2.source = lambda: None
        j.l_minis.dropEvent(ev2)
        assert pedidos[0][1] == 0 and 2 in pedidos[0][0], pedidos
        assert pedidos[1] == (['/tmp/x.pdf'], 1), pedidos
        fechar(j)

    @caso
    def formulario_preencher_e_gravar():
        c = BASE / 'form.pdf'
        pdf_formulario(c)
        j = M.abrir(str(c), pv)
        j.resize(900, 760)
        j.show()
        app.processEvents()
        v = j.vista
        campos = v.campos(0)
        tipos = sorted(t for _, t, _ in campos)
        assert tipos == ['caixa', 'texto'], tipos
        txt = [x for x in campos if x[1] == 'texto'][0]
        p = v.para_tela(0, txt[2].center())
        v.mousePressEvent(QMouseEvent(QEvent.MouseButtonPress, p, Qt.LeftButton, Qt.LeftButton, Qt.NoModifier))
        ed = v.editor_campo[0]
        ed.setText('Maria Silva')
        v._fechar_campo()
        cx = [x for x in v.campos(0) if x[1] == 'caixa'][0]
        p = v.para_tela(0, cx[2].center())
        v.mousePressEvent(QMouseEvent(QEvent.MouseButtonPress, p, Qt.LeftButton, Qt.LeftButton, Qt.NoModifier))
        fechar(j)
        d = D.DocPDF(str(c))
        vals = {t: (cmp.text() if t == 'texto' else cmp.state()) for cmp, t, _ in d.campos(0)}
        assert vals == {'texto': 'Maria Silva', 'caixa': True}, vals
        d.fechar()

    @caso
    def marcadores():
        c, j = novo('marcadores.pdf', 3)
        j.vista.ir_para(1)
        j.alternar_marcador()
        assert j.marcadores and j.marcadores[0][0] == 1 and j.vista_lateral == 'marcadores'
        fechar(j)
        j = M.abrir(str(c), pv)
        assert j.marcadores and j.l_marcadores.count() == 1
        j._ir_item(j.l_marcadores.item(0))
        assert j.vista.atual == 1
        j.alternar_marcador()
        assert not j.marcadores
        fechar(j)

    @caso
    def imprimir_pelo_cups_e_para_pdf():
        from PyQt5.QtPrintSupport import QPrinter
        c, j = novo('imprimir.pdf', 2)
        pr = QPrinter()
        pr.setOutputFormat(QPrinter.PdfFormat)
        pr.setOutputFileName(str(BASE / 'impresso.pdf'))
        r = j.imprimir(pr)
        assert r[0] == 'arquivo' and D.DocPDF(str(BASE / 'impresso.pdf')).paginas() == 2
        chamadas = []
        M.subprocess.Popen = lambda cmd, **k: chamadas.append(cmd)
        pr = QPrinter()
        pr.setOutputFormat(QPrinter.NativeFormat)
        pr.setPrinterName('Escritorio')
        pr.setCopyCount(2)
        pr.setPrintRange(QPrinter.PageRange)
        pr.setFromTo(2, 2)
        cmd = j.imprimir(pr)
        if pr.printerName() == 'Escritorio':          # sem CUPS no teste, o Qt pode recusar o nome
            assert cmd[:3] == ['lp', '-d', 'Escritorio'] and '-n' in cmd and '2-2' in cmd, cmd
        assert cmd[0] == 'lp' and cmd[-1].endswith('.pdf') and chamadas, cmd
        fechar(j)

    @caso
    def reverter_para_o_original():
        c, j = novo('reverter.pdf', 2)
        antes = c.read_bytes()
        j.apagar_paginas([1])
        j.salvar()
        assert D.DocPDF(str(c)).paginas() == 1
        assert j.a_reverter.isEnabled()
        j.reverter()
        assert j.doc.paginas() == 2 and c.read_bytes() == antes
        fechar(j)

    @caso
    def inspetor_e_apresentacao():
        c, j = novo('info.pdf', 2)
        info = M.info_pdf(j.doc)
        assert info['Páginas'] == 2 and info['Tamanho da página'] == '210 × 297 mm', info
        j.mostrar_inspetor().close()
        j.apresentar()
        s = j._slides
        assert s.img is not None
        from PyQt5.QtGui import QKeyEvent
        s.keyPressEvent(QKeyEvent(QEvent.KeyPress, Qt.Key_Right, Qt.NoModifier))
        assert s.i == 1
        s.close()
        assert j.vista.atual == 1
        fechar(j)

    @caso
    def tema_escuro_desenha():
        pv.tema_escuro = lambda: True
        c, j = novo('escuro.pdf', 1)
        img = j.vista.grab().toImage()
        pv.tema_escuro = lambda: False
        canto = QColor(img.pixel(4, img.height() // 2))
        assert canto.lightness() < 80, canto.name()
        fechar(j)

    so = os.environ.get('SO', '')
    ok = 0
    for f in casos:
        if so and so not in f.__name__:
            continue
        try:
            f()
            ok += 1
            print('OK   ', 'pdf:', f.__name__.replace('_', ' '))
        except Exception:
            print('FALHA', 'pdf:', f.__name__.replace('_', ' '))
            traceback.print_exc()
    total = len([f for f in casos if not so or so in f.__name__])
    print(f'== Pré-Visualização (PDF): {ok}/{total} OK')
    shutil.rmtree(BASE, ignore_errors=True)
    return 0 if ok == total else 1


if __name__ == '__main__':
    sys.exit(main())
