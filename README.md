# LOCK.IN

[Русский](README.ru.md) · [Download for Windows x64](https://github.com/shebenari/lock-in/releases/latest/download/Setup.exe) · [Report an issue](https://github.com/shebenari/lock-in/issues)

LOCK.IN checks your public IP, DNS resolver, and website availability on Windows. Use Direct to check the system route, including TUN if enabled. Use Proxy to check a local HTTP or mixed-port proxy such as Mihomo or Clash.

![LOCK.IN checking IP, DNS, and service availability with sample data](screenshot.png)

## Install

1. Download `Setup.exe` from the official GitHub release.
2. Run the installer and open LOCK.IN from the Start menu. Setup installs into your Windows user profile.
3. If prompted, install the [Microsoft Edge WebView2 Evergreen Runtime](https://go.microsoft.com/fwlink/p/?LinkId=2124703) and run Setup again.

Windows 10 or 11 x64 is required. The setup wizard and app support Russian and English. Choose your language in the app header. LOCK.IN remembers your choice across launches.

## Run a check

- Select **Direct** or **Proxy**, then choose **Start check**. In Proxy mode, enter your client's HTTP proxy port or choose **Auto** to look for one on localhost. The default port is `10809`. Mihomo or Clash may use `7897`.
- Use **Configure** to choose built-in services or add a custom domain. The table shows the HTTP response, latency, and availability. A response that requires authentication or a browser challenge does not confirm anonymous access.
- Open **Check history** to label and compare up to three runs. The last 50 complete checks are stored locally without automatically recording IP or DNS addresses.
- Open **Diagnostics and logs** to review connection details and recent log entries.

## Updates

Starting with 1.6, LOCK.IN checks the latest stable GitHub release at startup. When a newer version is available, LOCK.IN displays the release notes. Choose **Install update** to download `Setup.exe` and open the interactive wizard. LOCK.IN verifies the download size and SHA-256 against the GitHub release asset metadata before starting Setup.

To publish a compatible update, use a stable numeric tag such as `v1.6` and attach the installer as `Setup.exe`. Set the same version in `config.py` and `LOCK.IN.iss` before building. Publish the release with notes and verify that the [release asset metadata](https://docs.github.com/en/rest/releases/assets#get-a-release-asset) contains a SHA-256 digest.

## Send feedback

Include your Windows version, LOCK.IN version, Direct or Proxy mode, steps to reproduce the issue, and what you expected to happen. A screenshot is helpful when it shows the result or layout. Review screenshots and diagnostics for personal information before posting them publicly.

## Run from source

On Windows, install Python 3.10 or later and the WebView2 Runtime, then run:

```powershell
python -m pip install -r requirements.txt
python main.py
```

Run `build.bat` to build the app with PyInstaller. Compile `LOCK.IN.iss` with Inno Setup to create `dist\Setup.exe`.

LOCK.IN is available for personal, non-commercial use under its [license](LICENSE). See [third-party notices](THIRD-PARTY-NOTICES.txt) for bundled components.
