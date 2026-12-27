"""v0.8 (historical split menu, not applicable to v0.15): Offline MIPS instruction tests: menu, native start, native VS result branch."""
import sys
import pairplay_patch as pp
import practice_patch as practice
import mode_menu6 as menu
import settings_patch as settings
import versus_patch as vs
from test_mode import setup,frame,open_menu,call,PAIR,PAIR_ACTIVE,OT
from test_options import assert_text,glyphs,press
from test_settings import make,copy
from test_pairplay import Machine

def main():
    with open(sys.argv[1],"rb") as f:
        exe,digest=pp.program_digest(f);ovl=pp.extract_data(f,pp.OVL_LBA,pp.OVL_SIZE)
        ext=pp.extract_data(f,settings.EXT_LBA,settings.EXT_SIZE)
    if digest==vs.V70:exe=vs.patch_exe(exe);ovl=vs.patch_overlay(ovl)
    for shift in (0,1):
        m,e=setup(exe,shift=shift);open_menu(m);frame(m)
        gs=glyphs(m,shift)
        titles=["ARCADE","PAIR PLAY 2P CO-OP","PAIR PLAY 4P MULTITAP","PRACTICE","VERSUS 2P","OPTIONS"]
        for i,title in enumerate(titles):assert_text(m,gs,shift,title,80,120+40*i)
        press(m,0x10);assert m.get(menu.STATE+menu.CURSOR,4)==5
        press(m,0x40);assert m.get(menu.STATE+menu.CURSOR,4)==0
        print("PASS six readable menu rows, wrap and UI budget",480>>shift,m.get(0x800abff0,4)-OT)
    for row in range(5):
        m,e=setup(exe);m.put(PAIR,2,2);m.put(PAIR_ACTIVE,2,1);m.put(vs.FLAG,4,1)
        m.put(vs.FREE_PLAY,2,1)
        open_menu(m);frame(m)
        for _ in range(row):press(m,0x40)
        press(m,0x4400)
        pair=row if row<3 else 0
        assert e[-1]==("game",0,3 if row in (2,4) else 1,pair,int(pair!=0)),e
        assert m.get(practice.STATE,4)==int(row==3)
        assert m.get(vs.FLAG,4)==int(row==4)
        assert m.get(menu.STATE,4)==0
        print("PASS mode",row,e)
    m,e=setup(exe,credit=lambda n:0);open_menu(m);frame(m)
    press(m,0x10);press(m,0x10);press(m,0x4000)
    assert m.get(menu.STATE,4)==1 and m.get(vs.FLAG,4)==0
    assert e==[("scene",13)] # no credit consumed and no 1P fallback
    assert_text(m,glyphs(m,0),0,"CHECK FREE PLAY OR COINS",64,338)
    print("PASS Free Play guard: no partial launch or consumed credit")
    # Original native game_start, NOT mocked: only unrelated subordinate
    # sound/record/credit functions stubbed. Both native human flags set.
    m,e=setup(exe);m.put(vs.FREE_PLAY,2,1);m.put(vs.EVENT_MODE,2,0)
    del m.hooks[practice.GAME_START]
    for addr in (0x8004d1e8,0x8004d1a0,0x80050dc8,0x80039550,0x80051bd8,0x80050c84,0x800514c4,0x8005157c,0x80051524,0x80051368,0x8004f6cc,0x8004f6f8):
        m.hooks[addr]=lambda m:None
    open_menu(m);frame(m);press(m,0x10);press(m,0x10);press(m,0x4000)
    assert m.get(0x800ac004,2)==1 and m.get(0x800ac006,2)==1
    assert m.get(0x800abfc8,2)==1 and m.get(0x800abfca,2)==1
    assert m.get(menu.SCENE,2)==4 and m.get(vs.EVENT_MODE,2)==0
    print("PASS actual native game_start sets both teams human, enters character-selection scene")
    # MATCH overlay's result logic must take the event finish path for
    # Versus only, without writing to the user's native Event Mode setting.
    for flag,event in [(1,0),(0,0),(0,1)]:
        m=Machine(exe);copy(m,0x801f7770,ovl[0xc000:0x10800])
        m.put(vs.FLAG,4,flag);m.put(vs.EVENT_MODE,2,event)
        m.r[16]=0x80130000;m.r[18]=0x800b0000
        if flag or event:
            m.hooks[0x8005150c]=lambda m:None
            m.run(vs.RESULT_SITE,0x801f81b8)
            assert m.get(0x800ac020,2)==15
        else:
            m.run(vs.RESULT_SITE,0x801f8514)
            assert m.get(0x800ac020,2)==0
        assert m.get(vs.EVENT_MODE,2)==event and m.get(vs.FLAG,4)==0
    print("PASS actual match result branch uses native match-end state only for Versus or original Event Mode")
    # v0.7 options still enter their existing extension.
    m,e,ev,slot=make(exe,ext,ovl)
    open_menu(m);frame(m);press(m,0x10);press(m,0x4000);frame(m)
    assert m.get(menu.STATE,4)==3 and ev==["seek","read","flush"]
    print("PASS Options still opens")
if __name__=="__main__":main()
