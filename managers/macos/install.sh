#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")/../.."
root="$(pwd)"
conda run -n jarvis-public pip install rumps==0.4.0
python_path="$(conda run -n jarvis-public python -c 'import sys; print(sys.executable)')"
export JARVIS_ROOT="$root" JARVIS_PYTHON="$python_path"
export JARVIS_HOST="${1:?Usage: bash managers/macos/install.sh YOUR_LAN_IPV4}"
"$python_path" - <<'PY'
import os,plistlib
from pathlib import Path
root=Path(os.environ["JARVIS_ROOT"])
state=Path.home()/".jarvis-smart-home/manager"
import ipaddress
host=ipaddress.IPv4Address(os.environ["JARVIS_HOST"])
if not any(host in ipaddress.ip_network(n) for n in ("10.0.0.0/8","172.16.0.0/12","192.168.0.0/16")): raise SystemExit("Private LAN IPv4 required")
state.mkdir(mode=0o700,parents=True,exist_ok=True)
(state/"host").write_text(str(host))
app=Path.home()/"Applications/JARVIS Standalone Manager.app/Contents"
(app/"MacOS").mkdir(parents=True,exist_ok=True)
import shlex
os.umask(0o077)
(app/"Resources").mkdir(exist_ok=True)
launcher=app/"Resources/launch.sh"
launcher.write_text("#!/bin/bash\ncd "+shlex.quote(str(root))+"\nexport PATH="+shlex.quote(str(Path(os.environ["JARVIS_PYTHON"]).parent))+":/usr/bin:/bin:/usr/sbin:/sbin\n"+shlex.join([os.environ["JARVIS_PYTHON"],str(root/"managers/macos/manager.py"),str(root)])+" >>"+shlex.quote(str(state/"manager.log"))+" 2>&1\nrc=$?\nif [ $rc -ne 0 ]; then /usr/bin/osascript -e 'display alert \"JARVIS Manager could not start\" message \"Startup diagnostics saved locally.\"'; fi\nexit $rc\n")
launcher.chmod(0o700)
(app/"Info.plist").write_bytes(plistlib.dumps({"CFBundleExecutable":"JARVIS","CFBundleInfoDictionaryVersion":"6.0","CFBundleVersion":"0.1","CFBundleShortVersionString":"0.1","CFBundleIdentifier":"local.jarvis.standalone.manager","CFBundleName":"JARVIS Manager","CFBundlePackageType":"APPL","LSUIElement":False,"CFBundleIconFile":"JARVIS.icns"}))
PY
# Finder launches a native executable; the shell launcher remains available for diagnostics.
app="$HOME/Applications/JARVIS Standalone Manager.app/Contents/MacOS"
tmp="$(mktemp -d)"
trap 'rm -rf "$tmp"' EXIT
cat > "$tmp/launcher.c" <<'C'
#include <mach-o/dyld.h>
#include <limits.h>
#include <stdint.h>
#include <string.h>
#include <unistd.h>
#include <stdio.h>
int main(void) {
    char path[PATH_MAX];
    uint32_t size=sizeof(path);
    if (_NSGetExecutablePath(path,&size)!=0) return 1;
    char *slash=strrchr(path,'/');
    if (!slash) return 1;
    *slash=0;
    char script[PATH_MAX];
    if (snprintf(script,sizeof(script),"%s/../Resources/launch.sh",path)>=sizeof(script)) return 1;
    execl("/bin/bash","bash",script,(char *)0);
    return 1;
}
C
/usr/bin/clang -Os "$tmp/launcher.c" -o "$tmp/JARVIS"
mv "$tmp/JARVIS" "$app/JARVIS"
chmod 700 "$app/JARVIS"
rm -f "$app/launch.sh"
# Generate a local vector-inspired icon using the native Cocoa drawing API.
"$python_path" - <<'PYICON'
import AppKit as A
from pathlib import Path
import subprocess,tempfile
with tempfile.TemporaryDirectory() as tmp:
    folder=Path(tmp)/"JARVIS.iconset"
    folder.mkdir()
    for n in (16,32,128,256,512):
        for scale in (1,2):
            size=n*scale
            image=A.NSImage.alloc().initWithSize_((size,size))
            image.lockFocus()
            A.NSColor.colorWithCalibratedRed_green_blue_alpha_(.035,.10,.16,1).setFill()
            A.NSBezierPath.bezierPathWithRoundedRect_xRadius_yRadius_(((0,0),(size,size)),size*.22,size*.22).fill()
            for radius,width,alpha in ((.36,.018,.5),(.27,.025,1),(.15,.035,1)):
                A.NSColor.colorWithCalibratedRed_green_blue_alpha_(.25,.88,1,alpha).setStroke()
                p=A.NSBezierPath.bezierPathWithOvalInRect_(((size*(.5-radius),size*(.5-radius)),(2*radius*size,2*radius*size)))
                p.setLineWidth_(max(1,size*width));p.stroke()
            image.unlockFocus()
            bitmap=A.NSBitmapImageRep.imageRepWithData_(image.TIFFRepresentation())
            data=bitmap.representationUsingType_properties_(A.NSBitmapImageFileTypePNG,{})
            data.writeToFile_atomically_(str(folder/f"icon_{n}x{n}{'@2x' if scale==2 else ''}.png"),True)
    subprocess.run(["/usr/bin/iconutil","-c","icns",str(folder),"-o",str(Path.home()/"Applications/JARVIS Standalone Manager.app/Contents/Resources/JARVIS.icns")],check=True)
PYICON
/usr/bin/codesign --force --sign - "$HOME/Applications/JARVIS Standalone Manager.app"
/usr/bin/codesign --verify --strict "$HOME/Applications/JARVIS Standalone Manager.app"
open "$HOME/Applications/JARVIS Standalone Manager.app"
echo "JARVIS Manager installed. To start at login, add it in System Settings > General > Login Items."
