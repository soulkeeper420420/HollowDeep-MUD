"""Validated shared defaults and per-account presentation. No native game data."""
from pathlib import Path
import html,json,re,stat,os
PREFIX="/website-account/"
SITE_DEFAULTS=Path("/var/lib/hollowdeep-appearance/site.json")
PALETTES={
    "forest":("#111a15","#1e2b22","#f4ecd8","#dcc28a"),
    "ocean":("#102334","#17394d","#f0f8ff","#83d6e9"),
    "midnight":("#10131c","#202537","#eef0fa","#c7b4ff"),
    "parchment":("#f1e4c6","#fff6df","#30271a","#75451c"),
    "contrast":("#080808","#161616","#ffffff","#ffdf00"),
}
PANELS={"stats":"Character statistics","attributes":"Attributes","equipment":"Equipped items","training":"Combat training","bounty":"Hunter’s Guild","survival":"Survival","professions":"Professions"}
ALLOWED={"theme":set(PALETTES)|{"custom","site"},"font":{"system","serif","mono"},"density":{"compact","comfortable","spacious"},"font_size":{"normal","large","extra"},"layout":{"two","one","wide"},"map_depth":{"1","2","3","4"},"map_labels":{"names","ids","both"},"map_directions":{"on","off"},"map_size":{"small","normal","large"}}
DEFAULT={"theme":"site","font":"system","density":"comfortable","font_size":"normal","layout":"two","map_depth":"2","map_labels":"names","map_directions":"on","map_size":"normal","background":PALETTES["forest"][0],"surface":PALETTES["forest"][1],"text":PALETTES["forest"][2],"accent":PALETTES["forest"][3],"title":"","bio":"","order":",".join(PANELS),"visible":",".join(PANELS)}
SITE_FIELDS=set(DEFAULT)-{"title","bio","order","visible"}
BRAND_DEFAULT={"site_title":"HollowDeep","site_tagline":"The Realm Below"}
COLOR_FIELDS=("background","surface","text","accent")
HEX=re.compile(r"#[0-9a-fA-F]{6}\Z")
def clean_text(value,limit):
    if not isinstance(value,str) or len(value)>limit or any(ord(c)<32 or ord(c)==127 for c in value):raise ValueError("Invalid display text")
    return value.strip()
def validate(values,site=False):
    if not isinstance(values,dict) or set(values)!=(SITE_FIELDS|set(BRAND_DEFAULT) if site else set(DEFAULT)):raise ValueError("Invalid preference fields")
    out={}
    for key in ALLOWED:
        value=values[key]
        if not isinstance(value,str) or value not in ALLOWED[key] or (site and key=="theme" and value=="site"):raise ValueError("Invalid "+key)
        out[key]=value
    for key in COLOR_FIELDS:
        value=values[key]
        if not isinstance(value,str) or not HEX.fullmatch(value):raise ValueError("Invalid color")
        out[key]=value.lower()
    if site:
        out["site_title"]=clean_text(values["site_title"],48)
        out["site_tagline"]=clean_text(values["site_tagline"],72)
        if not out["site_title"]:raise ValueError("Missing site title")
    else:
        out["title"]=clean_text(values["title"],64);out["bio"]=clean_text(values["bio"],300)
        order=values["order"];visible=values["visible"]
        if not isinstance(order,str) or not isinstance(visible,str):raise ValueError("Invalid panels")
        ordered=order.split(",");shown=visible.split(",") if visible else []
        if len(ordered)!=len(PANELS) or set(ordered)!=set(PANELS) or len(shown)!=len(set(shown)) or not set(shown)<=set(PANELS) or not shown:raise ValueError("Invalid panels")
        out["order"]=order;out["visible"]=",".join(k for k in ordered if k in shown)
    return out
