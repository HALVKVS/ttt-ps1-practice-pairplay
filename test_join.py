"""Instruction-level tests of v0.10 actual native opponent join and tag routing."""
import sys
import join_patch as j
import arcade_patch as old
import versus_patch as vs
import pairplay_patch as pp
import practice_patch as practice
import mode_menu6 as menu
import settings_patch as settings
import options_patch as opt
from test_mode import setup,frame,open_menu,call,PAIR,PAIR_ACTIVE
from test_options import assert_text,glyphs,press
from test_pairplay import packet,getwords
from test_settings import make,copy
from test_arcade import native_word
START,CROSS,LEFT,RIGHT=8,0x4000,0x80,0x20
NATIVE_JOIN=0x800509b4
NATIVE_INPUT=0x8002feac
PRESSED=0x800abfe0
HELD=0x800abfa8
SELECT_OVERLAY=0x17000

def assignments(m):return tuple(m.get(j.STATE+j.ASSIGN+i,1) for i in range(4))
def mapping(m):return tuple(m.get(j.STATE+j.MAP+i,1) for i in range(4))
def poll(m,raw=(0,0,0,0),tap=False):
    m.slots={i+1:packet(raw[i]) for i in range(1,4)} if tap else {}
    m.put(old.H8_WORDS,2,native_word(raw[0]));m.put(old.H8_WORDS+2,2,0 if tap else native_word(raw[1]))
    m.hooks[pp.SOUND_STEP]=lambda m:None
    call(m,j.HEAD)
    call(m,NATIVE_INPUT)
def start(exe,side=0):
    m,ev=setup(exe);m.put(vs.FREE_PLAY,2,1)
    # Execute native game_start, including initialization of the human flags;
    # only unrelated sound/records/credit bookkeeping calls stubbed.
    del m.hooks[practice.GAME_START]
    del m.hooks[menu.CREDIT]
    del m.hooks[menu.SIDE_INIT]
    for addr in (0x8004d1e8,0x8004d1a0,0x80050dc8,0x80039550,0x80051bd8,0x80050c84,0x800514c4,0x8005157c,0x80051524,0x80051368,0x8004f6cc,0x8004f6f8,0x8004fcac,0x8004d29c):
        m.hooks[addr]=lambda m:None
    open_menu(m,side);frame(m)
    frame(m,0x4000 if side==0 else 0,0x4000 if side==1 else 0)
    assert m.get(menu.STATE,4)==0 and m.get(menu.SCENE,2)==4
    assert (m.get(j.HUMAN,2),m.get(j.HUMAN+2,2))==((1,0) if side==0 else (0,1))
    assert assignments(m)==((1,0,0,0) if side==0 else (0,2,0,0))
    assert mapping(m)==((0,255,255,255) if side==0 else (255,1,255,255))
    assert m.get(practice.STATE,4)==0 and m.get(j.STATE+j.SESSION,4)==1
    # Model native screen transition and select initialization: CPU side
    # has auto picks, human side initially has no chosen fighters.
    m.put(menu.SCENE,2,5);m.put(j.PHASE,2,4);m.put(j.LOCK,2,0)
    m.put(j.PICKS+4*(1-side),4,2);m.put(j.PICKS+4*side,4,0)
    return m
def native_join(m,side,ovl):
    # Actual select_side_update case 2 from the native SELECT overlay.
    # It calls the original player_join_with_credit and resets the CPU
    # selector state to 0 to build a human cursor on the following frame.
    copy(m,0x801f7770,ovl[SELECT_OVERLAY:])
    state=0x80133000+4*side;m.put(state,4,2)
    m.r[16]=side;m.r[17]=state;m.r[18]=0
    m.run(0x801f9f64,0x801f9f94)
    assert m.get(j.HUMAN+2*side,2)==1 and m.get(state,4)==0
    # The next native case 0 resets both picks for the newly human side.
    m.put(j.PICKS+4*side,4,0)
