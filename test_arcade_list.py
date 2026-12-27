"""v0.16 native pause, named move-list and cache isolation tests."""
import sys
import pairplay_patch as pp
import practice_patch as p
import arcade_list_patch as a
import join_patch as j
import mode_menu6 as menu
from test_mode import setup,call,OT
from test_options import assert_text
from test_settings import copy

ROUND_PHASE=0x800ab1d8
SELECT_EDGES=0x801f5ba8
START,CROSS,CIRCLE,RIGHT,LEFT=0x8000,0x40,0x20,0x400,0x800

def frame(m,side=0,pressed=0):
    m.put(p.PRESS,4,pressed if side==0 else 0)
    m.put(p.PRESS+4,4,pressed if side==1 else 0)
    m.put(OT+28,4,0x00ffffff)
    m.put(0x800abff0,4,OT+0x48)
    m.put(OT+p.UI_BUDGET,4,0x12345678)
    call(m,a.PORT_PAUSE)
    assert m.get(OT+p.UI_BUDGET,4)==0x12345678
    assert m.get(0x800abff0,4)<=OT+p.UI_BUDGET
    return m.r[2]

def glyphs(m,shift):
    addr=0x80000000|(m.get(OT+28,4)&0xffffff)
    assert m.get(addr,4)>>24==3,hex(addr)
    assert m.get(addr+4,4)==0x60302018
    out=[]
    while (n:=m.get(addr,4)&0xffffff)!=0xffffff:
        addr=0x80000000|n
        if m.get(addr,4)>>24==2:continue
        assert m.get(addr,4)>>24==4
        pos,uv,wh=[m.get(addr+i,4) for i in (8,12,16)]
        x,y,w,h=pos&65535,pos>>16,wh&65535,wh>>16
        assert 0<=x<=512-w and 0<=y<=(480>>shift)-h
        out.append((x,y,uv&65535,uv>>16))
    return out

