"""Local menu bar supervisor. No household data is published."""
import os, sys, time, subprocess, threading, ssl, urllib.request, shutil, tempfile, signal
from pathlib import Path
import rumps
import AppKit as A
from Foundation import NSObject
import fcntl
import atexit
import re
import json

ROOT=Path(sys.argv[1]).resolve()
STATE=Path(os.environ.get("JARVIS_STATE_DIR",str(Path.home()/".jarvis-smart-home")))/"manager"
STATE.mkdir(mode=0o700,parents=True,exist_ok=True)
os.umask(0o077)
ENV=dict(os.environ,GIT_TERMINAL_PROMPT="0",GIT_SSH_COMMAND="ssh -o BatchMode=yes")
ENV["PATH"]=str(Path(sys.executable).parent)+":/usr/bin:/bin:/usr/sbin:/sbin:"+ENV.get("PATH","")
def git(*args):
    return subprocess.check_output(["/usr/bin/git","-C",str(ROOT),*args],env=ENV,stderr=subprocess.DEVNULL,timeout=30,text=True).strip()
def host():
    return str(__import__("ipaddress").IPv4Address((STATE/"host").read_text().strip()))
def healthy():
    try:
        ctx=ssl.create_default_context(cafile=str(STATE.parent/"mobile/ca.pem"))
        with urllib.request.urlopen("https://"+host()+":8765/",context=ctx,timeout=2) as r:
            return r.status==200 and b"JARVIS" in r.read(65536)
    except Exception:
        return False

class WindowActions(NSObject):
    def clicked_(self,sender):
        action=str(sender.identifier())
        if action=="quit": self.manager.quit(None)
        elif action=="open": self.manager.open_ui(None)
        else: self.manager.request(action)

