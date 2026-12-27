"""Instruction-level tests for v0.15 actual packed overlays, frozen clocks and native settings copy."""
import sys
import pairplay_patch as pp
import settings_patch as s
import practice_patch as practice
import join_patch as join
import timer_patch as t
import clock_patch as c
import struct
from test_mode import setup,call,frame,STOP
from test_settings import make,hub,copy,EEP_START
from test_options import assert_text,glyphs,press
from test_pairplay import Machine

def main():
    with open(sys.argv[1],"rb") as f:
        exe,_=pp.program_digest(f);ovl=pp.extract_data(f,pp.OVL_LBA,pp.OVL_SIZE);ext=pp.extract_data(f,s.EXT_LBA,s.EXT_SIZE)
        # Reproduce the loader's redirect: read RANGE.BIN pieces, not
        # just canonical OVL.BIN. Verify every duplicate matches.
        loaded=bytearray(ovl)
        for k,at,off,n in c.overlay_ranges(f):
            piece=c.read_at(f,at,n)
            assert piece==ovl[off:off+n],("stale packed overlay",k)
            loaded[off:off+n]=piece
        ovl=bytes(loaded)
        print("PASS all four packed overlay copies match canonical OVL.BIN")
    for shift in (0,1):
        m,_,ev,slot=make(exe,ext,ovl,shift=shift)
        # Start with an older set of split round counts and 99-second time.
        m.put(s.CONFIG+1,1,1);m.put(s.CONFIG+2,1,4);m.put(t.TIME_CFG,1,4)
        hub(m);press(m,0x4000);frame(m)
        gs=glyphs(m,shift)
        for row,label in enumerate(["DIFFICULTY","ROUNDS TO WIN","ROUND TIME","CHANGE ON CONTINUE","GUARD DAMAGE","NEUTRAL GUARD"]):
            assert_text(m,gs,shift,label,48,84+row*40)
        # Six rows; up from top/bottom wraps correctly.
        press(m,0x10);assert m.get(s.STATE+s.ROW,4)==5
        press(m,0x40);assert m.get(s.STATE+s.ROW,4)==0
        press(m,0x40);press(m,0x20)
        assert m.get(s.CONFIG+1,1)==m.get(s.CONFIG+2,1)==2
        assert m.get(0x800ac028,2)==m.get(0x800ac02a,2)==2
        press(m,0x40);press(m,0x20);frame(m)
        assert m.get(t.TIME_CFG,1)==5 and m.get(t.TIME_NATIVE,2)==4
        assert_text(m,glyphs(m,shift),shift,"INFINITE",310,164)
        press(m,0x20);assert m.get(t.TIME_CFG,1)==0 and m.get(t.TIME_NATIVE,2)==0
        press(m,0x80);assert m.get(t.TIME_CFG,1)==5 and m.get(t.TIME_NATIVE,2)==4
        press(m,0x80);assert m.get(t.TIME_CFG,1)==4 and m.get(t.TIME_NATIVE,2)==4
        press(m,0x20);assert m.get(t.TIME_CFG,1)==5
        # Verify real settings_apply for every valid value and out-of-range
        # protection for bad older settings. Native card collect transfers
        # the entire 0xdc-byte config, untouched by our control data.
        for val in range(6):
            m.put(t.TIME_CFG,1,val);call(m,s.SETTINGS_APPLY)
            assert m.get(t.TIME_NATIVE,2)==min(val,4)
        m.put(t.TIME_CFG,1,255);call(m,s.SETTINGS_APPLY);assert m.get(t.TIME_NATIVE,2)==4
        m.put(t.TIME_CFG,1,5);call(m,s.SETTINGS_APPLY)
        def collect(m):
            for z in range(0xdc):m.put(EEP_START+z*2,2,m.get(s.CONFIG-0x33+z,1))
            ev.append("collect")
        m.hooks[s.COLLECT]=collect
        press(m,0x2000)
        for _ in range(4):press(m,0x40)
        press(m,0x4000);press(m,0x4000)
        data=slot["card"];assert data[0x34:0x36]==bytes([2,2]) and data[0x38]==5
        cold,_,_,_=make(exe,ext,ovl,card=data,shift=shift)
        call(cold,s.BOOT)
        # Model the native EEPROM-to-config copy, then execute the original
        # resident loop_settings_load copy section (actual boot instructions).
        for z in range(0xdc):cold.put(s.CONFIG-0x33+z,1,cold.get(EEP_START+z*2,1))
        cold.run(0x8002d0d4,0x8002d1c8)
        assert cold.get(t.TIME_CFG,1)==5 and cold.get(t.TIME_NATIVE,2)==4
        assert cold.get(0x800ac028,2)==cold.get(0x800ac02a,2)==2
        print("PASS six rows, both round globals, timer wrap and INFINITE native text, saved settings reload",480>>shift)

    # Real round_start instructions, rather than merely simulating a
    # settings copy. Seeds 99 seconds even if the old runtime index is 5
    # and the previous timer was 0. Also test all finite initial values.
    m=Machine(exe);game=0x8012f35c
    for cfg in range(6):
        for stale in (0,4,5,65535):
            m.put(t.TIME_CFG,1,cfg);m.put(t.TIME_NATIVE,2,stale)
            m.put(practice.TIMER,4,0)
            m.run(c.ROUND_INIT,0x8002d60c)
            assert m.get(t.TIME_NATIVE,2)==min(cfg,4)
            assert m.get(practice.TIMER,4)==(2160,2820,4260,5640,c.FIGHT_TICKS,c.FIGHT_TICKS)[cfg]
    print("PASS actual round initializer clamps invalid index, repairs zero timer, and initializes all six duration choices")
    # Actual phase counter block; finite durations decrement, Infinite
    # holds the complete native 99s clock, Practice's offset still works.
    m.r[18]=game
    for cfg,prac,initial,expected in [(0,0,2,1),(4,0,1,0),(5,0,c.FIGHT_TICKS,c.FIGHT_TICKS),(5,0,2,c.FIGHT_TICKS),(5,0,0,c.FIGHT_TICKS),(5,1,100,99)]:
        m.put(t.TIME_CFG,1,cfg);m.put(practice.STATE,4,prac)
        m.put(practice.TIMER,4,initial);m.put(game+0x34,4,90)
        m.run(0x800405bc,0x800405e0)
        assert m.get(practice.TIMER,4)==expected and m.get(game+0x34,4)==91
    m.put(t.TIME_CFG,1,5);m.put(practice.STATE,4,0);m.put(practice.TIMER,4,c.FIGHT_TICKS)
    for _ in range(8000):m.run(0x800405bc,0x800405e0)
    assert m.get(practice.TIMER,4)==c.FIGHT_TICKS
    p1,p2=0x8010b000,0x8010c000
    for cfg in range(6):
        m.put(t.TIME_CFG,1,cfg)
        for ticks in (0,1,c.FIGHT_TICKS):
            for hp1,hp2 in ((100,100),(0,100),(100,0),(0,0)):
                m.put(p1+0x3d0,4,hp1);m.put(p2+0x3d0,4,hp2)
                m.put(practice.TIMER,4,ticks);m.r[5]=p2;call(m,practice.ROUND_END,p1)
                assert m.r[2]==int(not hp1 or not hp2 or (ticks==0 and cfg!=5))
    # Simulate the very first fight loop with an unexpected expired clock.
    # Execute native wrapper, native KO/timeout tests and countdown as
    # a contiguous instruction path; no artificial return values.
    m.put(t.TIME_CFG,1,5);m.put(practice.TIMER,4,0)
    m.put(practice.STATE,4,0);m.put(p1+0x3d0,4,100);m.put(p2+0x3d0,4,100)
    m.r[4:6]=[p1,p2]
    m.run(0x800405a4,0x800405e0)
    assert m.get(practice.TIMER,4)==c.FIGHT_TICKS and m.get(0x800ac07c,4)==0
    print("PASS Infinite holds 99 for 8000 ticks, zero timer recovers, both KOs end rounds, finite expiry and Practice intact")

    # Actual SELECT code from the runtime's packed overlay. The native
    # counter remains at its initial positive value regardless of session.
    copy(m,t.OVL_BASE,ovl[t.SELECT_OFF:])
    sel=0x80160a54;done=0x800ac700
    for session in (0,1):
        for start in (0,1,2399,2400):
            m.put(t.SESSION_ADDR,4,session);m.put(sel+8,4,start)
            m.r[2]=sel;m.r[3]=start
            m.run(t.SELECT_COUNT,0x801fd00c)
            assert m.get(sel+8,4)==c.SELECT_TICKS
        for _ in range(3000):
            m.r[2]=sel;m.r[3]=m.get(sel+8,4)
            m.run(t.SELECT_COUNT,0x801fd00c)
        assert m.get(sel+8,4)==c.SELECT_TICKS
    # Actual final confirmation countdown decrement (untouched).
    m.r[16]=0x800b0000;m.put(done,2,3)
    m.run(0x801fd0d8,0x801fc150);assert m.get(done,2)==2
    assert m.get(t.SELECT_DRAW_CALL,4)==pp.jj(3,t.DIGITS)
    assert m.get(t.FIGHT_DRAW_CALL,4)==pp.jj(3,t.DIGITS)
    print("PASS selector holds 39 for 3000 frames per session state, confirmed-pick transition and original digits intact")
if __name__=="__main__":main()
