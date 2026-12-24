🇧🇷 Português · [🇺🇸 English](README.en.md)

# Pomar Pré-Visualização

Abre e ajusta imagens: miniaturas da pasta, zoom, girar, cortar, marcação, ajustar cor e tamanho e exportar.

Faz parte do **[Pomar OS](https://github.com/Pomar-OS/pomar-os)**, que dá o jeito do Mac a qualquer computador com Ubuntu 24.04, principalmente aos Macs antigos. O desenvolvimento acontece no `pomar-os`; este repositório é uma cópia sincronizada a cada versão, para quem quer estudar ou reaproveitar só este programa.

![Pré-Visualização](https://raw.githubusercontent.com/Pomar-OS/pomar-os/main/docs/imagens/pre-visualizacao.webp)

## O que faz

- Barra lateral com as imagens da pasta; ← e → trocam
- Zoom com ⌘+ ⌘− ⌘0 ⌘9, pinça de dois dedos ou clique duplo
- Girar, espelhar, selecionar e Cortar (⌘K), Ajustar Tamanho e Ajustar Cor
- Marcação (⇧⌘A): caneta, formas, setas e texto
- Grava ao trocar de imagem, como no Mac; o original fica guardado para Reverter
- Exporta JPEG, PNG, HEIC, TIFF, WebP e AVIF; Apresentação de Slides (⇧⌘F)

## Atalhos

| Atalho | O que faz |
|---|---|
| ⌘K | cortar |
| ⇧⌘A | marcação |
| ⌘L / ⌘R | girar |
| ⌘I | inspetor |

## Usar

O jeito mais simples é instalar o Pomar OS inteiro: veja o [guia de instalação](https://github.com/Pomar-OS/pomar-os/blob/main/docs/INSTALAR.md).

Para estudar ou rodar só este programa num Ubuntu 24.04 com KDE Plasma 5, o código está em `src/` (com `src/comum/`, a biblioteca comum dos apps). As dependências de cada app estão na etapa `75-macos.sh` do pomar-os.

Os nomes que aparecem na tela vêm do pacote de marca (`src/comum/marca.py`).

## Testes

Os arquivos `teste_*.py` rodam sem tela (`QT_QPA_PLATFORM=offscreen`), com dados e serviços falsos.

## Licença e autores

GPL-3.0. Criado por **Alan Grossi** e **Claude** (Anthropic), 2026.

