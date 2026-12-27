"""v0.14 native accepted challenge -> selector repicks, winner-stays regression."""
import sys
import pairplay_patch as pp
import reselect_patch as patch
import winner_patch as w
from test_winner import *
from test_challenge import TIMER

SELECT_SIDE=0x801f98f8
SELECT_INIT_END=0x801f9984
SELECT_MENU=0x80160a54

def finish_challenge(m):
    assert m.get(j.PHASE,2)==13
    call(m,ARCADE_STEP)
    assert m.get(j.PHASE,2)==14
    m.put(TIMER,4,90);call(m,ARCADE_STEP)
    assert m.get(j.PHASE,2)==0
    call(m,ARCADE_STEP)
    assert m.get(menu.SCENE,2)==5 and m.get(j.PHASE,2)==0

def init_picks(m,ovl,side):
    # Execute native select_side_update case 0 through the interactive
    # state transition. Only preview costume/model creation is mocked.
    copy(m,0x801f7770,ovl[SELECT_OVERLAY:])
    m.hooks[0x80073ab4]=lambda m:m.r.__setitem__(2,0)
    m.hooks[0x801f89ac]=lambda m:None
    m.hooks[0x801f88ec]=lambda m:None
    state=SELECT_MENU+0x14+side*0x24
    m.put(state,4,0);m.put(state+0x18,4,0)
    m.r[4:6]=[SELECT_MENU,side]
    sp=m.r[29]
    m.run(SELECT_SIDE,SELECT_INIT_END)
    assert m.get(state,4)==1,("not editable",side,m.get(state,4))
    assert m.get(j.PICKS+side*4,4)==0
    assert all(m.get(j.CHAR_SELECT+side*8+k*4,4)==0xffffffff for k in (0,1,4,5))
    assert m.get(SELECT_MENU+8,4)==2400
    m.r[29]=sp

