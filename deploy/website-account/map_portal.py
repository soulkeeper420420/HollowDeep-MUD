"""Authenticated, generation-bound map view, read-only game data."""
import html
import appearance
import json
import hmac
import re
from pathlib import Path
from map_snapshot import known_route, validate_graph

PREFIX = "/website-account/"
MAP_CSP = "default-src 'none'; script-src 'self'; style-src 'self'; connect-src 'self'; form-action 'self'; frame-ancestors 'none'; base-uri 'none'"
ASSETS = {PREFIX+"map.js": ("map.js", "text/javascript; charset=utf-8"),
          PREFIX+"map.css": ("map.css", "text/css; charset=utf-8")}
def esc(value):
    return html.escape(str(value), quote=True)

def map_page(character, csrf, prefs=None):
    p=appearance.resolved(prefs)
    return f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<meta name="hd-map-session" content="{esc(csrf)}"><title>Character atlas | HollowDeep</title>
<link rel="stylesheet" href="{PREFIX}map.css"><link rel="stylesheet" href="{PREFIX}appearance.css"><script defer src="{PREFIX}map.js"></script></head>
<body data-depth="{esc(p["map_depth"])}" data-labels="{esc(p["map_labels"])}" data-directions="{esc(p["map_directions"])}"><main class="shell">
<nav><a href="{PREFIX}">← Your account</a><a href="/hollowdeep-site/explorer.php">Explorer's Workbench</a><a href="{PREFIX}appearance">Customize atlas</a></nav>
<header class="hero"><div><p class="eyebrow">HollowDeep</p><h1>Character atlas</h1><p>Discover the realm with {esc(character)}. Only rooms you have seen and paths you have travelled are shown.</p></div><button id="refresh" type="button">Refresh map</button></header>
<p id="status" class="status" role="status" aria-live="polite">Loading your discoveries…</p>
<div id="workspace" hidden>
<section class="summary" aria-label="Exploration summary"><div><strong id="room-count">0</strong><span>Discovered rooms</span></div><div><strong id="link-count">0</strong><span>Travelled directions</span></div><div><strong id="saved-count">0</strong><span>Saved places &amp; routes</span></div></section>
<div class="layout">
<section class="panel atlas"><div class="panelhead"><h2>Explored map</h2><label>Find a room<input id="search" type="search" placeholder="Search discovered rooms" maxlength="80" autocomplete="off"></label></div>
<div class="graph" id="graph" tabindex="0" aria-label="Interactive known room connections"></div><p class="legend">Arrows show travelled directions, not future exits. This is a connection map, not an exact geographic scale.</p>
<div id="search-results" class="room-list" aria-label="Discovered room search results"></div>
</section>
<aside class="panel inspector"><h2>Selected room</h2><h3 id="selected-name">Choose a discovered room</h3><div id="exits"></div>
<form id="marker-form"><h3>Save a marker</h3><label>Marker name<input id="marker-label" maxlength="80" required></label><label>Note<input id="marker-note" maxlength="240"></label><button type="submit">Save marker</button></form>
<hr><h2>Plan a known route</h2><label>From room<select id="route-from"></select></label><label>To room<select id="route-to"></select></label><button id="plan" type="button">Find directions</button><ol id="directions"></ol><p id="route-status" role="status"></p>
<button id="copy" type="button" disabled>Copy directions</button>
<form id="route-form"><label>Route name<input id="route-label" maxlength="80" required></label><button type="submit" id="save-route" disabled>Save route</button></form>
</aside>
</div>
<section class="panel saved"><h2>My saved markers and routes</h2><div id="bookmarks"></div></section>
</div>
<noscript>Your private interactive atlas needs JavaScript enabled. The rest of your website account remains available.</noscript>
</main></body></html>"""

def json_reply(handler, status, payload):
    return handler.reply(status, json.dumps(payload, ensure_ascii=True, separators=(",", ":")), content_type="application/json; charset=utf-8")

def active_identity(store, token, session):
    if session is None or session[0] is None:
        return None
    return store.linked_identity(session[0], token)

def get(handler, token, session):
    server = handler.server
    if not server.map_fetcher:
        return handler.reply(404)
    if handler.path in ASSETS:
        file, mime = ASSETS[handler.path]
        data = (Path(__file__).parent / file).read_bytes()
        if len(data) > 160000:
            return handler.reply(503)
        return handler.reply(200, data, content_type=mime)
    identity = active_identity(server.store, token, session)
    if handler.path == PREFIX+"map":
        if identity is None:
            return handler.reply(403, '<p>Sign in and confirm your character link to open the atlas. <a href="/website-account/">Return to your account</a>.</p>')
        return handler.reply(200, map_page(identity[0],session[1],server.store.get_appearance(session[0],token)), csp=MAP_CSP)
    if session is None or session[0] is None:
        return json_reply(handler,401,{"status":"sign-in-required"})
    if identity is None:
        return json_reply(handler,403,{"status":"link-required"})
    # A page is bound to its creating website session; a stale tab cannot
    # display a different account's discoveries after a sign-in switch.
    if not hmac.compare_digest(handler.headers.get("X-HD-Map-View","").encode(), session[1].encode()):
        return json_reply(handler,403,{"status":"session-changed"})
    if not server.store.rate("map:"+str(session[0]),30):
        return json_reply(handler,429,{"status":"retry-later"})
    result=server.map_fetcher(*identity)
    if result.get("status")!="ok":
        return json_reply(handler,409 if result.get("status")=="not-current" else 503,{"status":result.get("status","unavailable")})
    try:
        graph=validate_graph(result["graph"])
    except (KeyError,ValueError):
        return json_reply(handler,503,{"status":"unavailable"})
    return json_reply(handler,200,{"status":"ok","character":identity[0],"graph":graph,
        "bookmarks":server.store.map_bookmarks(session[0],token)})

def positive_id(value, maximum):
    if not isinstance(value,str) or not re.fullmatch(r"[1-9][0-9]{0,9}",value):
        return None
    integer=int(value)
    return integer if integer<=maximum else None

def post(handler, owner, token, action, fields):
    server=handler.server;store=server.store
    if not server.map_fetcher:
        return handler.reply(404)
    identity=store.linked_identity(owner,token)
    if identity is None:
        return json_reply(handler,403,{"status":"link-required"})
    if not store.rate("map-edit:"+str(owner),30):
        return json_reply(handler,429,{"status":"retry-later"})
    # Ask the broker for the current exact generation before allowing edits.
    # Never trust browser-provided ids to represent discovered rooms.
    result=server.map_fetcher(*identity)
    if result.get("status")!="ok":
        return json_reply(handler,409 if result.get("status")=="not-current" else 503,{"status":result.get("status","unavailable")})
    try:
        graph=validate_graph(result["graph"])
    except (KeyError,ValueError):
        return json_reply(handler,503,{"status":"unavailable"})
    if action=="map-delete":
        item=positive_id(fields.get("id"),0x7fffffff)
        if set(fields)!={"csrf","id"} or item is None or not store.delete_map_bookmark(owner,token,item):
            return json_reply(handler,400,{"status":"invalid-item"})
        return json_reply(handler,200,{"status":"ok","bookmarks":store.map_bookmarks(owner,token)})
    room=positive_id(fields.get("room"),32767);known={r["id"] for r in graph["rooms"]}
    if room not in known:
        return json_reply(handler,400,{"status":"unknown-room"})
    if action=="map-marker":
        if set(fields)!={"csrf","label","room","note"}:
            return json_reply(handler,400,{"status":"invalid-item"})
        kind="marker";dest=None;note=fields["note"]
    else:
        if set(fields)!={"csrf","label","room","destination"}:
            return json_reply(handler,400,{"status":"invalid-item"})
        kind="route";dest=positive_id(fields["destination"],32767);note=""
        if dest==room or dest not in known or known_route(graph,room,dest) is None:
            return json_reply(handler,400,{"status":"no-known-route"})
    if not store.save_map_bookmark(owner,token,kind,fields["label"],room,dest,note):
        return json_reply(handler,400,{"status":"invalid-or-full"})
    return json_reply(handler,200,{"status":"ok","bookmarks":store.map_bookmarks(owner,token)})
