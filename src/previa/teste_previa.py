#!/usr/bin/env python3
"""Testes da Pré-Visualização, sem tela, com imagens geradas na hora numa pasta temporária.
Uso: python3 teste_previa.py [caminho/do/previa]     SO=trecho filtra os casos."""
import os
import shutil
import struct
import sys
import tempfile
import time
import traceback
from importlib.machinery import SourceFileLoader
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path

os.environ['QT_QPA_PLATFORM'] = 'offscreen'
os.environ['MACBOOK_PREVIA_SEM_PERGUNTA'] = '1'
BASE = Path(tempfile.mkdtemp(prefix='teste-previa-'))
os.environ['XDG_CACHE_HOME'] = str(BASE / 'cache')
PRV = Path(sys.argv[1] if len(sys.argv) > 1 else Path(__file__).with_name('previa.py'))
casos = []


def caso(f):
    casos.append(f)
    return f


def jpeg_com_exif(caminho, img_jpeg):
    """Injeta um APP1 EXIF mínimo (Fabricante, Modelo, ISO) logo após o SOI."""
    ent = [(0x010F, 2, b'Apple\x00'), (0x0110, 2, b'iPhone 15\x00'), (0x8827, 3, struct.pack('<H', 200) + b'\0\0')]
    n = len(ent)
    dados_off = 8 + 2 + 12 * n + 4
    ifd, extra = b'', b''
    for tag, tipo, v in ent:
        if tipo == 2 and len(v) > 4:
            ifd += struct.pack('<HHII', tag, tipo, len(v), dados_off + len(extra))
            extra += v
        else:
            ifd += struct.pack('<HHI', tag, tipo, 1) + v[:4].ljust(4, b'\0')
    tiff = b'II*\x00' + struct.pack('<I', 8) + struct.pack('<H', n) + ifd + b'\0\0\0\0' + extra
    app1 = b'\xff\xe1' + struct.pack('>H', len(tiff) + 8) + b'Exif\x00\x00' + tiff
    d = Path(img_jpeg).read_bytes()
    Path(caminho).write_bytes(d[:2] + app1 + d[2:])


