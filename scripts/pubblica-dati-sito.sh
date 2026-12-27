#!/usr/bin/env bash
# Pubblica l'export del sito nella Release «dati-sito» del repository (T3.7, D-127), da cui la build di Vercel lo scarica
# (web/scripts/scarica-dati.mjs). Si lancia dal Mac (prima pubblicazione) o dalla procedura notturna dopo l'export.
# Pacchetto: data/processed/site/ + open/manifest.json + open/LICENSE.txt (il resto del dataset aperto non serve alla build).
# Serve `gh` autenticato (sul runner: GH_TOKEN=${{ github.token }} con permesso contents: write).
# Uso: scripts/pubblica-dati-sito.sh [--dry-run]
set -euo pipefail
cd "$(dirname "$0")/.."
TAG="${PIC_DATI_TAG:-dati-sito}"
P=data/processed
test -f "$P/site/meta.json" || { echo "[dati] manca $P/site/meta.json: lanciare l'export"; exit 1; }
test -f "$P/open/manifest.json" || { echo "[dati] manca $P/open/manifest.json"; exit 1; }
OUT="$(mktemp -d)"
trap 'rm -rf "$OUT"' EXIT
COPYFILE_DISABLE=1 tar -czf "$OUT/dati-sito.tgz" -C "$P" site open/manifest.json open/LICENSE.txt
( cd "$OUT" && shasum -a 256 dati-sito.tgz > dati-sito.sha256 )
RUN=$(python3 -c "import json;print(json.load(open('$P/site/meta.json'))['run_controlli'])")
echo "[dati] pacchetto $(du -h "$OUT/dati-sito.tgz" | cut -f1), run_controlli $RUN"
if [ "${1:-}" = "--dry-run" ]; then exit 0; fi
if ! gh release view "$TAG" >/dev/null 2>&1; then
  gh release create "$TAG" --prerelease --latest=false --title "Export del sito (build)" \
    --notes "Pacchetto dell'export usato dalla build del sito (D-127). Sostituito a ogni pubblicazione dei dati: non è una versione del dataset."
fi
gh release upload "$TAG" "$OUT/dati-sito.tgz" "$OUT/dati-sito.sha256" --clobber
gh release edit "$TAG" --notes "Pacchetto dell'export usato dalla build del sito (D-127). Sostituito a ogni pubblicazione dei dati: non è una versione del dataset. Ultimo: run_controlli $RUN."
echo "[dati] pubblicato in $TAG"
