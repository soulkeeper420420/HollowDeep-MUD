"""Per-owner website preference persistence, validation, and authenticated views."""
import unittest,tempfile,json
from pathlib import Path
from appearance import DEFAULT,validate,resolved,css,editor,form_values,site_defaults,PANELS,SITE_FIELDS,BRAND_DEFAULT
from store import Store
from profile_portal import render
from map_portal import map_page
from test_character_profile import PROFILE
class Appearance(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.path=Path(self.tmp.name)/"account.sqlite3";self.store=Store(self.path)
        self.a=self.store.register("customone","abc");self.b=self.store.register("customtwo","xyz")
        self.ta=self.store.create_session(self.a);self.tb=self.store.create_session(self.b)
    def tearDown(self):self.store.db.close();self.tmp.cleanup()
    def test_persist_isolate_reset(self):
        p=dict(DEFAULT,theme="ocean",title="Mariner",layout="wide",map_depth="4",map_labels="both")
        self.assertTrue(self.store.save_appearance(self.a,self.ta,p))
        self.assertIsNone(self.store.get_appearance(self.a,self.tb))
        self.assertFalse(self.store.save_appearance(self.a,self.tb,dict(DEFAULT)))
        self.assertIsNone(self.store.get_appearance(self.b,self.tb))
        self.store.db.close();self.store=Store(self.path)
        self.assertEqual(self.store.get_appearance(self.a,self.ta),p)
        self.assertFalse(self.store.reset_appearance(self.a,self.tb))
        self.assertTrue(self.store.reset_appearance(self.a,self.ta))
        self.assertIsNone(self.store.get_appearance(self.a,self.ta))
    def test_validation_css_and_profile(self):
        p=dict(DEFAULT,theme="custom",background="#123456",accent="#abcdef",
               title="<script>alert(1)</script>",bio="<img src=x onerror=alert(1)>",
               order="professions,bounty,survival,stats,training,attributes,equipment",visible="stats,training")
        self.assertIn("#123456",css(p));self.assertNotIn("<script>",css(p))
        content=render("Explorer",PROFILE,p,{"professions":"private profession","bounty":"private bounty","survival":"private survival"})
        self.assertIn("&lt;script&gt;",content);self.assertNotIn("<script>",content)
        self.assertIn("Character statistics",content);self.assertIn("Combat training",content)
        self.assertNotIn("Equipped items",content);self.assertNotIn("private bounty",content)
        for bad in (dict(p,background="#000000;display:none"),dict(p,theme="javascript:foo"),dict(p,map_depth="999"),dict(p,visible=""),dict(p,order="stats,stats")):
            with self.assertRaises(ValueError):validate(bad)
    def test_site_defaults_and_map_prefs(self):
        p={k:DEFAULT[k] for k in SITE_FIELDS};p.update(BRAND_DEFAULT,theme="ocean",map_depth="3",font="mono")
        path=Path(self.tmp.name)/"site.json";path.write_text(json.dumps(p))
        self.assertEqual(site_defaults(path),p)
        self.assertEqual(resolved(None,p)["map_depth"],"3")
        self.assertEqual(resolved(dict(DEFAULT,theme="contrast"),p)["background"],"#080808")
        path.write_text('{"theme":"bad"}');self.assertEqual(site_defaults(path)["theme"],"forest")
        markup=map_page("Explorer","a"*64,dict(DEFAULT,map_depth="4",map_labels="ids",map_directions="off"))
        self.assertIn('data-depth="4"',markup);self.assertIn('data-labels="ids"',markup);self.assertIn('data-directions="off"',markup)
        self.assertIn("appearance.css",markup)
    def test_form_fields_bounded(self):
        p=dict(DEFAULT)
        fields={k:v for k,v in p.items() if k not in ("order","visible")}
        fields.update({"order"+str(i):k for i,k in enumerate(PANELS)})
        fields.update({"show-"+k:"yes" for k in PANELS});fields["csrf"]="a"*64
        self.assertEqual(form_values(fields),p)
        with self.assertRaises(ValueError):form_values(dict(fields,owner="123"))
        with self.assertRaises(ValueError):form_values(dict(fields,order0="attributes"))
        self.assertIn("Reset to website defaults",editor(p,fields["csrf"]))
if __name__=="__main__":unittest.main()
