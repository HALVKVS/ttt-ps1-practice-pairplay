#!/usr/bin/env python3
"""TTT-PS1 v0.6: native controller options, four independent profiles."""
import argparse,hashlib,shutil,struct,sys
from pathlib import Path
import pairplay_patch as pp
import practice_patch as practice
import mode_patch as legacy
import mode_menu6 as menu
from pairplay_patch import Asm,jj,exe_offset
V50="e471e2e010536f455ae866bada091f6f05d01a76"
# Explicit unused intervals in supplied linker script, with alignment margins.
# Each injection is also checked against all-zero bytes in the exact executable.
NAV, NAV_END = 0x800105b8,0x80010730
EDIT,EDIT_END=0x8001e78c,0x8001e84c
MAPPER,MAPPER_END=0x80028cac,0x80028d8c
FOOT,FOOT_END=0x80028ffc,0x800290f4
DATA,DATA_END=0x8002b13c,0x8002b258
DRAW,DRAW_END=0x8002b8f0,0x8002ba10
DIRECT_CALL=0x8008bd34
PAUSED=0x801f5bac
PHASE=0x800ac020
DEFAULT=bytes([1,3,4,2,5,0,0,0])
# Each entry is one raw System 12 action word, not a simulated input sequence.
ACTIONS=[("OFF",0),("LP",0x200),("RP",0x100),("LK",0x40),("RK",0x20),("TAG",0x80),
         ("LP+RP",0x300),("LK+RK",0x60),("LP+LK",0x240),("RP+RK",0x120),
         ("LP+RK",0x220),("RP+LK",0x140),("ALL",0x360)]
N=len(ACTIONS)
BUTTONS=["SQUARE","CROSS","CIRCLE","TRIANGLE","R1","L1","R2","L2"]
# Physical bits 15 down to 8 correspond to these rows in order.
def build_data():
    b=bytearray(DEFAULT*4);l={"profiles":DATA}
    def put(k,v):
        l[k]=DATA+len(b);b.extend(v)
    put("row",bytes(4));put("profile",bytes(4));put("default",DEFAULT)
    put("masks",struct.pack("<"+"H"*N,*(m for _,m in ACTIONS)))
    put("values",b"".join(s.encode().ljust(8,b"\0") for s,_ in ACTIONS))
    # TRIANGLE fits 8 chars exactly; rows use a NUL-terminated fixed stride of 9.
    put("buttons",b"".join(s.encode().ljust(9,b"\0") for s in BUTTONS))
    put("title",b"CONTROLLER 1\0")
    assert DATA+len(b)<=DATA_END,(len(b),DATA_END-DATA)
    return bytes(b),l
