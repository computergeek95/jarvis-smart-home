# Release validation

Automated checks compile Python, import the core and test certificate generation and CA reuse when OpenSSL is available. These do not connect to household devices. A skipped TLS test is not a pass.

Manual clean-install checklist (record platform and versions, not private addresses or identifiers):

- Create a fresh environment and pair a single Google TV.
- Start HTTPS and trust only the generated public CA on the client.
- Verify incorrect enrollment code and unauthenticated control requests are rejected.
- Verify trusted session survives restart, logout revokes it, and deletion of sessions.json revokes all sessions.
- Test navigation, playback, volume, native app launches, wake and Google TV Voice with explicit permission.
- Test TV Off on macOS and document alternatives elsewhere.
- Test Manager installation, start/stop/restart, quit, recovery, update and rollback using controlled releases.
- Confirm no runtime credentials, logs, personal data or private repository references enter the release.
- Verify clean publication history and remove temporary collaborators before public release.

## Manual validation — 2026-12-26

Owner-reported results on Apple Silicon macOS, iPhone Safari and Chromecast with Google TV HD:

- 5/5 initial installation checks passed: clone, Conda environment, automated tests, pairing, HTTPS startup.
- 14/14 mobile checks passed: HTTPS trust, login, navigation, Home/Back, playback, volume, mute, YouTube, Netflix, Google TV Voice, TV Off, TV On, session persistence after reopening Safari, logout/revocation.
- Optional macOS Manager installed and launched. Server lifecycle, updates, rollback, recovery and cleanup remain unverified.
- No physical validation on Linux, Windows or other TV models. Docker is outside release scope.