def site_defaults(path=SITE_DEFAULTS):
    base={k:v for k,v in DEFAULT.items() if k in SITE_FIELDS};base["theme"]="forest";base.update(BRAND_DEFAULT)
    try:
        # Read only a bounded regular config, never follow a symlink.
        fd=os.open(path,os.O_RDONLY|os.O_NONBLOCK|os.O_NOFOLLOW)
        try:
            meta=os.fstat(fd)
            if not stat.S_ISREG(meta.st_mode) or meta.st_size>4096:raise ValueError("Unsafe defaults")
            raw=os.read(fd,4097)
            if len(raw)>4096:raise ValueError("Too large")
        finally:os.close(fd)
        return validate(json.loads(raw),site=True)
    except (OSError,ValueError,UnicodeError):return base
def resolved(prefs,site=None):
    site=site_defaults() if site is None else validate(site,site=True)
    p=dict(DEFAULT) if prefs is None else validate(prefs)
    if p["theme"]=="site":
        # Theme/site inheritance affects colors. Other personal settings are
        # still independently editable; never overwrite stored choices.
        palette=site
    else:palette=p
    colors=PALETTES.get(palette["theme"])
    if colors:
        for k,v in zip(COLOR_FIELDS,colors):p[k]=v
    else:
        for k in COLOR_FIELDS:p[k]=palette[k]
    if prefs is None:
        for k in SITE_FIELDS-COLOR_SET-{"theme"}:p[k]=site[k]
    return p
COLOR_SET=set(COLOR_FIELDS)
def luminance(color):
    f=lambda x:x/12.92 if x<=.04045 else ((x+.055)/1.055)**2.4
    r,g,b=(f(int(color[i:i+2],16)/255) for i in (1,3,5))
    return .2126*r+.7152*g+.0722*b
def readable(accent):
    return "#000000" if luminance(accent)>.179 else "#ffffff"
def css(prefs,site=None):
    p=resolved(prefs,site)
    # CSS is generated exclusively from exact palettes, hex colors, and
    # finite identifier mappings. User text is never interpolated into CSS.
    font={"system":"system-ui,sans-serif","serif":"Georgia,serif","mono":"ui-monospace,monospace"}[p["font"]]
    size={"normal":16,"large":18,"extra":20}[p["font_size"]]
    padding={"compact":12,"comfortable":20,"spacious":30}[p["density"]]
    bg,surface,ink,accent=(p[k] for k in COLOR_FIELDS);button=readable(accent)
    cols={"one":"1fr","two":"repeat(2,minmax(0,1fr))","wide":"repeat(3,minmax(0,1fr))"}[p["layout"]]
    graph={"small":390,"normal":600,"large":850}[p["map_size"]]
    return f""":root{{--bg:{bg};--panel:{surface};--ink:{ink};--quiet:{ink};--gold:{accent};--gold-ink:{button};--border:{accent};--green:{accent};color-scheme:{'light' if luminance(bg)>.179 else 'dark'}}}
body{{background:{bg};color:{ink};font-family:{font};font-size:{size}px}}
a,h1,h2,h3,.summary strong{{color:{accent}}}h1,h2,h3{{font-family:{font}}}
.card,.panel,.summary>div,.status,.notice,.saved-item{{background:{surface};border-color:{accent};color:{ink}}}
.card,.panel{{padding:{padding}px}}label,.muted,small,.legend,.profile-grid dt,.hero p:not(.eyebrow),#route-status{{color:{ink}}}
input,select,textarea,code,.graph{{background:{bg};color:{ink};border-color:{accent}}}button,.button{{background:{accent};color:{button};border-color:{accent}}}
button.secondary,.room-list button,.exit{{background:{surface};color:{ink};border-color:{accent}}}
button:focus-visible,a:focus-visible,input:focus-visible,select:focus-visible{{outline:3px solid {accent};outline-offset:3px}}
.profile-grid{{grid-template-columns:{cols};gap:{padding//2}px}}
select,textarea{{display:block;box-sizing:border-box;width:100%;margin-top:6px;padding:10px;font:inherit;border:1px solid {accent};border-radius:6px}}input[type=checkbox]{{width:auto;margin:0 8px 0 0;vertical-align:middle}}input[type=color]{{height:44px;padding:4px}}.profile-grid .card{{margin:0;min-width:0}}
main.account-wide{{max-width:{'1200px' if p['layout']=='wide' else '760px'}}}
.graph svg{{min-width:{graph}px}}.map-edge,.room-node rect{{stroke:{accent}}}.room-node rect{{fill:{surface}}}.room-node text,.edge-label{{fill:{ink}}}.edge-label{{stroke:{bg}}}.arrow-tip{{fill:{accent}}}.room-node.selected rect,.room-node:hover rect{{fill:{bg};stroke:{accent}}}.route-edge,.room-node.marked rect{{stroke:{ink}}}
@media(max-width:650px){{.profile-grid{{grid-template-columns:1fr}}.card,.panel{{padding:min({padding}px,16px)}}}}
"""
def esc(x):return html.escape(str(x),quote=True)
def select(key,options,value):
    return '<select name="'+key+'">'+''.join(f'<option value="{esc(v)}"{" selected" if v==value else ""}>{esc(label)}</option>' for v,label in options)+'</select>'
