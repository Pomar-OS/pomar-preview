# Pré-Visualização

Imagens (`previa.py`, o app de sempre) e **PDF** (`pdfprevia.py` + `pdfdoc.py`), como o Preview do macOS.
O executável é um só, `macbook-previa`: um PDF abre na sua própria janela de PDF; imagens, na janela de imagens.

## Arquivos

| Arquivo | O que é |
|---|---|
| `previa.py` | o app (imagens) e a porta de entrada para PDFs (`/usr/local/bin/macbook-previa`) |
| `pdfprevia.py` | a janela de PDF: vista, barra lateral, marcação, assinaturas, impressão |
| `pdfdoc.py` | o motor do PDF, sem janelas: abrir, desenhar, texto, busca, anotações, formulários, páginas, gravar |
| `instalar-pdf.sh` | instala a parte de PDF (root; `instalar-pdf.sh [usuário]`, `--remover`) e torna a Pré-Visualização o padrão para PDF |
| `teste_previa.py` / `teste_pdf.py` | testes sem tela (imagens: 17 casos; PDF: 20 casos, com PDFs gerados na hora) |

## PDF: o que faz

- Vista contínua, uma página ou duas páginas; zoom (⌘+ ⌘− ⌘0), Ajustar à Página (⌘9) e à Largura (⌥⌘9),
  ou ⌘ + rolagem.
- Só as páginas visíveis são desenhadas, numa linha de execução à parte, na resolução do zoom (com teto de 12
  megapixels por página e cache de ~220 MB); as miniaturas vêm depois.
- Barra lateral (⌥⌘1–5): Miniaturas, Índice, Destaques e Notas, Marcadores, e os resultados da busca.
- Buscar (⌘F): marca todas as ocorrências (sem diferenciar maiúsculas nem acentos) e lista com o trecho; ⌘G/⇧⌘G.
- Selecionar e copiar texto (ferramenta de texto); links internos e de internet clicáveis.
- Marcação (⇧⌘A): destacar, sublinhar, tachar, caneta, retângulo, oval, linha, seta, caixa de texto, nota e
  **assinatura** (desenhada com o trackpad ou o mouse em "Criar Assinatura" e guardada para as próximas vezes).
  Escolher, mover, apagar (⌫) e editar com clique duplo.
- Formulários simples: campos de texto, caixas de seleção e listas.
- Páginas: girar (⌘L/⌘R), apagar, reordenar arrastando as miniaturas, inserir de outro PDF ou em branco,
  **combinar** arrastando PDFs ou imagens para a barra lateral, arrastar miniaturas para fora (vira um PDF),
  Exportar Páginas Escolhidas…, Exportar como PDF…, Imprimir (⌘P, pelo CUPS).
- Desfazer/Refazer (⌘Z/⇧⌘Z) de tudo; grava ao fechar, como no Mac; o original fica guardado para Reverter.
- Marcadores (⌘D), Inspetor (⌘I), Apresentação (⇧⌘F), PDF com senha.

## Como as marcações são gravadas

Como anotações de PDF de verdade (Highlight, Underline, StrikeOut, Square, Circle, Line, Ink, FreeText, Text),
gravadas pelo Poppler de forma incremental: o texto do documento continua selecionável e outros leitores
(Okular, Chrome, Adobe) mostram e editam as marcas. Limites conhecidos:

- o texto das caixas de texto é sempre preto (o Poppler-Qt5 não deixa escolher a cor da fonte);
- itens do Índice que apontavam para páginas apagadas ficam sem destino;
- marcadores (⌘D) ficam no app (`~/.local/share/macbook-previa/marcadores.json`), não no PDF, como no Mac;
- assinaturas ficam em `~/.local/share/macbook-previa/assinaturas.json`;

## Motores (invisíveis)

- **Poppler** (`python3-poppler-qt5`, GPL-2+): desenho, texto, busca, links, índice, formulários e anotações.
  O mesmo motor do Okular, já instalado; libera o GIL ao desenhar, então a linha de execução à parte compensa.
  O PyMuPDF (AGPL, ~40 MB a mais) faria o mesmo; o `pdftoppm` por processo seria lento demais para rolar.
- **pypdf** (`python3-pypdf`, BSD, Python puro): girar, apagar, reordenar, inserir e exportar páginas,
  preservando índice e formulários.

## Testes

```bash
python3 teste_pdf.py [/usr/local/bin/macbook-previa]
SO=busca python3 teste_pdf.py
python3 teste_previa.py [/usr/local/bin/macbook-previa]
```
