# Code Signing & Verification Policy

AutoClip is a free, MIT-licensed desktop application maintained independently. Every public release is built transparently on GitHub Actions ([`Desktop Build`](../.github/workflows/desktop-build.yml)).

## Current Signing Status

| Platform | Status | First Launch |
|---|---|---|
| **macOS (Apple Silicon, `v1.7.3+`)** | **Signed & notarized** — signed with an Apple Developer ID Application certificate, Hardened Runtime enabled, notarized via `xcrun notarytool`, stapled, and verified with `spctl -a -vvv` | Drag **AutoClip Desktop** to `/Applications` and double-click to open directly (no `xattr` or Gatekeeper workaround needed) |
| **Windows (x64)** | **Unsigned** — official OSS code signing via SignPath Foundation is pending (tracked in [#119](https://github.com/zhouxiaoka/autoclip/issues/119)) | Windows Defender SmartScreen will show an "unidentified publisher" prompt: click **More info → Run anyway** |

---

## Platform Launch & Verification Notes

### macOS (Apple Silicon)

Starting in **v1.7.3**, both `AutoClip Desktop.app` and the `.dmg` installer are signed with an Apple Developer ID Application certificate with Hardened Runtime enabled, notarized via Apple's `xcrun notarytool`, stapled with the notarization ticket, and verified with `spctl -a -vvv`.

1. Open the `.dmg` and drag **AutoClip Desktop** into `/Applications`.
2. Double-click **AutoClip Desktop** to launch directly — Gatekeeper verifies the notarization automatically.

You can optionally verify the signature and notarization locally:

```bash
spctl -a -vvv -t exec "/Applications/AutoClip Desktop.app"
```

> **Older releases (`v1.7.2` and earlier) or unsigned development builds:** if macOS Gatekeeper blocks an unsigned build, upgrade to an official notarized `v1.7.3+` release or open **System Settings → Privacy & Security → Open Anyway**.

### Windows (x64)

Official OSS Authenticode signing via SignPath Foundation is still pending ([#119](https://github.com/zhouxiaoka/autoclip/issues/119)). When running `AutoClip Desktop_*_x64-setup.exe`, if **Windows Defender SmartScreen** appears:

1. Click **More info** (*更多信息*).
2. Click **Run anyway** (*仍要运行*).

---

## How to Verify Installer Integrity

Every official release is built exclusively from tagged commits on GitHub Actions ([`Desktop Build`](../.github/workflows/desktop-build.yml)) and ships with `build-provenance.json` containing the exact source commit SHA and SHA-256 hashes of every installer.

- **macOS / Linux:**
  ```bash
  shasum -a 256 "AutoClip Desktop_"*"_aarch64.dmg"
  ```
- **Windows (PowerShell):**
  ```powershell
  Get-FileHash "AutoClip Desktop_*_x64-setup.exe" -Algorithm SHA256
  ```

Compare the output against the SHA-256 listed in the corresponding [GitHub Release](https://github.com/zhouxiaoka/autoclip/releases/latest) assets.

---

## Network & Privacy Guarantee

AutoClip is **local-first**:

- Cutting, reframing, caption burning, and rendering run locally on your machine.
- Your videos are **never** uploaded to any AutoClip server.
- API keys are stored locally on your machine and sent only to the model provider endpoint you configure.
- Optional anonymous crash reports and usage analytics can be turned off at any time in **Settings**. See [Privacy Policy](PRIVACY.en.md).

---

## Summary (Signing Status & Installer Verification)

AutoClip is maintained for free by an independent developer. Every official installer is built publicly on GitHub Actions and ships with `build-provenance.json` (containing the source commit and SHA-256 checksums):

- **macOS (Apple Silicon, from `v1.7.3`)**: signed with an Apple Developer ID Application certificate, Hardened Runtime enabled, notarized by Apple via `xcrun notarytool`, ticket stapled, and verified with `spctl -a -vvv`. After downloading the `.dmg`, drag the app into **Applications** and double-click to open it. No `xattr` command or Gatekeeper workaround is needed.
- **Windows (x64)**: the open-source code signing certificate requested through SignPath Foundation is still in progress (see [#119](https://github.com/zhouxiaoka/autoclip/issues/119)). If the blue SmartScreen dialog appears during installation, click **More info → Run anyway**.
- **Privacy commitment**: clipping and rendering run entirely on your machine, and your videos and API keys are never uploaded. Optional anonymous analytics can be turned off at any time in Settings.
