#!/bin/sh
set -eu
cd "$(dirname "$0")"
raw=app/src/debug/res/raw
if [ ! -f "$raw/test_authority.pem" ]; then
  mkdir -p "$raw"
  keytool -genkeypair -alias test -keyalg EC -dname CN=test -validity 1 -storetype PKCS12 -keystore /tmp/test.p12 -storepass changeit -noprompt
  keytool -exportcert -rfc -alias test -keystore /tmp/test.p12 -storepass changeit > "$raw/test_authority.pem"
fi
sh gradlew --no-daemon --console=plain testDebugUnitTest lintRelease assembleRelease assembleDebug assembleDebugAndroidTest "$@"
