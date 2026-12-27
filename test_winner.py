"""Offline PS1 native winner-stays result, ladder restart and controller ownership."""
import sys
import winner_patch as w
import pairplay_patch as pp
import versus_patch as vs
from test_join import *
from test_challenge import battle,challenge,ARCADE_STEP
from test_settings import copy
from test_mode import call,PAIR,PAIR_ACTIVE
from test_pairplay import Machine
RESULT=0x801f8184
MATCH=0xc000
LADDER=0x80160954
FIX_COSTUME=0x801f7ee4
PLAYERS=0x22
HUMAN_MASK=0x23
HUMAN_SIDE=0x24
WINNER=0x28
LOSER=0x29
STAGE=0x2c
JOIN_TIMER=0x800abf68
CHOSEN=0x800ac000

def install_match(m,ovl):
    copy(m,0x801f7770,ovl[MATCH:0x10800])
    # Unrelated record counters/name entry are mocked, not the native
    # result branch, winner streak, loser join timer or new slot release.
    for addr in (0x801f8768,0x801f8804,0x801f8630,0x801f87d8,0x801f7bf8,0x800514c4):
        m.hooks[addr]=lambda m:m.r.__setitem__(2,0)
    m.put(w.GAMEMODE+STAGE,4,3)
    m.put(j.CHAR_SELECT,4,1);m.put(j.CHAR_SELECT+4,4,2)
    m.put(j.CHAR_SELECT+8,4,4);m.put(j.CHAR_SELECT+12,4,5)
    m.put(CHOSEN,2,1);m.put(CHOSEN+2,2,1)
    for k,v in enumerate((8,10,0,0,5)):m.put(LADDER+3*5+k,1,v)
    m.put(vs.EVENT_MODE,2,0)
    m.put(j.LOCK,2,1)

def resolve(m,win,players=2):
    m.put(w.GAMEMODE+PLAYERS,1,players)
    m.put(w.GAMEMODE+WINNER,1,win);m.put(w.GAMEMODE+LOSER,1,win^1)
    m.put(j.PHASE,2,8);call(m,RESULT,w.GAMEMODE)

def resume(m,win):
    # Actual resident state 2 recalculates human side/mask. Execute the
    # actual native fix_costume_clash via its overlay entry, then stop
    # after its return, before unrelated VS screen rendering/loading.
    def fix(m):
        ret=m.r[31];m.run(FIX_COSTUME,ret)
    m.hooks[0x80094c5c]=fix
    m.r[31]=0x80000100
    m.run(ARCADE_STEP,0x8005003c)
    assert m.get(w.GAMEMODE+PLAYERS,1)==1
    assert m.get(w.GAMEMODE+HUMAN_MASK,1)==1<<win
    assert m.get(w.GAMEMODE+HUMAN_SIDE,1)==win
    assert m.get(w.GAMEMODE+STAGE,4)==3
    assert [m.get(j.CHAR_SELECT+win*8+i*4,4) for i in (0,1)]==([1,2] if win==0 else [4,5])
    assert [m.get(j.CHAR_SELECT+(win^1)*8+i*4,4) for i in (0,1)]==[8,10]
    # Finish the staged setup in the test harness; the actual native
    # intro/fight join path is covered by test_challenge.
    m.r[29]+=112
    m.put(j.PHASE,2,8);m.put(j.LOCK,2,0);m.put(w.PAUSED,1,0)