def main():
    from PyQt5.QtCore import QEvent, QPoint, QPointF, QRectF, Qt
    from PyQt5.QtGui import QColor, QImage, QMouseEvent, QPainter
    from PyQt5.QtWidgets import QApplication
    app = QApplication(sys.argv)
    spec = spec_from_file_location('previa', PRV, loader=SourceFileLoader('previa', str(PRV)))
    pv = module_from_spec(spec)
    spec.loader.exec_module(pv)
    pv.tema_escuro = lambda: True

    def esperar(cond, t=2.0):
        fim = time.time() + t
        while time.time() < fim:
            app.processEvents()
            if cond():
                return True
            time.sleep(0.01)
        return bool(cond())

    P = BASE / 'Fotos'
    P.mkdir()

    def fazer(nome, w=400, h=300, cor=QColor(200, 30, 30), alfa=False):
        img = QImage(w, h, QImage.Format_ARGB32)
        img.fill(Qt.transparent if alfa else Qt.white)
        p = QPainter(img)
        p.fillRect(0, 0, w // 2, h // 2, cor)                      # quadrante superior esquerdo colorido
        p.end()
        assert img.save(str(P / nome)), nome
        return P / nome

    a = fazer('a.png')
    fazer('b.jpg', cor=QColor(30, 30, 200))
    fazer('c.webp', 200, 200)
    (P / 'notas.txt').write_text('não é imagem')
    (P / '.oculta.png').write_bytes(a.read_bytes())

    def janela(*cs):
        j = pv.Previa([str(c) for c in cs])
        j.resize(1000, 700)
        j.show()
        esperar(lambda: j.isVisible(), 1)
        app.processEvents()
        return j

    def ev(w, tipo, pos, botao=Qt.LeftButton, botoes=Qt.LeftButton):
        app.sendEvent(w, QMouseEvent(tipo, QPointF(pos), botao, botoes, Qt.NoModifier))

    def pixel(c, x, y):
        return QColor(QImage(str(c)).pixel(x, y))

    @caso
    def abre_a_pasta_inteira_na_lateral():
        j = janela(P / 'b.jpg')
        nomes = [os.path.basename(c) for c in j.lista]
        assert nomes == ['a.png', 'b.jpg', 'c.webp'], nomes
        assert j.i == 1 and j.lateral.count() == 3 and j.lateral.currentRow() == 1
        assert 'b.jpg' in j.windowTitle() and '2 de 3' in j.t_nome.text(), (j.windowTitle(), j.t_nome.text())
        assert esperar(lambda: all(j.lateral.item(r).data(Qt.UserRole + 1) for r in range(3))), 'miniaturas'
        j.close()

    @caso
    def setas_trocam_de_imagem():
        j = janela(a)
        from PyQt5.QtTest import QTest
        QTest.keyClick(j, Qt.Key_Right)
        assert j.i == 1, j.i
        QTest.keyClick(j, Qt.Key_Right)
        QTest.keyClick(j, Qt.Key_Right)
        assert j.i == 2, 'passou do fim'
        QTest.keyClick(j, Qt.Key_Left)
        assert j.i == 1
        j.passo(1, ciclico=True)
        j.passo(1, ciclico=True)
        assert j.i == 0, 'apresentação não volta ao início'
        j.close()

    @caso
    def zoom_ajustar_e_tamanho_real():
        big = fazer('grande.png', 3000, 2000)
        j = janela(big)
        assert j.vista.ajustar and j.vista.escala < 0.5, j.vista.escala
        j.vista.definir_escala(1.0)
        assert j.l_zoom.text() == '100%', j.l_zoom.text()
        j.vista.zoom(1.25)
        assert abs(j.vista.escala - 1.25) < 1e-6
        j.vista.ajustar_janela()
        assert j.vista.ajustar and j.vista.escala < 0.5
        from PyQt5.QtTest import QTest
        e0 = j.vista.escala
        QTest.keyClick(j, Qt.Key_Plus, Qt.ControlModifier | Qt.KeypadModifier)   # pinça (touchegg)
        assert j.vista.escala > e0 * 1.2, 'Ctrl+KP_Add não ampliou'
        QTest.keyClick(j, Qt.Key_Minus, Qt.ControlModifier | Qt.KeypadModifier)
        assert abs(j.vista.escala - e0) < 1e-6, 'Ctrl+KP_Subtract não reduziu'
        j.vista.ajustar_janela()
        # imagem pequena não é ampliada ao ajustar
        j.mostrar(j.lista.index(str(P / 'c.webp')))
        assert j.vista.escala == 1.0, j.vista.escala
        # clique duplo alterna ajustar ↔ 100%
        j.mostrar(j.lista.index(str(big)))
        app.sendEvent(j.vista, QMouseEvent(QEvent.MouseButtonDblClick, QPointF(300, 300), Qt.LeftButton,
                                           Qt.LeftButton, Qt.NoModifier))
        assert j.vista.escala == 1.0 and not j.vista.ajustar
        j.close()
        big.unlink()

    @caso
    def girar_grava_ao_trocar_e_reverte():
        j = janela(a)
        j.girar(90)
        assert (j.vista.doc.img.width(), j.vista.doc.img.height()) == (300, 400)
        assert 'Editado' in j.windowTitle()
        j.passo(1)                                   # trocar de imagem grava, como no Mac
        im = QImage(str(a))
        assert (im.width(), im.height()) == (300, 400), (im.width(), im.height())
        # girado 90° à direita: o vermelho (canto sup. esquerdo) vai para o canto superior direito
        assert pixel(a, 290, 10).red() > 150 and pixel(a, 10, 10).green() > 200, 'rotação errada'
        assert os.path.exists(pv.caminho_original(str(a))), 'não guardou o original'
        j.passo(-1)
        assert j.a_reverter.isEnabled()
        j.reverter()
        im = QImage(str(a))
        assert (im.width(), im.height()) == (400, 300), 'não reverteu'
        assert not os.path.exists(pv.caminho_original(str(a)))
        j.close()

    @caso
    def cortar_pela_selecao_com_o_mouse():
        j = janela(P / 'c.webp')
        j.barra_marcacao(True)
        j.escolher_ferramenta('selecao')
        v = j.vista
        ini = v.para_tela(QPointF(0, 0)).toPoint()
        fim = v.para_tela(QPointF(100, 100)).toPoint()
        ev(v, QEvent.MouseButtonPress, ini)
        ev(v, QEvent.MouseMove, ini + QPoint(50, 50), Qt.NoButton)
        ev(v, QEvent.MouseMove, fim, Qt.NoButton)
        ev(v, QEvent.MouseButtonRelease, fim, botoes=Qt.NoButton)
        assert abs(v.sel.width() - 100) < 2 and abs(v.sel.height() - 100) < 2, v.sel
        j.cortar()
        img = v.doc.img
        assert abs(img.width() - 100) < 2 and abs(img.height() - 100) < 2, (img.width(), img.height())
        assert QColor(img.pixel(50, 50)).red() > 150, 'cortou o lugar errado'
        j.desfazer()
        assert v.doc.img.width() == 200, 'desfazer não voltou'
        assert not v.doc.modificado and 'Editado' not in j.windowTitle(), 'desfazer tudo deixou como editado'
        j.refazer()
        assert v.doc.img.width() < 110
        j.desfazer()
        v.doc.modificado = False
        j.close()

    @caso
    def marcacao_desenha_move_e_apaga():
        j = janela(a)
        j.barra_marcacao(True)
        v = j.vista
        j.escolher_ferramenta('retangulo')
        j.escolher_cor(QColor(52, 199, 89))
        p1, p2 = v.para_tela(QPointF(250, 200)).toPoint(), v.para_tela(QPointF(350, 280)).toPoint()
        ev(v, QEvent.MouseButtonPress, p1)
        ev(v, QEvent.MouseMove, p2, Qt.NoButton)
        ev(v, QEvent.MouseButtonRelease, p2, botoes=Qt.NoButton)
        assert len(v.doc.anot) == 1 and v.doc.anot[0].tipo == 'retangulo'
        j.escolher_ferramenta('seta')
        q1, q2 = v.para_tela(QPointF(220, 60)).toPoint(), v.para_tela(QPointF(380, 60)).toPoint()
        ev(v, QEvent.MouseButtonPress, q1)
        ev(v, QEvent.MouseMove, q2, Qt.NoButton)
        ev(v, QEvent.MouseButtonRelease, q2, botoes=Qt.NoButton)
        assert len(v.doc.anot) == 2
        # escolher e arrastar a seta 20 px para baixo (na imagem)
        j.escolher_ferramenta(None)
        m = v.para_tela(QPointF(300, 60)).toPoint()
        ev(v, QEvent.MouseButtonPress, m)
        ev(v, QEvent.MouseMove, v.para_tela(QPointF(300, 80)).toPoint(), Qt.NoButton)
        ev(v, QEvent.MouseButtonRelease, v.para_tela(QPointF(300, 80)).toPoint(), botoes=Qt.NoButton)
        assert v.escolhida is v.doc.anot[1]
        assert abs(v.doc.anot[1].pontos[0].y() - 80) < 2, v.doc.anot[1].pontos
        assert v.apagar_escolhida() and len(v.doc.anot) == 1
        j.desfazer()
        assert len(v.doc.anot) == 2, 'desfazer não trouxe a seta'
        j.close()                                     # fechar grava as marcações na imagem
        c = pixel(a, 250, 240)                        # borda esquerda do retângulo verde
        assert c.green() > 150 and c.red() < 120, c.name()
        assert pixel(a, 300, 80).green() > 150, 'seta não ficou na nova posição'

    @caso
    def texto_e_caneta():
        f = fazer('t.png')
        j = janela(f)
        v = j.vista
        v.doc.antes()
        v.doc.anot.append(pv.Anotacao('texto', QColor(10, 132, 255), 5, [QPointF(220, 180)], 'Olá'))
        j.escolher_ferramenta('caneta')
        pts = [v.para_tela(QPointF(x, 250 + (x % 20))).toPoint() for x in range(220, 380, 10)]
        ev(v, QEvent.MouseButtonPress, pts[0])
        for p in pts[1:]:
            ev(v, QEvent.MouseMove, p, Qt.NoButton)
        ev(v, QEvent.MouseButtonRelease, pts[-1], botoes=Qt.NoButton)
        assert v.doc.anot[-1].tipo == 'caneta' and len(v.doc.anot[-1].pontos) >= len(pts)
        img = v.doc.final()
        azul = sum(1 for x in range(220, 280) for y in range(180, 215) if QColor(img.pixel(x, y)).blue() > 200 and
                   QColor(img.pixel(x, y)).red() < 100)
        assert azul > 20, f'texto não desenhado ({azul} px)'
        v.doc.modificado = False
        j.close()
        f.unlink()

    @caso
    def ajustar_tamanho_mantem_marcacoes():
        f = fazer('r.png', 400, 300)
        j = janela(f)
        j.vista.doc.antes()
        j.vista.doc.anot.append(pv.Anotacao('linha', QColor(0, 0, 0), 4, [QPointF(0, 150), QPointF(400, 150)]))
        j.ajustar_tamanho((200, 150))
        d = j.vista.doc
        assert (d.img.width(), d.img.height()) == (200, 150)
        assert abs(d.anot[0].pontos[1].x() - 200) < 1 and abs(d.anot[0].pontos[0].y() - 75) < 1
        dlg = pv.DialogoTamanho(j, 400, 300)
        dlg.larg.setValue(800)
        assert dlg.alt.value() == 600, 'não manteve a proporção'
        j.close()
        assert QImage(str(f)).width() == 200
        f.unlink()

    @caso
    def ajustar_cor_numpy():
        img = QImage(10, 10, QImage.Format_ARGB32)
        img.fill(QColor(100, 100, 100))
        clara = pv.ajustar_cor(img, exposicao=50)
        assert QColor(clara.pixel(5, 5)).red() >= 195, QColor(clara.pixel(5, 5)).name()
        img.fill(QColor(200, 100, 100))
        cinza = pv.ajustar_cor(img, saturacao=-100)
        c = QColor(cinza.pixel(5, 5))
        assert abs(c.red() - c.green()) < 3 and abs(c.green() - c.blue()) < 3, c.name()
        quente = QColor(pv.ajustar_cor(img, temperatura=100).pixel(5, 5))
        assert quente.red() > 200 and quente.blue() < 100, quente.name()
        sep = QColor(pv.ajustar_cor(img, sepia=100).pixel(5, 5))
        assert sep.red() > sep.green() > sep.blue(), sep.name()
        j = janela(P / 'b.jpg')
        antes = QColor(j.vista.doc.img.pixel(300, 250))
        j.ajustar_cor({'exposicao': -100, 'contraste': 0, 'saturacao': 0, 'temperatura': 0, 'sepia': 0})
        depois = QColor(j.vista.doc.img.pixel(300, 250))
        assert depois.lightness() < antes.lightness() - 80, (antes.name(), depois.name())
        j.desfazer()
        j.vista.doc.modificado = False
        j.close()

    @caso
    def exportar_formatos_e_qualidade():
        j = janela(a)
        j.vista.doc.anot.append(pv.Anotacao('retangulo', QColor(0, 0, 255), 6, [QPointF(10, 10), QPointF(60, 60)]))
        j.vista.doc.modificado = True
        out = BASE / 'Export'
        out.mkdir()
        feitos = []
        for nome, ext, _ in pv.EXPORTAR:
            dest = j.exportar(str(out / f'x.{ext}'), 80)
            if dest:
                feitos.append(ext)
                im = QImage(dest)
                assert (im.width(), im.height()) == (400, 300), ext
                assert QColor(im.pixel(10, 30)).blue() > 150, f'{ext} sem a marcação'
        assert {'jpg', 'png', 'tif', 'webp'} <= set(feitos), feitos
        q1 = j.exportar(str(out / 'q10.jpg'), 10)
        q2 = j.exportar(str(out / 'q95.jpg'), 95)
        assert os.path.getsize(q1) < os.path.getsize(q2), 'qualidade não muda o tamanho'
        # PNG com transparência para JPEG: fundo branco
        t = fazer('alfa.png', 100, 100, alfa=True)
        j.abrir([str(t)])
        d = j.exportar(str(out / 'alfa.jpg'))
        assert QColor(QImage(d).pixel(90, 90)).lightness() > 240, 'transparência virou preto'
        j.close()
        t.unlink()
        dlg = pv.DialogoExportar(None, str(a))
        assert dlg.nome.text() == 'a' and dlg.formato.count() >= 4
        dlg.formato.setCurrentIndex(dlg.formato.findData('png'))
        assert dlg.qual.isHidden(), 'PNG não tem qualidade'

    @caso
    def inspetor_mostra_dimensoes_e_exif():
        fazer('base.jpg')
        jpeg_com_exif(P / 'foto.jpg', P / 'base.jpg')
        (P / 'base.jpg').unlink()
        ex = pv.ler_exif(str(P / 'foto.jpg'))
        assert ex.get('Fabricante') == 'Apple' and ex.get('Modelo') == 'iPhone 15' and ex.get('ISO') == '200', ex
        j = janela(P / 'foto.jpg')
        j.mostrar_inspetor()
        i = j.inspetor.info
        assert i['Dimensões'] == '400 × 300 pixels' and i['Tipo'] == 'JPEG' and i['Modelo'] == 'iPhone 15', i
        assert 'KB' in i['Tamanho'] or 'bytes' in i['Tamanho']
        assert pv.ler_exif(str(a)) == {}, 'PNG não tem EXIF'
        j.close()
        (P / 'foto.jpg').unlink()

    @caso
    def apagar_vai_para_a_lixeira():
        f = fazer('lixo.png')
        j = janela(f)
        movidos = []

        def falsa(c):
            movidos.append(c)
            os.rename(c, str(BASE / 'lixeira-falsa.png'))
            return 0
        j.mover_para_lixeira = falsa
        n = len(j.lista)
        j.apagar()
        assert movidos == [str(f)] and not f.exists()
        assert len(j.lista) == n - 1 and str(f) not in j.lista and j.lateral.count() == n - 1
        assert j.vista.doc is not None and j.isVisible()
        j.close()

    @caso
    def copiar_selecao_e_novo_da_area():
        j = janela(a)
        j.vista.sel = QRectF(0, 0, 50, 40)
        j.copiar()
        cb = QApplication.clipboard().image()
        assert (cb.width(), cb.height()) == (50, 40) and QColor(cb.pixel(5, 5)).red() > 150
        j.novo_da_area()
        assert j.vista.doc.caminho is None and j.vista.doc.img.width() == 50
        assert 'Sem Título' in j.windowTitle()
        dest = j.exportar(str(BASE / 'Sem Título.png'))
        assert dest and QImage(dest).width() == 50 and j.vista.doc.caminho == dest
        j.close()

    @caso
    def gif_animado_nao_e_editado():
        from PyQt5.QtGui import QImageWriter
        if b'gif' not in [bytes(f) for f in QImageWriter.supportedImageFormats()]:
            # sem gravador de GIF: monta um GIF de 2 quadros na mão
            pass
        gif = P / 'anim.gif'
        quadro = (b'\x21\xf9\x04\x00\x0a\x00\x00\x00'                 # controle: 0,1 s
                  b'\x2c\x00\x00\x00\x00\x02\x00\x02\x00\x00\x02\x02\x44\x01\x00')
        gif.write_bytes(b'GIF89a\x02\x00\x02\x00\x80\x00\x00\xff\x00\x00\x00\x00\xff'
                        b'\x21\xff\x0bNETSCAPE2.0\x03\x01\x00\x00\x00' + quadro + quadro + b'\x3b')
        j = janela(gif)
        assert j.vista.doc.animado and j.vista.filme is not None
        orig = gif.read_bytes()
        pv.QMessageBox.information = staticmethod(lambda *a, **k: None)
        j.girar(90)
        assert not j.vista.doc.modificado
        j.close()
        assert gif.read_bytes() == orig
        gif.unlink()

    @caso
    def formatos_extra_e_ignora_o_resto():
        f = pv.formatos_leitura()
        assert {'png', 'jpg', 'gif', 'svg'} <= f, f
        lista = [os.path.basename(c) for c in pv.Previa()._imagens_da_pasta(str(P))]
        assert 'notas.txt' not in lista and '.oculta.png' not in lista, lista
        extra = {'webp', 'tiff', 'heic'} - f
        if extra:
            raise AssertionError('faltam os plugins de formato: ' + ' '.join(sorted(extra)))

    @caso
    def abrir_varios_arquivos_e_pasta():
        j = pv.Previa([str(a), str(P / 'c.webp')])
        assert [os.path.basename(c) for c in j.lista] == ['a.png', 'c.webp']
        j.abrir([str(P)])
        assert len(j.lista) >= 3 and j.i == 0
        assert not pv.Previa([str(P / 'notas.txt')]).lista, 'abriu um .txt'
        j.close()

    @caso
    def apresentacao_de_slides():
        os.environ['MACBOOK_PREVIA_SLIDE'] = '0.1'
        j = janela(a)
        j.apresentar()
        s = j.slides
        assert s.isVisible() and not s.img.isNull()
        assert esperar(lambda: j.i == 1, 1.5), 'não avançou sozinho'
        from PyQt5.QtTest import QTest
        QTest.keyClick(s, Qt.Key_Space)
        i = j.i
        esperar(lambda: False, 0.35)
        assert j.i == i, 'pausa não parou'
        QTest.keyClick(s, Qt.Key_Escape)
        assert not s.isVisible()
        j.close()

    so = os.environ.get('SO', '')
    sel = [c for c in casos if so in c.__name__]
    ok = 0
    for c in sel:
        try:
            c()
            ok += 1
            print(f'OK    previa: {c.__name__.replace("_", " ")}')
        except Exception as e:
            print(f'FALHA previa: {c.__name__.replace("_", " ")}\n        → {e}')
            if os.environ.get('DEPURAR'):
                traceback.print_exc()
    print(f'== Pré-Visualização: {ok}/{len(sel)} OK')
    shutil.rmtree(BASE, ignore_errors=True)
    return 0 if ok == len(sel) else 1


if __name__ == '__main__':
    sys.exit(main())
