"""Generate a local CA and IP-specific HTTPS certificate using OpenSSL."""
import argparse
import ipaddress
import os
import shutil
import subprocess
from pathlib import Path
import tempfile

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--host", required=True)
    args = parser.parse_args()
    address = ipaddress.IPv4Address(args.host)
    if not any(address in ipaddress.ip_network(net) for net in ("10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16")):
        parser.error("Use an RFC1918 private LAN IPv4 address")
    openssl = shutil.which("openssl")
    if not openssl:
        parser.error("OpenSSL must be installed and on PATH")
    os.umask(0o077)
    state = Path(os.environ.get("JARVIS_STATE_DIR", str(Path.home()/".jarvis-smart-home")))/"mobile"
    state.mkdir(parents=True, exist_ok=True, mode=0o700)
    def run(*args):
        subprocess.run([openssl, *map(str,args)], check=True)
    ca, key = state/"ca.pem", state/"ca.key"
    if ca.exists() != key.exists():
        parser.error("Incomplete CA; restore the missing file before continuing")
    with tempfile.TemporaryDirectory(dir=state) as folder:
        tmp = Path(folder)
        config = tmp/"openssl.cnf"
        config.write_text("[req]\ndistinguished_name=dn\n[dn]\n[ca]\nbasicConstraints=critical,CA:TRUE\nkeyUsage=critical,keyCertSign,cRLSign\nsubjectKeyIdentifier=hash\n[server]\nbasicConstraints=critical,CA:FALSE\nkeyUsage=critical,digitalSignature,keyEncipherment\nextendedKeyUsage=serverAuth\nsubjectAltName=IP:"+str(address)+"\n")
        if not ca.exists():
            run("req","-x509","-newkey","rsa:3072","-nodes","-days","365","-sha256","-subj","/CN=JARVIS Local Root","-config",config,"-extensions","ca","-keyout",tmp/"ca.key","-out",tmp/"ca.pem")
            os.replace(tmp/"ca.key",key)
            os.replace(tmp/"ca.pem",ca)
        run("req","-new","-newkey","rsa:2048","-nodes","-subj","/CN=JARVIS","-config",config,"-keyout",tmp/"server.key","-out",tmp/"server.csr")
        run("x509","-req","-in",tmp/"server.csr","-CA",ca,"-CAkey",key,"-CAcreateserial","-days","30","-sha256","-extfile",config,"-extensions","server","-out",tmp/"server.pem")
        run("verify","-CAfile",ca,"-verify_ip",str(address),tmp/"server.pem")
        run("x509","-in",ca,"-outform","DER","-out",tmp/"JARVIS-Root.cer")
        for name in ("server.key","server.pem","JARVIS-Root.cer"):
            os.replace(tmp/name,state/name)
    print("Public trust certificate:",state/"JARVIS-Root.cer")
    print("Keep all private keys on this computer.")

if __name__ == "__main__":
    main()
