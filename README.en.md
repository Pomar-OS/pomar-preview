[🇧🇷 Português](README.md) · 🇺🇸 English

# Pomar Preview

Open and adjust images and PDFs: markup, signatures, forms, search, and pages to rotate, reorder and combine.

Part of **[Pomar OS](https://github.com/Pomar-OS/pomar-os)**, which brings the Mac way of working to any computer running Ubuntu 24.04, especially old Macs. Development happens in `pomar-os`; this repository is a copy synced on every release, for anyone who wants to study or reuse just this program. The interface is in Brazilian Portuguese (in Pomar OS this app is called **Pré-Visualização**).

![Preview](https://raw.githubusercontent.com/Pomar-OS/pomar-os/main/docs/imagens/pre-visualizacao.webp)

## What it does

- Images: folder thumbnails, zoom, rotate, Crop (⌘K), Adjust Size and Color, export JPEG, PNG, HEIC, TIFF, WebP and AVIF
- PDF: continuous, single or two-page view; thumbnails, table of contents, notes and bookmarks in the sidebar
- Find (⌘F) with a results list; select and copy text; clickable links
- Markup (⇧⌘A): highlight, underline, strikethrough, shapes, arrows, text boxes, notes and a saved signature
- Fills in forms; marks become standard PDF annotations and the text stays selectable
- Rotate (⌘L/⌘R), delete, reorder by dragging thumbnails, insert and combine PDFs, export pages and print (⌘P)

## Shortcuts

| Shortcut | What it does |
|---|---|
| ⇧⌘A | markup |
| ⌘L / ⌘R | rotate |
| ⌘F | find |
| ⌘K | crop (image) |
| ⌥⌘1–5 | sidebar |
| ⌘9 / ⌥⌘9 | fit page / fit width |
| ⌘D | add bookmark |
| ⌘P | print |
| ⌘I | inspector |

## Use

The easiest way is to install the whole of Pomar OS: see the [install guide](https://github.com/Pomar-OS/pomar-os/blob/main/docs/INSTALL.en.md).

To study or run just this program on Ubuntu 24.04 with KDE Plasma 5, the code is in `src/` (with `src/comum/`, the library shared by the apps). Dependencies for each app are listed in step `75-macos.sh` of pomar-os.

The names shown on screen come from the brand package (`src/comum/marca.py`).

## Tests

The `teste_*.py` files run headless (`QT_QPA_PLATFORM=offscreen`) with fake data and services.

## License and authors

GPL-3.0. Created by **Alan Grossi** and **Claude** (Anthropic), 2026.

