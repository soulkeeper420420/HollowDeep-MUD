import unittest,json
from pathlib import Path
from stage_update import patch_help
class StageTest(unittest.TestCase):
    def test_help_scope(self):
        topics=json.loads((Path(__file__).resolve().parent.parent/'help-guide/topics.json').read_text())
        s='static const char *const hd_guide_equipment[]={"old",NULL};\nunchanged\n    if (!strcmp(token[1], "guide")) {\nlegacy\n'
        out=patch_help(s,topics)
        self.assertIn('compare <item> with <reference>',out)
        self.assertIn(r'EQUIPMENT COMPARISON\n',out)
        self.assertIn('unchanged\n',out)
        self.assertIn('legacy\n',out)
        with self.assertRaises(ValueError):patch_help(out,topics)
        with self.assertRaises(ValueError):patch_help('drift',topics)
if __name__=='__main__':unittest.main()
