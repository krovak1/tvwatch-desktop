#!/usr/bin/env bash
# Sestaví online instalátor pro Windows (NSIS) z Linuxu: potřebuje makensis a python3-pip.
set -e
cd "$(dirname "$0")/.."
O=windows/online
rm -rf $O/stage $O/out; mkdir -p $O/stage/app $O/stage/lib $O/out
cp -r tvwatch $O/stage/app/tvwatch; cp run.py tvwatch.png tvwatch.ico $O/stage/app/
find $O/stage/app -name __pycache__ -prune -exec rm -rf {} +
python3 -m pip install --target $O/stage/lib --only-binary=:all: --platform win_amd64 --implementation cp --python-version 3.12 PyQt6 certifi --break-system-packages
(cd $O && makensis -V2 tvwatch-setup.nsi)
ls -la $O/out