def make(exe,pages,shift):
    m,_=setup(exe,shift=shift)
    m.put(menu.SCENE,2,4);m.put(j.PHASE,2,8);m.put(ROUND_PHASE,4,1)
    m.put(j.HUMAN,2,1);m.put(j.HUMAN+2,2,1)
    m.hooks[0x80092768]=lambda m:None # music volume hardware
    reads=[];seek=[None]
    def seek_cb(m):
        assert m.r[4]==4
        seek[0]=m.r[5]-p.FILE_OFF
        assert 0<=seek[0]<=len(pages)-p.RECORD and seek[0]%p.RECORD==0
    def read_cb(m):
        assert m.r[4:7]==[4,p.RECORD,a.CACHE_BUFFER]
        reads.append(seek[0]//p.RECORD)
        copy(m,a.CACHE_BUFFER,pages[seek[0]:seek[0]+p.RECORD])
    m.hooks[p.CD_SEEK]=seek_cb;m.hooks[p.CD_READ]=read_cb
    # Sentinels around the documented card scratch area, plus the entire
    # resident JOIN/bridge code that the older command-list cache damaged.
    m.put(a.CACHE_KEY-4,4,0x11223344)
    m.put(a.CACHE_BUFFER+p.RECORD,4,0x55667788)
    m.put(a.CACHE_KEY,4,1) # stale data that looks like a real cache key
    return m,reads

def shown(m,shift,pages,style,page):
    rec=pages[(style*p.PAGES+page)*p.RECORD:(style*p.PAGES+page+1)*p.RECORD]
    title=rec[:p.STRING].split(b"\0")[0].decode("ascii")
    gs=glyphs(m,shift);assert_text(m,gs,shift,"COMMAND LIST",64,78)
    assert_text(m,gs,shift,title,64,110)
    for row in range(p.ROWS):
        k=p.STRING*(1+row*2)
        name=rec[k:k+p.STRING].split(b"\0")[0].decode("ascii")
        cmd=rec[k+p.STRING:k+2*p.STRING].split(b"\0")[0].decode("ascii")
        if name:
            assert_text(m,gs,shift,name,64,155+64*row)
            assert_text(m,gs,shift,cmd,76,181+64*row)
    assert_text(m,gs,shift,"LEFT RIGHT PAGE CIRCLE BACK",64,420)

def main():
    with open(sys.argv[1],"rb") as f:
        exe,_=pp.program_digest(f)
        pages=pp.extract_data(f,p.FILE_LBA+p.FILE_OFF//pp.DATA,p.N*p.PAGES*p.RECORD)
    for shift in (0,1):
        for side in (0,1):
            m,reads=make(exe,pages,shift)
            # The left and right active fighters have different move styles.
            for player,style in zip(a.PLAYERS,(0,9)):
                m.put(player+0x18,2,style);m.put(player+0x1a,2,style)
            before=bytes(m.mem[0x26120:0x26330])
            m.put(p.TIMER,4,6000)
            # Real port_pause_step opens from the chosen side's Start edge.
            frame(m,side,START)
            assert m.get(a.PAUSED,1)==side+1 and m.get(a.CACHE_KEY,4)==0
            assert not m.get(p.STATE+p.MODE,4)
            gs=glyphs(m,shift)
            for idx,t in enumerate(("PAUSE","X COMMAND LIST","START   CONTINUE","SELECT  MAIN MENU")):
                assert_text(m,gs,shift,t,64,92+64*idx)
            # Other side's Cross is ignored; the pause owner controls list.
            frame(m,side^1,CROSS);assert not reads
            frame(m,side,CROSS)
            style=(0,9)[side]
            assert m.get(p.STATE+p.VIEW,4)==1 and m.get(p.STATE+p.P0,4)==a.PLAYERS[side]
            assert reads==[style*p.PAGES]
            shown(m,shift,pages,style,0)
            for _ in range(5):frame(m)
            assert len(reads)==1
            frame(m,side,RIGHT);assert reads[-1]==style*p.PAGES+1
            shown(m,shift,pages,style,1)
            frame(m,side,LEFT);shown(m,shift,pages,style,0)
            frame(m,side,CIRCLE);assert m.get(p.STATE+p.VIEW,4)==0 and m.get(a.PAUSED,1)==side+1
            assert_text(m,glyphs(m,shift),shift,"X COMMAND LIST",64,156)
            # Open again, resume from inside list, then tag to True Ogre.
            frame(m,side,CROSS);frame(m,side,START)
            assert m.get(a.PAUSED,1)==0 and m.get(p.STATE+p.VIEW,4)==0
            assert m.get(p.TIMER,4)==6000
            pointer=a.PLAYERS[side]
            m.put(pointer+0x18,2,14);m.put(pointer+0x1a,2,20)
            frame(m,side,START);frame(m,side,CROSS)
            assert reads[-1]==35*p.PAGES;shown(m,shift,pages,35,0)
            assert bytes(m.mem[0x26120:0x26330])==before
            assert m.get(a.CACHE_KEY-4,4)==0x11223344 and m.get(a.CACHE_BUFFER+p.RECORD,4)==0x55667788
            # Select retains the native leave action even inside the viewer.
            for addr in (0x8004d1e8,0x80051368,0x8004fc7c):m.hooks[addr]=lambda m:None
            m.put(SELECT_EDGES,1,1<<side);assert frame(m)==1
            assert m.get(a.PAUSED,1)==0 and not m.get(p.STATE+p.VIEW,4)
            print("PASS arcade pause, correct active fighter, paging/cache/KO state, resume, tag change, native leave",480>>shift,"side",side+1)
        # Practice still follows its original two-row menu and dummy mode.
        m,reads=make(exe,pages,shift);m.put(p.STATE+p.MODE,4,1)
        m.put(p.STATE+p.P0,4,a.PLAYERS[0]);m.put(a.PLAYERS[0]+0x18,2,0)
        frame(m,0,START);gs=glyphs(m,shift)
        assert_text(m,gs,shift,"PRACTICE",64,92)
        assert_text(m,gs,shift,"COMMAND LIST",64,174)
        assert_text(m,gs,shift,"DUMMY ACTION",64,224)
        frame(m,0,CROSS);shown(m,shift,pages,0,0)
        frame(m,0,CIRCLE);assert m.get(p.STATE+p.VIEW,4)==0
        frame(m,0,0x1000);frame(m,0,RIGHT);assert m.get(p.STATE+p.DUMMY,4)==1
        print("PASS original Practice list and dummy controls",480>>shift)
if __name__=="__main__":main()