def main():
    with open(sys.argv[1],"rb") as f:exe,digest=pp.program_digest(f);ovl=pp.extract_data(f,pp.OVL_LBA,pp.OVL_SIZE);ext=pp.extract_data(f,settings.EXT_LBA,settings.EXT_SIZE)
    if digest==j.V90:exe=j.patch_exe(exe)
    # Main menu still three rows; Arcade immediately enters original selector
    # without ACTIVE=4 or a lobby. Physical P2 may start on the right.
    for side in (0,1):start(exe,side)
    print("PASS real native game_start, direct left/right host, no lobby")
    m=start(exe);poll(m);poll(m,(0,START,0,0))
    assert mapping(m)==(0,1,255,255) and m.get(PRESSED+4,4)&0x8000
    assert m.get(j.HUMAN+2,2)==0 # only native join is allowed to claim CPU
    native_join(m,1,ovl);poll(m)
    assert m.get(j.HUMAN,2)==1 and m.get(j.HUMAN+2,2)==1 and assignments(m)==(1,2,0,0)
    print("PASS actual native CPU-to-human join branch and human flags")
    # Two ordinary pads on same team; preserve the first chosen fighter.
    m=start(exe);m.put(j.PICKS,4,1);m.put(j.CHAR_SELECT,4,15)
    poll(m);poll(m,(0,START|LEFT,0,0))
    assert mapping(m)==(0,255,1,255) and m.get(PAIR_ACTIVE,2)==1 and m.get(j.PAIR_STATE+8,4)==3
    assert m.get(j.PICKS,4)==1 and m.get(j.CHAR_SELECT,4)==15
    assert m.get(j.CUR,4)==1
    poll(m,(0x8000,CROSS,0,0))
    assert m.get(HELD,4)==native_word(CROSS)
    m.put(j.PICKS,4,0);poll(m,(0x8000,CROSS,0,0))
    assert m.get(HELD,4)==native_word(0x8000)
    print("PASS partner join after first pick, no reset, native parity handoff")
    # P2 starts right; P1 can join same team without waiting for left CPU.
    m=start(exe,1);poll(m,(START|RIGHT,0,0,0));assert mapping(m)==(255,1,255,0)
    assert m.get(j.PAIR_STATE+12,4)==3
    print("PASS right-team co-op without left human")
    # P2/P3/P4 join on multitap, including simultaneous late join requests.
    m=start(exe);poll(m,tap=True);poll(m,(0,START|RIGHT,START|LEFT,START|RIGHT),True)
    assert mapping(m)==(0,1,2,255) # right lead has not yet native-joined
    native_join(m,1,ovl)
    poll(m,(0,0,0,START|RIGHT),True)
    assert mapping(m)==(0,1,2,3) and assignments(m)==(1,2,1,2)
    assert m.get(j.PAIR_STATE+8,4)==3 and m.get(j.PAIR_STATE+12,4)==3
    assert m.get(j.HUMAN,2)==1 and m.get(j.HUMAN+2,2)==1 and m.get(j.STATE+j.TAP_NEED,4)!=0
    for lp in (0,1):
        for rp in (0,1):
            m.put(j.PICKS,4,lp);m.put(j.PICKS+4,4,rp)
            raw=(0x8000,0x1000,0x4000,0x2000);poll(m,raw,True)
            w=list(map(native_word,raw));assert getwords(m)==w
            assert (m.get(HELD,4),m.get(HELD+4,4))==(w[lp*2],w[rp*2+1])
    print("PASS four-player late join, native input routing for both tag parities")
    # Pregame guards: already chosen second fighter, join lock, exit phase,
    # challenger transition. Existing human assignments cannot be changed.
    for phase,lock,scene,picks in [(4,0,5,2),(4,1,5,0),(5,0,5,0),(14,0,4,0)]:
        m=start(exe);m.put(j.PHASE,2,phase);m.put(j.LOCK,2,lock);m.put(menu.SCENE,2,scene);m.put(j.PICKS,4,picks)
        poll(m,(0,START|LEFT,0,0));assert mapping(m)==(0,255,255,255)
    print("PASS no joining after a team locks its second pick or while the challenger transition is locked")
    # A third request cannot claim a full team, but plain Start can take
    # an empty opponent instead. Existing player ownership is immutable.
    m=start(exe);poll(m,(0,START|LEFT,0,0),True)
    poll(m,(0,0,START|LEFT,0),True);assert assignments(m)==(1,1,0,0)
    poll(m,(0,0,START,0),True);assert assignments(m)==(1,1,2,0)
    native_join(m,1,ovl);poll(m,tap=True)
    assert mapping(m)==(0,2,1,255) and m.get(j.HUMAN,2)==1 and m.get(j.HUMAN+2,2)==1
    print("PASS team capacity and default selection")
    # Profiles are interpreted at the physical slot before dynamic routing.
    for pad,action in enumerate((1,2,3,4)):m.put(opt.DATA+pad*8,1,action)
    m.put(menu.SCENE,2,4);m.put(j.PHASE,2,8)
    m.slots={2:packet(0x8000),3:packet(0x8000),4:packet(0x8000)}
    m.put(old.H8_WORDS,2,opt.ACTIONS[1][1]);m.put(old.H8_WORDS+2,2,0);call(m,j.HEAD)
    assert getwords(m)==[opt.ACTIONS[n][1] if n else 0 for n in (1,3,2,0)]
    m.put(menu.SCENE,2,2);poll(m,tap=True);assert m.get(j.STATE+j.SESSION,4)==0 and m.get(PAIR_ACTIVE,2)==0
    print("PASS physical profiles preserved and session clears on exit")
    # When Arcade is not in its supported free-play configuration, it
    # must stay in the main menu and not accidentally launch a CPU team.
    for free,event in [(0,0),(1,1)]:
        m,ev=setup(exe);m.put(vs.FREE_PLAY,2,free);m.put(vs.EVENT_MODE,2,event)
        open_menu(m);frame(m);press(m,0x4000)
        assert m.get(menu.STATE,4)==1 and m.get(j.STATE+j.SESSION,4)==0
        assert_text(m,glyphs(m,0),0,"FREE PLAY ON  EVENT MODE OFF",64,338)
    print("PASS original Free Play/Event Mode guards")
    # Practice and previous Options are unchanged.
    m,ev=setup(exe);open_menu(m);frame(m);press(m,0x40);press(m,0x4000)
    assert ev[-1]==("game",0,1,0,0) and m.get(practice.STATE,4)==1
    m,ev,ee,slot=make(exe,ext,ovl);open_menu(m);frame(m);press(m,0x10);press(m,0x4000);frame(m)
    assert m.get(menu.STATE,4)==3 and ee==["seek","read","flush"]
    print("PASS Practice and Options")
if __name__=="__main__":main()
