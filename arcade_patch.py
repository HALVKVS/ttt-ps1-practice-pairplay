#!/usr/bin/env python3
"""v0.9: one Arcade entry, four physical controllers, selectable teams."""
import sys,struct,hashlib,shutil,tempfile,argparse
from pathlib import Path
import pairplay_patch as pp
import practice_patch as practice
import mode_menu6 as menu
import settings_patch as settings
import versus_patch as vs
from pairplay_patch import Asm,jj,exe_offset,i,rr
V80="dae615a0cafc85fc24c5fc84e7be3a09bb1ab380"
STATE=0x800224f0
PHYS,PREV,ASSIGN,MAP,SESSION,TAP_B,TAP_NEED,NOTICE=0,8,16,20,24,28,32,36
TEXT=0x8002254c
HEAD=0x8001ed74
BRIDGE=0x80025ea0
LOBBY=0x80026120
ENTRY=0x8001fb64
DRAW=0x80026454
TAIL=0x8002944c
PRACTICE_START=0x800113cc
FINAL1=0x80010254
FINAL2=0x80028f6c
FINAL3=0x80025fc8
FOOT=0x800290b0
DISPATCH=0x8002b9bc
PAIR_STATE=0x800ac680
H8_WORDS=pp.H8+0x3140
LOBBY_ACTIVE=4

