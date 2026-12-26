import argparse
import asyncio
import getpass
import json
import logging
import os
import re
from datetime import datetime, timezone
from pathlib import Path

logging.disable(logging.CRITICAL)

def discover():
    import socket
    import time
    from zeroconf import Zeroconf, ServiceBrowser, ServiceListener
    service = "_androidtvremote2._tcp.local."
    class Listener(ServiceListener):
        def __init__(self):
            self.hosts = {}
        def add_service(self, zc, kind, name):
            self.update_service(zc, kind, name)
        def update_service(self, zc, kind, name):
            info = zc.get_service_info(kind, name, timeout=2000)
            if info:
                self.hosts[name] = [socket.inet_ntoa(a) for a in info.addresses if len(a) == 4]
        def remove_service(self, zc, kind, name):
            self.hosts.pop(name, None)
    listener = Listener()
    zc = Zeroconf()
    browser = ServiceBrowser(zc, service, listener)
    try:
        time.sleep(12)
    finally:
        browser.cancel()
        zc.close()
    hosts = sorted({h for addresses in listener.hosts.values() for h in addresses})
    return hosts

async def run(allow_pair):
    r = {"schema": 1, "utc": datetime.now(timezone.utc).isoformat(),
         "status": "not_started", "pairing_completed": False,
         "authenticated": False, "power_state_available": False,
         "volume_state_available": False, "remote_hosts_discovered": 0}
    remote = None
    stage = "discovery"
    try:
        from androidtvremote2 import AndroidTVRemote, InvalidAuth
        hosts = await asyncio.to_thread(discover)
        r["remote_hosts_discovered"] = len(hosts)
        if len(hosts) != 1:
            r["status"] = "no_remote_found" if not hosts else "multiple_remotes_found"
            return r
        host = hosts[0]
        if allow_pair:
            print("One Android TV Remote endpoint found. Confirm your Chromecast is the only Android TV device on this network.", flush=True)
            if (await asyncio.to_thread(input, "Type PAIR to continue: ")).strip() != "PAIR":
                r["status"] = "cancelled"
                return r
        stage = "credentials"
        os.umask(0o077)
        folder = Path(os.environ.get("JARVIS_STATE_DIR", str(Path.home()/".jarvis-smart-home"))) / "androidtv"
        folder.mkdir(parents=True, exist_ok=True, mode=0o700)
        folder.chmod(0o700)
        cert, key = folder / "cert.pem", folder / "key.pem"
        remote = AndroidTVRemote("Project JARVIS", str(cert), str(key), host)
        generated = await asyncio.wait_for(remote.async_generate_cert_if_missing(), 30)
        for p in (cert, key):
            p.chmod(0o600)
        needs_pair = generated
        if not generated:
            stage = "connect"
            try:
                await asyncio.wait_for(remote.async_connect(), 20)
            except InvalidAuth:
                needs_pair = True
        if needs_pair:
            if not allow_pair:
                r["status"] = "pairing_required"
                return r
            stage = "pairing_start"
            await asyncio.wait_for(remote.async_start_pairing(), 20)
            print("Look at the television for the six-character pairing code.", flush=True)
            stage = "pairing_code"
            code = (await asyncio.to_thread(getpass.getpass, "Enter TV pairing code (hidden): ")).strip().upper()
            if not re.fullmatch(r"[0-9A-F]{6}", code):
                r["status"] = "invalid_code_format"
                return r
            await asyncio.wait_for(remote.async_finish_pairing(code), 20)
            r["pairing_completed"] = True
            stage = "connect"
            await asyncio.wait_for(remote.async_connect(), 20)
        r["authenticated"] = True
        await asyncio.sleep(2)
        r["power_state_available"] = isinstance(remote.is_on, bool)
        r["volume_state_available"] = bool(remote.volume_info)
        r["status"] = "ok"
    except Exception as exc:
        r["status"] = stage + ("_timeout" if isinstance(exc, TimeoutError) else "_error")
    finally:
        if remote is not None:
            try:
                remote.disconnect()
            except Exception:
                pass
    return r

if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--allow-pair", action="store_true")
    args = parser.parse_args()
    report = asyncio.run(run(args.allow_pair))
    print(json.dumps(report, indent=2))
    raise SystemExit(0 if report["status"]=="ok" else 1)
