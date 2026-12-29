"""Self-only, read-only native character dashboard; no client identifiers."""
from datetime import datetime, timezone, timedelta
import html
import appearance
from map_portal import active_identity
from profile_snapshot import SLOTS, WEAPONS, REALMS, validate_profile
from bounty_snapshot import validate_bounty, FACTIONS, REWARD_THRESHOLDS, faction_rank
from survival_snapshot import validate_survival, reserve_text
from profession_snapshot import validate_profession, progress

PREFIX = "/website-account/"


def esc(value):
    return html.escape(str(value), quote=True)


def rows(items):
    return "<dl>" + "".join(f"<div><dt>{esc(k)}</dt><dd>{esc(v)}</dd></div>" for k, v in items) + "</dl>"


def render(character, profile, preferences=None, extra=None):
    p = validate_profile(profile);s = p["stats"]
    prefs=appearance.resolved(preferences)
    timestamp = (datetime(1970, 1, 1, tzinfo=timezone.utc) +
                 timedelta(seconds=p["recorded"])).strftime("%Y-%m-%d %H:%M:%S UTC")
    body = (f'<p>Linked character: <strong>{esc(character)}</strong></p>'
            f'<p class="muted">Last recorded: <time>{esc(timestamp)}</time>. '
            'This is a private snapshot, not a real-time combat display. Visit a visible room '
            'in the game and refresh this page for newer information.</p>')
    if prefs["title"]:body+=f'<h2>{esc(prefs["title"])}</h2>'
    if prefs["bio"]:body+=f'<p class="notice">{esc(prefs["bio"])}</p>'
    cards={}
    def card(title,content):return '<section class="card"><h2>'+esc(title)+'</h2>'+content+'</section>'
    cards["stats"]=card("Character statistics",rows([("Level", s["level"]), ("Health", f'{s["health"]:,} / {s["health_max"]:,}'),
                  ("Mana", f'{s["mana"]:,} / {s["mana_max"]:,}'),
                  ("Experience", f'{s["experience"]:,}'), ("Gold carried", f'{s["gold"]:,}')]))
    cards["attributes"]=card("Attributes",rows((key.capitalize(),s[key]) for key in ("strength","dexterity","constitution","intelligence","piety")))
    worn={item["slot"]:item["name"] for item in p["equipment"]}
    cards["equipment"]=card("Equipped items",rows((label,worn.get(slot,"Empty")) for slot,label in enumerate(SLOTS,1)))
    cards["training"]=card("Combat training","<h3>Weapons</h3>"+rows((name,f"{points:,} pts") for name,points in zip(WEAPONS,p["weapons"]))+
        "<h3>Magic realms</h3>"+rows((name,f"{points:,} pts") for name,points in zip(REALMS,p["realms"])))
    if extra:cards.update(extra)
    shown=set(prefs["visible"].split(","))
    return body+'<div class="profile-grid">'+''.join(cards[k] for k in prefs["order"].split(",") if k in shown and k in cards)+'</div>'


def faction_section(b):
    if "standing" not in b:
        return ('<h3>Regional factions</h3><p>Regional standing has not been recorded in this older snapshot. '
                'Visit a visible room in the game to refresh it.</p>')
    body = '<h3>Regional factions</h3><p>Each region advances independently. Standing is not spent when redeeming gear.</p>'
    for i, (town, name, desk, key, rewards) in enumerate(FACTIONS):
        points = b["standing"][i]
        rank, target = faction_rank(points)
        next_rank = (f"{target-points:,} more to {faction_rank(target)[0]}" if target is not None
                     else "Highest rank reached")
        body += f'<h4>{esc(name)}</h4>' + rows([("Standing", f"{points:,}"), ("Rank", rank),
                                                  ("Next rank", next_rank), ("Guild desk", desk)])
        body += '<ul>'
        for j, (reward_key, reward_name) in enumerate(rewards):
            threshold = REWARD_THRESHOLDS[j]
            if b["redeemed"] & (1 << (2*i+j)):
                status = "Redeemed"
            elif points >= threshold:
                status = f"Eligible at last sync — bounty redeem {reward_key}"
            else:
                status = f"{threshold-points:,} more standing"
            body += f'<li>{esc(reward_name)} ({threshold} standing) — {esc(status)}</li>'
        body += f'</ul><p>In game: <code>bounty faction {esc(key)}</code></p>'
    return body + '<p>Daily regional claims build standing. Weekly elite hunts grant global reputation only. Redemption takes place in the game, subject to inventory and eligibility checks.</p>'

def bounty_card(result):
    header = '<section class="card"><h2>Hunter’s Guild and bounties</h2>'
    if isinstance(result, dict):
        if result.get("status") == "not-recorded":
            return header + '<p>No bounty summary recorded yet. Visit a visible room in the game.</p></section>'
        if result.get("status") == "ok":
            try:
                b = validate_bounty(result["bounty"])
            except (KeyError, ValueError, TypeError):
                pass
            else:
                stamp = (datetime(1970, 1, 1, tzinfo=timezone.utc) +
                         timedelta(seconds=b["recorded"])).strftime("%Y-%m-%d %H:%M:%S UTC")
                body = header + f'<p class="muted">Last recorded: <time>{esc(stamp)}</time>. This is a saved snapshot; a website refresh does not record new game progress.</p>'
                body += rows([("Guild rank", b["rank"]), ("Reputation", f'{b["reputation"]:,}'),
                              ("Contracts claimed", f'{b["completed"]:,}')])
                if b["active_id"]:
                    state = "Ready to claim at last sync" if b["progress"] == b["required"] else "In progress at last sync"
                    body += rows([("Active contract", b["title"]), ("Progress", f'{b["progress"]} / {b["required"]}'),
                                  ("Status", state)])
                else:
                    body += '<p>No active contract.</p>'
                body += faction_section(b)
                return body + '<p>Use <strong>bounty active</strong> or <strong>bounty guild</strong> in the game. Accept and claim contracts there, not here.</p></section>'
    return header + '<p>Bounty progress is temporarily unavailable.</p></section>'

