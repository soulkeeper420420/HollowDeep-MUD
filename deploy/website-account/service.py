#!/usr/bin/env python3
"""Website-only account portal. Run behind the existing HTTPS site."""
import argparse
import html
import hmac
import http.cookies
import http.server
import ipaddress
import os
from pathlib import Path
import socket
import stat
import struct
from urllib.parse import parse_qs
from store import Store
import map_portal
import profile_portal
import appearance
from map_fetch import fetch_map, fetch_profile, fetch_bounty, fetch_survival, fetch_profession

PREFIX="/website-account/"
COOKIE="__Secure-hollowdeep-web"
CSS="""body{font:16px system-ui;background:#101913;color:#eee3ca;margin:0}main{max-width:760px;margin:6vh auto;padding:24px}
a{color:#e0c480}nav{display:flex;gap:16px;flex-wrap:wrap}h1,h2{font-family:Georgia,serif;color:#eddfb9}
.card{background:#202b21;border:1px solid #56644a;border-radius:12px;padding:24px;margin:20px 0}
label{display:block;margin-bottom:16px}input{box-sizing:border-box;width:100%;background:#131e15;color:#fff;border:1px solid #68775d;border-radius:6px;padding:12px;margin-top:6px;font:inherit}
button,.button{box-sizing:border-box;display:inline-block;border:1px solid #ae9b65;background:#d2bd82;color:#1c2219;padding:12px 18px;border-radius:6px;font:600 16px system-ui;text-decoration:none;cursor:pointer}
small,.muted{color:#becbb8}code{overflow-wrap:anywhere;display:block;padding:14px;background:#101913;color:#f7df9b}
.notice{border-left:4px solid #d2bd82;padding:12px;background:#30382b}.error{border-color:#ec947b}
.profile-grid{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:14px}.profile-grid .card{margin:0;min-width:0}.profile-grid h2{margin-top:0}.profile-grid dl{margin:0}.profile-grid dl div{display:flex;justify-content:space-between;gap:12px;border-bottom:1px solid #465244;padding:8px 0}.profile-grid dt{color:#becbb8}.profile-grid dd{margin:0;text-align:right;overflow-wrap:anywhere}.profile-grid dt,.profile-grid dd{min-width:0}
@media(max-width:650px){.profile-grid{grid-template-columns:1fr}}
@media(max-width:560px){main{margin:0;padding:16px}.card{padding:18px}}"""
def esc(value):return html.escape(str(value),quote=True)
def form(action,csrf,body,label):
    return f'<form method="post" action="{PREFIX}{action}"><input type="hidden" name="csrf" value="{esc(csrf)}">{body}<button>{esc(label)}</button></form>'
def page(title,body):
    return f"""<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>{esc(title)} | HollowDeep</title><style>{CSS}</style><link rel="stylesheet" href="{PREFIX}appearance.css"><main class="account-wide"><nav><a href="/hollowdeep-site/">HollowDeep website</a><a href="/hollowdeep-site/game-account.php">Browser game login / signup</a></nav><h1>{esc(title)}</h1>{body}</main></html>"""
def dashboard(store,owner,token,csrf,code=None,notice="",map_enabled=False,profile_enabled=False):
    name=esc(store.name(owner)); linked=store.link(owner); candidate=store.candidate(owner,token)
    body=f'<p>Signed in to the website as <strong>{name}</strong>. This does not connect you to the MUD.</p>'
    if notice:body+=f'<p class="notice">{esc(notice)}</p>'
    body+='<section class="card"><h2>Linked MUD character</h2>'
    if linked:
        body+=f'<p>Linked: <strong>{esc(linked)}</strong>. Play or sign up using your character credentials separately.</p>'
        if profile_enabled:body+=f'<p><a class="button" href="{PREFIX}profile">Open your character dashboard</a></p>'
        if map_enabled:body+=f'<p><a class="button" href="{PREFIX}map">Open your character atlas</a></p>' 
    elif candidate:
        body+=f'<p>Character confirmed in-game: <strong>{esc(candidate)}</strong>. Link this character to your website account?</p>'
        body+=form("confirm",csrf,"","Confirm link")+form("cancel",csrf,"","Cancel link")
    elif code:
        body+=f'<p>Open the MUD with your character, then type this command within 10 minutes:</p><code>weblink {esc(code)}</code><p>Never enter a code from someone else. Return here after submitting the command and refresh this page.</p><a class="button" href="{PREFIX}">Check link status</a>'
    else:
        body+='<p>Link your own character by proving ownership in the game. Your MUD password is never sent to the website account service.</p>'+form("pair",csrf,"","Generate link code")
    body+='</section><section class="card"><h2>Website customization</h2><p>Choose your own colors, profile layout and atlas preferences.</p><a class="button" href="/website-account/appearance">Customize your website</a></section><section class="card"><h2>Enter the realm</h2><p>Game signup and login are independent of website accounts.</p><a class="button" href="/hollowdeep-site/game-account.php">Browser game accounts</a></section>'
    return page("Your website account",body+form("logout",csrf,"","Sign out of website"))
