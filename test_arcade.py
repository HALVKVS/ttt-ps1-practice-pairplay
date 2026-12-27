"""v0.9 (historical lobby, not applicable to v0.15): Offline R3000A tests of real lobby, SIO polling and native tag routing."""
import sys,struct
import arcade_patch as a
import versus_patch as vs
import pairplay_patch as pp
import practice_patch as practice
import mode_menu6 as menu
import settings_patch as settings
from test_mode import setup,frame,open_menu,call
from test_options import assert_text,glyphs,press
from test_pairplay import packet,getwords,test_input_read
from test_settings import make
from test_mode import PAIR,PAIR_ACTIVE
START,CROSS,CIRCLE,LEFT,RIGHT=8,0x4000,0x2000,0x80,0x20

def native_word(raw):
    return ((raw&8)<<12)|((raw&16)<<9)|((raw&64)<<6)|((raw&128)<<4)|((raw&32)<<5)|((raw&0x8000)>>6)|((raw&0x1000)>>4)|((raw&0x800)>>4)|((raw&0x4000)>>8)|((raw&0x2000)>>8)
def poll(m,raw,tap):
    m.slots={i+1:packet(raw[i]) for i in range(1,4)} if tap else {}
    m.put(a.H8_WORDS,2,native_word(raw[0]));m.put(a.H8_WORDS+2,2,0 if tap else native_word(raw[1]))
    m.hooks[pp.SOUND_STEP]=lambda m:None
    call(m,a.HEAD)
def f(m,raw=(0,0,0,0),tap=False):
    poll(m,raw,tap);frame(m)
def tap_press(m,pad,value,tap=False):
    f(m,tap=tap);raw=[0]*4;raw[pad]=value;f(m,raw,tap)
def assignments(m):return tuple(m.get(a.STATE+a.ASSIGN+i,1) for i in range(4))
def mapping(m):return tuple(m.get(a.STATE+a.MAP+i,1) for i in range(4))
def lobby(e,shift=0):
    m,ev=setup(e,shift=shift);m.put(vs.FREE_PLAY,2,1);open_menu(m);frame(m);press(m,0x4000)
    assert m.get(menu.STATE,4)==4
    return m,ev
