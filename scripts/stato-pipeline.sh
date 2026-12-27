#!/usr/bin/env bash
# Stato della procedura notturna (PIPE, D-127 (3), D-131): database DuckDB, cache delle fonti (data/raw), dataset aperto e
# file di QA che l'export rilegge, stato delle notti. Ogni notte viaggia nella cache di GitHub Actions; questo script ne fa
# la copia nella Release privata «stato-pipeline» (copia settimanale, e prima semina dal Mac) e la ripristina quando la
# cache di Actions non c'è (primo run, voce scaduta).
# ATTENZIONE (D-130 (a)): il pacchetto contiene dati Openpolis (cache di verifica e votazioni di D-27/D-61): la Release va
# tolta prima di rendere pubblico il repository (checklist S5-06, passo 2b).
#
# Uso: scripts/stato-pipeline.sh pubblica      # crea i pacchetti e li carica nella Release (serve gh con contents: write)
#      scripts/stato-pipeline.sh ripristina    # scarica, verifica lo sha256 ed estrae in data/
#      scripts/stato-pipeline.sh pacchetti DIR # solo i pacchetti in DIR (prova)
set -euo pipefail
cd "$(dirname "$0")/.."
TAG="${PIC_STATO_TAG:-stato-pipeline}"
DB=data/chimirappresenta.duckdb

pacchetti() {
  local out="$1"
  mkdir -p "$out"
  test -f "$DB" || { echo "[stato] manca $DB"; exit 1; }
  # database: copia coerente solo a pipeline ferma (nessun .wal aperto)
  test ! -f "$DB.wal" || { echo "[stato] $DB.wal presente: database in uso"; exit 1; }
  COPYFILE_DISABLE=1 tar -czf "$out/stato-db.tgz" "$DB"
  # cache delle fonti: niente dump estratti (si riscaricano), log, sonde e appunti
  COPYFILE_DISABLE=1 tar -czf "$out/stato-raw.tgz" --exclude 'data/raw/camera/dump' \
    data/raw/camera data/raw/senato data/raw/openpolis \
    $(ls -d data/processed/open data/processed/qa data/stato 2>/dev/null)
  ( cd "$out" && shasum -a 256 stato-db.tgz stato-raw.tgz > stato.sha256 )
  echo "[stato] pacchetti: $(du -h "$out/stato-db.tgz" | cut -f1) database, $(du -h "$out/stato-raw.tgz" | cut -f1) cache e QA"
}

case "${1:-}" in
  pacchetti)
    pacchetti "${2:?cartella}" ;;
  pubblica)
    OUT="$(mktemp -d)"; trap 'rm -rf "$OUT"' EXIT
    pacchetti "$OUT"
    if ! gh release view "$TAG" >/dev/null 2>&1; then
      gh release create "$TAG" --prerelease --latest=false --title "Stato della pipeline (privato)" \
        --notes "Copia dello stato della procedura notturna (D-127 (3), D-131). Contiene dati Openpolis: da togliere prima che il repository diventi pubblico (D-130)."
    fi
    gh release upload "$TAG" "$OUT/stato-db.tgz" "$OUT/stato-raw.tgz" "$OUT/stato.sha256" --clobber
    gh release edit "$TAG" --notes "Copia dello stato della procedura notturna (D-127 (3), D-131). Contiene dati Openpolis: da togliere prima che il repository diventi pubblico (D-130). Ultima copia: $(date -u +%Y-%m-%dT%H:%MZ)."
    echo "[stato] pubblicato in $TAG" ;;
  ripristina)
    OUT="$(mktemp -d)"; trap 'rm -rf "$OUT"' EXIT
    gh release download "$TAG" --dir "$OUT" --pattern 'stato-*.tgz' --pattern 'stato.sha256'
    ( cd "$OUT" && shasum -a 256 -c stato.sha256 )
    tar -xzf "$OUT/stato-db.tgz"
    tar -xzf "$OUT/stato-raw.tgz"
    echo "[stato] ripristinato da $TAG: $(du -sh "$DB" | cut -f1) database, $(du -sh data/raw | cut -f1) cache" ;;
  *)
    echo "uso: $0 pubblica|ripristina|pacchetti DIR"; exit 2 ;;
esac
