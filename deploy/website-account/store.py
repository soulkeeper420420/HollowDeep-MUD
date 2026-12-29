"""Independent website identities. No native passwords or player records read."""
import hashlib
import json
from appearance import validate
import hmac
import re
import secrets
import sqlite3
import time

NAME = re.compile(r"[a-z0-9_]{3,24}\Z", re.ASCII)
CHAR = re.compile(r"[A-Za-z]{3,19}\Z", re.ASCII)
HEX = re.compile(r"[0-9a-f]{32}\Z", re.ASCII)
TOKEN = re.compile(r"[0-9a-f]{64}\Z", re.ASCII)
SESSION_SECONDS = 12 * 3600
PAIR_SECONDS = 600
CAP = 10000

def digest(value):
    return hashlib.sha256(value.encode("ascii")).hexdigest()

def password_hash(password, salt):
    return hashlib.scrypt(password.encode("utf-8"), salt=salt,
                          n=32768, r=8, p=3, maxmem=64*1024*1024, dklen=32)

def valid_login_password(password):
    # Existing accounts may use the previous 12–128 character policy.
    # Never truncate or rehash a password merely because registration changed.
    return isinstance(password, str) and 3 <= len(password) <= 128 and len(password.encode("utf-8")) <= 256 and "\x00" not in password

def valid_new_password(password):
    return valid_login_password(password) and len(password) <= 16