def login(csrf,register=False,error=""):
    body='<p>Website accounts are separate from game characters. Use a different password from your MUD password.</p>'
    if register:body+='<p>Choose a password from 3 to 16 characters. We recommend using all 16 characters and a unique password.</p>'
    if error:body+=f'<p class="notice error" role="alert">{esc(error)}</p>'
    fields='<label>Website username<input name="name" autocomplete="username" required minlength="3" maxlength="24" pattern="[A-Za-z0-9_]+"></label>'
    fields+=f'<label>Website password<input type="password" name="password" autocomplete="{"new-password" if register else "current-password"}" required minlength="3" maxlength="{16 if register else 128}"></label>'
    if register: fields+='<label>Confirm website password<input type="password" name="confirm" autocomplete="new-password" required minlength="3" maxlength="16"></label>'
    body+='<section class="card">'+form("register" if register else "login",csrf,fields,"Create website account" if register else "Sign in to website")+'</section>'
    body+=f'<p><a href="{PREFIX}{"login" if register else "register"}">{"Already registered? Website sign in" if register else "New? Create a website account"}</a></p><p>Want to play instead? <a href="/hollowdeep-site/game-account.php">Character login and signup</a>.</p>'
    return page("Create website account" if register else "Website sign in",body)

def trusted_proof(sock,store,uid):
    # Linux kernel credentials, not an address or claimed identity.
    try:data, anc, flags, _=sock.recvmsg(128,socket.CMSG_SPACE(struct.calcsize("3i")))
    except BlockingIOError:return False
    if flags & (socket.MSG_TRUNC|socket.MSG_CTRUNC):return True
    cred=[struct.unpack("3i",x[:struct.calcsize("3i")]) for level,kind,x in anc if level==socket.SOL_SOCKET and kind==socket.SCM_CREDENTIALS and len(x)>=struct.calcsize("3i")]
    if len(cred)!=1 or cred[0][1]!=uid:return True
    try:
        parts=data.decode("ascii").split(" ")
        if len(parts)==4 and parts[0]=="HDWEB1":store.native_proof(*parts[1:])
    except UnicodeError:pass
    return True

