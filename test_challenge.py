"""v0.11: execute native arcade challenge and side routing in the PS1 instruction harness."""
import sys
import challenge_patch as c
import pairplay_patch as pp
import join_patch as j
import versus_patch as vs
import settings_patch as settings
from test_join import *
from test_mode import call
ARCADE_STEP=0x8004fe28
ROUND_PHASE=0x800ab1d8
TIMER=0x800ac310

def battle(exe,side=0,phase=8):
    m=start(exe,side);m.put(menu.SCENE,2,4);m.put(j.PHASE,2,phase)
    m.put(ROUND_PHASE,4,1)
    # These unrelated name-entry/visual/audio/transport calls are stubs.
    # Actual arcade_state_step, port_pause_step, credit, input_read and
    # player_join_with_credit are executed by the instruction harness.
    for addr in (0x80051120,0x8004cf4c,0x8004d29c,0x8004d0c0,0x80094c7c,0x800538a4,0x80075490,0x8002d8cc,0x800799ac,0x80094be8):
        m.hooks[addr]=lambda m:m.r.__setitem__(2,0)
    return m

def challenge(m,raw,tap=False):
    poll(m);poll(m,raw,tap)
    assert m.get(j.STATE+j.NOTICE,4)!=0
    assert m.get(j.HUMAN,2)+m.get(j.HUMAN+2,2)==1
    call(m,ARCADE_STEP)
    assert m.get(j.PHASE,2)==13
    assert (m.get(j.HUMAN,2),m.get(j.HUMAN+2,2))==(1,1)
    poll(m,tap=tap)
    assert m.get(j.STATE+j.NOTICE,4)==0 and m.get(j.HUMAN,2)==1 and m.get(j.HUMAN+2,2)==1

