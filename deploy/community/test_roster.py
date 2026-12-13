import unittest
from roster import roster

class RosterTest(unittest.TestCase):
    sample = """HOLLOWDEEP_CLANS 5 202612 20300 2 3 1 0
owl Mia - 5 1 2 616263
fox Ash - 1 0 0 -
1 Ash
0 Sol
0 Mia
0 Eve 999999
"""
    def test_public_fields(self):
        self.assertEqual(roster(self.sample), [
            dict(tag='fox', leader='Ash', members=['Ash']),
            dict(tag='owl', leader='Mia', members=['Mia','Sol'])])

    def test_invalid(self):
        for value in ['0 Mia2','1 Mia','2 Mia','0 Sol','0 <script>','-1 Mia']:
            with self.assertRaises(ValueError):
                roster(self.sample.replace('0 Mia', value))

    def test_empty(self):
        self.assertEqual(roster('HOLLOWDEEP_CLANS 1 202612 20300 0 0 0'), [])
