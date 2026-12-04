#!/bin/sh
set -e
cd "$(dirname "$0")"
V=3.3
R=/tmp/tvwatch-deb
rm -rf $R
install -d $R/usr/share/tvwatch
cp -r tvwatch $R/usr/share/tvwatch/
find $R -name __pycache__ -prune -exec rm -rf {} +
install -Dm755 tvwatch.sh $R/usr/bin/tvwatch
install -Dm644 tvwatch.desktop $R/usr/share/applications/tvwatch.desktop
for s in 16 32 48 64 128 256 512; do
  install -Dm644 icons/$s.png $R/usr/share/icons/hicolor/${s}x${s}/apps/tvwatch.png
done
mkdir -p $R/DEBIAN
cat > $R/DEBIAN/control <<EOF
Package: tvwatch
Version: 3.3
Section: video
Priority: optional
Architecture: all
Depends: python3, python3-pyqt6, python3-pyqt6.qtmultimedia, python3-pyqt6.qtsvg, ffmpeg
Recommends: mesa-va-drivers, mpv
Maintainer: Marek Chromy <marek@localhost>
Description: IPTV prehravac s EPG a nahravanim
 PyQt6 IPTV prehravac: EPG, nahravani podle EPG na pozadi, H.265 pres AMD VAAPI,
 timeshift, tray.
EOF
dpkg-deb --root-owner-group -b $R tvwatch_${V}_all.deb
echo "Hotovo: tvwatch_${V}_all.deb"