def build():
    oldextra,oldmain,_=legacy.build_code()
    extra,main,ml=menu.build_code();data,l=build_data()
    out=[]
    def chunk(lo,hi,b):
        assert lo+len(b)<=hi,(hex(lo),len(b),hi-lo)
        out.append((lo,bytes(len(b)),b))
    chunk(DATA,DATA_END,data)
    # Native input translator: two ordinary pad slots vs three multitap slots.
    # t0 is deliberately never touched (native fake_h8 retains raw buttons in it).
    a=Asm(MAPPER)
    a.mark("direct");a.move("a1","s3");a.go("map")
    a.mark("tap");a.imm(9,"a1","s1",-1)
    a.mark("map")
    a.addr("t1",legacy.SCENE);a.imm(37,"t2","t1",0);a.li("t3",4);a.bne("t2","t3","native")
    a.imm(37,"t2","t1",PHASE-legacy.SCENE);a.li("t3",8);a.bne("t2","t3","native")
    a.addr("t1",PAUSED);a.load(36,"t2","t1",0);a.bne("t2","zero","native")
    a.shift(0,"t1","a1",3);a.addr("t2",DATA+7);a.op(33,"t1","t1","t2")
    a.shift(2,"t2","a0",8);a.addr("t3",l["masks"]);a.move("t4","zero");a.li("t5",8)
    a.mark("bit");a.imm(12,"v1","t2",1);a.beq("v1","zero","advance")
    a.load(36,"v1","t1",0);a.shift(0,"v1","v1",1);a.op(33,"v1","v1","t3")
    a.load(37,"v1","v1",0);a.op(37,"t4","t4","v1")
    a.mark("advance");a.imm(9,"t1","t1",-1);a.shift(2,"t2","t2",1);a.imm(9,"t5","t5",-1)
    a.bne("t5","zero","bit")
    a.save(24,["ra"]);a.imm(12,"a0","a0",0xff);a.jump(pp.PLAYER_WORD,True)
    a.op(37,"v0","v0","t4");a.imm(35,"ra","sp",20);a.imm(9,"sp","sp",24);a.ret()
    a.mark("native");a.jump(pp.PLAYER_WORD)
    chunk(MAPPER,MAPPER_END,a.finish());mapper=a.labels
    # Shared stack layout with the mode selector. Its panel and restore
    # tails can be reused safely; the selected mode remains unchanged.
    n=Asm(NAV);n.save(64,["ra","s0","s1","s2","s3"]);n.addr("s0",DATA)
    n.addr("t0",practice.PAD_RAW);n.load(37,"t1","t0",0);n.load(37,"t2","t0",2);n.op(37,"t1","t1","t2")
    n.addr("t0",legacy.STATE);n.load(35,"t2","t0",legacy.PREV);n.store(43,"t1","t0",legacy.PREV)
    n.op(39,"t2","t2","zero");n.op(36,"s3","t1","t2")
    n.imm(12,"t1","s3",0x2000);n.beq("t1","zero","navigate")
    n.li("t1",1);n.store(43,"t1","t0",legacy.ACTIVE);n.jump(ml["done"])
    n.mark("navigate")
    n.load(35,"s1","s0",l["row"]-DATA);n.load(35,"s2","s0",l["profile"]-DATA)
    for bit,reg,delta,name in [(0x10,"s1",-1,"up"),(0x40,"s1",1,"down"),(0x400,"s2",-1,"prev"),(0x800,"s2",1,"next")]:
        n.imm(12,"t0","s3",bit);n.beq("t0","zero",name);n.imm(9,reg,reg,delta);n.mark(name)
    n.imm(12,"s1","s1",7);n.imm(12,"s2","s2",3)
    n.store(43,"s1","s0",l["row"]-DATA);n.store(43,"s2","s0",l["profile"]-DATA)
    n.jump(EDIT);chunk(NAV,NAV_END,n.finish())
    # Edit selected action; a reset affects only the visible profile.
    e=Asm(EDIT);e.shift(0,"t0","s2",3);e.op(33,"t0","t0","s0")
    e.imm(12,"t1","s3",0x1000);e.beq("t1","zero","cycle")
    e.load(35,"t1","s0",l["default"]-DATA);e.load(35,"t2","s0",l["default"]-DATA+4)
    e.store(43,"t1","t0",0);e.store(43,"t2","t0",4);e.jump(DRAW)
    e.mark("cycle");e.op(33,"t0","t0","s1");e.load(36,"t1","t0",0)
    e.imm(12,"t2","s3",0x80);e.beq("t2","zero","right")
    e.imm(9,"t1","t1",-1);e.go("wrap")
    e.mark("right");e.imm(12,"t2","s3",0x4020);e.beq("t2","zero","draw");e.imm(9,"t1","t1",1)
    e.mark("wrap");e.li("t2",-1);e.bne("t1","t2","wrap_hi");e.li("t1",N-1)
    e.mark("wrap_hi");e.li("t2",N);e.bne("t1","t2","store");e.move("t1","zero")
    e.mark("store");e.store(40,"t1","t0",0)
    e.mark("draw");e.jump(DRAW);chunk(EDIT,EDIT_END,e.finish())
    # Draw with the proven native guarded helper. No new graphics/font atlas.
    d=Asm(DRAW)
    d.addr("a0",l["title"]);d.imm(9,"t0","s2",49);d.store(40,"t0","a0",11)
    d.li("a1",48);d.li("a2",40);d.li("a3",5);d.jump(legacy.TEXT,True)
    d.move("s3","zero")
    d.mark("row")
    d.shift(0,"t0","s3",3);d.op(33,"t0","t0","s3")
    d.addr("a0",l["buttons"]);d.op(33,"a0","a0","t0");d.li("a1",48)
    def y(a):
        a.shift(0,"a2","s3",5);a.shift(0,"t0","s3",2);a.op(33,"a2","a2","t0");a.imm(9,"a2","a2",84)
    y(d);d.li("a3",6);d.bne("s3","s1","name");d.li("a3",5)
    d.mark("name");d.jump(legacy.TEXT,True)
    d.shift(0,"t0","s2",3);d.op(33,"t0","t0","s3");d.op(33,"t0","t0","s0");d.load(36,"t1","t0",0)
    d.shift(0,"t1","t1",3);d.addr("a0",l["values"]);d.op(33,"a0","a0","t1")
    d.li("a1",300);y(d);d.li("a3",3);d.bne("s3","s1","value");d.li("a3",7)
    d.mark("value");d.jump(legacy.TEXT,True)
    d.imm(9,"s3","s3",1);d.li("t0",8);d.bne("s3","t0","row")
    d.jump(FOOT);chunk(DRAW,DRAW_END,d.finish())
    # Compact footer plus original bounded panel routine.
    f=Asm(FOOT)
    footer=[("UP DOWN SELECT   L1 R1 PAD",374,1),("LEFT RIGHT CHANGE",400,1),("TRIANGLE RESET  CIRCLE BACK",426,6)]
    # each text sequence 7 instructions, trailing jump 2; align just after code.
    size=4*(7*len(footer)+2)
    off=FOOT+size;strings=bytearray()
    for text,y,pal in footer:
        f.addr("a0",off+len(strings));f.li("a1",48);f.li("a2",y);f.li("a3",pal);f.jump(legacy.TEXT,True)
        strings+=text.encode()+b"\0"
    f.jump(ml["panel"]);fc=f.finish();assert len(fc)==size
    chunk(FOOT,FOOT_END,fc+strings)
    # Upgrade by replacing only known v0.5 menu bytes. Restore the zero tail
    # in both occupied gaps before expanding/replacing their contents.
    for addr,old,new in [(legacy.STATE,oldextra,extra),(legacy.MAIN,oldmain,main)]:
        size=max(len(old),len(new));out.append((addr,old.ljust(size,b"\0"),new.ljust(size,b"\0")))
    return out,mapper,ml,l

