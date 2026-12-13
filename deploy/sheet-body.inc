{
        char xp[48], gold[48], needed[48];
        hd_sheet_number(xp, ply_ptr->experience);
        hd_sheet_number(gold, ply_ptr->gold);
        hd_sheet_number(needed, expneeded > ply_ptr->experience ?
                        expneeded - ply_ptr->experience : 0);
        hd_sheet_section(fd, "Vitality & progress");
        hd_sheet_meter(fd, "Hit Points", ply_ptr->hpcur, ply_ptr->hpmax, GREEN);
        hd_sheet_meter(fd, "Magic Points", ply_ptr->mpcur, ply_ptr->mpmax, MAGENTA);
        print(fd, "  Experience: %s", xp);
#ifdef HD74_PRIVATE_NATIVE
        if (ply_ptr->level >= HD74_LEVEL_CAP) print(fd, "  (level cap reached)\n");
        else
#endif
        print(fd, "  (%s more needed)\n", needed);
        print(fd, "  Gold: %s   Armor Class: %d\n", gold, ply_ptr->armor/10);
        print(fd, "  Inventory Weight: %d lbs (%d items)\n", weight_ply(ply_ptr), cnt);
        hd_sheet_section(fd, "Proficiencies");
        print(fd, "  Sharp: %2d%%     Thrust: %2d%%    Blunt: %2d%%\n",
              profic(ply_ptr, SHARP), profic(ply_ptr, THRUST), profic(ply_ptr, BLUNT));
        print(fd, "  Pole:  %2d%%     Missile: %2d%%\n",
              profic(ply_ptr, POLE), profic(ply_ptr, MISSILE));
        hd_sheet_section(fd, "Magical Realms");
        print(fd, "  Earth: %2d%%     Wind: %2d%%      Fire: %2d%%\n",
              mprofic(ply_ptr, EARTH), mprofic(ply_ptr, WIND), mprofic(ply_ptr, FIRE));
        print(fd, "  Water: %2d%%     Void: %2d%%\n",
              mprofic(ply_ptr, WATER), mprofic(ply_ptr, VOID_REALM));
        ANSI(fd, YELLOW);
        print(fd, "  effect: active magic   |   spells: spellbook\n");
        ANSI(fd, WHITE);
    }
    