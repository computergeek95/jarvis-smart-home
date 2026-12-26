"""Authenticated HTTPS mobile prototype."""
import ssl
import base64
import tempfile
import subprocess
import hashlib
import os
from http.cookies import SimpleCookie
import argparse
import ipaddress
import asyncio
import json
import secrets
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import re
from urllib.parse import urlencode

def search_request(message):
    patterns=(r"(?:search|find|look for|cerca|trova)\s+(?:on\s+|su\s+)?(youtube|netflix)\s+(?:for\s+|per\s+)?(.+)",r"(?:search(?: for)?|find|look for|cerca|trova)\s+(.+?)\s+(?:on|su)\s+(youtube|netflix)")
    for i,pattern in enumerate(patterns):
        match=re.fullmatch(pattern,message.strip(),re.IGNORECASE)
        if match:
            platform,query=match.groups() if i==0 else match.groups()[::-1]
            query=query.strip()
            if 0<len(query)<=200 and query.isprintable(): return platform.lower()+"_search",query
    return None
from androidtv_command import discover, activate_receiver
from androidtvremote2 import AndroidTVRemote

TOKEN = secrets.token_urlsafe(24)
SESSION_FILE = Path(os.environ.get("JARVIS_STATE_DIR", str(Path.home()/".jarvis-smart-home")))/"mobile/sessions.json"
SESSION_LOCK = threading.Lock()
SESSION_AGE = 90*86400
def digest(value):
    return hashlib.sha256(value.encode()).hexdigest()
def sessions():
    if not SESSION_FILE.exists():
        return {}
    return json.loads(SESSION_FILE.read_text())
def save_sessions(data):
    tmp = SESSION_FILE.with_suffix(".tmp")
    fd = os.open(tmp, os.O_WRONLY|os.O_CREAT|os.O_TRUNC, 0o600)
    with os.fdopen(fd,"w") as f:
        json.dump(data,f)
    os.replace(tmp,SESSION_FILE)
def cookie_token(handler):
    try:
        c=SimpleCookie(handler.headers.get("Cookie",""))
        return c["jarvis_session"].value
    except Exception:
        return ""
def authenticated(handler):
    value=cookie_token(handler)
    with SESSION_LOCK:
        return bool(value and sessions().get(digest(value),0)>time.time())