def main():
    with open(sys.argv[1],"rb") as f:e,d=pp.program_digest(f);ovl=pp.extract_data(f,pp.OVL_LBA,pp.OVL_SIZE)
    # New challenge during the first CPU fight: both old and new sides
    # can repick, even if the old settings card had Change at VS OFF.
    for side in (0,1):
        for phase in (7,8):
            m=battle(e,side,phase);m.put(CHOSEN+2*side,2,1)
            m.put(w.GAMEMODE+3,1,0);m.put(w.GAMEMODE+STAGE,4,5)
            raw=[0,0,0,0];raw[side^1]=START
            challenge(m,raw)
            assert m.get(CHOSEN+2*side,2)==1 # until transition finished
            m0=mapping(m);a0=assignments(m)
            finish_challenge(m)
            assert m.get(CHOSEN,4)==0 and m.get(j.HUMAN,2)==m.get(j.HUMAN+2,2)==1
            assert m.get(w.GAMEMODE+STAGE,4)==5
            assert mapping(m)==m0 and assignments(m)==a0
            for which in (0,1):init_picks(m,ovl,which)
    print("PASS accepted CPU-to-human challenge opens actual native cursors; both sides, intro/fight, old option off")
    # Real match result and interrupted CPU ladder reload, then challenge
    # again with arbitrary controller mapping and both possible winners.
    for win in (0,1):
        m=battle(e);install_match(m,ovl)
        m.put(j.HUMAN,2,1);m.put(j.HUMAN+2,2,1);m.put(PAIR,2,2);m.put(PAIR_ACTIVE,2,1)
        for k,v in enumerate((2,3,0,1)):m.put(j.STATE+j.MAP+k,1,v)
        for k,v in enumerate((1,2,1,2)):m.put(j.STATE+j.ASSIGN+k,1,v)
        # In a previous fight the lead may have joined while fighter 2
        # was active; preserve even an inverted lane ownership.
        for side in (0,1):
            m.put(j.PAIR_STATE+side*4,4,1);m.put(j.PAIR_STATE+8+side*4,4,3)
        m.put(j.STATE+j.TAP_B,4,1)
        m.put(w.GAMEMODE+3,1,0)
        resolve(m,win);assert m.get(CHOSEN+win*2,2)==1
        resume(m,win)
        # True ordinary CPU ladder transition did not reopen the winning
        # team. It should stay locked until a new opponent accepts.
        assert m.get(CHOSEN+win*2,2)==1
        loser=win^1;raw=[0,0,0,0];raw[loser+2]=START
        poll(m,tap=True);poll(m,raw,True)
        m.hooks[0x8004dc2c]=lambda m:m.r.__setitem__(2,0)
        call(m,ARCADE_STEP);assert m.get(j.PHASE,2)==13
        poll(m,tap=True);finish_challenge(m)
        assert m.get(CHOSEN,4)==0 and m.get(w.GAMEMODE+STAGE,4)==3
        assert m.get(j.PAIR_STATE+win*4,4)==1
        assert mapping(m)[win]==win+2 and mapping(m)[win+2]==win
        for which in (0,1):init_picks(m,ovl,which)
        m.put(j.PHASE,2,4);m.put(j.LOCK,2,0)
        # A second challenger teammate may join this now-editable side.
        raw=[0,0,0,0];raw[loser]=START|(LEFT if loser==0 else RIGHT)
        poll(m,raw,True)
        assert mapping(m)[loser]==loser+2 and mapping(m)[loser+2]==loser
        # No artificial CUR assignments: execute the actual selection
        # increment block to advance each pick counter (and emulate undo
        # by lowering the count). Verify native input_read then hands the
        # cursor to the corresponding physical fighter owner.
        fixed=mapping(m);owners=assignments(m)
        raw=(0x8000,0x1000,0x4000,0x2000);words=list(map(native_word,raw))
        poll(m,raw,True)
        for side in (0,1):
            offset=m.get(j.PAIR_STATE+side*4,4)&1
            assert m.get(HELD+side*4,4)==words[fixed[side+2*offset]]
            sp=m.r[29];m.put(sp+0x44,4,j.PICKS+side*4)
            m.run(0x801f9f1c,0x801f9f4c)
            assert m.get(j.PICKS+side*4,4)==1
            poll(m,raw,True)
            assert m.get(HELD+side*4,4)==words[fixed[side+2*(offset^1)]]
            # Model the native undo's pick counter write and verify cursor
            # routing goes back without altering physical assignments.
            m.put(j.PICKS+side*4,4,0)
            poll(m,raw,True)
            assert m.get(HELD+side*4,4)==words[fixed[side+2*offset]]
        assert mapping(m)==fixed and assignments(m)==owners
        # In the actual fight the tag parity remains the engine's value.
        m.put(menu.SCENE,2,4);m.put(j.PHASE,2,8)
        m.put(j.PICKS,4,2);m.put(j.PICKS+4,4,2)
        for side in (0,1):
            for parity in (0,1):
                m.put(j.CUR+side*4,4,parity);poll(m,raw,True)
                offset=m.get(j.PAIR_STATE+side*4,4)&1
                assert m.get(HELD+side*4,4)==words[fixed[side+2*(offset^parity)]]
    print("PASS both 2v2 winners preserve ladder and ownership; genuine repick cursor handoff, undo and normal tagging")
    # Native service option remains authoritative outside custom Arcade:
    # the very same challenge completion code either locks or clears the
    # sides based on its original value. No global setting was changed.
    for flag in (0,1):
        m=battle(e)
        m.put(j.STATE+j.SESSION,4,0);m.put(w.GAMEMODE+3,1,flag)
        m.put(CHOSEN,4,0x00010001);m.put(j.PHASE,2,14);m.put(TIMER,4,90)
        call(m,ARCADE_STEP)
        assert m.get(CHOSEN,4)==(0 if flag else 0x00010001)
    print("PASS non-Arcade retains native Change at VS setting")
if __name__=="__main__":main()
