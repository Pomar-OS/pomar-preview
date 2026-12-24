# Integrar: PDF na Pré-Visualização (no lugar do Okular)

Mudanças dentro de `scripts/remote/arquivos/previa/`:

- **novos**: `pdfdoc.py`, `pdfprevia.py`, `instalar-pdf.sh`, `teste_pdf.py`, `README.md`, este arquivo;
- **alterados**: `previa.py` (abre PDFs pela janela de PDF; `MACBOOK_APARENCIA=claro|escuro` força o tema para
  testes e capturas; filtro "Imagens e PDF" no Abrir) e `macbook-previa.desktop` (`application/pdf` no
  MimeType, palavras-chave pdf/okular/assinar). Os 17 testes de imagem continuam passando.

"Pré-Visualização" é o nome do próprio macOS: vale para as duas marcas. O Okular continua instalado
(40-desktop), só sai da Colheita e da Dock (Abrir Com ▸ Okular continua).

## 1. Instalação (75-macos.sh)

Logo depois das linhas que instalam `macbook-previa` (linhas ~129–130):

```bash
# PDF na Pré-Visualização (Poppler + pypdf); o Okular fica de reserva (NoDisplay) e sai da Dock
bash "$ARQ/previa/instalar-pdf.sh" "$DESKTOP_USER" || aviso "PDF da Pré-Visualização não instalado (fica o Okular)"
```

No bloco `--remover`:

```bash
  bash "$ARQ/previa/instalar-pdf.sh" --remover "$DESKTOP_USER" || true
```

Pacotes (o script instala se faltarem): `python3-poppler-qt5 python3-pypdf` (~1 MB; o Poppler já vem com o Okular).
Se o apt falhar, o script não muda o padrão do PDF: o Okular continua abrindo.

Na troca da Dock que já existe (linha ~296), acrescentar o par do Okular, para quem já tem a Dock montada:

```bash
for par in org.kde.elisa:macbook-musica org.kde.gwenview:macbook-previa org.kde.okular:macbook-previa; do
```

(se a Dock já tiver a Pré-Visualização, o item do Okular só sai: o `instalar-pdf.sh` já apaga
`*-org.kde.okular.dockitem`; trocar a linha acima é opcional.)

## 2. Padrão, Dock e Colheita (fora desta pasta; não editei)

`70-usuario.sh`, linha 118: trocar

```bash
padrao okularApplication_pdf.desktop application/pdf
```

por

```bash
padrao macbook-previa.desktop application/pdf
```

`70-usuario.sh`, linha 134 (Dock padrão): tirar `org.kde.okular` da lista:

```
for a in arquivos macbook-launchpad google-chrome youtube firefox firefox_firefox macbook-musica vlc macbook-previa macbook-fotos macbook-lembretes macbook-notas macbook-calendario libreoffice-startcenter macbook-editor macbook-calculadora org.kde.konsole macbook-loja systemsettings; do
```

`macos/launchpad.py`: em `PRIMEIRA`, tirar `'org.kde.okular.desktop'` (linha ~57); em `SUBSTITUTOS`,
acrescentar `'org.kde.okular.desktop': 'macbook-previa.desktop'`. (O Okular já some da Colheita sozinho: o
`instalar-pdf.sh` grava a cópia com `NoDisplay=true` em /usr/local/share/applications/org.kde.okular.desktop.)
Rodar `macos/teste_launchpad.py` depois, se existir.

## 3. Testes (85-testes.sh)

```bash
teste_app "Pré-Visualização (PDF)" previa/teste_pdf.py   /usr/local/bin/macbook-previa
```

Checagens:

```bash
chk "PDF abre na Pré-Visualização"  "[ \"\$(como_user xdg-mime query default application/pdf)\" = macbook-previa.desktop ]"
chk "Okular fora da Colheita"       "grep -q '^NoDisplay=true' /usr/local/share/applications/org.kde.okular.desktop"
chk "Okular fora da Dock"           "! ls $C/plank/dock1/launchers/ | grep -q org.kde.okular.dockitem"
chk "Poppler e pypdf"               "python3 -c 'import popplerqt5, pypdf'"
```

Nas capturas, trocar `app 45-visualizador-pdf okular` por um PDF de verdade (o manual do sistema, por exemplo):

```bash
  app 45-visualizador-pdf        macbook-previa "$(ls /usr/share/doc/*/*.pdf 2>/dev/null | head -1)"
```

## 4. docs/DECISOES.md

