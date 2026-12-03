#!/bin/sh
cd "$(dirname "$0")"
command -v dpkg-deb >/dev/null && sh build-deb.sh
command -v rpmbuild >/dev/null && sh build-rpm.sh