def editor(prefs,csrf):
    p=dict(DEFAULT) if prefs is None else validate(prefs)
    if prefs is None:
        site=site_defaults()
        for key in SITE_FIELDS-{"theme"}:p[key]=site[key]
    def field(key,label,options):return f'<label>{esc(label)}{select(key,options,p[key])}</label>'
    body=f'<p><a href="{PREFIX}">Your account</a> · <a href="{PREFIX}profile">Character dashboard</a> · <a href="{PREFIX}map">Character atlas</a></p><p>Personal appearance follows your website account. It never edits native character information or changes which rooms are known.</p><form method="post" action="{PREFIX}appearance"><input type="hidden" name="csrf" value="{esc(csrf)}">'
    body+='<section class="card"><h2>Appearance</h2>'
    body+=field("theme","Theme",[(k,k.title()) for k in ("site",*PALETTES,"custom")])
    for k in COLOR_FIELDS:body+=f'<label>{k.title()} color (custom theme)<input type="color" name="{k}" value="{esc(p[k])}" required></label>'
    for k,label in (("font","Font family"),("font_size","Text size"),("density","Spacing"),("layout","Dashboard columns")):
        body+=field(k,label,[(x,x.title()) for x in sorted(ALLOWED[k])])
    body+='</section><section class="card"><h2>Profile personalization</h2>'
    body+=f'<label>Personal headline<input name="title" maxlength="64" value="{esc(p["title"])}"></label><label>Private profile note<textarea name="bio" maxlength="300" rows="3">{esc(p["bio"])}</textarea></label><p>These are private website labels. Your actual character name and stats stay unchanged.</p>'
    order=p["order"].split(",");visible=set(p["visible"].split(","))
    for i,key in enumerate(order):
        body+=f'<label>Panel {i+1}{select("order"+str(i),list(PANELS.items()),key)}</label>'
    for key,label in PANELS.items():body+=f'<label><input type="checkbox" name="show-{key}" value="yes"{" checked" if key in visible else ""}> Show {esc(label)}</label>'
    body+='</section><section class="card"><h2>Atlas preferences</h2>'
    for k,label in (("map_depth","Nearby connection depth"),("map_labels","Room labels"),("map_directions","Direction labels"),("map_size","Map scale")):
        body+=field(k,label,[(x,x.title()) for x in sorted(ALLOWED[k])])
    body+='</section><button>Save preferences</button></form>'
    return body+f'<form method="post" action="{PREFIX}appearance-reset"><input type="hidden" name="csrf" value="{esc(csrf)}"><button>Reset to website defaults</button></form>'
def form_values(fields):
    allowed=set(DEFAULT)-{"order","visible"}
    order_keys={"order"+str(i) for i in range(len(PANELS))}
    shows={"show-"+k for k in PANELS}
    if set(fields)-{"csrf"}-allowed-order_keys-shows or not (allowed|order_keys)<=set(fields):raise ValueError("Invalid form fields")
    if any(fields[k]!="yes" for k in shows&set(fields)):raise ValueError("Invalid visibility")
    p={key:fields[key] for key in allowed}
    p["order"]=",".join(fields["order"+str(i)] for i in range(len(PANELS)))
    p["visible"]=",".join(k for k in PANELS if "show-"+k in fields)
    return validate(p)