APP_ACTIONS = {"youtube_native":"vnd.youtube.launch://","netflix_native":"netflix://"}
KEYS = {"up":"DPAD_UP","down":"DPAD_DOWN","left":"DPAD_LEFT","right":"DPAD_RIGHT","ok":"DPAD_CENTER","back":"BACK","mute":"VOLUME_MUTE","home":"HOME","pause":"MEDIA_PAUSE","play":"MEDIA_PLAY","volume_up":"VOLUME_UP","volume_down":"VOLUME_DOWN"}
LOOP = asyncio.new_event_loop()
REMOTE = None
REMOTE_HOST = None
LOCK = None
PENDING = {}
async def execute(action,query=None):
    global REMOTE, REMOTE_HOST
    async with LOCK:
        try:
            if REMOTE is None:
                hosts = await asyncio.to_thread(discover)
                if len(hosts)!=1:
                    return "Device not unique"
                folder=Path(os.environ.get("JARVIS_STATE_DIR", str(Path.home()/".jarvis-smart-home")))/"androidtv"
                REMOTE_HOST=hosts[0]
                REMOTE=AndroidTVRemote("Project JARVIS",str(folder/"cert.pem"),str(folder/"key.pem"),hosts[0],enable_ime=False,enable_voice=True)
                await asyncio.wait_for(REMOTE.async_connect(),20)
            if action in ("youtube_search","netflix_search"):
                if not isinstance(query,str) or not 0<len(query)<=200 or not query.isprintable(): return "Invalid search"
                return "Native search unavailable; open the app and use its Search screen"
            if action=="off":
                if not __import__("sys").platform=="darwin": return "Use TV Voice to turn off the TV on this platform"
                def synthesize_off():
                    with tempfile.TemporaryDirectory() as directory:
                        audio=Path(directory)/"power.aiff"
                        subprocess.run(["/usr/bin/say","-o",str(audio),"Turn off the TV"],check=True,timeout=15,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
                        return subprocess.run(["ffmpeg","-nostdin","-v","error","-i",str(audio),"-t","10","-ac","1","-ar","8000","-f","s16le","-"],check=True,timeout=15,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL).stdout
                query=await asyncio.to_thread(synthesize_off)
                if not 0<len(query)<=160000: return "Power voice generation failed"
            if action in ("tv_voice","off"):
                if not getattr(REMOTE,"is_voice_enabled",False): return "TV voice not negotiated"
                async with await REMOTE.start_voice() as session:
                    session.send_chunk(query)
                    await asyncio.sleep(0.25)
                if action=="off": return "TV off requested via Google; check TV"
                return "TV voice sent (20 KB packet mode; "+str(round(len(query)/16000,1))+" s); check TV"
            if action=="keyboard_test":
                if not isinstance(query,str) or not 0<len(query)<=100 or not query.isprintable(): return "Invalid keyboard text"
                send=getattr(REMOTE,"send_text",None)
                if not callable(send): return "Keyboard API unavailable"
                import inspect
                result=send(query)
                awaited=inspect.isawaitable(result)
                if awaited: await result
                return "Text dispatched; IME enabled: "+str(getattr(REMOTE,"_enable_ime",None))
            if action in KEYS:
                REMOTE.send_key_command(KEYS[action])
            elif action in APP_ACTIONS:
                REMOTE.send_launch_app_command(APP_ACTIONS[action])
                await asyncio.sleep(2)
                expected={"youtube_native":"com.google.android.youtube.tv","netflix_native":"com.netflix.ninja"}[action]
                if getattr(REMOTE,"current_app",None)==expected:
                    return "Command sent"
                return "Launch requested; foreground app not confirmed"
            elif action in ("on","youtube_cast"):
                if not await asyncio.to_thread(activate_receiver,"CC1AD845" if action=="on" else "233637DE",REMOTE_HOST):
                    return "Receiver not confirmed"
                if action=="on":
                    REMOTE.send_key_command("HOME")
            elif action=="status":
                return "Remote connected; status fields available: "+str(isinstance(REMOTE.is_on,bool))
            return "Command sent"
        except Exception:
            if REMOTE is not None:
                try: REMOTE.disconnect()
                except Exception: pass
            REMOTE=None
            return "Command uncertain; no automatic replay"

PAGE = """<!doctype html><html><head><meta name="viewport" content="width=device-width,initial-scale=1,viewport-fit=cover"><meta name="apple-mobile-web-app-capable" content="yes"><title>JARVIS</title><style>
body{background:#101820;color:#d9faff;font:17px system-ui;max-width:480px;margin:auto;padding:24px}h1{color:#67e8f9;letter-spacing:5px;text-align:center}section{background:#1b2935;padding:18px;border-radius:18px;margin:16px 0}button,input{font:inherit;padding:14px;border-radius:12px;border:1px solid #456575;background:#263d4b;color:white;box-sizing:border-box}input{width:100%;margin:8px 0}button{cursor:pointer}button:disabled{opacity:.5}button.active,button.success{background:#15803d;border-color:#86efac;color:white;opacity:1}button.failure{background:#b91c1c;border-color:#fca5a5;color:white;opacity:1}.grid{display:grid;grid-template-columns:repeat(3,1fr);gap:8px}#out{white-space:pre-wrap;overflow-wrap:anywhere}small{color:#9cbac7}button{min-height:48px;touch-action:manipulation;-webkit-tap-highlight-color:transparent}.dpad{display:grid;grid-template-columns:repeat(3,1fr);grid-template-rows:repeat(3,1fr);width:min(260px,100%);aspect-ratio:1;margin:20px auto;background:#263d4b;border:1px solid #456575;border-radius:50%;overflow:hidden;gap:3px;padding:8px;box-sizing:border-box}.dpad button{border:0;background:#263d4b;font-size:26px;padding:0}.dpad button[data-action=ok]{border:2px solid #67e8f9;border-radius:50%;font-size:18px;background:#101820}.dpad button.active,.dpad button.success{background:#15803d}.dpad button.failure{background:#b91c1c}.apps{display:grid;grid-template-columns:1fr 1fr;gap:10px}.apps button{min-height:66px;background:#111}.apps button.active,.apps button.success{background:#15803d}.apps button.failure{background:#b91c1c}.apps button[data-action=youtube_native]{color:#ff6969}.apps button[data-action=netflix_native]{color:#ff4d59}select{background:#263d4b;color:white;padding:10px;border-radius:8px}body{padding:8px 12px max(8px,env(safe-area-inset-bottom));font-size:15px}h1{font-size:19px;letter-spacing:3px;margin:0}header{display:flex;align-items:center;justify-content:space-between;gap:8px;min-height:44px}#signed:not([hidden]){display:flex;align-items:center;gap:6px;font-size:11px;color:#86efac}#logout{font-size:11px;padding:4px 8px;min-height:44px}section{padding:8px;margin:5px 0;border-radius:12px}button,input{padding:7px 5px;border-radius:9px}button{min-height:44px;font-size:14px}input{font-size:16px;margin:0;min-width:0;min-height:44px}.grid,.apps{gap:5px}.apps{grid-template-columns:repeat(3,minmax(0,1fr))}.apps button{min-height:44px;font-size:13px}.dpad{width:min(192px,100%);margin:7px auto;padding:5px;gap:2px}.dpad button{font-size:23px}.askrow{display:grid;grid-template-columns:minmax(0,1fr) auto;gap:5px}.voicerow{display:flex;gap:5px;margin-top:5px}.voicerow button{flex:1}select{font-size:14px;padding:5px;min-height:44px}#out{font-size:12px;line-height:1.3;margin:5px 0 0;min-height:16px;max-height:34px;overflow:auto}#login:not([hidden]){margin:5px 0}#login input{margin:5px 0}@media(max-height:700px){.dpad{width:156px;margin:4px auto}.dpad button{min-height:44px}section{padding:5px;margin:4px 0}body{padding-top:3px}}html{background:#0b131c}body{box-sizing:border-box;min-height:100vh;min-height:100dvh;max-width:480px;display:flex;flex-direction:column;padding: max(10px,env(safe-area-inset-top)) 16px max(10px,env(safe-area-inset-bottom));background:radial-gradient(ellipse at 50% 28%,#182c3a 0%,#101b26 44%,#0b131c 85%);gap:10px}header{min-height:48px;flex-shrink:0}h1{font-size:23px;letter-spacing:4px;font-weight:650}#signed:not([hidden]){font-size:12px}#logout{background:transparent;border-color:#344b5c}section{margin:0;padding:0;background:transparent;border-radius:0}section[aria-label="TV remote"]{flex:1;display:flex;flex-direction:column;justify-content:space-evenly;gap:10px}section[aria-label="Ask JARVIS"]{flex-shrink:0;padding:10px;background:#142331;border:1px solid #293e50;border-radius:18px}button{font-size:15px;font-weight:550;min-height:clamp(44px,6.6dvh,60px);border-radius:15px;background:linear-gradient(155deg,#263c4c,#1b2c3b);border:1px solid #395365;box-shadow:0 3px 8px #0003}button.active,button.success{background:#15803d}button.failure{background:#b91c1c}.grid,.apps{gap:9px}.dpad{width:min(78vw,clamp(150px,33dvh,290px));flex-shrink:0;margin:0 auto;padding:10px;gap:4px;background:radial-gradient(circle,#213746,#172735);border:1px solid #456575;box-shadow:0 10px 30px #0005,inset 0 0 22px #67e8f90a}.dpad button{background:transparent;box-shadow:none;font-size:30px;min-height:44px}.dpad button[data-action=ok]{font-size:20px;box-shadow:0 0 16px #67e8f91a}.apps button{min-height:clamp(44px,6.6dvh,60px);font-size:14px;background:#10171e;border-color:#344654}.askrow,.voicerow{gap:8px}.voicerow{margin-top:8px}.askrow input{background:#0e1923;border-color:#344b5c;border-radius:12px;padding:10px}.voicerow select{border:1px solid #395365;border-radius:12px;padding:8px}#out{min-height:16px;max-height:32px;margin-top:6px;color:#a8c9d6} @media(max-height:700px){body{gap:5px;padding:6px 12px}header{min-height:44px}section[aria-label="TV remote"]{gap:5px}.grid,.apps{gap:5px}.dpad{width:min(65vw,clamp(150px,27dvh,190px));padding:5px}section[aria-label="Ask JARVIS"]{padding:6px}.voicerow{margin-top:5px}} #connection{display:block;font-size:11px;letter-spacing:0;font-weight:500;margin-top:3px;color:#facc15}#connection[data-state=online]{color:#86efac}#connection[data-state=offline]{color:#fca5a5} .askrow{grid-template-columns:minmax(0,1fr) auto}#topkeys{grid-template-columns:repeat(4,minmax(0,1fr))}#topkeys button{font-size:13px}#topkeys button[data-action=off]:not(.active):not(.success):not(.failure){color:#fca5a5}</style></head><body><header><div><h1>J.A.R.V.I.S.</h1><span id="connection" role="status" aria-live="polite">● Connecting</span></div><div id="signed" hidden>● Trusted <button id="logout">Logout</button></div></header><div id="login"><label>Session access code<input id="token" type="password" autocomplete="off"></label><button id="signin">Remember this device</button></div><section aria-label="TV remote"><div class="grid" id="topkeys"></div><div class="dpad" id="dpad"></div><div class="grid" id="keys"></div><div class="apps" id="apps"></div></section><section aria-label="TV Voice"><div class="voicerow"><button id="mic" aria-label="Record TV Voice">🎙 TV Voice (Google)</button></div><p id="out" role="status"></p></section><script>
const out=document.getElementById('out');let busy=false;
let signed=false;
function showAuth(ok){signed=ok;document.getElementById('login').hidden=ok;document.getElementById('signed').hidden=!ok}
async function auth(path,data){const r=await fetch(path,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(data)});return await r.json()}
let checkingConnection=false;
async function checkConnection(){
 if(checkingConnection)return;
 checkingConnection=true;
 const indicator=document.getElementById('connection');
 const controller=new AbortController();
 const timeout=setTimeout(()=>controller.abort(),3000);
 try{
  const response=await fetch('/session',{method:'POST',headers:{'Content-Type':'application/json'},body:'{}',cache:'no-store',signal:controller.signal});
  if(!response.ok)throw Error('Unavailable');
  const result=await response.json();
  if(typeof result.ok!=='boolean')throw Error('Invalid response');
  showAuth(result.ok);
  indicator.dataset.state='online';indicator.textContent='● Connected';
 }catch(e){indicator.dataset.state='offline';indicator.textContent='● Disconnected'}
 finally{clearTimeout(timeout);checkingConnection=false}
}
checkConnection();
setInterval(checkConnection,5000);
document.addEventListener('visibilitychange',()=>{if(!document.hidden)checkConnection()});
window.addEventListener('online',checkConnection);
document.getElementById('signin').onclick=async()=>{try{let r=await auth('/login',{code:document.getElementById('token').value.trim()});showAuth(r.ok);out.textContent=r.ok?'Device remembered':(r.message||'Invalid access code');if(r.ok)document.getElementById('token').value=''}catch(e){out.textContent='Connection error'}};
document.getElementById('logout').onclick=async()=>{try{await auth('/logout',{});showAuth(false);out.textContent='Signed out'}catch(e){out.textContent='Logout failed'}};
async function api(data){const r=await fetch('/api',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(data)});return await r.json()}
async function run(data,button){if(busy||keyRunning)return;if(!signed){out.textContent='Sign in first.';return}busy=true;const buttons=[...document.querySelectorAll('button')];buttons.forEach(b=>b.disabled=true);button.classList.remove('success','failure');button.dataset.feedback='';button.classList.add('active');let ok=false;try{out.textContent='Working…';let r=await api(data);if(r.ticket)r=await api({ticket:r.ticket});out.textContent=r.message||'Done';ok=(typeof r.message==='string'&&r.message.startsWith('Text dispatched'))||r.message==='Text sent; check TV field'||r.message==='TV off requested via Google; check TV'||r.message==='Command sent'||r.message==='Search requested; check TV results'||r.message==='Launch requested; foreground app not confirmed'||(typeof r.message==='string'&&r.message.startsWith('Remote connected;'))}catch(e){out.textContent='Connection error'}finally{button.classList.remove('active');button.classList.add(ok?'success':'failure');buttons.forEach(b=>b.disabled=false);busy=false;const stamp=String(performance.now());button.dataset.feedback=stamp;setTimeout(()=>{if(button.dataset.feedback===stamp)button.classList.remove('success','failure')},650)}}
const fastKeys=new Set(['up','down','left','right','ok','back','mute','home','pause','play','volume_up','volume_down']);
let keyQueue=[],keyRunning=false;
function tapKey(a,b){
 if(!signed||busy){out.textContent='Sign in or wait for current operation.';return}
 if(keyQueue.length>=4){out.textContent='Remote busy; wait briefly.';return}
 b.classList.remove('failure','success');b.classList.add('active');
 keyQueue.push({a,b,at:performance.now()});drainKeys();
}
async function drainKeys(){
 if(keyRunning)return;
 keyRunning=true;
 try{
  while(keyQueue.length){
   const {a,b,at}=keyQueue.shift();
   let ok=false;
   try{
    if(!signed||performance.now()-at>1500)throw Error('Stale tap');
    const start=performance.now();
    const r=await api({action:a});
    ok=r.message==='Command sent';
    out.textContent=(r.message||'Unknown result')+' · '+Math.round(performance.now()-start)+' ms (server '+(r.server_ms??'?')+' ms)';
   }catch(e){out.textContent='Tap expired or connection failed; not retried'}
   b.classList.remove('active');b.classList.add(ok?'success':'failure');
   const stamp=String(performance.now());b.dataset.feedback=stamp;
   setTimeout(()=>{if(b.dataset.feedback===stamp)b.classList.remove('success','failure')},300);
   if(!ok){for(const item of keyQueue)item.b.classList.remove('active');keyQueue=[]}
  }
 }finally{keyRunning=false}
}
function addKey(group,a,label,position){const b=document.createElement('button');b.textContent=label;b.dataset.action=a;b.setAttribute('aria-label',a.replaceAll('_',' '));if(position){b.style.gridArea=position}b.onclick=()=>fastKeys.has(a)?tapKey(a,b):run({action:a},b);document.getElementById(group).append(b)}
for(const [a,label] of Object.entries({on:'⏻ TV On',off:'⏻ TV Off',home:'⌂ Home',status:'Status'}))addKey('topkeys',a,label);
for(const [a,label,pos] of [['up','▲','1 / 2'],['left','◀','2 / 1'],['ok','OK','2 / 2'],['right','▶','2 / 3'],['down','▼','3 / 2']])addKey('dpad',a,label,pos);
for(const [a,label] of Object.entries({back:'↩ Back',play:'▶ Play',pause:'Ⅱ Pause',volume_down:'Vol −',mute:'Mute',volume_up:'Vol +'}))addKey('keys',a,label);
for(const [a,label] of Object.entries({youtube_native:'▶ YouTube',netflix_native:'N Netflix'}))addKey('apps',a,label);
document.getElementById('apps').style.gridTemplateColumns='repeat(2,minmax(0,1fr))';
let recorder=null, stream=null, timer=null;
const mic=document.getElementById('mic');
mic.onclick=async()=>{
 if(recorder&&recorder.state==='recording'){recorder.stop();return}
 if(busy||keyRunning||!signed)return;
 try{
  const mode='tv';
  stream=await navigator.mediaDevices.getUserMedia({audio:true});
  recorder=new MediaRecorder(stream);
  const chunks=[];
  recorder.ondataavailable=e=>{if(e.data.size)chunks.push(e.data)};
  recorder.onstop=async()=>{
   clearTimeout(timer);stream.getTracks().forEach(t=>t.stop());mic.textContent='🎙 TV Voice (Google)';mic.classList.remove('active');
   busy=true;mic.disabled=true;out.textContent='Sending to Google TV…';
   try{
    const blob=new Blob(chunks,{type:recorder.mimeType});
    if(blob.size>4000000)throw Error('Recording too large');
    const encoded=await new Promise((resolve,reject)=>{const reader=new FileReader();reader.onload=()=>resolve(reader.result.split(',')[1]);reader.onerror=reject;reader.readAsDataURL(blob)});
    const result=await auth('/voice',{audio:encoded,language:mode});
    out.textContent=result.message||'TV voice request failed';
   }catch(e){out.textContent='Voice request failed'}finally{busy=false;mic.disabled=false;recorder=null}
  };
  recorder.start();mic.textContent='Stop recording';mic.classList.add('active');timer=setTimeout(()=>{if(recorder.state==='recording')recorder.stop()},10000);
 }catch(e){if(stream)stream.getTracks().forEach(t=>t.stop());out.textContent='Microphone unavailable. Check permission.'}
};
</script></body></html>"""
LOGIN_LOCK=threading.Lock()
LOGIN_FAILURES=[]

class Handler(BaseHTTPRequestHandler):
    def setup(self):
        self.request.settimeout(15)
        super().setup()
    def log_message(self,*args): pass
    def reply(self,status,data,kind="application/json",cookie=None):
        body=(json.dumps(data) if kind=="application/json" else data).encode()
        self.send_response(status);self.send_header("Content-Type",kind);self.send_header("Cache-Control","no-store");self.send_header("Content-Length",str(len(body)))
        if cookie: self.send_header("Set-Cookie",cookie)
        self.send_header("X-Content-Type-Options","nosniff")
        self.send_header("X-Frame-Options","DENY")
        self.send_header("Referrer-Policy","no-referrer")
        self.send_header("Permissions-Policy","microphone=(self), camera=(), geolocation=()")
        self.send_header("Content-Security-Policy","default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; connect-src 'self'; img-src 'self' data:; frame-ancestors 'none'; base-uri 'none'; form-action 'self'")
        self.end_headers();self.wfile.write(body)
    def do_GET(self):
        if self.path=="/": self.reply(200,PAGE,"text/html; charset=utf-8")
        else: self.reply(404,{"message":"Not found"})
    def do_POST(self):
        try:
            if self.headers.get("Content-Type","").split(";")[0]!="application/json" or self.headers.get("Sec-Fetch-Site")=="cross-site":
                self.reply(403,{"message":"Forbidden"});return
            origin=self.headers.get("Origin")
            if origin and origin!="https://"+self.headers.get("Host",""):
                self.reply(403,{"message":"Forbidden"});return
            n=int(self.headers.get("Content-Length","0"))
            if not 0<n<=(5600000 if self.path=="/voice" else 8192): raise ValueError()
            d=json.loads(self.rfile.read(n))
            if not isinstance(d,dict): raise ValueError()
            if self.path=="/session":
                self.reply(200,{"ok":authenticated(self)});return
            if self.path=="/login":
                code=d.get("code","")
                with LOGIN_LOCK:
                    now=time.monotonic()
                    LOGIN_FAILURES[:]=[t for t in LOGIN_FAILURES if now-t<60]
                    if len(LOGIN_FAILURES)>=10:
                        self.reply(429,{"ok":False,"message":"Too many attempts; wait one minute"});return
                    if not isinstance(code,str) or not secrets.compare_digest(code.encode(),TOKEN.encode()):
                        LOGIN_FAILURES.append(now)
                        self.reply(403,{"ok":False});return
                value=secrets.token_urlsafe(32)
                with SESSION_LOCK:
                    data={k:v for k,v in sessions().items() if v>time.time()}
                    data.pop(digest(cookie_token(self)),None)
                    data[digest(value)]=time.time()+SESSION_AGE
                    save_sessions(data)
                self.reply(200,{"ok":True},cookie=f"jarvis_session={value}; Path=/; Max-Age={SESSION_AGE}; Secure; HttpOnly; SameSite=Strict");return
            if self.path=="/logout":
                with SESSION_LOCK:
                    data=sessions()
                    data.pop(digest(cookie_token(self)),None)
                    save_sessions(data)
                self.reply(200,{"ok":True},cookie="jarvis_session=; Path=/; Max-Age=0; Secure; HttpOnly; SameSite=Strict");return
            if self.path=="/voice" and authenticated(self):
                language=d.get("language")
                if language!="tv": raise ValueError()
                audio=base64.b64decode(d["audio"],validate=True)
                if not 0<len(audio)<=4000000: raise ValueError()
                if not VOICE_LOCK.acquire(blocking=False):
                    self.reply(429,{"message":"Voice engine busy"});return
                try:
                    with tempfile.TemporaryDirectory() as folder:
                        source=Path(folder)/"audio"
                        source.write_bytes(audio)
                        wav=Path(folder)/"audio.wav"
                        subprocess.run(["ffmpeg","-nostdin","-v","error","-i",str(source),"-t","10","-ac","1","-ar","16000",str(wav)],check=True,timeout=30,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
                        if language=="tv":
                            pcm=subprocess.run(["ffmpeg","-nostdin","-v","error","-i",str(wav),"-t","10","-ac","1","-ar","8000","-f","s16le","-"],check=True,timeout=30,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL).stdout
                            if not 0<len(pcm)<=160000: raise ValueError()
                            result=asyncio.run_coroutine_threadsafe(execute("tv_voice",pcm),LOOP).result(timeout=180)
                            self.reply(200,{"message":result});return
                except Exception:
                    self.reply(503,{"message":"TV voice unavailable"})
                finally:
                    VOICE_LOCK.release()
                return
            if self.path!="/api" or not authenticated(self):
                self.reply(403,{"message":"Access expired. Sign in again."});return
            # Explicit remote key taps are already owner-approved; no ticket round trip.
            if set(d)=={"action"} and isinstance(d["action"],str) and d["action"] in KEYS:
                started=time.monotonic()
                result=asyncio.run_coroutine_threadsafe(execute(d["action"]),LOOP).result(timeout=180)
                self.reply(200,{"message":result,"server_ms":round((time.monotonic()-started)*1000)});return
            if set(d)=={"ticket"} and isinstance(d["ticket"],str):
                with TICKET_LOCK:
                    item=PENDING.get(d["ticket"])
                    if item and item[2]==digest(cookie_token(self)):
                        PENDING.pop(d["ticket"],None)
                if not item or item[1]<time.monotonic() or item[2]!=digest(cookie_token(self)): raise ValueError()
                result=asyncio.run_coroutine_threadsafe(execute(item[0],item[3]),LOOP).result(timeout=180)
                self.reply(200,{"message":result});return
            action=d.get("action")
            query=None
            if set(d)!={"action"} or not isinstance(action,str) or action not in (set(APP_ACTIONS)|set(KEYS)|{"on","off","status"}):
                self.reply(200,{"message":"Unsupported request; use TV Voice or remote buttons"});return
            ticket=secrets.token_urlsafe(24)
            with TICKET_LOCK:
                for k,v in list(PENDING.items()):
                    if v[1]<time.monotonic(): PENDING.pop(k,None)
                if len(PENDING)>=100: raise ValueError()
                PENDING[ticket]=(action,time.monotonic()+60,digest(cookie_token(self)),query)
            self.reply(200,{"ticket":ticket,"action":action})
        except Exception: self.reply(400,{"message":"Request failed or expired; do not assume execution"})
TICKET_LOCK=threading.Lock()
VOICE_LOCK=threading.Lock()
async def init():
    global LOCK
    LOCK=asyncio.Lock()
if __name__=="__main__":
    os.umask(0o077)
    SESSION_FILE.parent.mkdir(parents=True,exist_ok=True)
    LOOP.run_until_complete(init())
    threading.Thread(target=LOOP.run_forever,daemon=True).start()
    parser=argparse.ArgumentParser()
    parser.add_argument("--host",required=True)
    parser.add_argument("--cert",required=True)
    parser.add_argument("--key",required=True)
    args=parser.parse_args()
    address=ipaddress.IPv4Address(args.host)
    if not any(address in ipaddress.ip_network(net) for net in ("10.0.0.0/8","172.16.0.0/12","192.168.0.0/16")):
        parser.error("Use a private LAN address")
    server=ThreadingHTTPServer((str(address),8765),Handler)
    context=ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    context.minimum_version=ssl.TLSVersion.TLSv1_2
    context.load_cert_chain(args.cert,args.key)
    server.socket=context.wrap_socket(server.socket,server_side=True)
    print("Local URL: https://"+str(address)+":8765",flush=True)
    print("Session access code:",TOKEN,flush=True)
    server.serve_forever()
