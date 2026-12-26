# Security and privacy

Development snapshot; not independently security audited.

- Use only a trusted private LAN. Never forward port 8765 or expose it through a public tunnel.
- Generate a unique local CA per installation. Transfer only JARVIS-Root.cer to clients. Never share ca.key, server.key, pairing keys or enrollment codes.
- Trust the CA only on devices you control. Remove its trust when retiring the installation. The CA expires after one year; replace it and re-enroll client trust when necessary.
- Session tokens are stored as hashes locally and expire after 90 days. Logout revokes the current token. To revoke all sessions, stop the server, delete mobile/sessions.json in the state directory, and restart.
- Remote commands can interrupt playback and affect physical TV power. Green feedback indicates dispatch, not physical confirmation.
- TV Voice and the dedicated macOS TV Off command send audio to Google TV for Google voice processing. Core navigation does not require a cloud AI service.
- No automatic report upload is included. Keep runtime files and logs out of Git.
- Windows file permissions and cross-platform behavior require validation before release.
