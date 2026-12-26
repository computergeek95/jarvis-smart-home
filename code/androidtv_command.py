import argparse
import asyncio
import getpass
import json
import logging
import os
import re
import time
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

def activate_receiver(app_id, host):
    import time
    import pychromecast
    casts, browser = [], None
    try:
        casts, browser = pychromecast.get_chromecasts(timeout=10)
        targets = [c for c in casts if c.cast_info.host == host]
        if len(targets) != 1:
            return False
        cast = targets[0]
        cast.wait(timeout=10)
        cast.start_app(app_id)
        deadline = time.monotonic() + 20
        while time.monotonic() < deadline:
            if cast.status and cast.status.app_id == app_id:
                time.sleep(10)
                return True
            time.sleep(0.25)
        return False
    finally:
        if browser is not None:
            try:
                pychromecast.discovery.stop_discovery(browser)
            except Exception:
                pass
        for cast in casts:
            try:
                cast.disconnect(timeout=5)
            except Exception:
                pass