| Data | Decisão | Motivo |
|---|---|---|
| 2026-12-24 | PDF na Pré-Visualização (janela própria em PyQt5), Okular de reserva (NoDisplay) | No Mac, PDF e imagem abrem no Preview. O Okular não tem o visual nem a marcação/assinatura do Preview |
| 2026-12-24 | Desenho e anotações pelo Poppler (`python3-poppler-qt5`) | O mais leve e robusto: o mesmo motor do Okular, já instalado; dá texto com posição, busca, links, índice, formulários e grava anotações de forma incremental (o texto continua selecionável). PyMuPDF é AGPL e ~40 MB; `pdftoppm` por processo é lento para rolar |
| 2026-12-24 | Operações de página pelo pypdf (BSD, Python puro) | O Poppler-Qt5 não reordena nem apaga páginas. O pypdf gira, apaga, reordena, insere e exporta, preservando índice e AcroForm (testado) |
| 2026-12-24 | Só as páginas visíveis são desenhadas, numa thread, na resolução do zoom; cache de ~220 MB, teto de 12 MP por página | Fluido na HD 3000 com PDFs grandes; o Poppler libera o GIL ao desenhar |
| 2026-12-24 | Marcações são anotações de PDF padrão; caixa de texto sempre com letra preta | Outros leitores as veem e editam. O Poppler-Qt5 não expõe a cor da fonte do FreeText |
| 2026-12-24 | Imprimir pelo CUPS (`lp`) com o PDF gravado | Sem rasterizar: sai com a qualidade do PDF e as anotações; "Salvar como PDF" no diálogo grava uma cópia |

## 5. scripts/publicar/apps.py

Substituir a entrada `pomar-preview` por:

```python
    dict(repo='pomar-preview', nome='Pré-Visualização', en='Preview', pagina='pre-visualizacao',
         papel='Pré-Visualização', papel_en='Image and PDF viewer and editor',
         fontes=['previa'], bin='macbook-previa', imagens=['pre-visualizacao', 'pre-visualizacao-pdf'],
         resumo='Abre e ajusta imagens e PDFs: marcação, assinatura, formulários, busca e páginas para girar, reordenar e combinar.',
         resumo_en='Open and adjust images and PDFs: markup, signatures, forms, search, and pages to rotate, reorder and combine.',
         itens=['Imagens: miniaturas da pasta, zoom, girar, Cortar (⌘K), Ajustar Tamanho e Cor, exportar JPEG, PNG, HEIC, TIFF, WebP e AVIF',
                'PDF: vista contínua, uma ou duas páginas; miniaturas, índice, notas e marcadores na barra lateral',
                'Buscar (⌘F) com a lista de resultados; selecionar e copiar texto; links clicáveis',
                'Marcação (⇧⌘A): destacar, sublinhar, tachar, formas, setas, caixa de texto, notas e assinatura guardada',
                'Preenche formulários; as marcas viram anotações de PDF padrão e o texto continua selecionável',
                'Girar (⌘L/⌘R), apagar, reordenar arrastando miniaturas, inserir e combinar PDFs, exportar páginas e imprimir (⌘P)'],
         itens_en=['Images: folder thumbnails, zoom, rotate, Crop (⌘K), Adjust Size and Color, export JPEG, PNG, HEIC, TIFF, WebP and AVIF',
                   'PDF: continuous, single or two-page view; thumbnails, table of contents, notes and bookmarks in the sidebar',
                   'Find (⌘F) with a results list; select and copy text; clickable links',
                   'Markup (⇧⌘A): highlight, underline, strikethrough, shapes, arrows, text boxes, notes and a saved signature',
                   'Fills in forms; marks become standard PDF annotations and the text stays selectable',
                   'Rotate (⌘L/⌘R), delete, reorder by dragging thumbnails, insert and combine PDFs, export pages and print (⌘P)'],
         atalhos=[('⇧⌘A', 'marcação', 'markup'), ('⌘L / ⌘R', 'girar', 'rotate'), ('⌘F', 'buscar', 'find'),
                  ('⌘K', 'cortar (imagem)', 'crop (image)'), ('⌥⌘1–5', 'barra lateral', 'sidebar'),
                  ('⌘9 / ⌥⌘9', 'ajustar à página / à largura', 'fit page / fit width'),
                  ('⌘D', 'adicionar marcador', 'add bookmark'), ('⌘P', 'imprimir', 'print'),
                  ('⌘I', 'inspetor', 'inspector')]),
```

EQUIVALENCIAS (macOS → Pomar):

| pt | en |
|---|---|
| Pré-Visualização (PDF) → Pré-Visualização (`macbook-previa`), no lugar do Okular | Preview (PDF) → Pré-Visualização (`macbook-previa`), replacing Okular |
| Ferramentas ▸ Anotar / Mostrar Barra de Marcação (⇧⌘A) → as mesmas | Tools ▸ Annotate / Show Markup Toolbar (⇧⌘A) → the same |
| Ferramentas ▸ Anotar ▸ Assinatura → Assinar… (assinatura desenhada no trackpad, sem câmera nem iPhone) | Tools ▸ Annotate ▸ Signature → Assinar… (drawn on the trackpad, no camera or iPhone) |
| Editar ▸ Inserir ▸ Página de Arquivo / Página em Branco → os mesmos | Edit ▸ Insert ▸ Page from File / Blank Page → the same |
| Arquivo ▸ Exportar como PDF… → o mesmo | File ▸ Export as PDF… → the same |

Créditos para a página (pt/en): Poppler (GPL-2+), pypdf (BSD-3-Clause).

Capturas para a página: `docs/imagens/pre-visualizacao-pdf.png` — ver as capturas da VM no relatório.
