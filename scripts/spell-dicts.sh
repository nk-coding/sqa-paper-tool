#!/usr/bin/env bash
# Fetch the Hunspell dictionaries of the editor's spell check (en_US, de_DE_frami) for local
# development into the backend's first SPELL_DICT_DIRS folder (default DATA_DIR/hunspell, i.e.
# backend/data/hunspell with the dev .env), without root: the Debian packages
# the backend image installs are downloaded and unpacked. Dictionaries are GPL/LGPL data used only
# by the server; they are never sent to the browser. With --if-missing (scripts/dev.sh) it does
# nothing when both are already there.
set -euo pipefail
cd "$(dirname "$0")/../backend"
target="$(uv run --quiet python -c 'from sqa_papers.config import settings; print(settings.spell_dict_dirs[0])')"
mirror="https://deb.debian.org/debian/pool/main"
debs=(
  "s/scowl/hunspell-en-us_2020.12.07-4_all.deb"
  "libr/libreoffice-dictionaries/hunspell-de-de-frami_26.8.3.1-1_all.deb"
)
if [ "${1:-}" = "--if-missing" ] && [ -f "$target/en_US.dic" ] && [ -f "$target/de_DE_frami.dic" ]; then
  exit 0
fi
tmp="$(mktemp -d)"
trap 'rm -rf "$tmp"' EXIT
mkdir -p "$target"
for deb in "${debs[@]}"; do
  curl -fsSL -o "$tmp/pkg.deb" "$mirror/$deb"
  dpkg-deb -x "$tmp/pkg.deb" "$tmp/root"
done
cp -L "$tmp"/root/usr/share/hunspell/{en_US,de_DE_frami}.{aff,dic} "$target/"
echo "Dictionaries in $target:" && ls "$target"
