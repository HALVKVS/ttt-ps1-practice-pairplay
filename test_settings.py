"""Offline R3000A tests. Mock only CD transfer/card transport and screen transitions."""
import sys
from pathlib import Path
import settings_patch as s
import options_patch as o
import mode_patch as p
import practice_patch as practice
import pairplay_patch as pp
from test_mode import setup,frame,open_menu,call,OT
from test_options import glyphs,assert_text,press,profile,input_word
EEP_START=pp.H8+0x1900
STOP=0x80000100

def copy(m,addr,b):
    m.mem[addr&0x1fffff:(addr&0x1fffff)+len(b)]=b
def make(exe,ext,ovl,card=None,fail=False,shift=0):
    m,e=setup(exe,shift=shift)
    copy(m,0x801f7770,ovl[:0x56f8]);m.put(s.OVL_CUR,4,0)
    ev=[];slot={"card":card,"fail":fail}
    def seek(m):assert m.r[4:6]==[4,0];ev.append("seek")
    def read(m):
        assert m.r[4:7]==[4,s.EXT_SIZE,s.EXTENSION];copy(m,s.EXTENSION,ext);ev.append("read")
    def wait(m):
        assert m.get(s.OVL_ASKED,4)==0;m.put(s.OVL_ASKED,4,0xffffffff);m.put(s.OVL_CUR,4,0);ev.append("flush")
    def collect(m):ev.append("collect")
    def target(m):
        ev.append("find");m.put(s.CARD_STATUS,1,0 if slot["fail"] else 4);m.r[2]=0 if slot["fail"] else 1
    def write(m):
        ev.append("write")
        slot["card"]=bytes(m.get(EEP_START+i*2,1) for i in range(0x560))
        m.put(s.CARD_STATUS,1,6);m.put(s.CARD_DIRTY,1,0);m.r[2]=1
    def load(m):
        ev.append("load");data=slot["card"]
        m.r[2]=int(data is not None);m.put(s.CARD_STATUS,1,5 if data is not None else 0)
        if data is not None:
            for i,v in enumerate(data):m.put(EEP_START+i*2,2,v)
    m.hooks.update({practice.CD_SEEK:seek,practice.CD_READ:read,s.OVL_WAIT:wait,s.COLLECT:collect,s.TARGET_FIND:target,s.TARGET_WRITE:write,s.CARD_LOAD:load,s.CARD_PLUGGED:load})
    return m,e,ev,slot
def hub(m):
    open_menu(m);frame(m);press(m,0x10);assert m.get(p.STATE+p.CURSOR,4)==2
    press(m,0x4000);assert m.get(p.STATE,4)==3
    frame(m);assert m.get(s.STATE+s.LOADED,4)==1
def pick(m,n):
    for _ in range(n):press(m,0x40)
    press(m,0x4000)
