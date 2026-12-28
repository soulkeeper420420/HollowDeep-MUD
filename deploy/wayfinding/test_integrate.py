import unittest
from integrate import transform
class Transform(unittest.TestCase):
    def test_guard_order(self):
        c='int process_cmd(fd, cmnd)\n{\n\tif(match == 0) {\nunknown;\n}\nmoderation();\ngo();\n}'
        h='int help(creature *player, cmd *command)\n{\n    print(player->fd, found ? "Spell name not unique.\\n" : "No matching command or spell. Use help search <text>.\\n");\n}'
        a,b,m=transform(c,h,'all:\n')
        self.assertLess(a.index('hd_way_rewrite_exit'),a.index('unknown;'))
        self.assertLess(a.index('unknown;'),a.index('moderation();'))
        self.assertIn('if (!found) hd_way_help_suggest(player, token[1], 0);',b)
        self.assertIn('command1.o:',m)
        with self.assertRaises(ValueError):transform(a,b,m)
        with self.assertRaises(ValueError):transform('unexpected',h,'all:')
    def test_explicit_magic(self):
        c='int process_cmd(fd, cmnd)\n\tif(match == 0) {\n'
        h='int help(creature *player, cmd *command)\nspell_lookup:\n    print(player->fd, found ? "Spell name not unique.\\n" : "No matching command or spell. Use help search <text>.\\n");'
        self.assertIn('spell_name != token[1]',transform(c,h,'x')[1])
if __name__=='__main__':unittest.main()