def main():
    with open(sys.argv[1],"rb") as f:e,d=pp.program_digest(f);ovl=pp.extract_data(f,pp.OVL_LBA,pp.OVL_SIZE)
    if d==w.V11:e=w.patch_exe(e);ovl=w.patch_overlay(ovl)
    # Two ordinary pads, both sides can win; old "standalone VS" flag
    # intentionally set to prove it cannot force native event finish.
    for win in (0,1):
        m=battle(e);challenge(m,(0,START,0,0));install_match(m,ovl)
        m.put(vs.FLAG,4,1);m.put(w.GAMEMODE+0x30,4,4)
        m.put(j.STATE+j.PHYS+2*(win^1),2,0x8000)
        resolve(m,win)
        assert m.get(j.PHASE,2)==2 and m.get(menu.SCENE,2)==4
        assert m.get(j.HUMAN+2*win,2)==1 and m.get(j.HUMAN+2*(win^1),2)==0
        assert m.get(JOIN_TIMER+2*(win^1),2)==898 and m.get(CHOSEN+2*win,2)==1
        assert m.get(w.GAMEMODE+0x30,4)==5 and m.get(w.GAMEMODE+STAGE,4)==3
        assert mapping(m)==((0,255,255,255) if win==0 else (255,1,255,255))
        assert assignments(m)==((1,0,0,0) if win==0 else (0,2,0,0))
        assert m.get(j.STATE+j.PREV+(win^1),1)==1
        assert m.get(PAIR,2)==0 and m.get(PAIR_ACTIVE,2)==0
        resume(m,win)
        raw=[0,0,0,0];raw[win^1]=START
        poll(m,raw);assert assignments(m)[win^1]==0 # held at defeat
        poll(m)
        poll(m,raw);assert assignments(m)[win^1]==(win^1)+1
        # Real original join timer routine and native challenge accepts a
        # fresh Start after the player is released.
        m.hooks[0x8004dc2c]=lambda m:m.r.__setitem__(2,0)
        m.put(j.PHASE,2,8);call(m,ARCADE_STEP)
        assert m.get(j.PHASE,2)==13
        assert m.get(j.HUMAN,2)==m.get(j.HUMAN+2,2)==1
    print("PASS both sides win, native match result -> stage 2 and actual CPU ladder reload; fresh Start rematch")
    # Four controllers: winning pair survives; losing pair slots freed.
    # Use nonstandard cyclic mapping [P3 left lead,P4 right lead,
    # P1 left partner,P2 right partner] and arbitrary pair order.
    for win in (0,1):
        m=battle(e);install_match(m,ovl)
        m.put(j.HUMAN,2,1);m.put(j.HUMAN+2,2,1)
        m.put(PAIR,2,2);m.put(PAIR_ACTIVE,2,1)
        for k,v in enumerate((2,3,0,1)):m.put(j.STATE+j.MAP+k,1,v)
        for k,v in enumerate((1,2,1,2)):m.put(j.STATE+j.ASSIGN+k,1,v)
        m.put(j.PAIR_STATE,4,1);m.put(j.PAIR_STATE+4,4,1);m.put(j.PAIR_STATE+8,4,3);m.put(j.PAIR_STATE+12,4,3)
        m.put(j.STATE+j.TAP_B,4,1)
        # Physical pad profiles are separate, keep sentinels.
        for k in range(4):m.put(opt.DATA+k*8,1,k+1)
        m.put(j.STATE+j.PHYS+2*(win^1),2,0x8000)
        resolve(m,win)
        assert m.get(PAIR_ACTIVE,2)==1 and m.get(PAIR,2)==2
        assert m.get(j.PAIR_STATE+4*win,4)==1 and m.get(j.PAIR_STATE+8+4*win,4)==3
        assert m.get(j.PAIR_STATE+4*(win^1),4)==0 and m.get(j.PAIR_STATE+8+4*(win^1),4)==1
        expected=(2,255,0,255) if win==0 else (255,3,255,1)
        assert mapping(m)==expected
        assert assignments(m)==((1,0,1,0) if win==0 else (0,2,0,2))
        assert [m.get(opt.DATA+k*8,1) for k in range(4)]==[1,2,3,4]
        resume(m,win)
        # Existing winner controls both tag parity lanes uninterrupted.
        for parity in (0,1):
            m.put(j.CUR+4*win,4,parity)
            raw=(0x8000,0x1000,0x4000,0x2000);poll(m,raw,True)
            words=list(map(native_word,raw))
            assert m.get(HELD+4*win,4)==words[expected[win+2*(parity^1)]]
            assert m.get(HELD+4*(win^1),4)==0
        # Replace defeated team, then a new pair rejoin without disturbing winner.
        loser=win^1;raw=[0,0,0,0];raw[loser+2]=START
        poll(m,raw,True);assert m.get(j.STATE+j.MAP+loser,1)==loser+2
        m.hooks[0x8004dc2c]=lambda m:m.r.__setitem__(2,0)
        call(m,ARCADE_STEP);assert m.get(j.PHASE,2)==13
        poll(m,tap=True);m.put(menu.SCENE,2,5);m.put(j.PHASE,2,4);m.put(j.LOCK,2,0);m.put(j.PICKS+4*loser,4,0)
        raw=[0,0,0,0];raw[loser]=START|(LEFT if loser==0 else RIGHT)
        poll(m,raw,True);assert m.get(j.STATE+j.MAP+loser+2,1)==loser
        assert m.get(j.STATE+j.MAP+win,1)==win+2 and m.get(j.STATE+j.MAP+win+2,1)==win
    print("PASS 2v2 winner stays, winning tag parity and all profiles preserved; defeated slots rejoin")
    # If winner was solo and loser had a partner, pair flag must turn off.
    m=battle(e);install_match(m,ovl);m.put(j.HUMAN+2,2,1)
    for k,v in enumerate((0,1,255,3)):m.put(j.STATE+j.MAP+k,1,v)
    for k,v in enumerate((1,2,0,2)):m.put(j.STATE+j.ASSIGN+k,1,v)
    m.put(PAIR,2,2);m.put(PAIR_ACTIVE,2,1);resolve(m,0)
    assert mapping(m)==(0,255,255,255) and m.get(PAIR,2)==m.get(PAIR_ACTIVE,2)==0
    print("PASS asymmetric 1v2/2v1 winner, pair flag if winner has no teammate")
    # Solo CPU loss uses native continue state, retaining own controller;
    # a normal CPU victory advances the arcade stage, not a human win.
    for win in (0,1):
        m=battle(e);install_match(m,ovl);m.put(w.GAMEMODE+HUMAN_SIDE,1,0)
        resolve(m,win,players=1)
        assert mapping(m)==(0,255,255,255)
        assert m.get(j.PHASE,2)==(2 if win==0 else 9)
        assert m.get(w.GAMEMODE+STAGE,4)==(4 if win==0 else 3)
    print("PASS ordinary Arcade CPU victory/continue unchanged")
    # Non-session/native event mode still executes its untouched result.
    m=Machine(e);install_match(m,ovl);m.put(j.HUMAN,2,1);m.put(j.HUMAN+2,2,1)
    m.put(vs.EVENT_MODE,2,1);m.hooks[0x8005150c]=lambda m:None
    resolve(m,0);assert m.get(j.PHASE,2)==15 and m.get(vs.EVENT_MODE,2)==1
    print("PASS native Event Mode remains native")
    # Without a custom Arcade session, the timer trampoline must call
    # the original timer and leave custom input state alone.
    m=Machine(e);install_match(m,ovl);m.put(j.HUMAN,2,1);m.put(j.HUMAN+2,2,1)
    m.put(j.STATE+j.MAP,4,0x03020100);m.put(j.STATE+j.ASSIGN,4,0x02010201)
    m.put(j.STATE+j.SESSION,4,0);resolve(m,0)
    assert m.get(j.PHASE,2)==2 and m.get(j.HUMAN+2,2)==0 and m.get(JOIN_TIMER+2,2)==898
    assert m.get(j.STATE+j.MAP,4)==0x03020100 and m.get(j.STATE+j.ASSIGN,4)==0x02010201
    print("PASS original non-session timer unchanged")
if __name__=="__main__":main()
