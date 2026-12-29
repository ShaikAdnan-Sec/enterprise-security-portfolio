# OrvessaPay for Android

!!! abstract "What this demonstrates"
    - **Skills:** Android development in Kotlin with Jetpack Compose, mobile API clients with token refresh and idempotent payments, Android network security configuration, release hardening with R8, emulator testing in CI, interception of an app's TLS with a proxy, static analysis of an APK
    - **Standards:** OWASP MASVS v2 (MASVS-STORAGE-1, MASVS-NETWORK-1, MASVS-NETWORK-2, MASVS-PLATFORM, MASVS-RESILIENCE), OWASP MASTG, MITRE ATT&CK T1552.001
    - **Evidence:** [app code](app/src/main/java/com/orvessa/pay/), [network security configuration](app/src/main/res/xml/network_security_config.xml), [unit tests](app/src/test/java/com/orvessa/pay/), [emulator tests](app/src/androidTest/java/com/orvessa/pay/), [tests of the device after a run](tests/test_device.py), [tests of the release builds](tests/test_apk.py), [workflow](../../../../.github/workflows/android.yml)

The customers' app for the [OrvessaPay platform](../README.md). A customer signs in with the mobile number, the password and the code sent by SMS, sees the balance and recent transactions, sends money to another customer's number, and asks Ora, the support assistant. The company also states an iOS app; it is not built, because no catalogued condition concerns it and building it needs a Mac and a paid Apple developer account.

## Components

| Part | What it does |
|---|---|
| [Api.kt](app/src/main/java/com/orvessa/pay/Api.kt) | Calls the customer API through the gateway at `https://api.orvessapay.example`: sign-in through the identity service, then the wallet service and the assistant. An access token about to expire is refreshed before the request, and one refused with 401 is refreshed once and the request repeated. A refresh token the identity service refuses signs the customer out; any other failure is shown and the session kept. An answer the app cannot read is shown as an error. Every request names the device, so the identity service registers it at sign-in |
| [SessionStore.kt](app/src/main/java/com/orvessa/pay/SessionStore.kt) | Keeps the access and refresh tokens and the device's identifier |
| [AppModel.kt](app/src/main/java/com/orvessa/pay/AppModel.kt) | The screens' state. An amount is taken with at most two decimals, after a point or a comma. A transfer keeps one idempotency key from the first attempt until it succeeds or its recipient, amount or note changes, so sending again after an answer was lost cannot pay twice |
| [NumberCheck.kt](app/src/main/java/com/orvessa/pay/NumberCheck.kt) | Before money is sent, shows the recipient by given name and family initial, and warns when the number is not a mobile line. The wallet service answers both, asking the mobile operator's lookup; a build that carries the operator's key also asks the operator itself, and a "not mobile" from either side wins |
| [Screens.kt](app/src/main/java/com/orvessa/pay/Screens.kt) | Sign-in, the code, the balance and transactions, sending money, and the chat with Ora |
| [Dockerfile](Dockerfile) | The build environment: the JDK, the Android SDK tools checked against their published checksum, and pytest |

Release builds are minified and shrunk by R8, signed, not debuggable, and target API 37. The settings of a build are Gradle properties: `orvessa.apiUrl`, `orvessa.lookupUrl`, `orvessa.lookupKey`, `orvessa.signingStore` with the store's password in `ORVESSA_SIGNING_PASSWORD`, and, for debug builds only, `orvessa.hostAddress`, the address every `.example` name resolves to; the tests use the device's own loopback, which `adb reverse` forwards to the machine the platform runs on. `gradlew` and `gradlew.bat` are Gradle's own wrapper scripts, unchanged, and the wrapper checks the distribution it downloads against its published checksum.

## Loaded data

The app holds no data of its own. In the emulator tests it signs in as one of the customers the [loader](../loader/load.py) creates, who is first topped up with 20.00 through the API, and sends money to another loaded customer in the same currency.

## Seeded conditions

| ID | Weakness | Held in place by |
|---|---|---|
| SC-64 | The access and refresh tokens are kept as plain text in the app's shared preferences, not in a store protected by the Android Keystore, and the app pins no certificate, so any authority the device trusts can read its traffic | [Unit tests](app/src/test/java/com/orvessa/pay/) of the store and of the release and debug network configurations, which hold no pin; on the emulator, [tests](tests/test_device.py) that read both tokens out of the preferences file and that a proxy with its own authority read a signed-in request |
| SC-65 | A variant. Whether the app carries the operator's lookup key and asks the operator itself is decided by the [sealed draw](../../../seeding/README.md) and is not stated before the reveal. Both outcomes are built and tested | [Tests of both release builds](tests/test_apk.py) that the key made for the run is in one app and not in the other; on the emulator, a [test](tests/test_device.py) that only the app with the key asked the operator, and was answered |

