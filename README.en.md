[🇧🇷 Português](README.md) · 🇺🇸 English

# Pomar Preview

Open and adjust images: folder thumbnails, zoom, rotate, crop, markup, color and size adjustments and export.

Part of **[Pomar OS](https://github.com/Pomar-OS/pomar-os)**, which brings the Mac way of working to any computer running Ubuntu 24.04, especially old Macs. Development happens in `pomar-os`; this repository is a copy synced on every release, for anyone who wants to study or reuse just this program. The interface is in Brazilian Portuguese (in Pomar OS this app is called **Pré-Visualização**).

![Preview](https://raw.githubusercontent.com/Pomar-OS/pomar-os/main/docs/imagens/pre-visualizacao.webp)

## What it does

- Sidebar with the images in the folder; ← and → switch between them
- Zoom with ⌘+ ⌘− ⌘0 ⌘9, a two-finger pinch or a double click
- Rotate, flip, select and Crop (⌘K), Adjust Size and Adjust Color
- Markup (⇧⌘A): pen, shapes, arrows and text
- Saves when you move to another image, as on a Mac; the original is kept so you can Revert
- Exports JPEG, PNG, HEIC, TIFF, WebP and AVIF; Slideshow (⇧⌘F)

## Shortcuts

| Shortcut | What it does |
|---|---|
| ⌘K | crop |
| ⇧⌘A | markup |
| ⌘L / ⌘R | rotate |
| ⌘I | inspector |

## Use

The easiest way is to install the whole of Pomar OS: see the [install guide](https://github.com/Pomar-OS/pomar-os/blob/main/docs/INSTALL.en.md).

To study or run just this program on Ubuntu 24.04 with KDE Plasma 5, the code is in `src/` (with `src/comum/`, the library shared by the apps). Dependencies for each app are listed in step `75-macos.sh` of pomar-os.

The names shown on screen come from the brand package (`src/comum/marca.py`).

## Tests

The `teste_*.py` files run headless (`QT_QPA_PLATFORM=offscreen`) with fake data and services.

## License and authors

GPL-3.0. Created by **Alan Grossi** and **Claude** (Anthropic), 2026.

