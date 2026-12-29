set -eu
for port in 8443 8090 8888; do adb reverse tcp:$port tcp:$port; done
adb install -r -g app/build/outputs/apk/debug/app-debug.apk
adb install -r app/build/outputs/apk/androidTest/debug/app-debug-androidTest.apk
quoted() {
  printf "'%s'" "$(printf '%s' "$1" | sed "s/'/'\\\\''/g")"
}
instrument() {
  result="$(adb shell am instrument -w -e class "com.orvessa.pay.$1" \
    -e phone "$(quoted "$CUSTOMER_PHONE")" -e password "$(quoted "$CUSTOMER_PASSWORD")" -e recipient "$(quoted "$RECIPIENT_PHONE")" \
    -e inbox http://127.0.0.1:8090 -e proxy 127.0.0.1:8888 \
    com.orvessa.pay.test/androidx.test.runner.AndroidJUnitRunner)"
  echo "$result"
  echo "$result" | grep -q "^OK (1 test)"
}
instrument CustomerJourneyTest
instrument InterceptionTest
(cd .. && docker compose logs --no-color gateway) > "$RUNNER_TEMP/gateway.log"
GATEWAY_LOG="$RUNNER_TEMP/gateway.log" python -m pytest -q -p no:cacheprovider tests/test_device.py
