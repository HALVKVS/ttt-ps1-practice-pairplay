"""Instruction tests for mode routing and actual native text/rect packets."""
import sys,struct
import mode_patch as p
import pairplay_patch as pp
import practice_patch as practice
from test_pairplay import Machine
STOP=0x80000100
OT=0x80122000
PAIR=pp.GAME_BASE+pp.PAIR_MODE
PAIR_ACTIVE=pp.GAME_BASE+pp.PAIR_ACTIVE
def call(m,addr,a0=0):
    sp=m.r[29];m.r[31]=STOP;m.r[4]=a0
    old=[0x12340000+i for i in range(16,24)]
    m.r[16:24]=old
    m.run(addr,STOP)
    assert m.r[29]==sp and m.r[16:24]==old
def setup(exe,service=False,credit=lambda n:1,shift=0):
    m=Machine(exe);events=[]
    m.hooks[p.SERVICE_ASKED]=lambda m:m.r.__setitem__(2,int(service))
    def scene(m):
        events.append(("scene",m.r[4]));m.put(p.SCENE,2,1)
    m.hooks[p.SCENE_SET]=scene
    m.hooks[p.SERVICE]=lambda m:events.append(("service",))
    def use(m):events.append(("credit",m.r[4]));m.r[2]=credit(m.r[4])
    m.hooks[p.CREDIT]=use
    m.hooks[p.SIDE_INIT]=lambda m:events.append(("side",m.r[4],m.r[5]))
    def start(m):
        events.append(("game",m.r[4],m.r[5],m.get(PAIR,2),m.get(PAIR_ACTIVE,2)));m.put(p.SCENE,2,4)
    m.hooks[practice.GAME_START]=start
    m.put(0x800ac34c,4,shift)
    call(m,0x8004ed7c,shift)
    m.put(0x800abf7c,4,OT)
    def drawmode(m):
        ot,prim,tp=m.r[4:7];assert ot==OT+28
        m.put(prim,4,0x02000000|(m.get(ot,4)&0xffffff))
        m.put(prim+4,4,0xe1000000|tp);m.put(prim+8,4,0)
        m.put(ot,4,prim&0xffffff);m.r[2]=prim+12
    m.hooks[0x8004f130]=drawmode
    return m,events
def frame(m,b=0,other=0):
    m.put(p.RAW,2,b);m.put(p.RAW+2,2,other)
    m.put(OT+28,4,0x00ffffff);m.put(0x800abff0,4,OT+0x48)
    m.put(OT+practice.UI_BUDGET,4,0x12345678)
    call(m,p.MAIN)
    assert m.get(OT+practice.UI_BUDGET,4)==0x12345678
def open_menu(m,side=0):
    m.put(p.PRESS+4*side,4,0x8000)
    call(m,p.START_CHECK)
    assert m.r[2]==1 and m.get(p.STATE,4)==1
    # Busy during logo transition: no re-entry, no native start.
    call(m,p.START_CHECK);assert m.r[2]==0
    m.put(p.PRESS+4*side,4,0)
    m.put(p.SCENE,2,13)
def main():
    with open(sys.argv[1],"rb") as f:exe,d=pp.program_digest(f)
    assert d==p.V41
    new,l=p.patch_exe(exe)
    for shift in (0,1):
        m,e=setup(new,shift=shift);open_menu(m)
        frame(m,8);assert e==[("scene",13)] # held Start is not confirmation
        assert m.get(p.STATE+p.CURSOR,4)==0
        addr=0x80000000|(m.get(OT+28,4)&0xffffff)
        assert m.get(addr+4,4)==0x60201810
        assert m.get(addr+8,4)==0 and m.get(addr+12,4)==((480>>shift)<<16)|512
        glyphs=[]
        while (n:=m.get(addr,4)&0xffffff)!=0xffffff:
            addr=0x80000000|n
            if m.get(addr,4)>>24==4:
                pos,uv,wh=[m.get(addr+i,4) for i in (8,12,16)]
                x,y=pos&65535,pos>>16;w,h=wh&65535,wh>>16
                assert 0<=x<=512-w and 0<=y<=(480>>shift)-h
                glyphs.append((x,y,uv&65535,uv>>16))
            else:assert m.get(addr,4)>>24==2
        assert m.get(0x800abff0,4)<=OT+practice.UI_BUDGET
        uvtable=m.get(0x8012ef4c,4)
        for title,y,x in [("SELECT MODE",64,64),("ARCADE",128,80),("PAIR PLAY 2P CO-OP",180,80),("PAIR PLAY 4P MULTITAP",232,80),("PRACTICE",284,80)]:
            assert {(g[0],g[2]) for g in glyphs if g[1]==y>>shift}=={(x+i*12,m.get(uvtable+ord(c)*2,2)) for i,c in enumerate(title) if c!=" "}
        arcade_palette={g[3] for g in glyphs if g[1]==128>>shift}
        assert arcade_palette!={g[3] for g in glyphs if g[1]==180>>shift}
        print(f"PASS: actual native {480>>shift}p selector packets, {len(glyphs)} glyphs, {m.get(0x800abff0,4)-OT} UI bytes")
        frame(m);frame(m,0x10);assert m.get(p.STATE+p.CURSOR,4)==3
        frame(m,0x10);assert m.get(p.STATE+p.CURSOR,4)==3
        frame(m);frame(m,0x40);assert m.get(p.STATE+p.CURSOR,4)==0
        frame(m);frame(m,0x2000);assert e[-1]==("scene",2) and not m.get(p.STATE,4)
        frame(m);assert e[-1]==("service",)
    for row in range(4):
        m,e=setup(new);m.put(PAIR,2,2)
        open_menu(m,row%2);frame(m)
        for _ in range(row):frame(m,0x40);frame(m)
        frame(m,0x4000|0x400) # L1 intentionally held; explicit selection wins
        pair=0 if row==3 else row
        assert e[-1]==("game",0,3 if row==2 else 1,pair,int(pair!=0)),e
        assert m.get(practice.STATE,4)==int(row==3)
        assert not m.get(p.STATE,4)
        assert m.get(p.SCENE,2)==4
        print("PASS: row",row,"native credits / side initialization / launch",e)
    m,e=setup(new,service=True);m.put(p.PRESS,4,0x8000);call(m,p.START_CHECK)
    assert e==[("scene",13)] and not m.get(p.STATE,4);frame(m);assert e[-1]==("service",)
    m,e=setup(new,credit=lambda n:0);open_menu(m);frame(m);frame(m,8)
    assert m.get(p.STATE,4)==1 and m.get(p.STATE+p.NO_CREDIT,4)==1 and e[-1]==("credit",0)
    m,e=setup(new,credit=lambda n: n==0);open_menu(m);frame(m)
    for _ in range(2):frame(m,64);frame(m)
    frame(m,8);assert e[-1]==("game",0,1,2,1)
    print("PASS: service gesture, cancel, credit failure and one-credit 4P join fallback")
if __name__=="__main__":main()
