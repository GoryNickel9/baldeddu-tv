#!/bin/sh
set -eu
export LC_ALL=C
# Use the Android release number, independent of the server API version.
app_version=$(sed -n 's/^app\.version=//p' "$3" | tr -d '\r')
case "$app_version" in *[!0-9.]*|'') exit 1 ;; esac
printf '%s\n' "$app_version" | grep -Eq '^[0-9]+\.[0-9]+\.[0-9]+$'
printf 'export const APP_VERSION = "%s";\n' "$app_version" > app-version.js
version=$1
revision=$2
[ -n "$revision" ] || exit 0
test -n "$version"
# Distinct paths cover every relative import, including Shaka and language files.
name="th-$(printf '%s' "$revision" | cut -c1-20)"
mkdir "$name"
cp -R ./*.js ./lib ./lang "$name/"
sed -i -e "s|__V__|$version-$revision|g" \
    -e "s|rel=\"modulepreload\" href=\"/y/|rel=\"modulepreload\" href=\"/y/$name/|g" \
    -e "s|g.href=\"/y/lang/|g.href=\"/y/$name/lang/|g" \
    -e "s|import(\"/y/i18n.js\")|import(\"/y/$name/i18n.js\")|" \
    -e "s|import(\"/y/main.js?|import(\"/y/$name/main.js?|" ../index.html
sed -i "s|/y/performance.js|/y/$name/performance.js|g" ./server.html
sed -i "s|/y/i18n.js|/y/$name/i18n.js|g" ./auth.html ./server.html ./activate.html
grep -Fq "/y/$name/i18n.js" ../index.html
grep -Fq "/y/$name/main.js?" ../index.html
printf '%s\n' "$revision" > homelab-revision.txt
