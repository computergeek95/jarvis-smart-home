"""Start standalone JARVIS without a graphical manager or Git."""
import argparse
import os
from pathlib import Path
import subprocess
import sys

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--host", required=True, help="Private LAN IPv4 address")
    args = parser.parse_args()
    code = Path(__file__).resolve().parent
    state = Path(os.environ.get("JARVIS_STATE_DIR", str(Path.home()/".jarvis-smart-home")))/"mobile"
    subprocess.run([sys.executable,str(code/"setup_tls.py"),"--host",args.host],check=True)
    raise SystemExit(subprocess.call([sys.executable,str(code/"mobile.py"),"--host",args.host,"--cert",str(state/"server.pem"),"--key",str(state/"server.key")]))

if __name__ == "__main__":
    main()
