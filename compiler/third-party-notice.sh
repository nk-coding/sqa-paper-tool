#!/bin/sh
# Writes the image's third-party notice (infra/Dockerfile.compiler; docs/develop/licensing.md).
#
# The service's own code is Apache-2.0. The image also carries programs, fonts and TeX packages
# under their own licences, as separate works the service runs or TeX reads, unmodified. For the
# components under the GNU AGPL the notice names each one with its exact version and where its
# complete corresponding source is: Debian's snapshot archive, and the dated TeX Live snapshot the
# image was installed from. It is generated from what is installed, so it cannot miss one; the build
# fails if the notice comes out empty or without a source address for an entry.
#
# Usage: third-party-notice.sh <TeX Live repository URL> <output file>
set -eu
repo="$1"
out="$2"
tlpdb="$(kpsewhich -var-value SELFAUTOPARENT)/tlpkg/texlive.tlpdb"

debian_agpl() {
  for copyright in /usr/share/doc/*/copyright; do
    grep -qE '^License: *AGPL' "$copyright" || continue
    pkg="$(basename "$(dirname "$copyright")")"
    dpkg-query -W -f '${Package} ${Version} ${source:Package} ${source:Version}\n' "$pkg" 2>/dev/null || true
  done | sort -u
}

# name, revision, catalogue licence, whether the package has separate source files
tex_agpl() {
  awk '
    /^name /              { name = $2; rev = ""; lic = ""; src = 0 }
    /^revision /          { rev = $2 }
    /^catalogue-license / { lic = substr($0, 19) }
    /^srcfiles/           { src = 1 }
    /^$/                  { if (tolower(lic) ~ /agpl/) print name "|" rev "|" lic "|" src; name = "" }
    END                   { if (name != "" && tolower(lic) ~ /agpl/) print name "|" rev "|" lic "|" src }
  ' "$tlpdb" | sort
}

{
  echo "# Third-party software in the SQA Paper Tool compile image"
  echo
  echo "The compile service (compiler/ in the SQA Paper Tool repository) is licensed under the Apache"
  echo "License 2.0. This image also contains third-party programs, fonts and TeX packages under their"
  echo "own licences, used unmodified as separate works: Debian packages (licences in"
  echo "/usr/share/doc/<package>/copyright, sources at https://snapshot.debian.org/ by package and"
  echo "version, see \`dpkg -l\`) and TeX Live (licences in /usr/local/texlive/*/LICENSE.* and each"
  echo "package's catalogue licence in tlpkg/texlive.tlpdb, sources in $repo/archive/)."
  echo
  echo "## Components under the GNU Affero General Public License"
  echo
  echo "Each is unmodified. Its complete corresponding source is at the address given."
  echo
  echo "### Debian packages"
  echo
  echo "| Package | Version | Source |"
  echo "|---|---|---|"
  debian_agpl | while read -r pkg version src srcversion; do
    echo "| $pkg | $version | https://snapshot.debian.org/package/${src:-$pkg}/${srcversion:-$version}/ |"
  done
  echo
  echo "### TeX Live packages"
  echo
  echo "| Package | Revision | Catalogue licence | Source |"
  echo "|---|---|---|---|"
  tex_agpl | while IFS='|' read -r name rev lic src; do
    archive="$repo/archive/$name.tar.xz"
    [ "$src" = 1 ] && archive="$repo/archive/$name.source.tar.xz"
    echo "| $name | $rev | $lic | $archive |"
  done
} > "$out"

# Every listed component carries a source address, and the AGPL sections are not empty when the
# image holds AGPL components.
if debian_agpl | grep -q . || tex_agpl | grep -q .; then
  rows="$(grep -c '^| .*https://' "$out" || true)"
  test "$rows" -eq "$(( $(debian_agpl | grep -c . || true) + $(tex_agpl | grep -c . || true) ))"
fi