def main():
    with open(sys.argv[1],"rb") as f:exe,digest=pp.program_digest(f);ovl=pp.extract_data(f,pp.OVL_LBA,pp.OVL_SIZE)
    if digest==c.V10:exe=c.patch_exe(exe)
    for side in (0,1):
        for phase in (7,8):
            m=battle(exe,side,phase)
            challenge(m,(0,START,0,0) if side==0 else (START,0,0,0))
            assert mapping(m)==(0,1,255,255)
            # Execute branch 13 setup and 14 native challenger delay, then
            # state 0 moves to character select. Hardware drawing stubs only.
            call(m,ARCADE_STEP)
            assert m.get(j.PHASE,2)==14 and m.get(j.LOCK,2)==1
            m.put(TIMER,4,90)
            call(m,ARCADE_STEP)
            assert m.get(j.PHASE,2)==0
            call(m,ARCADE_STEP)
            assert m.get(menu.SCENE,2)==5 and m.get(j.PHASE,2)==0
            assert mapping(m)==(0,1,255,255)
    print("PASS native state 7/8 challenger -> 13/14 -> scene 5, both sides")
    for side in (0,1):
        for parity in (0,1):
            m=battle(exe,side);m.put(j.CUR+4*side,4,parity)
            p=1-side;raw=[0,0,0,0];raw[side]=0x8000;raw[p]=START|(LEFT if side==0 else RIGHT)
            poll(m);poll(m,raw)
            assert assignments(m)==((1,1,0,0) if side==0 else (2,2,0,0))
            assert m.get(j.PAIR_STATE+4*side,4)==parity
            assert m.get(HELD+4*side,4)==native_word(raw[side])
            assert not m.get(PRESSED+4*side,4)&0x8000
            poll(m,raw);assert not m.get(HELD+4*side,4)&0x8000
            raw[p]=CROSS;poll(m,raw);m.put(j.CUR+4*side,4,parity^1);poll(m,raw)
            assert m.get(HELD+4*side,4)==native_word(CROSS)
            raw[p]=START;poll(m,raw)
            assert m.get(PRESSED+4*side,4)&0x8000
    print("PASS both teams, both active parities, late teammate joins without pausing or stealing active fighter; normal Start restored")
    # CPU challenger from multitap C, teammate B during existing fight.
    m=battle(exe);poll(m,tap=True);poll(m,(0,START|LEFT,START|RIGHT,0),True)
    assert mapping(m)==(0,2,1,255)
    assert m.get(j.STATE+j.NOTICE,4)==3
    # Use the actual native challenger routine with pair play enabled.
    call(m,ARCADE_STEP);assert m.get(j.PHASE,2)==13
    poll(m,tap=True);assert m.get(j.HUMAN,2)==1 and m.get(j.HUMAN+2,2)==1
    m.put(menu.SCENE,2,5);m.put(j.PHASE,2,4);m.put(j.LOCK,2,0);m.put(j.PICKS+4,4,0)
    poll(m,(0,0,0,START|RIGHT),True)
    assert mapping(m)==(0,2,1,3) and assignments(m)==(1,1,2,2)
    for lp in (0,1):
        for rp in (0,1):
            m.put(j.PICKS,4,lp);m.put(j.PICKS+4,4,rp)
            raw=(0x8000,0x1000,0x4000,0x2000);poll(m,raw,True)
            w=list(map(native_word,raw))
            assert (m.get(HELD,4),m.get(HELD+4,4))==(w[lp],w[2+rp])
    print("PASS multitap challenge and 2v2 after the selector opens")
    # No join when the native game disallows it (locked, paused, loading,
    # transition, no native join permission) or not an Arcade session.
    for phase,lock,paused,enabled in [(7,1,0,1),(8,0,1,1),(8,0,0,0),(6,0,0,1),(13,0,0,1),(14,0,0,1),(10,0,0,1)]:
        m=battle(exe,phase=phase);m.put(j.LOCK,2,lock);m.put(c.PAUSED,1,paused);m.put(c.GAMEMODE+2,1,enabled)
        poll(m,(0,START,0,0));assert mapping(m)==(0,255,255,255)
        poll(m,(0,START|LEFT,0,0));assert mapping(m)==(0,255,255,255)
    m=battle(exe);m.put(j.STATE+j.SESSION,4,0);poll(m,(0,START,0,0));assert assignments(m)==(1,0,0,0)
    print("PASS native lock, pause, transitions, Practice/session guards")
    # A native rejection (credits switched off, e.g.) must not occupy a
    # team indefinitely. Force the real native game to refuse at credit_use.
    m=battle(exe);m.hooks[menu.CREDIT]=lambda m:m.r.__setitem__(2,0)
    poll(m,(0,START,0,0));assert mapping(m)==(0,1,255,255)
    call(m,NATIVE_JOIN,1);assert m.r[2]==0 and m.get(j.HUMAN+2,2)==0
    poll(m);assert mapping(m)==(0,255,255,255) and assignments(m)==(1,0,0,0)
    assert m.get(j.STATE+j.NOTICE,4)==0
    print("PASS native refusal releases the reserved controller/slot")
    # Four physical pads can join a live 1v1, with existing assignments fixed.
    m=battle(exe);challenge(m,(0,START,0,0),True)
    m.put(j.PHASE,2,8);m.put(j.LOCK,2,0)
    poll(m,(0,0,START|LEFT,START|RIGHT),True)
    assert mapping(m)==(0,1,2,3) and assignments(m)==(1,2,1,2)
    for lp in (0,1):
        for rp in (0,1):
            m.put(j.CUR,4,lp);m.put(j.CUR+4,4,rp)
            raw=(0x8000,0x1000,0x4000,0x2000);poll(m,raw,True)
            w=list(map(native_word,raw))
            assert (m.get(HELD,4),m.get(HELD+4,4))==(w[2*lp],w[2*rp+1])
    print("PASS live 1v1 becomes 2v2, unchanged owners and native tag handoff")
if __name__=="__main__":main()
