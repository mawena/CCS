#!/bin/bash
# Construit l'APK release (non signé pour la diffusion : re-signé sur le VPS) sur Modal.
set -euo pipefail
export DEBIAN_FRONTEND=noninteractive
apt-get update -qq >/dev/null
apt-get install -y -qq openjdk-21-jdk-headless unzip curl >/dev/null
export ANDROID_HOME=/opt/sdk
if [ ! -x $ANDROID_HOME/cmdline-tools/latest/bin/sdkmanager ]; then
  mkdir -p $ANDROID_HOME/cmdline-tools
  curl -sSLo /tmp/clt.zip https://dl.google.com/android/repository/commandlinetools-linux-13114758_latest.zip
  unzip -q /tmp/clt.zip -d /tmp/clt && mv /tmp/clt/cmdline-tools $ANDROID_HOME/cmdline-tools/latest
fi
yes | $ANDROID_HOME/cmdline-tools/latest/bin/sdkmanager --licenses >/dev/null || true
$ANDROID_HOME/cmdline-tools/latest/bin/sdkmanager "platforms;android-36" "build-tools;36.0.0" >/dev/null
echo "sdk.dir=$ANDROID_HOME" > local.properties
./gradlew --no-daemon -q testReleaseUnitTest assembleRelease
ls -l app/build/outputs/apk/release/