class Handler(http.server.BaseHTTPRequestHandler):
    def setup(self):
        super().setup();self.connection.settimeout(5)
    def log_message(self,*args):pass # Never log credentials, codes or cookie values.
    def reply(self,status,body="",token=None,redirect=None,content_type="text/html; charset=utf-8",csp=None):
        self.send_response(status)
        for k,v in {"Cache-Control":"no-store","Content-Type":content_type,"Referrer-Policy":"same-origin",
            "X-Content-Type-Options":"nosniff","Content-Security-Policy":csp or "default-src 'none'; style-src 'self' 'unsafe-inline'; form-action 'self'; frame-ancestors 'none'; base-uri 'none'","X-Frame-Options":"DENY"}.items():self.send_header(k,v)
        if token is not None:self.send_header("Set-Cookie",f"{COOKIE}={token}; Path={PREFIX}; HttpOnly; Secure; SameSite=Strict"+("; Max-Age=0" if not token else ""))
        if redirect:self.send_header("Location",redirect)
        data=body if isinstance(body,bytes) else body.encode();self.send_header("Content-Length",str(len(data)));self.end_headers()
        self.wfile.write(data)
    def get_token(self):
        try:
            cookie=http.cookies.SimpleCookie(self.headers.get("Cookie",""));return cookie[COOKIE].value if COOKIE in cookie else ""
        except http.cookies.CookieError:return ""
    def source(self):
        # Listener is loopback-only; reverse proxy must replace X-Real-IP.
        try:return str(ipaddress.ip_address(self.headers.get("X-Real-IP", "")))
        except ValueError:return None
    def do_GET(self):
        is_map=self.path in (PREFIX+"map",PREFIX+"map-data",*map_portal.ASSETS)
        is_profile=self.path==PREFIX+"profile"
        is_appearance=self.path in (PREFIX+"appearance",PREFIX+"appearance.css")
        if self.path not in (PREFIX,PREFIX+"login",PREFIX+"register") and not is_map and not is_profile and not is_appearance:return self.reply(404)
        ip=self.source()
        if ip is None:return self.reply(403)
        store=self.server.store;token=self.get_token();session=store.session(token);new=None
        if is_appearance:
            prefs=store.get_appearance(session[0],token) if session and session[0] is not None else None
            if self.path.endswith(".css"):return self.reply(200,appearance.css(prefs),content_type="text/css; charset=utf-8")
            if session is None or session[0] is None:return self.reply(403,page("Website customization","<p>Sign in to change your own website preferences.</p>"))
            return self.reply(200,page("Website customization",appearance.editor(prefs,session[1])))
        if is_map:return map_portal.get(self,token,session)
        if is_profile:return profile_portal.get(self,token,session,page)
        if not session:
            if not store.rate("session:"+ip,30):return self.reply(429)
            try:token=store.create_session()
            except ValueError:return self.reply(503)
            new=token;session=store.session(token)
        owner,csrf,_=session
        body=dashboard(store,owner,token,csrf,map_enabled=bool(self.server.map_fetcher),profile_enabled=bool(self.server.profile_fetcher)) if owner is not None else login(csrf,self.path.endswith("/register"))
        self.reply(200,body,new)
    def do_POST(self):
        if self.path not in tuple(PREFIX+x for x in ("register","login","logout","pair","confirm","cancel","map-marker","map-route","map-delete","appearance","appearance-reset")):return self.reply(404)
        if self.headers.get("Origin")!=self.server.origin or self.headers.get("Content-Type","").split(";")[0]!="application/x-www-form-urlencoded":return self.reply(403)
        ip=self.source()
        if ip is None:return self.reply(403)
        try:
            length=int(self.headers.get("Content-Length",""))
            if not 0<length<=4096:raise ValueError
            raw=self.rfile.read(length)
            if len(raw)!=length:raise ValueError
            fields=parse_qs(raw.decode("utf-8"),keep_blank_values=True,strict_parsing=True,max_num_fields=40 if self.path==PREFIX+"appearance" else 5)
            if any(len(v)!=1 for v in fields.values()):raise ValueError
            fields={k:v[0] for k,v in fields.items()}
        except (ValueError,UnicodeError):return self.reply(400)
        store=self.server.store;token=self.get_token();session=store.session(token)
        if not session or not hmac.compare_digest(fields.get("csrf","").encode(),session[1].encode()):return self.reply(403)
        owner,csrf,_=session;action=self.path[len(PREFIX):]
        if action in ("login","register"):
            if owner is not None:return self.reply(303,redirect=PREFIX)
            name=fields.get("name",""); password=fields.get("password","")
            if not store.rate("auth:"+ip,8) or not store.rate("name:"+name.lower()[:24],8):return self.reply(429,page("Please wait","<p>Too many attempts. Try again later.</p>"))
            if action=="register":
                uid=store.register(name,password) if password==fields.get("confirm","") else None
            else:uid=store.authenticate(name,password)
            if uid is None:return self.reply(400,login(csrf,action=="register","Unable to sign in or create the account. Check the details and try again."))
            try:new=store.rotate(token,uid)
            except ValueError:return self.reply(503)
            return self.reply(303,token=new,redirect=PREFIX)
        if owner is None:return self.reply(403)
        if action in ("appearance","appearance-reset"):
            if not store.rate("appearance:"+str(owner),30):return self.reply(429)
            try:
                if action=="appearance":
                    ok=store.save_appearance(owner,token,appearance.form_values(fields))
                else:
                    ok=set(fields)=={"csrf"} and store.reset_appearance(owner,token)
            except ValueError:ok=False
            if not ok:return self.reply(400,page("Website customization","<p role=alert>Choose valid colors and a unique order for the visible panels.</p>"+appearance.editor(store.get_appearance(owner,token),csrf)))
            return self.reply(303,redirect=PREFIX+"appearance")
        if action in ("map-marker","map-route","map-delete"):return map_portal.post(self,owner,token,action,fields)
        if action=="logout":
            store.logout(token);return self.reply(303,token="",redirect=PREFIX)
        if action=="pair":
            if not store.rate("pair:"+str(owner),6):return self.reply(429)
            code=store.start_pair(owner,token)
            return self.reply(200,dashboard(store,owner,token,csrf,code,map_enabled=bool(self.server.map_fetcher),profile_enabled=bool(self.server.profile_fetcher)))
        if action=="confirm":
            ok=store.confirm(owner,token)
            return self.reply(200,dashboard(store,owner,token,csrf,notice="Character linked." if ok else "Link unavailable. Generate a new code.",map_enabled=bool(self.server.map_fetcher),profile_enabled=bool(self.server.profile_fetcher)))
        store.cancel(owner,token);return self.reply(303,redirect=PREFIX)

