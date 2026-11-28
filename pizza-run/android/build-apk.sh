#!/bin/sh
# Baut die Android-App (APK) ohne Gradle/Android Studio – nur mit dem Android SDK.
# Ergebnis: pizza-run/PizzaRun.apk (signiert, direkt auf Android-Handys installierbar).
#
# Voraussetzungen: JDK 17 unter ~/.jdks, Android SDK unter ~/Library/Android/sdk
# mit "build-tools;34.0.0" und "platforms;android-34".
set -e
cd "$(dirname "$0")"
APP=$(cd .. && pwd)

: "${JAVA_HOME:=$(ls -d "$HOME"/.jdks/jdk-17*/Contents/Home | head -1)}"
: "${ANDROID_HOME:=$HOME/Library/Android/sdk}"
export JAVA_HOME PATH="$JAVA_HOME/bin:$PATH"
BT="$ANDROID_HOME/build-tools/34.0.0"
JAR="$ANDROID_HOME/platforms/android-34/android.jar"
VERSION_CODE=${VERSION_CODE:-$(git -C "$APP" rev-list --count HEAD 2>/dev/null || echo 1)}
VERSION_NAME=${VERSION_NAME:-1.0.$VERSION_CODE}

# Signierschlüssel (außerhalb des Repos, damit er nicht geteilt wird).
# WICHTIG: Behalten! Updates der App lassen sich nur mit demselben Schlüssel installieren.
KEYDIR="$HOME/.android"
KEYSTORE="$KEYDIR/pizzarun-release.jks"
PASSFILE="$KEYDIR/pizzarun-release.pass"
mkdir -p "$KEYDIR"
if [ ! -f "$KEYSTORE" ]; then
  LC_ALL=C tr -dc 'A-Za-z0-9' </dev/urandom | head -c 24 > "$PASSFILE"
  chmod 600 "$PASSFILE"
  keytool -genkeypair -keystore "$KEYSTORE" -alias pizzarun -keyalg RSA -keysize 2048 \
    -validity 10000 -storepass "$(cat "$PASSFILE")" -dname "CN=Pizza Run" >/dev/null
  echo "Neuer Signierschlüssel: $KEYSTORE"
fi

# 1) Web-Spiel bauen
"$APP/build.sh"

B=build; rm -rf $B; mkdir -p $B/classes $B/assets/www
cp -R "$APP/dist/." $B/assets/www/
rm -f $B/assets/www/sw.js

# 2) Ressourcen + Manifest
"$BT/aapt2" compile --dir res -o $B/res.zip
"$BT/aapt2" link -o $B/unsigned.apk -I "$JAR" --manifest AndroidManifest.xml \
  --min-sdk-version 24 --target-sdk-version 34 \
  --version-code "$VERSION_CODE" --version-name "$VERSION_NAME" \
  -A $B/assets $B/res.zip

# 3) Java → Dalvik-Bytecode
javac -source 8 -target 8 -nowarn -Xlint:-options -bootclasspath "$JAR" -d $B/classes $(find src -name '*.java')
"$BT/d8" --release --min-api 24 --lib "$JAR" --output $B $(find $B/classes -name '*.class')
(cd $B && zip -q unsigned.apk classes.dex)

# 4) Ausrichten + signieren
"$BT/zipalign" -f -p 4 $B/unsigned.apk $B/aligned.apk
"$BT/apksigner" sign --ks "$KEYSTORE" --ks-pass "file:$PASSFILE" --out "$APP/PizzaRun.apk" $B/aligned.apk
"$BT/apksigner" verify "$APP/PizzaRun.apk"
echo "Fertig: $APP/PizzaRun.apk ($(du -h "$APP/PizzaRun.apk" | cut -f1)), Version $VERSION_NAME"
