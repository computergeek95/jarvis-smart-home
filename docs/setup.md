# Standalone installation (development preview)

Requirements: Python 3.11, FFmpeg, OpenSSL, a supported Google TV device and a trusted local network. Install Miniconda or Anaconda for the following commands. Platform compatibility is not yet verified.

From the repository root:

```sh
conda env create -f environment.yml
conda activate jarvis-public
python code/androidtv_pair.py --allow-pair
```

Confirm the single discovered TV and enter its on-screen pairing code. Multiple TV devices are not supported yet.

Find your server computer's private LAN IPv4 address in its network settings. Replace YOUR_LAN_IPV4 below with that address:

```sh
python code/start.py --host YOUR_LAN_IPV4
```

The launcher generates a local CA on first use and renews the IP-specific server certificate on each start. It then prints the HTTPS URL and enrollment code. Stop with Ctrl+C. Do not start multiple instances.

State defaults to ~/.jarvis-smart-home (under the user home on Windows); JARVIS_STATE_DIR overrides it. Transfer only mobile/JARVIS-Root.cer from that directory to your client device. On iOS, install the certificate profile and enable full trust in Settings > General > About > Certificate Trust Settings. On other clients follow their OS/browser CA trust instructions. Never bypass TLS warnings. Open the printed HTTPS URL on the same LAN, enter the enrollment code, and optionally add the page to the home screen. Never share private keys or forward the server port.

For troubleshooting, check that both devices are on the same non-isolated LAN, multicast discovery is permitted, and the firewall permits local TCP 8765. If the IP changes, restart with the new IP and revisit the new URL. If the CA expires, stop the server, back up and replace the CA files locally, then remove old client trust and install the new public CA. See [security](security.md).

TV Voice requires Google services and FFmpeg. Dedicated TV Off currently uses macOS speech synthesis; use TV Voice on other platforms. No clean-install or cross-platform tests have yet been completed.