def survival_card(result):
    header='<section class="card"><h2>Survival and gathering</h2>'
    text="Survival progress is temporarily unavailable."
    if isinstance(result,dict) and result.get("status")=="not-recorded":
        text="No survival snapshot has been recorded yet."
    if isinstance(result,dict) and result.get("status")=="ok":
        try:s=validate_survival(result["survival"])
        except (KeyError,ValueError,TypeError):pass
        else:
            stamp=(datetime(1970,1,1,tzinfo=timezone.utc)+timedelta(seconds=s["recorded"])).strftime("%Y-%m-%d %H:%M:%S UTC")
            header+=f'<p class="muted">Last recorded: <time>{esc(stamp)}</time>. Reserves and gathering recovery advance only in the game; this page is a snapshot.</p>'
            if s["state"]==1:
                wait=s["gather_wait"]
                recovery=f"{wait//60}m {wait%60:02d}s online remaining" if wait else "Cooldown ready"
                return header+rows([("Hunger (food)",reserve_text(s["food"],3600,s["food_empty"])),
                    ("Thirst (water)",reserve_text(s["water"],2700,s["water_empty"])),
                    ("Gathering recovery at last sync",recovery)])+'<p>Use <strong>provisions</strong> or <strong>crafts</strong> in the game for current status and available actions.</p></section>'
            text={2:"Survival reserves have not been recorded yet.",3:"Survival is paused or unavailable.",4:"This character is exempt from survival needs."}[s["state"]]
    return header+f"<p>{esc(text)}</p></section>"

def profession_card(result):
    header='<section class="card"><h2>Profession levels</h2>'
    text="Profession progress is temporarily unavailable."
    if isinstance(result,dict) and result.get("status")=="not-recorded":
        text="No profession snapshot has been recorded yet."
    if isinstance(result,dict) and result.get("status")=="ok":
        try:s=validate_profession(result["profession"])
        except (KeyError,ValueError,TypeError):pass
        else:
            stamp=(datetime(1970,1,1,tzinfo=timezone.utc)+timedelta(seconds=s["recorded"])).strftime("%Y-%m-%d %H:%M:%S UTC")
            header+=f'<p class="muted">Last recorded: <time>{esc(stamp)}</time>. Only successful committed native actions count; this is not a live tracker.</p>'
            if s["state"] in (1,2):
                return header+rows([(name.capitalize(),progress(s[name])) for name in ("fishing","foraging","cooking")])+'<p>Use <strong>crafts</strong> in the game to check your training and recipes.</p></section>'
    return header+f"<p>{esc(text)}</p></section>"

def get(handler, token, session, page):
    server = handler.server
    if not server.profile_fetcher:
        return handler.reply(404)
    identity = active_identity(server.store, token, session)
    back = f'<p><a href="{PREFIX}">Return to your account</a> · <a href="{PREFIX}map">Character atlas</a> · <a href="/website-account/appearance">Customize</a></p>'
    if identity is None:
        return handler.reply(403, page("Character dashboard", back + "<p>Sign in and confirm your own character link to view your dashboard.</p>"))
    if not server.store.rate("profile:" + str(session[0]), 30):
        return handler.reply(429, page("Character dashboard", back + "<p>Please wait before refreshing.</p>"))
    result = server.profile_fetcher(*identity)
    if isinstance(result, dict):
        status = result.get("status")
        if status == "not-current":
            return handler.reply(409, page("Character dashboard", back + "<p>This character link is no longer current.</p>"))
        if status == "not-recorded":
            return handler.reply(200, page("Character dashboard", back + "<p>No profile has been recorded yet. Enter the realm with the linked character, look at a visible room and refresh.</p>"))
        if status == "ok":
            try:
                validate_profile(result["profile"])
            except (KeyError, ValueError, TypeError):
                pass
            else:
                extra={}
                if server.bounty_fetcher:
                    bounty = server.bounty_fetcher(*identity)
                    if isinstance(bounty, dict) and bounty.get("status") == "not-current":
                        return handler.reply(409, page("Character dashboard", back + "<p>This character link is no longer current.</p>"))
                    extra["bounty"]=bounty_card(bounty)
                if server.survival_fetcher:
                    survival = server.survival_fetcher(*identity)
                    if isinstance(survival,dict) and survival.get("status")=="not-current":
                        return handler.reply(409,page("Character dashboard",back+"<p>This character link is no longer current.</p>"))
                    extra["survival"]=survival_card(survival)
                if server.profession_fetcher:
                    profession=server.profession_fetcher(*identity)
                    if isinstance(profession,dict) and profession.get("status")=="not-current":
                        return handler.reply(409,page("Character dashboard",back+"<p>This character link is no longer current.</p>"))
                    extra["professions"]=profession_card(profession)
                prefs=server.store.get_appearance(session[0],token)
                return handler.reply(200,page("Character dashboard",back+render(identity[0],result["profile"],prefs,extra)))
    return handler.reply(503, page("Character dashboard", back + "<p>Character data is temporarily unavailable.</p>"))
