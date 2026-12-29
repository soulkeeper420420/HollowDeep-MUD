"""Real Chromium HTTPS replay of the private atlas; synthetic accounts only."""
import os
from pathlib import Path
import ssl
import subprocess
import tempfile
import threading
from playwright.sync_api import sync_playwright, expect
from service import make_server, COOKIE
from store import Store
from test_linked_map import A,B,GRAPH,OTHER
from test_character_profile import PROFILE
from test_bounty_dashboard import BOUNTY
from test_survival_dashboard import SURVIVAL
from test_profession_dashboard import PROFESSION

def main():
    with tempfile.TemporaryDirectory(prefix="hd-linked-map-browser-") as td:
        d=Path(td);cert=d/"cert.pem";key=d/"key.pem"
        subprocess.run(["openssl","req","-x509","-newkey","rsa:2048","-nodes","-days","1","-subj","/CN=localhost","-keyout",str(key),"-out",str(cert)],check=True,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
        ready=threading.Event();state={"graph":GRAPH,"current":A}
        def serve():
            store=Store(d/"website.sqlite3")
            users=[store.register(n,"fixture-password") for n in ("explorerweb","rangerweb")]
            tokens=[store.create_session(u) for u in users]
            for user,token,gen in zip(users,tokens,(A,B)):
                assert store.native_proof(store.start_pair(user,token),gen,"Explorer")
                assert store.confirm(user,token)
            def fetch(name,gen):
                if gen!=state["current"]:return {"status":"not-current"}
                return {"status":"ok","graph":state["graph"] if gen==A else OTHER}
            def fetch_profile(name,gen):
                if gen!=state["current"]:return {"status":"not-current"}
                if gen==B:return {"status":"not-recorded"}
                return {"status":"ok","profile":PROFILE}
            def fetch_bounty(name,gen):
                if gen!=state["current"]:return {"status":"not-current"}
                if gen==B:return {"status":"not-recorded"}
                return {"status":"ok","bounty":BOUNTY}
            def fetch_survival(name,gen):
                if gen!=state["current"]:return {"status":"not-current"}
                return {"status":"ok","survival":SURVIVAL}
            def fetch_profession(name,gen):
                if gen!=state["current"]:return {"status":"not-current"}
                return {"status":"ok","profession":PROFESSION}
            server=make_server(store,"https://localhost",map_fetcher=fetch,profile_fetcher=fetch_profile,bounty_fetcher=fetch_bounty,survival_fetcher=fetch_survival,profession_fetcher=fetch_profession)
            origin=f"https://127.0.0.1:{server.server_port}";server.origin=origin
            context=ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER);context.load_cert_chain(cert,key)
            server.socket=context.wrap_socket(server.socket,server_side=True)
            state.update(server=server,origin=origin,tokens=tokens)
            ready.set();server.serve_forever();server.server_close();store.db.close()
        thread=threading.Thread(target=serve);thread.start();assert ready.wait(10)
        try:
            with sync_playwright() as p:
                executable=os.environ.get("CHROMIUM_PATH")
                browser=p.chromium.launch(headless=True,executable_path=executable,args=["--no-sandbox"])
                ctx=browser.new_context(ignore_https_errors=True,extra_http_headers={"X-Real-IP":"127.0.0.1"},viewport={"width":1240,"height":900})
                def sign_in(context,index):
                    context.add_cookies([{"name":COOKIE,"value":state["tokens"][index],"domain":"127.0.0.1","path":"/website-account/","secure":True,"httpOnly":True,"sameSite":"Strict"}])
                sign_in(ctx,0);page=ctx.new_page();errors=[]
                page.on("pageerror",lambda err:errors.append(str(err)))
                def open_map(page):
                    page.goto(state["origin"]+"/website-account/map")
                    expect(page.get_by_role("heading",name="Character atlas")).to_be_visible()
                    expect(page.locator("#room-count")).to_have_text(str(len(state["graph"]["rooms"])),timeout=10000)
                    expect(page.locator("#workspace")).to_be_visible()
                open_map(page)
                expect(page.get_by_role("button",name="Oceancrest Fountain",exact=True).first).to_be_visible()
                page.locator("#search").fill("Main")
                expect(page.locator("#search-results").get_by_role("button",name="Main Street")).to_be_visible()
                page.locator("#search-results").get_by_role("button",name="Main Street").click()
                expect(page.locator("#selected-name")).to_have_text("Main Street")
                page.locator("#marker-label").fill("<img src=x onerror=alert(1)>")
                page.locator("#marker-note").fill("Safe text")
                page.get_by_role("button",name="Save marker").click()
                expect(page.locator("#saved-count")).to_have_text("1")
                expect(page.locator("#bookmarks")).to_contain_text("<img src=x onerror=alert(1)>")
                assert page.locator("#bookmarks img").count()==0
                page.locator("#route-from").select_option("1001")
                page.locator("#route-to").select_option("1002")
                page.get_by_role("button",name="Find directions").click()
                expect(page.locator("#directions")).to_contain_text("east")
                page.locator("#route-label").fill("Fountain to street")
                page.get_by_role("button",name="Save route").click()
                expect(page.locator("#saved-count")).to_have_text("2")
                page.locator("#route-from").select_option("1002")
                page.locator("#route-to").select_option("1001")
                page.get_by_role("button",name="Find directions").click()
                expect(page.locator("#route-status")).to_have_text("No confirmed route connects these rooms.")
                expect(page.get_by_role("button",name="Save route")).to_be_disabled()
                # Same linked identity in a different browser context gets durable saved items.
                ctx2=browser.new_context(ignore_https_errors=True,extra_http_headers={"X-Real-IP":"127.0.0.1"},viewport={"width":390,"height":844})
                sign_in(ctx2,0);mobile=ctx2.new_page();open_map(mobile)
                expect(mobile.locator("#saved-count")).to_have_text("2")
                assert mobile.evaluate("document.documentElement.scrollWidth <= innerWidth")
                mobile.goto(state["origin"]+"/website-account/")
                mobile.get_by_role("link",name="Open your character dashboard").click()
                expect(mobile.get_by_role("heading",name="Character dashboard")).to_be_visible()
                expect(mobile.get_by_role("heading",name="Equipped items")).to_be_visible()
                expect(mobile.get_by_role("heading",name="Hunter’s Guild and bounties")).to_be_visible()
                expect(mobile.locator("main")).to_contain_text("Rats in the Ruins")
                expect(mobile.locator("main")).to_contain_text("Ready to claim")
                expect(mobile.get_by_role("heading",name="Survival and gathering")).to_be_visible()
                expect(mobile.locator("main")).to_contain_text("5.00/10 (normal)")
                expect(mobile.locator("main")).to_contain_text("2m 59s online remaining")
                expect(mobile.get_by_role("heading",name="Profession levels")).to_be_visible()
                expect(mobile.locator("main")).to_contain_text("Level 10 (mastery)")
                expect(mobile.locator("main")).to_contain_text("a <script> test blade")
                assert mobile.locator("script").count()==0
                assert mobile.evaluate("document.documentElement.scrollWidth <= innerWidth")
                ctx2.close()
                page.bring_to_front()
                # Native graph changes without any browser local storage or MUD login.
                state["graph"]={"revision":5,"rooms":[*GRAPH["rooms"],{"id":1003,"name":"Oceancrest Gate"}],"links":[*GRAPH["links"],{"from":1002,"to":1003,"direction":"north"}]}
                page.get_by_role("button",name="Refresh map").click()
                expect(page.locator("#room-count")).to_have_text("3")
                expect(page.locator("#link-count")).to_have_text("2")
                if os.environ.get("MAP_SCREENSHOT"):
                    page.locator("#search").fill("")
                    page.screenshot(path=os.environ["MAP_SCREENSHOT"],full_page=True)
                # Switch cookie to another account without reloading the old page:
                # the page-specific binding denies it instead of mixing generations.
                sign_in(ctx,1);page.get_by_role("button",name="Refresh map").click()
                expect(page.locator("#workspace")).to_be_hidden()
                expect(page.locator("#status")).to_contain_text("session or character link changed")
                assert page.locator("#graph").inner_text()==""
                state["current"]=B
                page.goto(state["origin"]+"/website-account/map")
                expect(page.locator("#room-count")).to_have_text("1")
                expect(page.locator("#search-results")).to_contain_text("Private other character")
                expect(page.locator("#saved-count")).to_have_text("0")
                assert "Oceancrest Fountain" not in page.locator("#workspace").inner_text()
                page.goto(state["origin"]+"/website-account/profile")
                expect(page.locator("main")).to_contain_text("No profile has been recorded yet")
                assert "test blade" not in page.locator("main").inner_text()
                assert "Rats in the Ruins" not in page.locator("main").inner_text()
                assert "5.00/10 (normal)" not in page.locator("main").inner_text()
                assert "Level 10 (mastery)" not in page.locator("main").inner_text()
                state["current"]=A
                sign_in(ctx,0)
                page.goto(state["origin"]+"/website-account/profile")
                expect(page.get_by_role("heading",name="Combat training")).to_be_visible()
                expect(page.locator("main")).to_contain_text("123,456")
                expect(page.locator("main")).to_contain_text("Void")
                expect(page.locator("main")).to_contain_text("Rats in the Ruins")
                assert page.locator("script").count()==0
                assert not errors,errors
                assert page.evaluate("localStorage.length===0 && sessionStorage.length===0")
                page.goto(state["origin"]+"/website-account/appearance")
                expect(page.get_by_role("heading",name="Website customization")).to_be_visible()
                page.locator("[name=theme]").select_option("ocean")
                page.locator("[name=title]").fill("<script>private test</script>")
                page.locator("[name=bio]").fill("Personal notes")
                page.locator("[name=layout]").select_option("wide")
                page.locator("[name=map_depth]").select_option("3")
                page.locator("[name=map_labels]").select_option("both")
                page.locator("[name=map_directions]").select_option("off")
                page.locator("[name=order0]").select_option("professions")
                page.locator("[name=order6]").select_option("stats")
                page.locator("[name=show-equipment]").uncheck()
                page.get_by_role("button",name="Save preferences").click()
                expect(page.locator("[name=theme]")).to_have_value("ocean")
                page.goto(state["origin"]+"/website-account/profile")
                expect(page.get_by_role("heading",name="<script>private test</script>",exact=True)).to_be_visible()
                expect(page.get_by_role("heading",name="Equipped items")).to_have_count(0)
                expect(page.locator(".profile-grid .card h2").first).to_have_text("Profession levels")
                assert page.locator("script").count()==0
                assert page.evaluate("getComputedStyle(document.body).backgroundColor")=="rgb(16, 35, 52)"
                page.goto(state["origin"]+"/website-account/map")
                expect(page.locator("#workspace")).to_be_visible()
                expect(page.locator("body")).to_have_attribute("data-depth","3")
                expect(page.locator("body")).to_have_attribute("data-labels","both")
                expect(page.locator("body")).to_have_attribute("data-directions","off")
                assert page.locator(".edge-label").count()==0
                custom_mobile=browser.new_context(ignore_https_errors=True,extra_http_headers={"X-Real-IP":"127.0.0.1"},viewport={"width":390,"height":844})
                sign_in(custom_mobile,0);mp=custom_mobile.new_page();mp.goto(state["origin"]+"/website-account/profile")
                expect(mp.get_by_role("heading",name="<script>private test</script>",exact=True)).to_be_visible()
                assert mp.evaluate("document.documentElement.scrollWidth <= innerWidth")
                custom_mobile.close()
                sign_in(ctx,1);page.goto(state["origin"]+"/website-account/appearance")
                expect(page.locator("[name=theme]")).to_have_value("site")
                expect(page.locator("[name=title]")).to_have_value("")
                sign_in(ctx,0);page.goto(state["origin"]+"/website-account/appearance")
                page.get_by_role("button",name="Reset to website defaults").click()
                expect(page.locator("[name=theme]")).to_have_value("site")
                expect(page.locator("[name=title]")).to_have_value("")
                assert not errors,errors
                ctx.close();browser.close()
                print("WEBSITE_APPEARANCE_BROWSER_OK saved themes, layout, atlas, mobile, isolation and reset",flush=True)
                print("LINKED_MAP_BROWSER_HTTPS_OK private atlas, safe labels, directed routes, saved items, refresh, mobile, session switching",flush=True)
        finally:
            state["server"].shutdown();thread.join(5)

if __name__=="__main__":main()