def make_server(store,origin,port=0,map_fetcher=None,profile_fetcher=None,bounty_fetcher=None,survival_fetcher=None,profession_fetcher=None):
    server=http.server.HTTPServer(("127.0.0.1",port),Handler)
    server.store=store;server.origin=origin;server.timeout=.2;server.map_fetcher=map_fetcher;server.profile_fetcher=profile_fetcher;server.bounty_fetcher=bounty_fetcher;server.survival_fetcher=survival_fetcher;server.profession_fetcher=profession_fetcher
    return server

def main():
    ap=argparse.ArgumentParser();ap.add_argument("--data",type=Path,required=True);ap.add_argument("--socket",type=Path,required=True)
    ap.add_argument("--native-uid",type=int,required=True);ap.add_argument("--socket-gid",type=int,required=True)
    ap.add_argument("--port",type=int,default=8792);ap.add_argument("--origin",default="https://www.hollowdeepmud.com")
    ap.add_argument("--map-socket",type=Path);ap.add_argument("--profile-dashboard",action="store_true");ap.add_argument("--bounty-dashboard",action="store_true");ap.add_argument("--survival-dashboard",action="store_true");ap.add_argument("--profession-dashboard",action="store_true");a=ap.parse_args();os.umask(0o077)
    if not a.data.is_absolute() or not a.socket.is_absolute():raise SystemExit("Use absolute private paths")
    if a.native_uid<=0 or a.native_uid==os.geteuid():raise SystemExit("Require a distinct non-root native service UID")
    info=a.data.lstat()
    if not stat.S_ISDIR(info.st_mode) or info.st_uid!=os.geteuid() or info.st_mode&0o077:raise SystemExit("Require an owner-only data directory")
    db=a.data/"website.sqlite3"
    if db.exists() or db.is_symlink():
        info=db.lstat()
        if not stat.S_ISREG(info.st_mode) or info.st_uid!=os.geteuid() or info.st_nlink!=1 or info.st_mode&0o077:raise SystemExit("Invalid database file")
    if a.map_socket is not None and not a.map_socket.is_absolute():raise SystemExit("Use an absolute map broker socket")
    fetcher=(lambda character,generation:fetch_map(a.map_socket,a.native_uid,a.socket_gid,character,generation)) if a.map_socket else None
    if a.profile_dashboard and not a.map_socket:raise SystemExit("Profile requires the confined broker socket")
    profile_fetcher=(lambda character,generation:fetch_profile(a.map_socket,a.native_uid,a.socket_gid,character,generation)) if a.profile_dashboard else None
    if a.bounty_dashboard and not a.profile_dashboard:raise SystemExit("Bounty dashboard requires profile dashboard")
    bounty_fetcher=(lambda character,generation:fetch_bounty(a.map_socket,a.native_uid,a.socket_gid,character,generation)) if a.bounty_dashboard else None
    if a.survival_dashboard and not a.profile_dashboard:raise SystemExit("Survival dashboard requires profile dashboard")
    survival_fetcher=(lambda character,generation:fetch_survival(a.map_socket,a.native_uid,a.socket_gid,character,generation)) if a.survival_dashboard else None
    if a.profession_dashboard and not a.profile_dashboard:raise SystemExit("Profession dashboard requires profile dashboard")
    profession_fetcher=(lambda character,generation:fetch_profession(a.map_socket,a.native_uid,a.socket_gid,character,generation)) if a.profession_dashboard else None
    store=Store(db);server=make_server(store,a.origin,a.port,fetcher,profile_fetcher,bounty_fetcher,survival_fetcher,profession_fetcher)
    sock=socket.socket(socket.AF_UNIX,socket.SOCK_DGRAM|socket.SOCK_NONBLOCK)
    sock.setsockopt(socket.SOL_SOCKET,socket.SO_PASSCRED,1)
    # Do not unlink an existing socket or arbitrary file.
    sock.bind(str(a.socket));os.chown(a.socket,os.geteuid(),a.socket_gid);os.chmod(a.socket,0o660)
    try:
        while True:
            for _ in range(32):
                if not trusted_proof(sock,store,a.native_uid):break
            server.handle_request()
    finally:
        sock.close();a.socket.unlink();server.server_close()
if __name__=="__main__":main()