def main():
    with open(sys.argv[1],"rb") as disc:exe,digest=pp.program_digest(disc);ovl=pp.extract_data(disc,pp.OVL_LBA,pp.OVL_SIZE);ext=pp.extract_data(disc,settings.EXT_LBA,settings.EXT_SIZE)
    if digest==a.V80:exe,_=a.patch_exe(exe)
    for shift in (0,1):
        m,ev=lobby(exe,shift);f(m);gs=glyphs(m,shift)
        assert_text(m,gs,shift,"ARCADE TEAM SELECT",64,64)
        for i in range(4):assert_text(m,gs,shift,f"P{i+1}   PRESS START",80,120+40*i)
        tap_press(m,0,START);gs=glyphs(m,shift);assert_text(m,gs,shift,"P1   LEFT TEAM",80,120)
        tap_press(m,1,START);assert assignments(m)==(1,2,0,0)
        tap_press(m,1,LEFT);assert assignments(m)==(1,1,0,0)
        tap_press(m,1,CIRCLE);assert assignments(m)==(1,0,0,0)
        tap_press(m,0,CIRCLE);tap_press(m,0,CIRCLE);assert m.get(menu.STATE,4)==1
        frame(m);gs=glyphs(m,shift)
        for i,title in enumerate(("ARCADE","PRACTICE","OPTIONS")):assert_text(m,gs,shift,title,80,120+40*i)
        print("PASS readable three-mode menu, lobby, join, switch, leave and back",480>>shift)
    # Solo, two-pad versus and co-op, 3P asymmetric, 4P split.
    for team,tap in [((1,0,0,0),False),((2,0,0,0),False),((1,2,0,0),False),((1,1,0,0),False),((1,2,1,0),True),((2,1,2,1),True)]:
        m,ev=lobby(exe);f(m,tap=tap)
        for i,want in enumerate(team):
            if want:
                tap_press(m,i,START,tap);tap_press(m,i,LEFT if want==1 else RIGHT,tap)
        assert assignments(m)==team,(team,assignments(m))
        tap_press(m,next(i for i,t in enumerate(team) if t),CROSS,tap)
        l=[i for i,t in enumerate(team) if t==1];r=[i for i,t in enumerate(team) if t==2]
        expected=(l[0] if l else 255,r[0] if r else 255,l[1] if len(l)>1 else 255,r[1] if len(r)>1 else 255)
        assert mapping(m)==expected,(team,mapping(m),expected)
        mask=int(bool(l))+2*int(bool(r));split=int(max(len(l),len(r))==2)
        assert ev[-1]==("game",0,mask,2*split,split),ev
        assert m.get(a.PAIR_STATE+8,4)==(3 if len(l)==2 else 1)
        assert m.get(a.PAIR_STATE+12,4)==(3 if len(r)==2 else 1)
        assert m.get(vs.FLAG,4)==int(mask==3)
        assert m.get(practice.STATE,4)==0
        # Run actual original input_read for all four tag parity combinations.
        raw=(0x8000,0x1000,0x4000,0x2000);words=list(map(native_word,raw))
        for lp in (0,1):
            for rp in (0,1):
                m.put(menu.SCENE,2,5);poll(m,raw,tap)
                assert getwords(m)==[words[k] if k<4 else 0 for k in expected]
                wantl=words[l[lp if len(l)==2 else 0]] if l else 0
                wantr=words[r[rp if len(r)==2 else 0]] if r else 0
                assert test_input_read(m,5,lp,rp,3 if len(l)==2 else 1,3 if len(r)==2 else 1)==(wantl,wantr)
        m.put(menu.SCENE,2,2);poll(m,(0,0,0,0),tap)
        assert m.get(a.STATE+a.SESSION,4)==0 and m.get(PAIR_ACTIVE,2)==0
        print("PASS team layout",team,"mapping",expected,"actual native fighter select/tag routing")
    m,ev=lobby(exe);f(m,tap=True)
    for i in range(4):tap_press(m,i,START,True)
    assert assignments(m)==(1,2,1,2)
    tap_press(m,0,RIGHT,True);assert assignments(m)==(1,2,1,2)
    print("PASS full team cannot be overfilled")
    m,ev=lobby(exe);f(m);tap_press(m,0,START);m.put(vs.FREE_PLAY,2,0);tap_press(m,0,CROSS)
    assert m.get(menu.STATE,4)==4 and m.get(a.STATE+a.SESSION,4)==0
    assert_text(m,glyphs(m,0),0,"FREE PLAY ON  EVENT MODE OFF",64,388)
    print("PASS Free Play guard")
    m,ev=lobby(exe);f(m);tap_press(m,0,START);m.put(vs.EVENT_MODE,2,1);tap_press(m,0,CROSS)
    assert m.get(menu.STATE,4)==4 and m.get(a.STATE+a.SESSION,4)==0
    print("PASS Event Mode guard avoids native forced two-team start")
    # Actual native game_start and native pair flags, with only unrelated
    # sound, records, credits and timing subordinate routines stubbed.
    m,ev=lobby(exe);f(m,tap=True)
    for i in range(4):tap_press(m,i,START,True)
    del m.hooks[practice.GAME_START]
    for addr in (0x8004d1e8,0x8004d1a0,0x80050dc8,0x80039550,0x80051bd8,0x80050c84,0x800514c4,0x8005157c,0x80051524,0x80051368,0x8004f6cc,0x8004f6f8):
        m.hooks[addr]=lambda m:None
    tap_press(m,0,CROSS,True)
    assert m.get(0x800ac004,2)==1 and m.get(0x800ac006,2)==1
    assert m.get(a.PAIR_STATE+8,4)==3 and m.get(a.PAIR_STATE+12,4)==3
    assert m.get(menu.SCENE,2)==4 and m.get(vs.EVENT_MODE,2)==0
    print("PASS actual native game_start: both teams human and split partner routing preserved")
    # Use the actual physical pad's profile in combat before lane remapping.
    import options_patch as opt
    for pad,action in enumerate((1,2,3,4)):
        m.put(opt.DATA+pad*8,1,action)
    m.put(opt.PHASE,2,8);m.put(menu.SCENE,2,4)
    # Direct A is produced by the native direct mapper; mock its already mapped
    # word, then use the real multitap mapper for slots B/C/D.
    m.slots={2:packet(0x8000),3:packet(0x8000),4:packet(0x8000)}
    m.put(a.H8_WORDS,2,opt.ACTIONS[1][1]);m.put(a.H8_WORDS+2,2,0)
    call(m,a.HEAD)
    assert getwords(m)==[opt.ACTIONS[n][1] for n in (1,2,3,4)]
    print("PASS physical controller profiles survive lane remapping")
    m,ev=setup(exe);open_menu(m);frame(m);press(m,0x40);press(m,0x4000)
    assert ev[-1]==("game",0,1,0,0) and m.get(practice.STATE,4)==1
    m,ev,ee,slot=make(exe,ext,ovl);open_menu(m);frame(m);press(m,0x10);press(m,0x4000);frame(m)
    assert m.get(menu.STATE,4)==3 and ee==["seek","read","flush"]
    print("PASS Practice and Options preserved")
if __name__=="__main__":main()
