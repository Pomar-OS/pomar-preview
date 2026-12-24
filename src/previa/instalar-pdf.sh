#!/usr/bin/env bash
# PDF na Pré-Visualização (como o Preview do macOS): o Okular fica instalado de reserva, fora da Colheita e da Dock.
# Idempotente. Roda depois de o 75-macos.sh instalar /usr/local/bin/macbook-previa.
#   /usr/local/share/pomar/previa/{pdfdoc,pdfprevia}.py       a janela de PDF e o motor
#   /usr/local/share/applications/org.kde.okular.desktop      cópia do Okular com NoDisplay=true
# Motores invisíveis (pacotes do Ubuntu): python3-poppler-qt5 (desenho, texto, busca, links, índice, formulários e
# anotações) e python3-pypdf (operações de página).
# Uso (root): instalar-pdf.sh [usuário] | instalar-pdf.sh --remover [usuário]
. "$(cd "$(dirname "$0")/../.." && pwd)/lib.sh"
E=$ARQ/previa
LIB=/usr/local/share/pomar/previa
APPS=/usr/local/share/applications
REMOVER=0
[ "${1:-}" = --remover ] && { REMOVER=1; shift; }
if [ -n "${1:-}" ]; then
  DESKTOP_USER=$1; UHOME=$(getent passwd "$DESKTOP_USER" | cut -d: -f6 || true)
  [ -n "$UHOME" ] || erro "usuário '$DESKTOP_USER' não existe"
fi
L=$UHOME/.config/plank/dock1/launchers
padrao(){ local app=$1 m; shift
  for m in "$@"; do como_user kwriteconfig5 --file mimeapps.list --group 'Default Applications' --key "$m" "$app" || true; done; }

if [ $REMOVER = 1 ]; then
  rm -rf "$LIB" "$APPS/org.kde.okular.desktop"
  padrao okularApplication_pdf.desktop application/pdf
  update-desktop-database -q "$APPS" || true
  echo "PDF da Pré-Visualização removido (o Okular volta a abrir PDF)."; exit 0
fi

dpkg -s python3-poppler-qt5 python3-pypdf >/dev/null 2>&1 || apt_i python3-poppler-qt5 python3-pypdf \
  || aviso "Pré-Visualização: sem python3-poppler-qt5/python3-pypdf, os PDFs continuam no Okular"
install -Dm644 "$E/pdfdoc.py" "$LIB/pdfdoc.py"
install -Dm644 "$E/pdfprevia.py" "$LIB/pdfprevia.py"
python3 -m py_compile "$LIB/pdfdoc.py" "$LIB/pdfprevia.py"
install -Dm644 "$E/macbook-previa.desktop" "$APPS/macbook-previa.desktop"     # agora com application/pdf

if python3 -c 'import popplerqt5, pypdf' 2>/dev/null; then
  # Okular de reserva: fora da Colheita e da Dock, sem deixar de existir (Abrir Com ▸ Okular continua)
  if [ -f /usr/share/applications/org.kde.okular.desktop ]; then
    grep -v '^NoDisplay=' /usr/share/applications/org.kde.okular.desktop \
      | sed '0,/^\[Desktop Entry\]/s//[Desktop Entry]\nNoDisplay=true/' > "$APPS/org.kde.okular.desktop"
  fi
  rm -f "$L"/*-org.kde.okular.dockitem 2>/dev/null || true
  padrao macbook-previa.desktop application/pdf
fi
update-desktop-database -q "$APPS" || true
echo "PDF na Pré-Visualização instalado."