class Store:
    def __init__(self, path, clock=time.time):
        self.db = sqlite3.connect(path, timeout=3, isolation_level=None)
        self.db.execute("PRAGMA foreign_keys=ON")
        self.db.execute("PRAGMA journal_mode=WAL")
        self.db.executescript("""
        CREATE TABLE IF NOT EXISTS users(id INTEGER PRIMARY KEY,name TEXT UNIQUE NOT NULL,
          salt BLOB NOT NULL, password BLOB NOT NULL);
        CREATE TABLE IF NOT EXISTS sessions(hash TEXT PRIMARY KEY,owner INTEGER REFERENCES users(id) ON DELETE CASCADE,
          csrf TEXT NOT NULL, expires INTEGER NOT NULL);
        CREATE TABLE IF NOT EXISTS pairing(hash TEXT PRIMARY KEY,owner INTEGER NOT NULL UNIQUE REFERENCES users(id) ON DELETE CASCADE,
          session TEXT NOT NULL REFERENCES sessions(hash) ON DELETE CASCADE, expires INTEGER NOT NULL,
          generation TEXT UNIQUE, character TEXT);
        CREATE TABLE IF NOT EXISTS links(owner INTEGER NOT NULL UNIQUE REFERENCES users(id) ON DELETE CASCADE,
          generation TEXT NOT NULL UNIQUE, character TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS rates(bucket TEXT PRIMARY KEY, start INTEGER NOT NULL, count INTEGER NOT NULL);
        CREATE TABLE IF NOT EXISTS map_bookmarks(id INTEGER PRIMARY KEY, owner INTEGER NOT NULL REFERENCES links(owner) ON DELETE CASCADE,
          generation TEXT NOT NULL, kind TEXT NOT NULL CHECK(kind IN ('marker','route')),
          label TEXT NOT NULL, room INTEGER NOT NULL, destination INTEGER, note TEXT NOT NULL);
        CREATE INDEX IF NOT EXISTS map_bookmark_owner_generation ON map_bookmarks(owner,generation);
        CREATE TABLE IF NOT EXISTS website_appearance(owner INTEGER PRIMARY KEY REFERENCES users(id) ON DELETE CASCADE,
          preferences TEXT NOT NULL CHECK(length(preferences)<=4096));
        """)
        self.clock = clock
        self.fake_salt = secrets.token_bytes(16)
    def now(self):
        return int(self.clock())
    def sweep(self):
        self.db.execute("DELETE FROM pairing WHERE expires<=?",(self.now(),))
        self.db.execute("DELETE FROM sessions WHERE expires<=?",(self.now(),))
        self.db.execute("DELETE FROM rates WHERE start<=?",(self.now()-600,))
    def rate(self,bucket,limit=8):
        self.sweep()
        row=self.db.execute("SELECT start,count FROM rates WHERE bucket=?",(bucket,)).fetchone()
        if row and row[1]>=limit: return False
        if not row and self.db.execute("SELECT COUNT(*) FROM rates").fetchone()[0]>=CAP:return False
        self.db.execute("INSERT INTO rates VALUES(?,?,1) ON CONFLICT(bucket) DO UPDATE SET count=count+1",(bucket,self.now()))
        return True
    def register(self,name,password):
        name=name.lower()
        if not NAME.fullmatch(name) or not valid_new_password(password):return None
        if self.db.execute("SELECT COUNT(*) FROM users").fetchone()[0]>=CAP:return None
        salt=secrets.token_bytes(16); hashed=password_hash(password,salt)
        try:return self.db.execute("INSERT INTO users(name,salt,password) VALUES(?,?,?)",(name,salt,hashed)).lastrowid
        except sqlite3.IntegrityError:return None
    def authenticate(self,name,password):
        name=name.lower()
        if not NAME.fullmatch(name) or not valid_login_password(password):return None
        row=self.db.execute("SELECT id,salt,password FROM users WHERE name=?",(name,)).fetchone()
        actual=password_hash(password,row[1] if row else self.fake_salt)
        return row[0] if row and hmac.compare_digest(actual,row[2]) else None
    def session(self,token):
        if not isinstance(token,str) or not TOKEN.fullmatch(token):return None
        self.sweep()
        row=self.db.execute("SELECT owner,csrf,expires FROM sessions WHERE hash=?",(digest(token),)).fetchone()
        return row
    def create_session(self,owner=None):
        self.sweep()
        if self.db.execute("SELECT COUNT(*) FROM sessions").fetchone()[0]>=CAP:raise ValueError("Session capacity")
        token=secrets.token_hex(32); csrf=secrets.token_hex(32)
        self.db.execute("INSERT INTO sessions VALUES(?,?,?,?)",(digest(token),owner,csrf,self.now()+SESSION_SECONDS))
        return token
    def rotate(self,old,owner):
        if old and TOKEN.fullmatch(old): self.db.execute("DELETE FROM sessions WHERE hash=?",(digest(old),))
        return self.create_session(owner)
    def logout(self,token):
        if TOKEN.fullmatch(token): self.db.execute("DELETE FROM sessions WHERE hash=?",(digest(token),))
    def name(self,owner):
        return self.db.execute("SELECT name FROM users WHERE id=?",(owner,)).fetchone()[0]
    def link(self,owner):
        row=self.db.execute("SELECT character FROM links WHERE owner=?",(owner,)).fetchone()
        return row[0] if row else None
    def start_pair(self,owner,token):
        session=self.session(token)
        if session is None or session[0]!=owner or self.link(owner):return None
        code=secrets.token_hex(16)
        self.db.execute("DELETE FROM pairing WHERE owner=?",(owner,))
        self.db.execute("INSERT INTO pairing(hash,owner,session,expires) VALUES(?,?,?,?)",(digest(code),owner,digest(token),self.now()+PAIR_SECONDS))
        return code
    def native_proof(self,code,generation,character):
        if not HEX.fullmatch(code) or not HEX.fullmatch(generation) or not CHAR.fullmatch(character):return False
        self.sweep()
        try:
            result=self.db.execute("""UPDATE pairing SET generation=?,character=? WHERE hash=? AND generation IS NULL
              AND expires>? AND NOT EXISTS(SELECT 1 FROM links WHERE generation=? OR owner=pairing.owner)""",
                (generation,character,digest(code),self.now(),generation))
            return result.rowcount==1
        except sqlite3.IntegrityError:return False
    def candidate(self,owner,token):
        if not TOKEN.fullmatch(token):return None
        self.sweep()
        row=self.db.execute("SELECT character FROM pairing WHERE owner=? AND session=? AND generation IS NOT NULL",
                            (owner,digest(token))).fetchone()
        return row[0] if row else None
    def confirm(self,owner,token):
        if not TOKEN.fullmatch(token):return False
        self.sweep()
        self.db.execute("BEGIN IMMEDIATE")
        try:
            row=self.db.execute("""SELECT generation,character FROM pairing WHERE owner=? AND session=?
             AND generation IS NOT NULL AND expires>?""",(owner,digest(token),self.now())).fetchone()
            if not row:
                self.db.execute("ROLLBACK");return False
            self.db.execute("INSERT INTO links VALUES(?,?,?)",(owner,*row))
            self.db.execute("DELETE FROM pairing WHERE owner=?",(owner,))
            self.db.execute("COMMIT");return True
        except sqlite3.IntegrityError:
            self.db.execute("ROLLBACK");return False
    def cancel(self,owner,token):
        if TOKEN.fullmatch(token):self.db.execute("DELETE FROM pairing WHERE owner=? AND session=?",(owner,digest(token)))

    def linked_identity(self,owner,token):
        """Only recover a confirmed generation through the current website session."""
        session=self.session(token)
        if session is None or owner is None or session[0]!=owner:return None
        row=self.db.execute("SELECT character,generation FROM links WHERE owner=?",(owner,)).fetchone()
        if not row or not CHAR.fullmatch(row[0]) or not HEX.fullmatch(row[1]):return None
        return row
    def map_bookmarks(self,owner,token):
        identity=self.linked_identity(owner,token)
        if identity is None:return []
        rows=self.db.execute("SELECT id,kind,label,room,destination,note FROM map_bookmarks WHERE owner=? AND generation=? ORDER BY id",(owner,identity[1])).fetchall()
        return [dict(zip(("id","kind","label","room","destination","note"),row)) for row in rows]
    def save_map_bookmark(self,owner,token,kind,label,room,destination,note):
        identity=self.linked_identity(owner,token)
        if identity is None:return False
        if kind not in ("marker","route") or not isinstance(label,str) or not isinstance(note,str):return False
        label=label.strip();note=note.strip()
        if not 1<=len(label)<=80 or len(note)>240 or any(ord(c)<32 or ord(c)==127 for c in label+note):return False
        if type(room) is not int or not 1<=room<=32767:return False
        if kind=="route":
            if type(destination) is not int or not 1<=destination<=32767 or room==destination:return False
        elif destination is not None:return False
        if self.db.execute("SELECT COUNT(*) FROM map_bookmarks WHERE owner=? AND generation=?",(owner,identity[1])).fetchone()[0]>=80:return False
        self.db.execute("INSERT INTO map_bookmarks(owner,generation,kind,label,room,destination,note) VALUES(?,?,?,?,?,?,?)",(owner,identity[1],kind,label,room,destination,note))
        return True
    def delete_map_bookmark(self,owner,token,bookmark):
        identity=self.linked_identity(owner,token)
        if identity is None or type(bookmark) is not int or not 1<=bookmark<=0x7fffffff:return False
        return self.db.execute("DELETE FROM map_bookmarks WHERE id=? AND owner=? AND generation=?",(bookmark,owner,identity[1])).rowcount==1

    def get_appearance(self,owner,token):
        session=self.session(token)
        if session is None or owner is None or session[0]!=owner:return None
        row=self.db.execute("SELECT preferences FROM website_appearance WHERE owner=?",(owner,)).fetchone()
        if not row:return None
        try:return validate(json.loads(row[0]))
        except (ValueError,TypeError):return None
    def save_appearance(self,owner,token,preferences):
        session=self.session(token)
        if session is None or owner is None or session[0]!=owner:return False
        try:encoded=json.dumps(validate(preferences),ensure_ascii=True,separators=(",",":"))
        except (ValueError,TypeError):return False
        if len(encoded)>4096:return False
        self.db.execute("INSERT INTO website_appearance(owner,preferences) VALUES(?,?) ON CONFLICT(owner) DO UPDATE SET preferences=excluded.preferences",(owner,encoded))
        return True
    def reset_appearance(self,owner,token):
        session=self.session(token)
        if session is None or owner is None or session[0]!=owner:return False
        self.db.execute("DELETE FROM website_appearance WHERE owner=?",(owner,))
        return True
