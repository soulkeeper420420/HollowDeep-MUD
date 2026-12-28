"""Self-only, read-only native character dashboard; no client identifiers."""
from datetime import datetime, timezone, timedelta
import html
from map_portal import active_identity
from profile_snapshot import SLOTS, WEAPONS, REALMS, validate_profile
from bounty_snapshot import validate_bounty
from survival_snapshot import validate_survival, reserve_text
from profession_snapshot import validate_profession, progress

PREFIX = "/website-account/"


def esc(value):
    return html.escape(str(value), quote=True)


def rows(items):
    return "<dl>" + "".join(f"<div><dt>{esc(k)}</dt><dd>{esc(v)}</dd></div>" for k, v in items) + "</dl>"


def render(character, profile):
    p = validate_profile(profile)
    s = p["stats"]
    # Arithmetic from epoch also works on a 32-bit platform.
    timestamp = (datetime(1970, 1, 1, tzinfo=timezone.utc) +
                 timedelta(seconds=p["recorded"])).strftime("%Y-%m-%d %H:%M:%S UTC")
    body = (f'<p>Linked character: <strong>{esc(character)}</strong></p>'
            f'<p class="muted">Last recorded: <time>{esc(timestamp)}</time>. '
            'This is a private snapshot, not a real-time combat display. Visit a visible room '
            'in the game and refresh this page for newer information.</p>')
    body += '<div class="profile-grid"><section class="card"><h2>Character statistics</h2>'
    body += rows([("Level", s["level"]), ("Health", f'{s["health"]:,} / {s["health_max"]:,}'),
                  ("Mana", f'{s["mana"]:,} / {s["mana_max"]:,}'),
                  ("Experience", f'{s["experience"]:,}'), ("Gold carried", f'{s["gold"]:,}')])
    body += '</section><section class="card"><h2>Attributes</h2>'
    body += rows((key.capitalize(), s[key]) for key in ("strength", "dexterity", "constitution", "intelligence", "piety"))
    body += '</section><section class="card"><h2>Equipped items</h2>'
    worn = {item["slot"]: item["name"] for item in p["equipment"]}
    body += rows((label, worn.get(slot, "Empty")) for slot, label in enumerate(SLOTS, 1))
    body += '</section><section class="card"><h2>Combat training</h2><h3>Weapons</h3>'
    body += rows((name, f"{points:,} pts") for name, points in zip(WEAPONS, p["weapons"]))
    body += '<h3>Magic realms</h3>' + rows((name, f"{points:,} pts") for name, points in zip(REALMS, p["realms"]))
    body += '</section></div>'
    return body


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
    back = f'<p><a href="{PREFIX}">Return to your account</a> · <a href="{PREFIX}map">Character atlas</a></p>'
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
                content = render(identity[0], result["profile"])
            except (KeyError, ValueError, TypeError):
                pass
            else:
                if server.bounty_fetcher:
                    bounty = server.bounty_fetcher(*identity)
                    if isinstance(bounty, dict) and bounty.get("status") == "not-current":
                        return handler.reply(409, page("Character dashboard", back + "<p>This character link is no longer current.</p>"))
                    content += bounty_card(bounty)
                if server.survival_fetcher:
                    survival = server.survival_fetcher(*identity)
                    if isinstance(survival,dict) and survival.get("status")=="not-current":
                        return handler.reply(409,page("Character dashboard",back+"<p>This character link is no longer current.</p>"))
                    content += survival_card(survival)
                if server.profession_fetcher:
                    profession=server.profession_fetcher(*identity)
                    if isinstance(profession,dict) and profession.get("status")=="not-current":
                        return handler.reply(409,page("Character dashboard",back+"<p>This character link is no longer current.</p>"))
                    content+=profession_card(profession)
                return handler.reply(200, page("Character dashboard", back + content))
    return handler.reply(503, page("Character dashboard", back + "<p>Character data is temporarily unavailable.</p>"))