def main():
    path=sys.argv[1]
    with open(path,"rb") as f:exe,d=pp.program_digest(f);ovl=pp.extract_data(f,pp.OVL_LBA,pp.OVL_SIZE)
    with open(path,"rb") as f:ext=pp.extract_data(f,s.EXT_LBA,s.EXT_SIZE)
    for shift in (0,1):
        m,e,ev,slot=make(exe,ext,ovl,shift=shift)
        hub(m);assert ev==["seek","read","flush"]
        gs=glyphs(m,shift);assert_text(m,gs,shift,"OPTIONS",48,40)
        for i,t in enumerate(["MATCH SETTINGS","CONTROLLER SETUP","RECORDS","DISPLAY ADJUST","MEMORY CARD","BACK TO MODES"]):
            assert_text(m,gs,shift,t,48,100+i*40)
        print("PASS hub",480>>shift,"line",m.get(0x800abff0,4)-OT,"UI bytes")
        # Native gameplay options are real settings table entries.
        m.put(s.CONFIG,1,1);m.put(s.CONFIG+1,1,1);m.put(s.CONFIG+2,1,1)
        press(m,0x4000);frame(m);assert m.get(s.STATE+s.PAGE,4)==1
        gs=glyphs(m,shift);assert_text(m,gs,shift,"MATCH SETTINGS",48,40)
        assert_text(m,gs,shift,"MEDIUM",310,84)
        press(m,0x20);assert m.get(s.CONFIG,1)==2
        # Actual settings_apply writes the native difficulty global.
        assert m.get(0x800ac00e,2)==2
        press(m,0x40);press(m,0x20);assert m.get(s.CONFIG+1,1)==2
        press(m,0x2000);assert m.get(s.STATE+s.PAGE,4)==0
        # Controller edit, return auto-saves.
        press(m,0x40);press(m,0x4000);assert m.get(p.STATE,4)==2
        press(m,0x20);assert profile(m,0)[0]==2
        press(m,0x800);press(m,0x20);assert profile(m,1)[0]==2
        # Sentinel game/record bytes around extension region.
        m.put(EEP_START+0xda*2,2,0x37);m.put(EEP_START+0x100*2,2,0x79)
        press(m,0x2000);assert m.get(p.STATE,4)==3
        frame(m);assert ev[-3:]==["collect","find","write"]
        c=slot["card"];assert c[0xda]==0x37 and c[0x100]==0x79
        assert c[0xdc:0xe0]==b"TC\x01\x01"
        assert c[0xe0:0x100]==b"".join(profile(m,i) for i in range(4))
        print("PASS auto-save and unchanged neighbouring EEPROM bytes")
        # Fresh machine: original boot path returns loaded, restores all layouts.
        cold,_,cold_ev,_=make(exe,ext,ovl,card=c,shift=shift)
        call(cold,s.BOOT);assert cold.r[2]==1
        assert profile(cold,0)[0]==2 and profile(cold,1)[0]==2
        assert cold.get(s.STATE+s.AUTO,4)==1
        assert cold_ev==["load"]
        # Open Memory Card page from hub row 1.
        for _ in range(3):press(m,0x40)
        assert m.get(s.STATE+s.ROW,4)==4
        press(m,0x4000);frame(m);assert m.get(s.STATE+s.PAGE,4)==3
        gs=glyphs(m,shift);assert_text(m,gs,shift,"MEMORY CARD",48,40)
        # Manual save, toggle off (persist), edit and no auto-save.
        press(m,0x4000);assert ev[-1]=="write"
        press(m,0x40);press(m,0x40);press(m,0x4000)
        assert m.get(s.STATE+s.AUTO,4)==0 and slot["card"][0xdf]==0
        press(m,0x2000);assert m.get(s.STATE+s.ROW,4)==4
        for _ in range(3):press(m,0x10)
        press(m,0x4000);assert m.get(p.STATE,4)==2
        before=len(ev);press(m,0x20);press(m,0x2000);frame(m)
        assert len(ev)==before
        assert profile(m,1)[0]==3
        for _ in range(3):press(m,0x40)
        press(m,0x4000);press(m,0x40);press(m,0x4000)
        assert profile(m,1)[0]==2 and m.get(s.STATE+s.AUTO,4)==0 and ev[-1]=="load"
        print("PASS manual save/load, persisted autosave toggle and unsaved edits remain unsaved")
        # Reboot with old save and invalid new data: leave defaults.
        for payload in (bytes(0x560),c[:0xe0]+bytes([255])+c[0xe1:]):
            older,_,_,_=make(exe,ext,ovl,card=payload,shift=shift);call(older,s.BOOT)
            assert older.r[2]==1 and profile(older,0)==o.DEFAULT
        print("PASS old/corrupt control layouts do not affect normal boot")
    m,e,ev,slot=make(exe,ext,ovl,fail=True);hub(m);pick(m,4);press(m,0x4000)
    assert m.get(s.STATE+s.NOTICE,4)==1 and ev[-1]=="find" and slot["card"] is None
    assert m.get(s.CARD_DIRTY,1)==1
    print("PASS no-card error leaves pending changes and never writes")
    # The original Records route and display adjustment are usable from the hub.
    m,e,ev,slot=make(exe,ext,ovl);hub(m);pick(m,2)
    assert m.get(p.SCENE,2)==7 and m.get(p.STATE,4)==0
    m,e,ev,slot=make(exe,ext,ovl);hub(m);pick(m,3)
    got=[];m.hooks[s.DISPLAY]=lambda m:got.append(m.r[4]);press(m,0x40);assert got[-1]==0x40
    press(m,0x2000);assert m.get(s.STATE+s.PAGE,4)==0
    print("PASS native Records and Display screen routing")
if __name__=="__main__":main()
