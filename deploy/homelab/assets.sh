#!/bin/sh
set -eu
cd /srv/web/y
version=$1
revision=$2
export LC_ALL=C
test -n "$version"
test -n "$revision"
# Distinct paths cover every relative import, including Shaka and language files.
name="th-$(printf '%s' "$revision" | cut -c1-20)"
mkdir "$name"
cp -R ./*.js ./lib ./lang "$name/"
sed -i -e "s|__V__|$version-$revision|g" \
    -e "s|import(\"/y/i18n.js\")|import(\"/y/$name/i18n.js\")|" \
    -e "s|import(\"/y/main.js?|import(\"/y/$name/main.js?|" ../index.html
sed -i "s|/y/performance.js|/y/$name/performance.js|g" ./server.html
sed -i "s|/y/i18n.js|/y/$name/i18n.js|g" ./auth.html ./server.html ./activate.html
grep -Fq "/y/$name/i18n.js" ../index.html
grep -Fq "/y/$name/main.js?" ../index.html
printf '%s\n' "$revision" > homelab-revision.txt