def patch_exe(exe):
    b=bytearray(exe)
    _,_,ml=menu.build_code()
    _,pl=pp.build_code()
    def write(addr,old,new):
        assert len(old)==len(new)
        off=exe_offset(addr)
        if b[off:off+len(old)]!=old:raise ValueError(f"Unexpected bytes at {addr:08x}")
        b[off:off+len(new)]=new
    def word(addr,old,new):write(addr,struct.pack("<I",old),struct.pack("<I",new))
    def place(addr,end,code,overwrite=False):
        assert addr+len(code)<=end,(hex(addr),len(code),end-addr)
        old=bytes(b[exe_offset(addr):exe_offset(addr)+len(code)]) if overwrite else bytes(len(code))
        write(addr,old,code)
    # Preserve checked original v0.8 build, including Options branch targets.
    for addr,old,new in [(0x800263e8,0x24110005,0x24110002),(0x800263ec,0x24080006,0x24080003),(0x80026430,0x24080005,0x24080002),(0x80026574,0x24080006,0x24080003)]:
        word(addr,old,new)
    rows=ml["rows"]
    write(rows,struct.pack("<6I",ml["arc"],ml["coop"],ml["four"],ml["prac"],rows+24,ml["options"]),struct.pack("<6I",ml["arc"],ml["prac"],ml["options"],0,0,0))
    # Direct service dispatch, preserving original controls/settings pages.
    d=Asm(DISPATCH);d.li("t2",LOBBY_ACTIVE);d.bne("t1","t2","old");d.jump(LOBBY)
    d.mark("old");d.jump(0x800106f4)
    # Translate direct Select from a joined physical pad to its assigned side.
    d.mark("coin");d.addr("t0",STATE);d.load(35,"t1","t0",SESSION);d.beq("t1","zero","coin_old")
    d.op(33,"t0","t0","a0");d.load(36,"t1","t0",ASSIGN);d.beq("t1","zero","coin_old")
    d.imm(9,"a0","t1",-1);d.mark("coin_old");d.jump(pl["coin_bridge"])
    dc=d.finish();place(DISPATCH,0x8002ba10,dc)
    word(0x8002635c,jj(2,0x800106f4),jj(2,DISPATCH))
    word(pp.COIN_CALL,jj(3,pl["coin_bridge"]),jj(3,d.labels["coin"]))
    # State and text in previously unused linker reservations.
    place(STATE,0x80022538,bytes(40))
    strings=bytearray();sl={}
    for k,v in [("none","P1   PRESS START"),("left","P1   LEFT TEAM"),("right","P1   RIGHT TEAM"),("title","ARCADE TEAM SELECT"),("join","START JOIN   LEFT RIGHT TEAM"),("play","CROSS PLAY   CIRCLE LEAVE"),("free","ENABLE FREE PLAY"),("back","CIRCLE BACK WHEN EMPTY")]:
        sl[k]=TEXT+len(strings);strings+=v.encode()+b"\0"
    strings+=bytes((-len(strings))%4);sl["table"]=TEXT+len(strings);strings+=struct.pack("<3I",sl["none"],sl["left"],sl["right"])
    place(TEXT,0x800225fc,strings)
    # Reclaim old unused Pair Play row labels for a single condition notice.
    old_labels=bytes(b[exe_offset(ml["coop"]):exe_offset(ml["prac"])])
    sl["free"]=ml["coop"]
    write(sl["free"],old_labels,b"FREE PLAY ON  EVENT MODE OFF\0".ljust(len(old_labels),b"\0"))
    # Polling validity separately from a neutral controller. This is safe for
    # the original individual-address multitap reader and custom mapper.
    word(0x800253e0,0,0x00001825) # or v1,zero,zero in fixed delay loop
    word(0x80025594,0,0x24030001) # valid return v1=1
    # Bridge dispatch. In the lobby direct input remains native, while a
    # session routes all four logical H8 lanes according to the assignment.
    a=Asm(HEAD);a.addr("t0",menu.STATE);a.load(35,"t1","t0",0)
    a.li("t2",LOBBY_ACTIVE);a.beq("t1","t2","lobby")
    a.addr("t0",STATE);a.load(35,"t1","t0",SESSION);a.beq("t1","zero","old")
    a.addr("t1",menu.SCENE);a.load(37,"t1","t1",0);a.imm(9,"t1","t1",-4);a.imm(11,"t1","t1",2)
    a.bne("t1","zero","game")
    a.store(43,"zero","t0",SESSION);a.lui("t0",0x800b);a.store(41,"zero","t0",pp.PAIR_MODE)
    a.mark("old");a.jump(pl["bridge"])
    a.mark("lobby");a.li("t2",1);a.jump(BRIDGE)
    a.mark("game");a.move("t2","zero");a.jump(BRIDGE)
    place(HEAD,0x8001edf4,a.finish(),True)
    word(pp.BRIDGE_CALL,jj(3,pl["bridge"]),jj(3,HEAD))
    a=Asm(BRIDGE);regs=["ra","s0","s1","s2","s3"];a.save(40,regs)
    a.addr("s0",STATE);a.addr("s1",H8_WORDS);a.move("s2","t2")
    a.load(35,"t0","s1",0);a.store(43,"t0","s0",PHYS);a.store(43,"zero","s0",PHYS+4)
    a.bne("s2","zero","poll");a.load(35,"t0","s0",TAP_NEED);a.beq("t0","zero","route")
    a.mark("poll");a.li("a0",2);a.jump(pl["read_slot"],True)
    a.beq("s2","zero","use_b");a.store(43,"v1","s0",TAP_B)
    a.mark("use_b");a.load(35,"t0","s0",TAP_B);a.beq("t0","zero","poll_c");a.store(41,"v0","s0",PHYS+2)
    a.mark("poll_c");a.li("a0",3);a.jump(pl["read_slot"],True);a.store(41,"v0","s0",PHYS+4)
    a.li("a0",4);a.jump(pl["read_slot"],True);a.store(41,"v0","s0",PHYS+6)
    a.mark("route");a.bne("s2","zero","done")
    a.move("t0","zero");a.li("t4",4)
    a.mark("slot");a.op(33,"t1","s0","t0");a.load(36,"t2","t1",MAP)
    a.move("t3","zero");a.imm(11,"t1","t2",4);a.beq("t1","zero","put")
    a.shift(0,"t2","t2",1);a.op(33,"t2","t2","s0");a.load(37,"t3","t2",PHYS)
    a.mark("put");a.shift(0,"t1","t0",1);a.op(33,"t1","t1","s1");a.store(41,"t3","t1",0)
    a.imm(9,"t0","t0",1);a.bne("t0","t4","slot")
    a.mark("done");a.restore(40,regs);a.jump(pp.SOUND_STEP)
    place(BRIDGE,0x80026000,a.finish())
    # Main mode entry: Arcade starts a join lobby, Practice reuses original
    # credits and start hook but explicitly selects practice after return.
    a=Asm(ENTRY);a.bne("s1","zero","practice")
    a.addr("t0",STATE);a.store(43,"zero","t0",ASSIGN);a.store(43,"zero","t0",SESSION);a.store(43,"zero","t0",NOTICE)
    a.li("t1",-1);a.store(43,"t1","t0",PREV);a.store(43,"t1","t0",PREV+4)
    a.li("t1",LOBBY_ACTIVE);a.store(43,"t1","s0",0);a.jump(ml["done"])
    a.mark("practice");a.move("a0","zero");a.jump(menu.CREDIT,True);a.bne("v0","zero","credit")
    a.li("t0",1);a.store(43,"t0","s0",menu.NO_CREDIT);a.jump(ml["draw"])
    a.mark("credit");a.jump(PRACTICE_START)
    place(ENTRY,0x8001fbf4,a.finish())
    word(ml["play"],jj(2,HEAD),jj(2,ENTRY))
    # Lobby input and bounded assignment. 0=not joined, 1=left, 2=right.
    # Joining defaults left/right by physical slot, with fallback if full.
    a=Asm(LOBBY);a.save(64,["ra","s0","s1","s2","s3"]);a.addr("s0",STATE);a.move("s1","zero");a.move("s2","zero")
    a.mark("pad");a.shift(0,"t0","s1",1);a.op(33,"t0","t0","s0")
    a.load(37,"t1","t0",PHYS);a.load(37,"t2","t0",PREV);a.store(41,"t1","t0",PREV)
    a.op(39,"t2","t2","zero");a.op(36,"t1","t1","t2")
    a.op(33,"t0","s0","s1");a.load(36,"t2","t0",ASSIGN)
    a.bne("t2","zero","joined")
    a.imm(12,"t3","t1",0x8000);a.beq("t3","zero","empty")
    a.imm(12,"t3","s1",1);a.imm(9,"t3","t3",1);a.li("t4",1);a.go("capacity")
    a.mark("empty");a.imm(12,"t3","t1",0x20);a.beq("t3","zero","next")
    a.load(35,"t3","s0",ASSIGN);a.bne("t3","zero","next")
    a.addr("t0",menu.STATE);a.li("t1",1);a.store(43,"t1","t0",0);a.store(43,"zero","t0",menu.CURSOR);a.li("t1",-1);a.store(43,"t1","t0",menu.PREV);a.jump(ml["done"])
    a.mark("joined");a.imm(12,"t3","t1",0x20);a.beq("t3","zero","play")
    a.store(40,"zero","t0",ASSIGN);a.go("next")
    a.mark("play");a.imm(12,"t3","t1",0x40);a.beq("t3","zero","choose")
    a.li("s2",1)
    a.mark("choose");a.imm(12,"t3","t1",0x0800);a.beq("t3","zero","right")
    a.li("t3",1);a.go("move")
    a.mark("right");a.imm(12,"t3","t1",0x0400);a.beq("t3","zero","next");a.li("t3",2)
    a.mark("move");a.beq("t3","t2","next");a.move("t4","zero")
    # Count occupancy; retry opposite side ONLY for first join if full.
    a.mark("capacity");a.move("t5","zero");a.move("t6","zero")
    a.mark("count");a.op(33,"t7","s0","t5");a.load(36,"t7","t7",ASSIGN)
    a.bne("t7","t3","inc");a.imm(9,"t6","t6",1)
    a.mark("inc");a.imm(9,"t5","t5",1);a.li("t8",4);a.bne("t5","t8","count")
    a.imm(11,"t6","t6",2);a.bne("t6","zero","assign");a.beq("t4","zero","next")
    a.li("t5",3);a.op(35,"t3","t5","t3");a.move("t4","zero");a.go("capacity")
    a.mark("assign");a.store(40,"t3","t0",ASSIGN)
    a.mark("next");a.imm(9,"s1","s1",1);a.li("t0",4);a.bne("s1","t0","pad")
    a.beq("s2","zero","show");a.load(35,"t0","s0",ASSIGN);a.beq("t0","zero","show")
    a.addr("t0",vs.EVENT_MODE);a.load(37,"t0","t0",0);a.bne("t0","zero","denied")
    a.addr("t0",vs.FREE_PLAY);a.load(37,"t0","t0",0);a.bne("t0","zero","launch")
    a.mark("denied");a.li("t0",1);a.store(43,"t0","s0",NOTICE)
    a.mark("show");a.jump(DRAW)
    a.mark("launch")
    # Map slots in physical pad order: lead L/R and partner L/R.
    a.li("t0",-1);a.store(43,"t0","s0",MAP);a.move("s1","zero");a.move("s2","zero");a.move("s3","zero")
    a.mark("map_loop");a.op(33,"t0","s0","s1");a.load(36,"t1","t0",ASSIGN);a.jump(TAIL)
    lc=a.finish();map_loop=a.labels["map_loop"]
    place(LOBBY,0x80026330,lc)
    # Draw one status string per controller using original font and bounded UI.
    a=Asm(DRAW)
    def txt(k,x,y,pal):a.addr("a0",sl[k]);a.li("a1",x);a.li("a2",y);a.li("a3",pal);a.jump(menu.TEXT,True)
    txt("title",64,64,5);a.move("s1","zero")
    a.mark("row");a.op(33,"t0","s0","s1");a.load(36,"t0","t0",ASSIGN)
    a.shift(0,"t0","t0",2);a.addr("t1",sl["table"]);a.op(33,"t0","t0","t1");a.load(35,"a0","t0",0)
    a.imm(9,"t0","s1",49);a.store(40,"t0","a0",1)
    a.li("a1",80);a.shift(0,"a2","s1",5);a.shift(0,"t0","s1",3);a.op(33,"a2","a2","t0");a.imm(9,"a2","a2",120)
    a.li("a3",6);a.jump(menu.TEXT,True)
    a.imm(9,"s1","s1",1);a.li("t0",4);a.bne("s1","t0","row")
    txt("join",64,318,1);txt("play",64,350,6)
    a.jump(FOOT)
    place(DRAW,0x80026510,a.finish(),True)
    a=Asm(FOOT);a.load(35,"t0","s0",NOTICE);a.addr("a0",sl["back"]);a.beq("t0","zero","draw");a.addr("a0",sl["free"])
    a.mark("draw");a.li("a1",64);a.li("a2",388);a.li("a3",6);a.jump(menu.TEXT,True);a.jump(ml["panel"])
    place(FOOT,0x800290f4,a.finish())
    # Split across known resident linker reservations (no new RAM).
    a=Asm(TAIL);a.beq("t1","zero","next");a.imm(9,"t1","t1",-1);a.li("t2",1);a.op(4,"t2","t1","t2") # sllv corrected below
    a.words[-1]=rr(4,"t2","t1","t2")
    a.op(33,"t3","s0","t1");a.op(36,"t4","s2","t2");a.bne("t4","zero","partner")
    a.op(37,"s2","s2","t2");a.store(40,"s1","t3",MAP);a.go("next")
    a.mark("partner");a.op(37,"s3","s3","t2");a.store(40,"s1","t3",MAP+2)
    a.mark("next");a.imm(9,"s1","s1",1);a.li("t0",4)
    a.emit(i(5,"t0","s1",(map_loop-a.pc-4)//4));a.nop()
    a.jump(FINAL1)
    place(TAIL,0x800294a8,a.finish())
    a=Asm(FINAL1);a.lui("t0",0x800b);a.op(43,"t1","zero","s3");a.store(41,"t1","t0",pp.PAIR_ACTIVE)
    a.shift(0,"t1","t1",1);a.store(41,"t1","t0",pp.PAIR_MODE)
    a.imm(9,"t0","t0",PAIR_STATE-0x800b0000)
    a.store(43,"zero","t0",0);a.store(43,"zero","t0",4)
    a.imm(12,"t1","s3",1);a.shift(0,"t1","t1",1);a.imm(9,"t1","t1",1);a.store(43,"t1","t0",8)
    a.imm(12,"t1","s3",2);a.imm(9,"t1","t1",1);a.store(43,"t1","t0",12);a.jump(FINAL2)
    place(FINAL1,0x800102a0,a.finish())
    # Restore old credit string before reclaiming former 4P/Versus row table tail.
    word(0x80026594,0x34848f82,0x34848f11)
    a=Asm(FINAL2);a.load(37,"t0","s0",ASSIGN+2);a.load(35,"t1","s0",TAP_B);a.op(37,"t0","t0","t1");a.store(43,"t0","s0",TAP_NEED)
    a.li("t1",1);a.store(43,"t1","s0",SESSION)
    a.addr("t0",vs.FLAG);a.imm(14,"t1","s2",3);a.imm(11,"t1","t1",1);a.store(43,"t1","t0",0)
    a.addr("t0",menu.STATE);a.store(43,"zero","t0",0);a.jump(FINAL3)
    place(FINAL2,0x80028fb8,a.finish(),True)
    a=Asm(FINAL3);a.move("a0","zero");a.move("a1","s2");a.jump(menu.START,True)
    a.addr("t0",practice.STATE);a.store(43,"zero","t0",practice.MODE);a.jump(ml["done"])
    place(FINAL3,0x80026000,a.finish())
    a=Asm(PRACTICE_START);a.lui("t0",0x800b);a.store(41,"zero","t0",pp.PAIR_MODE);a.store(41,"zero","t0",pp.PAIR_ACTIVE)
    a.addr("t0",vs.FLAG);a.store(43,"zero","t0",0);a.store(43,"zero","s0",0)
    a.move("a0","zero");a.li("a1",1);a.jump(menu.START,True);a.addr("t0",practice.STATE);a.li("t1",1);a.store(43,"t1","t0",practice.MODE);a.jump(ml["done"])
    place(PRACTICE_START,0x80011418,a.finish())
    return bytes(b),sl

def apply(source,dest,guide=None):
    source,dest=Path(source),Path(dest);cue=dest.with_suffix(".cue")
    if source.resolve()==dest.resolve() or dest.exists() or cue.exists():raise ValueError("Choose a new output filename")
    if source.stat().st_size!=pp.SECTORS*pp.RAW_SECTOR:raise ValueError("Unexpected disc size")
    guide=Path(guide) if guide else Path(__file__).resolve().with_name("move-list-guide.html")
    with source.open("rb") as f:_,digest=pp.program_digest(f)
    with tempfile.TemporaryDirectory(prefix="ttt-v09-",dir=dest.parent) as td:
        base=source
        if digest!=V80:
            import subprocess
            base=Path(td)/"base-v08.bin"
            subprocess.run([sys.executable,str(Path(__file__).resolve().with_name("versus_patch.py")),str(source),"--output",str(base),"--guide",str(guide)],check=True)
        with base.open("rb") as f:
            exe,digest=pp.program_digest(f)
            if digest!=V80:raise ValueError("Unexpected v0.8 executable digest: "+digest)
            ext=pp.extract_data(f,settings.EXT_LBA,2*pp.DATA)
            if ext!=settings.build()[-1].ljust(2*pp.DATA,b"\0"):raise ValueError("Unexpected v0.8 Options extension")
            ovl=pp.extract_data(f,pp.OVL_LBA,pp.OVL_SIZE)
            # Exact expected v0.8 overlay (reverse its two-instruction hook
            # in a temporary copy and compare with the known base hash).
            restored=bytearray(ovl)
            if restored[vs.RESULT_OFF:vs.RESULT_OFF+8]!=struct.pack("<II",jj(2,vs.RESULT),0):raise ValueError("Missing v0.8 result hook")
            restored[vs.RESULT_OFF:vs.RESULT_OFF+8]=struct.pack("<II",0x3c02800b,0x9442bfc0)
            if hashlib.sha256(restored).hexdigest()!=vs.OVL_HASH:raise ValueError("Unexpected v0.8 overlay")
            new,_=patch_exe(exe);changes=[]
            for k in range(0,len(exe),pp.DATA):
                if exe[k:k+pp.DATA]==new[k:k+pp.DATA]:continue
                lba=pp.EXE_LBA+k//pp.DATA;f.seek(lba*pp.RAW_SECTOR);raw=f.read(pp.RAW_SECTOR)
                if raw[15]!=2 or raw[18]&0x20 or pp.update_sector(raw,raw[24:2072])!=raw:raise ValueError("Damaged sector")
                changes.append((lba,pp.update_sector(raw,new[k:k+pp.DATA])))
        tmp=Path(td)/"output.bin"
        if base==source:shutil.copyfile(source,tmp)
        else:base.rename(tmp)
        with tmp.open("r+b") as f:
            for lba,raw in changes:f.seek(lba*pp.RAW_SECTOR);f.write(raw)
            f.flush()
            assert pp.extract_data(f,pp.EXE_LBA,pp.EXE_SIZE)==new
            assert pp.extract_data(f,pp.OVL_LBA,pp.OVL_SIZE)==ovl
            assert pp.extract_data(f,settings.EXT_LBA,2*pp.DATA)==ext
            for lba,raw in changes:f.seek(lba*pp.RAW_SECTOR);assert f.read(pp.RAW_SECTOR)==raw
        tmp.rename(dest)
        cue.write_text(f'FILE "{dest.name}" BINARY\n  TRACK 01 MODE2/2352\n    INDEX 01 00:00:00\n',encoding="ascii")
    print(f"Created {dest.name}, {cue.name}. Changed {len(changes)} additional sectors; original unchanged.")

def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument("bin",type=Path);ap.add_argument("--output",type=Path);ap.add_argument("--guide",type=Path)
    args=ap.parse_args()
    try:
        apply(args.bin,args.output or args.bin.with_name("TTT-PS1-Practice-v0.9.bin"),args.guide)
    except (OSError,ValueError,AssertionError,struct.error) as e:
        print("Patch failed:",e,file=sys.stderr);return 1
    except Exception as e:
        print("Upgrade failed:",e,file=sys.stderr);return 1
    return 0
if __name__=="__main__":sys.exit(main())