class Manager(rumps.App):
    def __init__(self):
        super().__init__("JARVIS",quit_button=None)
        self.status=rumps.MenuItem("Server: Starting…")
        self.detail=rumps.MenuItem("Starting…")
        self.online=False
        self.checking=False
        self.auto=rumps.MenuItem("Automatic updates",callback=self.toggle)
        self.auto.state=0
        self.start_item=rumps.MenuItem("Start server",callback=lambda _:self.request("start"))
        self.stop_item=rumps.MenuItem("Stop server",callback=lambda _:self.request("stop"))
        self.restart_item=rumps.MenuItem("Restart server",callback=lambda _:self.request("restart"))
        self.menu=[self.status,self.detail,self.auto,None,rumps.MenuItem("Check for updates",callback=lambda _:self.request("update")),rumps.MenuItem("Open JARVIS",callback=self.open_ui),self.restart_item,self.start_item,self.stop_item,rumps.MenuItem("Clean up storage",callback=lambda _:self.request("cleanup")),rumps.MenuItem("View local logs",callback=lambda _:subprocess.Popen(["/usr/bin/open",str(STATE)])),None,rumps.MenuItem("Quit manager",callback=self.quit)]
        self.lock=threading.Lock()
        self.proc=None
        self.active=None
        self.failed=None
        saved=STATE/"active-release"
        if saved.exists():
            name=saved.read_text().strip()
            if re.fullmatch(r"release-[0-9a-f]{40}",name) and (STATE/name/"code/start.py").is_file(): self.active=STATE/name
        self.enabled=True
        self.message="Starting"
        self.storage_label="Storage not checked"
        self.last=0
        self.timer=rumps.Timer(self.tick,2)
        self.timer.start()
        self.window=None
        self.request("start")
    def build_window(self):
        A.NSApp.setActivationPolicy_(A.NSApplicationActivationPolicyRegular)
        self.window=A.NSWindow.alloc().initWithContentRect_styleMask_backing_defer_(((0,0),(440,410)),A.NSWindowStyleMaskTitled|A.NSWindowStyleMaskClosable|A.NSWindowStyleMaskMiniaturizable,A.NSBackingStoreBuffered,False)
        self.window.setTitle_("JARVIS Manager")
        self.window.setReleasedWhenClosed_(False)
        view=self.window.contentView()
        self.window_status=A.NSTextField.labelWithString_("Starting…")
        self.window_status.setFrame_(((24,340),(392,36)))
        self.window_status.setFont_(A.NSFont.boldSystemFontOfSize_(22))
        view.addSubview_(self.window_status)
        self.window_detail=A.NSTextField.labelWithString_("")
        self.window_detail.setFrame_(((24,302),(392,30)))
        view.addSubview_(self.window_detail)
        self.actions=WindowActions.alloc().init()
        self.actions.manager=self
        self.window_buttons={}
        for i,(action,label) in enumerate([("open","Open JARVIS"),("update","Check for updates"),("start","Start server"),("stop","Stop server"),("restart","Restart server"),("quit","Quit JARVIS"),("cleanup","Clean up storage")]):
            b=A.NSButton.alloc().initWithFrame_(((24+(i%2)*200,235-(i//2)*58),(192,44)))
            b.setTitle_(label);b.setIdentifier_(action);b.setBezelStyle_(A.NSBezelStyleRounded);b.setTarget_(self.actions);b.setAction_("clicked:")
            view.addSubview_(b);self.window_buttons[action]=b
        self.window.center();self.window.makeKeyAndOrderFront_(None)
        A.NSApp.activateIgnoringOtherApps_(True)
    def toggle(self,sender):
        sender.state=not sender.state
    def open_ui(self,_):
        try: subprocess.Popen(["/usr/bin/open","https://"+host()+":8765/"])
        except Exception: self.message="Network unavailable"
    def request(self,action):
        if not self.lock.acquire(False): return
        threading.Thread(target=self.work,args=(action,),daemon=True).start()
    def stop(self):
        if self.proc is not None:
            try:
                os.killpg(self.proc.pid,signal.SIGTERM)
                self.proc.wait(timeout=8)
            except ProcessLookupError: pass
            except subprocess.TimeoutExpired:
                os.killpg(self.proc.pid,signal.SIGKILL)
                self.proc.wait()
            self.proc=None
    def rotate_logs(self):
        for name in ("manager.log","server.log"):
            path=STATE/name
            if path.is_symlink() or not path.is_file() or path.stat().st_size<5*1024*1024: continue
            backup=STATE/(name+".1")
            if backup.is_symlink(): continue
            # Writers use append mode; retain only the last 5 MiB.
            with path.open("rb") as source:
                source.seek(-5*1024*1024,os.SEEK_END)
                data=source.read(5*1024*1024)
            backup.write_bytes(data)
            with path.open("r+b") as source: source.truncate(0)
    def storage(self):
        releases=[p for p in STATE.iterdir() if re.fullmatch(r"release-[0-9a-f]{40}",p.name) and p.is_dir() and not p.is_symlink()]
        size=sum(f.stat().st_size for p in releases for f in p.rglob("*") if f.is_file() and not f.is_symlink())
        return releases,size
    def cleanup(self):
        # Only prune after a managed, healthy launch; never touch external servers.
        if not self.active or not self.proc or self.proc.poll() is not None or not healthy():
            return
        releases,_=self.storage()
        journal=STATE/"working-releases.json"
        try:
            history=json.loads(journal.read_text()) if journal.exists() else []
            if not isinstance(history,list): history=[]
        except (ValueError,OSError): history=[]
        valid={p.name for p in releases}
        history=list(dict.fromkeys([self.active.name]+[n for n in history if isinstance(n,str) and n in valid]))[:3]
        # Legacy snapshots lack a verified history. Preserve two recent candidates on migration.
        for p in sorted(releases,key=lambda p:p.stat().st_mtime,reverse=True):
            if len(history)>=3: break
            if p.name not in history: history.append(p.name)
        tmp=STATE/"working-releases.tmp"
        tmp.write_text(json.dumps(history))
        tmp.replace(journal)
        for p in releases:
            if p.name not in history: shutil.rmtree(p)
        releases,size=self.storage()
        self.storage_label=f"{len(releases)} releases · {size/1048576:.1f} MB"
    def snapshot(self,sha):
        dest=STATE/("release-"+sha)
        if dest.exists(): return dest
        tmp=Path(tempfile.mkdtemp(dir=STATE))
        try:
            archive=subprocess.check_output(["/usr/bin/git","-C",str(ROOT),"archive",sha,"code"],env=ENV,timeout=30)
            subprocess.run(["/usr/bin/tar","-xf","-","-C",str(tmp)],input=archive,check=True,timeout=30)
            subprocess.run([sys.executable,"-m","compileall","-q",str(tmp/"code")],check=True,timeout=30)
            subprocess.run([sys.executable,"-c","import mobile"],cwd=tmp/"code",env=ENV,check=True,timeout=30)
            tmp.rename(dest)
            return dest
        finally:
            if tmp.exists(): shutil.rmtree(tmp)
    def launch(self,release):
        if healthy(): raise RuntimeError("Port already occupied")
        (STATE/"server.log").write_text("")
        with open(STATE/"server.log","a") as log:
            self.proc=subprocess.Popen([sys.executable,str(release/"code/start.py"),"--host",host()],cwd=release,env=ENV,stdout=log,stderr=log,start_new_session=True)
        for _ in range(120):
            if self.proc.poll() is not None:
                print("Server process exited:",self.proc.returncode,flush=True)
                break
            if healthy():
                self.active=release
                (STATE/"active-release").write_text(release.name)
                return
            time.sleep(.5)
        self.stop()
        raise RuntimeError("Startup failed")
    def work(self,action):
        try:
            self.rotate_logs()
            if action=="cleanup":
                self.cleanup();return
            if action=="stop":
                self.enabled=False;self.stop();self.message="Stopped";return
            if action=="update" and not self.enabled: return
            self.enabled=True
            if self.proc is None and healthy():
                self.message="Online; existing server not managed. Stop its original launcher first."
                return
            if action=="update":
                if git("branch","--show-current")!="main" or git("status","--porcelain"): raise RuntimeError("Clean main required")
                git("fetch","origin","main")
                sha=git("rev-parse","origin/main")
                if sha==self.failed: return
                git("merge-base","--is-ancestor","HEAD",sha)
                if self.active and self.active.name=="release-"+sha and self.proc and self.proc.poll() is None: return
            else:
                sha=git("rev-parse","HEAD") if self.active is None else self.active.name.removeprefix("release-")
            candidate=self.snapshot(sha)
            old=self.active
            self.stop()
            try: self.launch(candidate)
            except Exception:
                if old and old!=candidate:
                    self.failed=sha;self.launch(old);self.message="Update failed; rolled back";return
                raise
            self.message="Online"
            try: self.cleanup()
            except OSError as exc: print("Cleanup failed:",type(exc).__name__,flush=True)
        except Exception as exc:
            print("Manager startup failure:",type(exc).__name__,str(exc),flush=True)
            self.message="Update/start failed; see local logs"
        finally:
            self.last=time.monotonic()
            self.lock.release()
    def check_health(self):
        try: self.online=healthy()
        finally: self.checking=False
    def tick(self,_):
        if self.window is None: self.build_window()
        if not self.checking:
            self.checking=True
            threading.Thread(target=self.check_health,daemon=True).start()
        label="🟢 Online" if self.online else ("🟡 Starting / updating" if self.lock.locked() else "🔴 Offline")
        self.status.title="Server: "+label
        running=self.proc is not None and self.proc.poll() is None
        busy=self.lock.locked()
        self.start_item._menuitem.setHidden_(running or self.online or busy)
        self.stop_item._menuitem.setHidden_(False)
        self.restart_item._menuitem.setHidden_(False)
        self.stop_item.set_callback((lambda _:self.request("stop")) if running and not busy else None)
        self.restart_item.set_callback((lambda _:self.request("restart")) if running and not busy else None)
        self.detail.title="Online — external server" if self.online and not running else self.message
        self.window_status.setStringValue_(label)
        self.window_detail.setStringValue_(self.detail.title+" · "+self.storage_label)
        for action,b in self.window_buttons.items():
            b.setEnabled_(not busy and (running if action in ("stop","restart") else not (running or self.online) if action=="start" else self.online if action=="open" else True))
        self.title="JARVIS "+("🟢" if self.online else ("🟡" if self.lock.locked() else "🔴"))
        if self.enabled and not self.lock.locked() and time.monotonic()-self.last>60:
            if self.proc is None or self.proc.poll() is not None: self.request("start")
            elif self.auto.state: self.request("update")
    def quit(self,_):
        if self.lock.locked(): return
        self.enabled=False;self.stop();rumps.quit_application()

if __name__=="__main__":
    with open(STATE/"manager.lock","a") as singleton:
        try:
            fcntl.flock(singleton,fcntl.LOCK_EX|fcntl.LOCK_NB)
        except BlockingIOError:
            print("JARVIS Manager already running",flush=True)
            sys.exit(0)
        manager=Manager()
        atexit.register(manager.stop)
        awake=subprocess.Popen(["/usr/bin/caffeinate","-i","-w",str(os.getpid())])
        def shutdown(signum,frame):
            manager.enabled=False
            raise SystemExit(0)
        signal.signal(signal.SIGTERM,shutdown)
        signal.signal(signal.SIGINT,shutdown)
        try:
            manager.run()
        finally:
            manager.enabled=False
            manager.stop()
            awake.terminate()

