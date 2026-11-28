#!/bin/sh
# Veröffentlicht die aktuelle Web-App auf GitHub Pages:
# https://liamrennekamp.github.io/Liams-Pizza-Run/
# Baut dist/ neu und schiebt es auf den Branch gh-pages (überschreibt ihn).
set -e
cd "$(dirname "$0")"
./build.sh
TMP=$(mktemp -d)
cp -R dist/. "$TMP"
touch "$TMP/.nojekyll"
NAME=$(git config user.name); MAIL=$(git config user.email)
cd "$TMP"
git init -q -b gh-pages
git add -A
git -c user.name="$NAME" -c user.email="$MAIL" commit -q -m "Pizza Run Web-App veröffentlichen"
git push -q -f https://github.com/liamrennekamp/Liams-Pizza-Run.git gh-pages
rm -rf "$TMP"
echo "Veröffentlicht – in 1–2 Minuten live: https://liamrennekamp.github.io/Liams-Pizza-Run/"
