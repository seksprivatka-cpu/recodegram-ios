# RecodeGram iOS

This repository builds a **full, real Telegram-iOS client** branded as RecodeGram and
pointed at the RecodeGram MTProto server (`31.77.232.21:2398`).

It is not a web wrapper or a stub. The workflow clones the complete Telegram-iOS source
(about 1 GB including submodules), patches it with `patch.py`, and builds the whole app
with Bazel + Xcode 26.2 using the upstream fake-codesigning setup. The result is an
**unsigned IPA** that must be sideloaded (Sideloadly, AltStore, etc.) with your own Apple ID.

## What `patch.py` changes

- Replaces both hard-coded MTProto RSA public keys with RecodeGram's production key.
- Forces all datacenters 1-5 to `31.77.232.21:2398` (seed + hard override), so the app
  never talks to Telegram's datacenters.
- Sets the API credentials to the same values as the Android fork (`17349`).
- Renames the displayed app to **RecodeGram** (including localized display names).
- Keeps the bundled fake provisioning profile bundle id/team id so the build works.

## Building

Dispatch the `Build RecodeGram iOS IPA` workflow (`.github/workflows/build.yml`) on
`main`. It runs on `macos-26`, which ships Xcode 26.2, matching `versions.json`.

The IPA is uploaded as the `recodegram-ios-ipa` artifact.

## Installing

1. Download the artifact and unzip it to get `RecodeGram-afat-ios.ipa`.
2. Sideload with Sideloadly / AltStore / another sideloading tool using your Apple ID.
3. On the iPhone: **Settings → General → VPN & Device Management → trust your certificate**.
4. Open RecodeGram and log in with your RecodeGram account.

Because the IPA is unsigned, it must be re-signed by the sideloading tool and is subject
to the standard 7-day free-Apple-ID certificate expiry (re-sideload weekly, or use a paid
developer account for a year-long certificate).