def patch_exe(exe):
    b=bytearray(exe);changes,mapper,ml,l=build()
    def write(addr,old,new):
        off=exe_offset(addr)
        if b[off:off+len(old)]!=old:raise ValueError(f"Unexpected bytes at {addr:08x}")
        b[off:off+len(new)]=new
    for addr,old,new in changes:write(addr,old,new)
    # Only two verified callers, so unrelated raw input routines are intact.
    write(DIRECT_CALL,struct.pack("<I",jj(3,pp.PLAYER_WORD)),struct.pack("<I",jj(3,mapper["direct"])))
    pcode,_=pp.build_code()
    word=struct.pack("<I",jj(3,pp.PLAYER_WORD))
    sites=[pp.CAVE+i for i in range(0,len(pcode)-3,4) if pcode[i:i+4]==word]
    assert len(sites)==1,sites
    write(sites[0],word,struct.pack("<I",jj(3,mapper["tap"])))
    return bytes(b),mapper|ml|l

def apply(source,dest,guide=None):
    source,dest=Path(source),Path(dest);cue=dest.with_suffix(".cue")
    if source.resolve()==dest.resolve() or dest.exists() or cue.exists():raise ValueError("Choose a new output filename")
    if source.stat().st_size!=pp.SECTORS*pp.RAW_SECTOR:raise ValueError("Unexpected disc size")
    with source.open("rb") as f:
        exe,digest=pp.program_digest(f)
        if digest in (V50,legacy.V41):
            base=exe
            pages=None
        else:
            supported=(pp.ORIGINAL_SHA1,practice.PAIR_SHA1,practice.V1_SHA1,practice.V2_SHA1,practice.V3_SHA1,practice.V4_SHA1)
            if digest not in supported:raise ValueError("Unsupported disc build: "+digest)
            mse=pp.extract_data(f,practice.MSE_LBA,practice.MSE_SIZE)
            from named_moves import FILE_LBA,FILE_OFF,N,PAGES,RECORD,RAW_SHA256
            first=FILE_LBA+FILE_OFF//pp.DATA
            old=pp.extract_data(f,first,N*PAGES*RECORD) if digest==practice.V4_SHA1 else None
            base,_,_,pages,_=practice.patch_exe(exe,digest,mse,guide,old)
        if digest!=V50:base,_=legacy.patch_exe(base)
        new,labels=patch_exe(base)
        changes=[]
        def add(lba,payload):
            f.seek(lba*pp.RAW_SECTOR);raw=f.read(pp.RAW_SECTOR)
            if raw[15]!=2 or raw[18]&0x20 or pp.update_sector(raw,raw[24:2072])!=raw:raise ValueError("Damaged original sector")
            changes.append((lba,pp.update_sector(raw,payload)))
        for k in range(0,len(exe),pp.DATA):
            if exe[k:k+pp.DATA]!=new[k:k+pp.DATA]:add(pp.EXE_LBA+k//pp.DATA,new[k:k+pp.DATA])
        if pages is not None:
            f.seek(first*pp.RAW_SECTOR);raw=f.read(len(pages)//pp.DATA*pp.RAW_SECTOR)
            if digest!=practice.V4_SHA1 and hashlib.sha256(raw).hexdigest()!=RAW_SHA256:raise ValueError("Unexpected MOVES.BIN tail; use original or v0.1-v0.3")
            for k in range(0,len(pages),pp.DATA):add(first+k//pp.DATA,pages[k:k+pp.DATA])
    temp=dest.with_suffix(dest.suffix+".part")
    if temp.exists():raise ValueError("Temporary file already exists")
    try:
        shutil.copyfile(source,temp)
        with temp.open("r+b") as f:
            for lba,raw in changes:f.seek(lba*pp.RAW_SECTOR);f.write(raw)
            f.flush()
            assert pp.extract_data(f,pp.EXE_LBA,pp.EXE_SIZE)==new
            if pages is not None:assert pp.extract_data(f,first,len(pages))==pages
            for lba,raw in changes:
                f.seek(lba*pp.RAW_SECTOR);assert f.read(pp.RAW_SECTOR)==raw
        temp.rename(dest)
        cue.write_text(f'FILE "{dest.name}" BINARY\n  TRACK 01 MODE2/2352\n    INDEX 01 00:00:00\n',encoding="ascii")
    except Exception:
        if temp.exists():temp.unlink()
        raise
    print(f"Created {dest.name}, {cue.name}. Changed {len(changes)} sectors; original unchanged.")
def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument("bin",type=Path);ap.add_argument("--output",type=Path);ap.add_argument("--guide",type=Path)
    args=ap.parse_args()
    if args.guide is None:
        for path in Path(__file__).resolve().parent.glob("*.html"):
            args.guide=path;break
    try:apply(args.bin,args.output or args.bin.with_name("TTT-PS1-Practice-v0.6.bin"),args.guide)
    except (OSError,ValueError,AssertionError,struct.error) as e:
        print("Patch failed:",e,file=sys.stderr);return 1
    return 0
if __name__=="__main__":sys.exit(main())
