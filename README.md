# JARVIS Smart Home

Local-first Google TV remote with an authenticated HTTPS web interface. No GitHub account, ChatGPT, Codex or local AI model is needed at runtime.

**Status:** pre-release; native installation and mobile controls passed manual testing on Apple Silicon macOS, iPhone Safari and Chromecast with Google TV HD. Other platforms and models remain unverified.

## Quick start

See [installation and pairing](docs/setup.md) and [security and privacy](docs/security.md). The optional macOS Manager is available separately; the core starts directly from Python.

Google TV Voice uses Google services. Dedicated TV Off currently requires macOS; other platforms can use TV Voice. No runtime data is uploaded to GitHub.

## Mobile remote

<p align="center"><img src="docs/images/jarvis-mobile.webp" alt="JARVIS mobile remote with TV controls and voice search" width="300"></p>

Screenshot of the original working mobile interface. The standalone build uses the same interface; it has passed manual mobile integration testing.

## Optional macOS Manager

![Illustrative preview of the native JARVIS Manager layout](docs/images/manager-preview.svg)

*Illustrative preview, not a screenshot of the standalone build.*

The optional Manager provides a native window and menu bar controls for server supervision, updates and storage cleanup. See [macOS Manager installation](docs/macos-manager.md). The core does not require macOS or the Manager.

## Compatibility and license

See [test results and limitations](docs/testing.md). Docker is outside release scope. The optional macOS Manager installed and launched successfully; advanced lifecycle and update features remain unverified.

Licensed under [MIT](LICENSE). Third-party dependencies retain their own licenses.
