#!/bin/sh
# Sestaví RPM balíček TV Watch. Spusť ve složce, kde leží tvwatch.spec, tvwatch.sh, tvwatch.desktop, icons/ a tvwatch/.
set -eu
cd "$(dirname "$0")"

for f in tvwatch.spec tvwatch.sh tvwatch.desktop icons tvwatch; do
    [ -e "$f" ] || { echo "CHYBA: chybí '$f' (spouštíš skript ze správné složky?)" >&2; exit 1; }
done

if ! command -v rpmbuild >/dev/null 2>&1; then
    if command -v dnf >/dev/null 2>&1; then
        sudo dnf install -y rpm-build
    else
        echo "CHYBA: rpmbuild není nainstalovaný (balíček rpm-build)." >&2; exit 1
    fi
fi

V=$(awk '/^Version:/ {print $2; exit}' tvwatch.spec)
[ -n "$V" ] || { echo "CHYBA: ve specu chybí Version" >&2; exit 1; }

TOP="$HOME/rpmbuild"
STAGE=$(mktemp -d)
trap 'rm -rf "$STAGE"' EXIT

mkdir -p "$TOP/SOURCES" "$TOP/SPECS" "$STAGE/tvwatch-$V"
cp -r tvwatch tvwatch.sh tvwatch.desktop icons "$STAGE/tvwatch-$V/"
find "$STAGE" -name '__pycache__' -prune -exec rm -rf {} +
tar -C "$STAGE" -czf "$TOP/SOURCES/tvwatch-$V.tar.gz" "tvwatch-$V"
cp tvwatch.spec "$TOP/SPECS/tvwatch.spec"

rpmbuild -bb --define "_topdir $TOP" "$TOP/SPECS/tvwatch.spec"

RPM=$(ls -t "$TOP"/RPMS/noarch/tvwatch-"$V"-*.rpm | head -n 1)
echo
echo "Hotovo: $RPM"
echo "Instalace:  sudo dnf install \"$RPM\""
