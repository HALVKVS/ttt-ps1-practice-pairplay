#!/usr/bin/env python3
"""User-installed TTT-PS1 1.0.0 mode selector. Patch only, no game assets."""
import argparse,hashlib,shutil,struct,sys
from pathlib import Path
import pairplay_patch as pp
import practice_patch as practice
from pairplay_patch import Asm,jj,exe_offset
V41="94b1f8e5dd7c00207cf28b9925e51220ea22f640"
STATE=0x80028e10
ENTRY=STATE+16
MAIN=0x80026330
START_CHECK=0x80050b68
SERVICE_CALL=0x8002d08c
SERVICE=0x80094bfc
SERVICE_ASKED=0x8008be04
SCENE_SET=0x8004fc7c
CREDIT=0x8004d5c8
SIDE_INIT=0x80075bd4
TEXT=0x80025dc4
START=0x80025630
RAW=practice.PAD_RAW
PRESS=practice.PRESS
ACTIVE,CURSOR,PREV,NO_CREDIT=0,4,8,12
SCENE=0x800ac00a
def build_code():
    a=Asm(ENTRY)
    a.addr("t0",STATE);a.load(35,"t1","t0",ACTIVE)
    a.bne("t1","zero","busy")
    a.addr("t0",PRESS);a.load(35,"t1","t0",0);a.load(35,"t2","t0",4)
    a.op(37,"t1","t1","t2");a.imm(12,"t1","t1",0x8000)
    a.beq("t1","zero","native")
    # The original service gesture retains priority.
    a.save(24,["ra"]);a.jump(SERVICE_ASKED,True)
    a.bne("v0","zero","service")
    a.addr("t0",STATE);a.li("t1",1);a.store(43,"t1","t0",ACTIVE)
    a.store(43,"zero","t0",CURSOR);a.store(43,"zero","t0",NO_CREDIT)
    a.li("t1",-1);a.store(43,"t1","t0",PREV)
    a.mark("service");a.li("a0",13);a.jump(SCENE_SET,True)
    a.li("v0",1);a.restore(24,["ra"]);a.ret()
    a.mark("busy");a.move("v0","zero");a.ret()
    a.mark("native");a.imm(9,"sp","sp",-40);a.store(43,"ra","sp",36);a.jump(0x80050b70)
    entry=a.finish()
    strs=bytearray();l={}
    for key,value in [("title","SELECT MODE"),("nav","UP DOWN SELECT"),("help","CROSS START ENTER"),("back","CIRCLE BACK"),("credit","INSERT COIN"),("arc","ARCADE"),("coop","PAIR PLAY 2P CO-OP"),("four","PAIR PLAY 4P MULTITAP"),("prac","PRACTICE")]:
        l[key]=ENTRY+len(entry)+len(strs)
        strs+=value.encode("ascii")+b"\0"
    assert ENTRY+len(entry)+len(strs)<=practice.EXTRA_END,(len(entry),len(strs))
    b=Asm(MAIN)
    # Untouched normal service screen when the custom menu is not requested.
    b.addr("t0",STATE);b.load(35,"t1","t0",ACTIVE)
    b.bne("t1","zero","menu");b.jump(SERVICE)
    b.mark("menu")
    regs=["ra","s0","s1","s2","s3"]
    b.save(64,regs);b.addr("s0",STATE)
    b.addr("t0",RAW);b.load(37,"t1","t0",0)
    # Other direct controller may also navigate, like the native service menu.
    b.load(37,"t2","t0",2);b.op(37,"t1","t1","t2")
    b.load(35,"t2","s0",PREV);b.store(43,"t1","s0",PREV)
    b.op(39,"t2","t2","zero");b.op(36,"s2","t1","t2")
    b.load(35,"s1","s0",CURSOR)
    b.imm(12,"t0","s2",0x10);b.beq("t0","zero","down")
    b.imm(9,"s1","s1",-1)
    b.mark("down");b.imm(12,"t0","s2",0x40);b.beq("t0","zero","save")
    b.imm(9,"s1","s1",1)
    b.mark("save");b.imm(12,"s1","s1",3);b.store(43,"s1","s0",CURSOR)
    b.imm(12,"t0","s2",0x2000);b.beq("t0","zero","enter")
    b.store(43,"zero","s0",ACTIVE);b.li("a0",2);b.jump(SCENE_SET,True);b.go("done")
    b.mark("enter");b.imm(12,"t0","s2",0x4008);b.beq("t0","zero","draw")
    # Reuse the native credit and side selection functions. No simulated
    # pad events, VRAM writes or UI allocations beyond the safe text helper.
    b.move("a0","zero");b.jump(CREDIT,True);b.bne("v0","zero","credits_ok")
    b.li("t0",1);b.store(43,"t0","s0",NO_CREDIT);b.go("draw")
    b.mark("credits_ok")
    b.addr("s3",pp.GAME_BASE)
    b.imm(11,"t0","s1",3);b.op(35,"t0","zero","t0");b.op(36,"t0","s1","t0")
    b.store(41,"t0","s3",pp.PAIR_MODE)
    b.op(43,"t1","zero","t0");b.store(41,"t1","s3",pp.PAIR_ACTIVE)
    b.li("s2",1)
    b.beq("t0","zero","launch")
    b.move("a0","zero");b.li("a1",1);b.jump(SIDE_INIT,True)
    # 4P starts both human teams if a second credit is available (free play).
    b.li("t0",2);b.bne("s1","t0","launch")
    b.li("a0",1);b.jump(CREDIT,True);b.beq("v0","zero","launch")
    b.li("a0",1);b.li("a1",1);b.jump(SIDE_INIT,True);b.li("s2",3)
    b.mark("launch");b.store(43,"zero","s0",ACTIVE)
    b.move("a0","zero");b.move("a1","s2");b.jump(START,True)
    # Existing Practice hook clears all session state. Explicitly choose
    # this mode after it returns, independently of the legacy L1 shortcut.
    b.addr("t0",practice.STATE);b.imm(14,"t1","s1",3);b.imm(11,"t1","t1",1)
    b.store(43,"t1","t0",practice.MODE);b.go("done")
    b.mark("draw")
    def txt(key,x,y,pal):
        b.addr("a0",l[key]);b.li("a1",x);b.li("a2",y);b.li("a3",pal);b.jump(TEXT,True)
    txt("title",64,64,5)
    for idx,key in enumerate(["arc","coop","four","prac"]):
        b.addr("a0",l[key]);b.li("a1",80);b.li("a2",128+idx*52)
        b.li("a3",6);b.li("t0",idx);b.bne("s1","t0","row"+str(idx))
        b.li("a3",5);b.mark("row"+str(idx));b.jump(TEXT,True)
    b.load(35,"t0","s0",NO_CREDIT);b.beq("t0","zero","nav")
    txt("credit",64,338,2)
    b.mark("nav");txt("nav",64,366,1);txt("help",64,394,6);txt("back",64,422,6)
    # Native UI renderer stores text and background in the same bucket.
    # Validate cursor before appending the 16-byte full-screen backdrop.
    b.addr("s3",pp.GAME_BASE);b.load(35,"a0","s3",-0x4084);b.load(35,"a1","s3",-0x4010)
    b.imm(9,"t0","a0",0x48);b.op(43,"t1","a1","t0");b.bne("t1","zero","done")
    b.imm(9,"t0","a0",practice.UI_BUDGET-16);b.op(43,"t1","t0","a1");b.bne("t1","zero","done")
    b.imm(9,"a0","a0",0x1c);b.addr("a2",0x60201810);b.move("a3","zero")
    b.addr("t0",0x01e00200);b.store(43,"t0","sp",16)
    b.jump(practice.QUAD,True);b.store(43,"v0","s3",-0x4010)
    b.mark("done");b.restore(64,regs);b.ret()
    main=b.finish()
    assert MAIN+len(main)<=pp.CAVE_END,(hex(MAIN+len(main)),hex(pp.CAVE_END))
    return bytes(16)+entry+strs,main,a.labels|b.labels|l
