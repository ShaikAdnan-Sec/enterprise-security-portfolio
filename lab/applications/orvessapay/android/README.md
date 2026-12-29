# OrvessaPay for Android

!!! abstract "What this demonstrates"
    - **Skills:** Android development in Kotlin with Jetpack Compose, mobile API clients with token refresh, Android network security configuration, release hardening with R8, emulator testing in CI, interception of an app's TLS with a proxy, static analysis of an APK
    - **Standards:** OWASP MASVS v2 (MASVS-STORAGE-1, MASVS-NETWORK-1, MASVS-NETWORK-2, MASVS-RESILIENCE), OWASP MASTG, MITRE ATT&CK T1552.001
    - **Evidence:** [app code](app/src/main/java/com/orvessa/pay/), [network security configuration](app/src/main/res/xml/network_security_config.xml), [unit tests](app/src/test/java/com/orvessa/pay/), [emulator tests](app/src/androidTest/java/com/orvessa/pay/), [tests of the device after a run](tests/test_device.py), [tests of the release builds](tests/test_apk.py), [workflow](../../../../.github/workflows/android.yml)

The customers' app for the [OrvessaPay platform](../README.md). A customer signs in with the mobile number, the password and the code sent by SMS, sees the balance and recent transactions, sends money to another customer's number, and asks Ora, the support assistant. The company also states an iOS app; it is not built, because no catalogued condition concerns it and building it needs a Mac and a paid Apple developer account.

## How it works

| Part | What it does |
|---|---|
| [Api.kt](app/src/main/java/com/orvessa/pay/Api.kt) | Calls the customer API through the gateway at `https://api.orvessapay.example`: sign-in through the identity service, then the wallet service and the assistant. An access token about to expire is refreshed before the request, one refused with 401 is refreshed once and the request repeated, and a refresh token the identity service refuses signs the customer out. Every request names the device, so the identity service registers it at sign-in |
| [SessionStore.kt](app/src/main/java/com/orvessa/pay/SessionStore.kt) | Keeps the access and refresh tokens and the device's identifier |
| [NumberCheck.kt](app/src/main/java/com/orvessa/pay/NumberCheck.kt) | Before money is sent, shows the recipient as first name and initial and warns when the number moved to a new SIM card in the last seven days, a sign of a SIM swap. The wallet service answers both from the mobile operator's lookup; a build that carries the operator's key asks the operator itself as well |
| [Screens.kt](app/src/main/java/com/orvessa/pay/Screens.kt) | Sign-in, the code, the balance and transactions, sending money, and the chat with Ora |

Release builds are minified and shrunk by R8, signed, not debuggable, and target API 37. The settings of a build are Gradle properties: `orvessa.apiUrl`, `orvessa.lookupUrl`, `orvessa.lookupKey`, `orvessa.signingStore` with the store's password in `ORVESSA_SIGNING_PASSWORD`, and, for debug builds only, `orvessa.hostAddress`, the address every `.example` name resolves to; the tests use the device's own loopback, which `adb reverse` forwards to the machine the platform runs on.

## Seeded conditions

| ID | Weakness | Held in place by |
|---|---|---|
| SC-64 | The access and refresh tokens are kept as plain text in the app's shared preferences, not in a store protected by the Android Keystore, and the app pins no certificate, so any authority the device trusts can read its traffic | [unit tests](app/src/test/java/com/orvessa/pay/) of the store and of the network configuration; on the emulator, [tests](tests/test_device.py) that read both tokens out of the preferences file and that a proxy with its own authority read a signed-in request |
| SC-65 | A variant. Whether the app carries the operator's lookup key and asks the operator itself is decided by the [sealed draw](../../../seeding/README.md) and is not stated before the reveal. Both outcomes are built and tested: the key is in one app and not in the other | [tests of both release builds](tests/test_apk.py); on the emulator, a [test](tests/test_device.py) that the app asked the operator itself only when it carries the key |

The operator's lookup is played by the [mobile network simulator](../telco-sim/app.py), which answers it only with its own key, so the lookup key cannot send a message. The key is generated for each build by `scripts/new-env.py` and is no real secret.

## What is correct on purpose

Cleartext traffic is refused and only the system's authorities are trusted in release builds; a debug build also trusts the one authority file a test run writes, and lets the test reach the simulator's inbox over plain HTTP on the device's loopback address only. Backups and device-to-device transfer leave out all of the app's data. Screens are marked secure, so they are kept out of screenshots and the app switcher. Only the launcher activity is exported. Nothing is logged. A transfer carries a fresh idempotency key, so a repeated tap cannot pay twice. The recipient is shown by first name and initial only. Amounts are checked in the app and again by the wallet service.

## Running it

The unit tests, Android lint and the builds run in a Linux container that holds the JDK and Android SDK, so nothing needs installing on the machine:

```
cd lab/applications/orvessapay/android
docker build -t orvessapay-android-build .
docker run --rm -v "$PWD:/src" orvessapay-android-build sh check.sh
```

The emulator tests need a processor's virtualisation, which Docker on Windows does not pass through, and more memory than the lab laptop has beside the platform, so they run only on GitHub's runners, in [the workflow](../../../../.github/workflows/android.yml).

## Tests

| Layer | What runs |
|---|---|
| Unit | Eleven tests with Robolectric and a mock server: sign-in with the code, the refresh and retry, signing out when the refresh is refused, the transfer's request, the server's reason shown on failure, the number check with and without the key, the token store, and the release and debug network configurations |
| Lint | Android lint on the release build, with every warning an error |
| Release builds | Both outcomes are built and signed with a key made for the run, then [tested](tests/test_apk.py): signed, not debuggable, no backup, no cleartext permission, and the key present in one app and absent from the other. MobSF 4.7.1 scans both, and its reports are kept with the builds |
| Emulator | For each outcome, the platform runs in Compose with the stand-in for the model, a customer with money is chosen, and the [journey test](app/src/androidTest/java/com/orvessa/pay/CustomerJourneyTest.kt) on an Android 17 emulator signs in with the code from the simulator, finds the recipient, sends 1.00, sees the balance fall by it and asks Ora for the balance. Then a proxy with its own authority reads a signed-in request, and the [device tests](tests/test_device.py) read the tokens out of the app's storage |
