🇧🇷 Português · [🇺🇸 English](README.en.md)

# Pomar Pré-Visualização

Abre e ajusta imagens e PDFs: marcação, assinatura, formulários, busca e páginas para girar, reordenar e combinar.

Faz parte do **[Pomar OS](https://github.com/Pomar-OS/pomar-os)**, que dá o jeito do Mac a qualquer computador com Ubuntu 24.04, principalmente aos Macs antigos. O desenvolvimento acontece no `pomar-os`; este repositório é uma cópia sincronizada a cada versão, para quem quer estudar ou reaproveitar só este programa.

![Pré-Visualização](https://raw.githubusercontent.com/Pomar-OS/pomar-os/main/docs/imagens/pre-visualizacao.webp)

## O que faz

- Imagens: miniaturas da pasta, zoom, girar, Cortar (⌘K), Ajustar Tamanho e Cor, exportar JPEG, PNG, HEIC, TIFF, WebP e AVIF
- PDF: vista contínua, uma ou duas páginas; miniaturas, índice, notas e marcadores na barra lateral
- Buscar (⌘F) com a lista de resultados; selecionar e copiar texto; links clicáveis
- Marcação (⇧⌘A): destacar, sublinhar, tachar, formas, setas, caixa de texto, notas e assinatura guardada
- Preenche formulários; as marcas viram anotações de PDF padrão e o texto continua selecionável
- Girar (⌘L/⌘R), apagar, reordenar arrastando miniaturas, inserir e combinar PDFs, exportar páginas e imprimir (⌘P)

## Atalhos

| Atalho | O que faz |
|---|---|
| ⇧⌘A | marcação |
| ⌘L / ⌘R | girar |
| ⌘F | buscar |
| ⌘K | cortar (imagem) |
| ⌥⌘1–5 | barra lateral |
| ⌘9 / ⌥⌘9 | ajustar à página / à largura |
| ⌘D | adicionar marcador |
| ⌘P | imprimir |
| ⌘I | inspetor |

## Usar

O jeito mais simples é instalar o Pomar OS inteiro: veja o [guia de instalação](https://github.com/Pomar-OS/pomar-os/blob/main/docs/INSTALAR.md).

Para estudar ou rodar só este programa num Ubuntu 24.04 com KDE Plasma 5, o código está em `src/` (com `src/comum/`, a biblioteca comum dos apps). As dependências de cada app estão na etapa `75-macos.sh` do pomar-os.

Os nomes que aparecem na tela vêm do pacote de marca (`src/comum/marca.py`).

## Testes

Os arquivos `teste_*.py` rodam sem tela (`QT_QPA_PLATFORM=offscreen`), com dados e serviços falsos.

## Licença e autores

GPL-3.0. Criado por **Alan Grossi** e **Claude** (Anthropic), 2026.