def patch_exe(exe):
    b=bytearray(exe);extra,main,labels=build_code()
    def write(addr,old,new):
        off=exe_offset(addr)
        if b[off:off+len(old)]!=old:raise ValueError(f"Unexpected bytes at {addr:08x}")
        b[off:off+len(new)]=new
    write(STATE,bytes(len(extra)),extra);write(MAIN,bytes(len(main)),main)
    write(START_CHECK,struct.pack("<II",0x27bdffd8,0xafbf0024),struct.pack("<II",jj(2,ENTRY),0))
    write(SERVICE_CALL,struct.pack("<I",jj(3,SERVICE)),struct.pack("<I",jj(3,MAIN)))
    return bytes(b),labels
def apply(source,dest,guide=None):
    source,dest=Path(source),Path(dest);cue=dest.with_suffix(".cue")
    if source.resolve()==dest.resolve() or dest.exists() or cue.exists():raise ValueError("Choose a new output filename")
    if source.stat().st_size!=pp.SECTORS*pp.RAW_SECTOR:raise ValueError("Unexpected disc size")
    with source.open("rb") as f:
        exe,digest=pp.program_digest(f)
        if digest==V41:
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
    try:apply(args.bin,args.output or args.bin.with_name("TTT-PS1-Practice-v0.5.bin"),args.guide)
    except (OSError,ValueError,AssertionError,struct.error) as e:
        print("Patch failed:",e,file=sys.stderr);return 1
    return 0
if __name__=="__main__":sys.exit(main())
