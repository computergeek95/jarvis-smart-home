# Optional macOS Manager

Development preview, not yet tested in the standalone edition. Requires macOS, Xcode Command Line Tools, Git, Conda and the jarvis-public environment. Complete pairing and standalone setup first, then stop the standalone server. Do not run two servers on the same address and port.

From a clean Git clone of the repository:

```sh
bash managers/macos/install.sh YOUR_LAN_IPV4
```

The installer creates JARVIS Standalone Manager.app in ~/Applications and installs rumps in the public Conda environment. It uses the default ~/.jarvis-smart-home state directory. Custom state paths are not supported by this installer. The app is locally ad-hoc signed, not notarized. The manager stores the supplied LAN address; rerun the installer if it changes.

The native window and menu bar offer start, stop, restart, open remote, local logs, storage cleanup and update checks. Automatic updates are off by default; enabling them trusts code from the clone's origin/main. Updates snapshot the code directory and attempt rollback if HTTPS startup fails. This is not a full functional rollback test or a signed release updater. The manager itself requires reinstalling for updates. Logs may contain enrollment codes; never share them. Add the app to Login Items only if desired. Quit the manager before uninstalling. The core can run without this app on any supported platform.

## Coexistence and uninstall

Do not run two JARVIS installations on the same host and port (8765). Separate installations can also interfere with browser authentication and Google TV pairing; the precise pairing mechanism has not been established. Quit the other installation before testing. To uninstall the optional standalone Manager, quit it and move `~/Applications/JARVIS Standalone Manager.app` to Trash. This leaves the clone, Conda environment and local state intact. Do not remove another installation's credentials or certificates.
