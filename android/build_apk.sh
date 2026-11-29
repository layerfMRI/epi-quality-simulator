#!/bin/bash
# Build an installable APK without Android Studio / Gradle.
# Downloads Android build-tools 34 + platform 34 into android/.sdk on first run (~200 MB),
# bundles ../index.html as the app's only asset and signs with a local keystore.
# Needs: Java 11+, curl, unzip, python3.  Output: android/build/epi-quality.apk
set -euo pipefail
cd "$(dirname "$0")"
SDK=.sdk; BT=$SDK/build-tools; PF=$SDK/platform; OUT=build
case "$(uname -s)" in Darwin) OS=macosx; BTZIP=build-tools_r34-macosx.zip;; *) OS=linux; BTZIP=build-tools_r34-linux.zip;; esac
URL=https://dl.google.com/android/repository
mkdir -p $SDK
if [ ! -x $BT/aapt2 ]; then
  curl -fL $URL/$BTZIP -o $SDK/bt.zip && unzip -q $SDK/bt.zip -d $SDK && mv $SDK/android-14 $BT && rm $SDK/bt.zip
fi
if [ ! -f $PF/android.jar ]; then
  curl -fL $URL/platform-34-ext7_r03.zip -o $SDK/pf.zip && unzip -q $SDK/pf.zip -d $SDK && mv $SDK/android-34 $PF && rm $SDK/pf.zip
fi
rm -rf $OUT && mkdir -p $OUT/classes $OUT/dex $OUT/assets
cp "${EPQ_PAGE:-../index.html}" $OUT/assets/index.html

# resources -> compiled flat files -> base APK with manifest
$BT/aapt2 compile --dir res -o $OUT/res.zip
$BT/aapt2 link -o $OUT/base.apk -I $PF/android.jar --manifest AndroidManifest.xml -A $OUT/assets $OUT/res.zip --auto-add-overlay
# code
javac -source 8 -target 8 -Xlint:-options -encoding UTF-8 -bootclasspath $PF/android.jar -d $OUT/classes $(find src -name '*.java')
$BT/d8 --release --min-api 24 --lib $PF/android.jar --output $OUT/dex $(find $OUT/classes -name '*.class')
(cd $OUT && cp base.apk unsigned.apk && cd dex && zip -q ../unsigned.apk classes.dex)
$BT/zipalign -f -p 4 $OUT/unsigned.apk $OUT/aligned.apk

# signing key: android/keystore.jks (kept out of git); created on first run
KS=keystore.jks; PASS=${EPQ_KS_PASS:-epiquality}
if [ ! -f $KS ]; then
  keytool -genkeypair -keystore $KS -storepass "$PASS" -keypass "$PASS" -alias epq -keyalg RSA -keysize 2048 \
    -validity 10000 -dname "CN=layerfMRI EPI Quality" >/dev/null
fi
$BT/apksigner sign --ks $KS --ks-pass pass:"$PASS" --key-pass pass:"$PASS" --ks-key-alias epq --out $OUT/epi-quality.apk $OUT/aligned.apk
$BT/apksigner verify --print-certs $OUT/epi-quality.apk | head -2
ls -la $OUT/epi-quality.apk
