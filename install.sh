#!/bin/bash
# Instala o "Capabilities PT" no Hermes Desktop (macOS).
# Uso:  curl -fsSL https://raw.githubusercontent.com/andrestpl/hermes-capabilities-pt/main/install.sh | bash
set -euo pipefail
REPO="https://raw.githubusercontent.com/andrestpl/hermes-capabilities-pt/main"
H="$HOME/.hermes"
[ -d "$H" ] || { echo "Não achei $H — instale o Hermes primeiro."; exit 1; }
command -v python3 >/dev/null || { echo "Preciso do python3."; exit 1; }
SRC=""
if [ -f "$(dirname "${BASH_SOURCE[0]:-$0}")/plugin/plugin.js" ] 2>/dev/null; then SRC="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"; fi
get() { # get <caminho-no-repo> <destino>
  mkdir -p "$(dirname "$2")"
  if [ -n "$SRC" ]; then cp "$SRC/$1" "$2"; else curl -fsSL "$REPO/$1" -o "$2"; fi
}
echo "→ Copiando o plugin…"
get plugin/plugin.js "$H/desktop-plugins/catalogo-pt/plugin.js"
echo "→ Copiando o gerador do catálogo…"
for f in shell.html build.py curated_pt.json; do get "catalogo-pt/$f" "$H/catalogo-pt/$f"; done
mkdir -p "$H/catalogo-pt/work"
# Cache de traduções já prontas (evita retraduzir tudo)
for f in tr_cache plugin_full_pt; do
  if get "catalogo-pt/seed/$f.json.gz" "/tmp/$f.json.gz" 2>/dev/null; then
    [ -f "$H/catalogo-pt/work/$f.json" ] || gunzip -c "/tmp/$f.json.gz" > "$H/catalogo-pt/work/$f.json"
    rm -f "/tmp/$f.json.gz"
  fi
done
echo "→ Gerando os dados (pode levar alguns minutos na 1ª vez)…"
python3 "$H/catalogo-pt/build.py" --budget 900 | tail -1
echo
echo "✅ Pronto! No Hermes Desktop aperte ⌘K e escolha \"Reload desktop plugins\"."
echo "   A página \"Capabilities PT\" aparece na barra lateral, abaixo de Capabilities."
