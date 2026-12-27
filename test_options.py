"""Offline R3000A tests for actual selector, options UI and controller routing."""
import sys
import options_patch as o
import mode_patch as p
import practice_patch as practice
from test_pairplay import Machine,packet,runbridge,getwords
from test_mode import setup,frame,open_menu,call,OT
from pairplay_patch import GAME_BASE,PAIR_MODE,PAIR_ACTIVE,program_digest,PLAYER_WORD
STOP=0x80000100

def input_word(m,addr,raw,slot):
    m.r[31]=STOP;m.r[4]=raw;m.r[19]=slot;m.r[17]=slot+1
    m.r[8]=0x87abcdef
    sp=m.r[29]
    m.run(addr,STOP)
    assert m.r[8]==0x87abcdef and m.r[29]==sp
    return m.r[2]
def expected(raw,profile):
    w=((raw&8)<<12)|((raw&16)<<9)|((raw&64)<<6)|((raw&128)<<4)|((raw&32)<<5)
    for i,v in enumerate(profile):
        if raw&(1<<(15-i)):w|=o.ACTIONS[v][1]
    return w
def glyphs(m,shift):
    a=0x80000000|(m.get(OT+28,4)&0xffffff)
    assert m.get(a+4,4)==0x60201810
    assert m.get(a+12,4)==((480>>shift)<<16)|512
    gs=[]
    while (n:=m.get(a,4)&0xffffff)!=0xffffff:
        a=0x80000000|n
        if m.get(a,4)>>24==4:
            pos,uv,wh=[m.get(a+i,4) for i in (8,12,16)]
            x,y,w,h=pos&65535,pos>>16,wh&65535,wh>>16
            assert 0<=x<=512-w and 0<=y<=(480>>shift)-h
            gs.append((x,y,uv&65535,uv>>16))
        else:assert m.get(a,4)>>24==2
    assert m.get(0x800abff0,4)<=OT+practice.UI_BUDGET
    return gs
def assert_text(m,gs,shift,text,x,y):
    uvtable=m.get(0x8012ef4c,4)
    found={(g[0],g[2]) for g in gs if g[1]==y>>shift and x<=g[0]<x+12*len(text)}
    exp={(x+i*12,m.get(uvtable+ord(c)*2,2)) for i,c in enumerate(text) if c!=" "}
    assert found==exp,(text,found,exp)
def press(m,raw):
    frame(m);frame(m,raw)
def profile(m,i):
    return bytes(m.get(o.DATA+8*i+j,1) for j in range(8))
def main():
    with open(sys.argv[1],"rb") as f:exe,d=program_digest(f)
    assert d==o.V50
    new,l=o.patch_exe(exe)
    # Mode selector remains functional, includes new Options row.
    for row in range(4):
        m,events=setup(new);open_menu(m);frame(m)
        for _ in range(row):press(m,0x40)
        press(m,0x4000)
        pair=row if row<3 else 0
        assert events[-1]==("game",0,3 if row==2 else 1,pair,int(pair!=0)),events
        assert m.get(practice.STATE,4)==int(row==3)
        print("PASS original mode",row)
    for shift in (0,1):
        m,events=setup(new,shift=shift);open_menu(m);frame(m)
        gs=glyphs(m,shift)
        for i,title in enumerate(["ARCADE","PAIR PLAY 2P CO-OP","PAIR PLAY 4P MULTITAP","PRACTICE","OPTIONS"]):
            assert_text(m,gs,shift,title,80,120+i*40)
        press(m,0x10);assert m.get(p.STATE+p.CURSOR,4)==4  # wrap up to Options
        press(m,0x4000);assert m.get(p.STATE,4)==2
        frame(m,0x4000);gs=glyphs(m,shift);assert profile(m,0)==o.DEFAULT
        assert_text(m,gs,shift,"CONTROLLER 1",48,40)
        for i,label in enumerate(o.BUTTONS):
            assert_text(m,gs,shift,label,48,84+36*i)
            assert_text(m,gs,shift,o.ACTIONS[o.DEFAULT[i]][0],300,84+36*i)
        print("PASS",480>>shift,"line options:",len(gs),"glyphs,",m.get(0x800abff0,4)-OT,"bytes")
        # Cycle left LP->OFF->ALL, then right back through zero.
        press(m,0x80);assert profile(m,0)[0]==0
        press(m,0x80);assert profile(m,0)[0]==o.N-1
        press(m,0x20);assert profile(m,0)[0]==0
        press(m,0x800);assert profile(m,1)==o.DEFAULT
        # switch profile, move row and assign another action
        press(m,0x40);press(m,0x20);assert profile(m,1)[1]==4
        assert profile(m,0)[0]==0
        press(m,0x1000);assert profile(m,1)==o.DEFAULT and profile(m,0)[0]==0
        press(m,0x400);assert m.get(l["profile"],4)==0
        press(m,0x1000);assert profile(m,0)==o.DEFAULT
        press(m,0x2000);assert m.get(p.STATE,4)==1
        frame(m);assert m.get(p.STATE+p.CURSOR,4)==4
        assert events==[("scene",13)]
    # Default mapping bit-exact with original native mapping for all 256
    # attack-button bit combinations; retain raw t0 and all directions/Start.
    m=Machine(new);m.put(p.SCENE,2,4);m.put(o.PHASE,2,8)
    for raw in range(0,256):
        raw=(raw<<8)|0xf8
        assert input_word(m,l["direct"],raw,0)==input_word(m,PLAYER_WORD,raw,0)
    print("PASS all 256 default action combinations, directions and Start")
    profiles=[bytes([5,6,7,8,9,10,11,12]),bytes([4,3,2,1,0,5,6,7]),bytes([0,0,0,0,0,0,0,0]),bytes([12,11,10,9,8,7,6,5])]
    for i,pr in enumerate(profiles):
        for j,v in enumerate(pr):m.put(o.DATA+i*8+j,1,v)
    for i,pr in enumerate(profiles):
        for bits in range(256):
            raw=(bits<<8)|0x58
            assert input_word(m,l["direct"] if i==0 else l["tap"],raw,i)==expected(raw,pr)
    print("PASS all 1024 custom combinations across 4 independent profiles")
    # Direct port 2 resolves the same profile as Multitap B.
    assert input_word(m,l["direct"],0xf000,1)==expected(0xf000,profiles[1])
    for scene,phase,pause in [(2,8,0),(5,4,0),(4,7,0),(4,8,1),(13,8,0)]:
        m.put(p.SCENE,2,scene);m.put(o.PHASE,2,phase);m.put(o.PAUSED,1,pause)
        assert input_word(m,l["direct"],0xffff,0)==input_word(m,PLAYER_WORD,0xffff,0)
    print("PASS menu, character select and pause controls remain native")
    # Actual multitap SIO reader uses mapper, preserving A/B/C/D routing.
    m=Machine(new,{2:packet(0x8000),3:packet(0x8000),4:packet(0x8000)})
    m.put(p.SCENE,2,4);m.put(o.PHASE,2,8)
    for i,act in enumerate((1,3,4,5)):m.put(o.DATA+8*i,1,act)
    runbridge(m,2,0x200,0)
    assert getwords(m)==[0x200,0x20,0x40,0x80],getwords(m)
    print("PASS actual multitap native Pair Play slot routing, custom attack bindings")
if __name__=="__main__":main()