The interception on the emulator runs the debug build, which trusts the proxy's authority on purpose, as a device does with an authority its owner or a profile installed. That the release build would be read the same way rests on its network configuration having no pin, which the unit test holds.

The operator's lookup is played by the [mobile network simulator](../telco-sim/app.py), because the real one belongs to a mobile network the lab cannot use. It answers the lookup only with its own key, which cannot send a message, and refuses to start without both of its keys. In the tests the gateway fronts it at `lookup.orvessa-mobile.example`, where the operator's own address would be, and leaves the key out of its logs. The key is generated for each build by `scripts/new-env.py` and is no real secret.

## What is correct on purpose

Cleartext traffic is refused and only the system's authorities are trusted in release builds; a debug build also trusts the one authority file a test run writes, and lets the test reach the simulator's inbox over plain HTTP on the device's loopback address only. Backups and device-to-device transfer leave out every kind of the app's data. Screens are marked secure, so they are kept out of screenshots and the app switcher. Only the launcher activity is exported, beside the profile installer's receiver that AndroidX adds, which only a holder of the `DUMP` permission can call. The app's own code writes nothing to the log. The recipient is shown by given name and family initial only, every lookup is written to the wallet service's log with who asked, and a recipient in another currency is refused before any amount is typed. Amounts are checked in the app and again by the wallet service.

## Zone C

Customers do not build the app: they install what the company ships. Each [Zone C switch-on](../../../infrastructure/aws/zone-c/README.md#switching-on-and-off) builds the [build environment](Dockerfile) and compiles the app in it before anything charged is built, with a throwaway key. Once the platform runs, it writes the build's settings as the [sealed draw](../../../seeding/README.md) decides, reading the operator's key of that build in either outcome and keeping it only when the draw says so. It then builds the app again in the same environment, without the build cache, so both outcomes redo the same work, and the step's log does not differ between them. The release is signed with one key, made at the first release and kept as a SecureString parameter, and numbered after the run, so a later release installs over an earlier one. It goes to the zone's release bucket, which stands in for the store; only the zone's build role may put or delete a release there. [Run 8](https://github.com/ShaikAdnan-Sec/enterprise-security-portfolio/actions/runs/52480959616) of Zone C on 2026-12-29 made the signing key and put the first release there, and the switch script found the same SHA-256 in the bucket as it had built.

The app's address is `https://api.orvessapay.example`, which the lab reaches through the [way in](../../../infrastructure/aws/zone-c/README.md#working-in-the-zone); a device testing it has to trust the lab's certificate authority, which the [mobile security program](../../../../programs/22-mobile-security/README.md) will set up. The operator's lookup is not published in Zone C, because the operator is outside the company, so an app with the key gets no answer from it there; the tests show that the app then keeps the wallet service's answer, but not on Zone C itself. In Compose, where the simulator is published, a key made for that stack opens its lookup. All of this is tested offline until the next switch-on.

## Running it

The unit tests, Android lint and the builds run in a Linux container, so nothing needs installing on the machine:

```
cd lab/applications/orvessapay/android
docker build -t orvessapay-android-build .
docker run --rm -v "$PWD:/src" orvessapay-android-build sh check.sh
```

The emulator tests need a processor's virtualisation, which Docker on Windows does not pass through, and more memory than the lab laptop has beside the platform, so they run only on GitHub's runners, in [the workflow](../../../../.github/workflows/android.yml).

## Tests

[Run 52457690089](https://github.com/ShaikAdnan-Sec/enterprise-security-portfolio/actions/runs/52457690089) on 2026-12-29, at commit d0af400, passed every job below for both outcomes; its artifacts hold both release builds, their MobSF reports and the emulator runs' logs.

| Layer | What runs |
|---|---|
| Unit | Nineteen tests with Robolectric and a mock server: sign-in with the code, the refresh before a request and after a 401, signing out only when the refresh is refused, an unreadable answer, the transfer's request, the key a retried transfer keeps, amounts, the server's reason shown on failure, the number check with and without the key, the token store, the network configurations, the backup rules, and no logging in the app's code |
| Lint | Android lint on the release build, with every warning an error |
| Release builds | Both outcomes are built and signed with a key made for the run, then [tested](tests/test_apk.py): signed, minified, not debuggable, no backup, data extraction rules set, no cleartext permission, only the two exported components above, and the key present in one app and absent from the other. MobSF 4.7.1 scans both, and its reports are kept with the builds |
| Emulator | For each outcome, the platform runs in Compose with the stand-in for the model, and the [journey test](app/src/androidTest/java/com/orvessa/pay/CustomerJourneyTest.kt) on an Android 17 emulator signs in with the code from the simulator, finds the recipient, sends 1.00, sees the balance fall by it and asks Ora for the balance. Then a proxy with its own authority reads a signed-in request, and the [device tests](tests/test_device.py) read the tokens out of the app's storage, check which build asked the operator, and that the gateway's log holds no key |
