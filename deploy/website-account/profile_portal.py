"""Self-only, read-only native character dashboard; no client identifiers."""
from datetime import datetime, timezone, timedelta
import html
from map_portal import active_identity
from profile_snapshot import SLOTS, WEAPONS, REALMS, validate_profile
from bounty_snapshot import validate_bounty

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
                 timedelta(seconds=p["recorded"])).strftime("%Y-%m-%d %H:%M UTC")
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
                         timedelta(seconds=b["recorded"])).strftime("%Y-%m-%d %H:%M UTC")
                body = header + f'<p class="muted">Last recorded: <time>{esc(stamp)}</time>.</p>'
                body += rows([("Guild rank", b["rank"]), ("Reputation", f'{b["reputation"]:,}'),
                              ("Contracts claimed", f'{b["completed"]:,}')])
                if b["active_id"]:
                    state = "Ready to claim" if b["progress"] == b["required"] else "In progress"
                    body += rows([("Active contract", b["title"]), ("Progress", f'{b["progress"]} / {b["required"]}'),
                                  ("Status", state)])
                else:
                    body += '<p>No active contract.</p>'
                return body + '<p>Use <strong>bounty active</strong> or <strong>bounty guild</strong> in the game. Accept and claim contracts there, not here.</p></section>'
    return header + '<p>Bounty progress is temporarily unavailable.</p></section>'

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
                return handler.reply(200, page("Character dashboard", back + content))
    return handler.reply(503, page("Character dashboard", back + "<p>Character data is temporarily unavailable.</p>"))
