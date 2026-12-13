# Adobe Connect fix

**Adobe Reconnect** — a minimal Android app with the package name of the
**original** Adobe Connect mobile app — `air.com.adobe.connectpro` — that
forwards **every intent sent to it, unchanged**, to the **current** app —
`com.adobe.connect.android.mobile`.

Session links on Android still carry `&appPackage=air.com.adobe.connectpro`
(Chrome's "Open in Application" pins that package), so the link resolves to an
app that no longer exists or can no longer be installed. With this app
installed, those intents land here and are retargeted at the current Connect
app instead.

## What it does

`MainActivity` is a trampoline (`Theme.NoDisplay`, finishes immediately):

1. copies the incoming intent verbatim,
2. clears its own component (so it cannot bounce back),
3. sets the package to `com.adobe.connect.android.mobile`,
4. starts it — action, data, type, categories, extras and flags are untouched.

If the target cannot be started (Connect not installed, or it does not handle
that action), it opens Connect's main screen when installed, otherwise its
Play Store listing.

Intent filters catch what can be addressed to this package:

| Filter | Catches |
| --- | --- |
| `MAIN` + `LAUNCHER` | icon taps, `MAIN` addressed to this package |
| `VIEW` (`https`, `http`, `adobeconnect`, `connectpro`, `air.com.adobe.connectpro`) | meeting links and custom-scheme deep links |
| `SEND` (`text/plain`) | text shares addressed to this package |
| activity-alias `AppEntry` | explicit component intents to the Adobe AIR entry activity `air.com.adobe.connectpro.AppEntry` |

Notes:

- Only **activity** intents can be redirected — services and broadcast
  receivers of the old app cannot be emulated by a third-party app.
- The `VIEW` filter includes `BROWSABLE` because Chrome adds that category to
  every `intent://` URL it launches — a filter without it never matches
  (`NO_MATCH_CATEGORY`), which shows up as "no app found".
- The `VIEW` filters intentionally have no host restriction, because Connect
  servers are frequently hosted on custom domains. Trim the `<intent-filter>`
  entries in `app/src/main/AndroidManifest.xml` if you want the app to appear
  in fewer "Open with" / share sheets.
- The target app must be installed; otherwise the Play Store listing opens.

## Building

Requires JDK 17.

```sh
./gradlew assembleDebug assembleRelease
```

Outputs:

- `app/build/outputs/apk/debug/app-debug.apk`
- `app/build/outputs/apk/release/app-release.apk` (or `app-release-unsigned.apk`)

The APK is deliberately tiny: no dependencies, a single activity, vector-only
resources, and R8 minification + resource shrinking on release.

## GitHub Actions

[`.github/workflows/build.yml`](.github/workflows/build.yml) builds **both**
variants on every push and pull request, prints their sizes, and uploads them
as the `adobe-connect-fix-debug` and `adobe-connect-fix-release` artifacts.
Pushing a tag `v*` additionally attaches both APKs to a GitHub Release.

### Optional release signing

Provide these repository secrets and the release APK is signed; without them
it is built unsigned:

| Secret | Value |
| --- | --- |
| `RELEASE_KEYSTORE_BASE64` | base64 of the keystore (`base64 -w0 release.jks`) |
| `RELEASE_KEYSTORE_PASSWORD` | keystore password |
| `RELEASE_KEY_ALIAS` | key alias |
| `RELEASE_KEY_PASSWORD` | key password |

Create a keystore with:

```sh
keytool -genkeypair -v -keystore release.jks -alias connect \
  -keyalg RSA -keysize 2048 -validity 10000
```

## Try it

```sh
adb install -r app/build/outputs/apk/debug/app-debug.apk

# Reproduce exactly what Chrome sends (Chrome adds category BROWSABLE to
# every intent:// URL it launches, then pins the package):
#   intent://…#Intent;scheme=connectpro;package=air.com.adobe.connectpro;end
adb shell am start -a android.intent.action.VIEW \
  -c android.intent.category.BROWSABLE \
  -d "connectpro://swfUrl%3Dhttps%253A%252F%252Fexample.com" \
  -p air.com.adobe.connectpro

# Watch the redirect happen:
adb logcat -s AdobeReconnect
```

The current Adobe Connect app opens with that URL.
