import unittest
from stage_branding import site_patch,browser_patch,image,IMAGES,HERE
SITE='''<head><link rel="stylesheet" href="site-theme.php"></head><body><header><span class="brand-symbol">H</span></header><main id="main" class="container"><p>Existing page</p></main><footer><span>Explore deeper. Write your legend.</span></footer></body>'''
BROWSER='''<head><link rel="icon" href="/browser-play/hollowdeep-crest.webp" type="image/webp"><script type="module" src="existing.js"></script></head><body><div id="root"></div></body>'''
class BrandingTest(unittest.TestCase):
    def test_asset_files(self):
        for n in IMAGES:self.assertGreater(len(image(n)),1000)
    def test_site_patch(self):
        s=site_patch(SITE)
        self.assertIn('site-theme.php',s)
        self.assertIn('Existing page',s)
        self.assertIn('href="terms.php"',s)
        self.assertIn('aria-hidden="true"',s)
        self.assertIn('alt=""',s)
        with self.assertRaises(ValueError):site_patch(s)
        with self.assertRaises(ValueError):site_patch(SITE.replace('class="brand-symbol"',''))
    def test_browser_patch(self):
        s=browser_patch(BROWSER)
        self.assertIn('existing.js',s)
        self.assertIn('<div id="root"></div>',s)
        self.assertIn('/browser-play/assets/hollowdeep-branding.css',s)
        with self.assertRaises(ValueError):browser_patch(s)
    def test_terms(self):
        s=(HERE/'terms.php').read_text()
        for n in ('Accounts and access','Fair play','Virtual items and trading','Staff moderation and appeals','community.php','do not add expiration timers'):
            self.assertIn(n,s)
        self.assertNotIn('<script',s)
        self.assertNotIn('<form',s)
if __name__=='__main__':unittest.main()
