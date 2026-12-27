#!/usr/bin/env python3
"""TTT-PS1 1.0.0 Practice + Pair Play, offline disc patch."""
import argparse,sys,struct,shutil,hashlib
from pathlib import Path
import pairplay_patch as pp
from pairplay_patch import Asm,jj,exe_offset
from commands import extract_commands,display_command
from named_moves import build_pages,encode_pages,decode_v4,N,PAGES,RECORD,STRING,ROWS,FILE_LBA,FILE_SIZE,FILE_OFF,RAW_SHA256
PAIR_SHA1="64b8886fd774ab98115c9d7d36c7d48dee6b6fca"
V1_SHA1="83ea28b18efe9f9dc836e50a6de869f3f514ad9c"
V2_SHA1="4351a3944dd762b948011c31bc207fd0454b64a9"
V3_SHA1="78b21de52d470d99420c791246ed3890ad93e0ab"
V4_SHA1="851763a955cdb8881ce2733bcb7b5eff395f9e27"
UI_BUDGET=0x1000
CD_SEEK=0x800895b0
CD_READ=0x80089690
MSE_LBA,MSE_SIZE=2156,2953216
STATE=0x80025610
BASE=0x80025630
DATA=0x80026000
# Second explicit unused 0x1b0-byte linker gap, with alignment margins.
EXTRA=0x80028e10
EXTRA_STR=0x80028ef0
EXTRA_END=0x80028fb8
MODE,P0,P1,PAGE,VIEW,CURSOR,DUMMY,RECOVERY=range(0,32,4)
GAME_START=0x80053e5c
ROUND_END=0x80041d30
AI_PAD=0x80060e04
TEXT=0x8004e418
QUAD=0x8004f0b4
PAD_RAW=0x8016ce66
TIMER=0x800abf80
SELECT=0x8013e7bc
PAUSE_EXIT=0x80091334
PAUSE_NORMAL=0x80091354
PRESS=0x800abfe0
def build_data(counts):
    b=bytearray();labels={}
    for label,value in [("main","PRACTICE"),("list","COMMAND LIST"),("dummy","DUMMY ACTION"),
      ("stand","STAND"),("back","HOLD BACK"),("cpu","CPU"),
      ("nav","UP DOWN SELECT   X ENTER"),("change","LEFT RIGHT CHANGE DUMMY"),
      ("exit","START RESUME   SELECT EXIT"),("none","NO COMMANDS ON PAGE"),
      ("legend","LP SQUARE RP TRIANGLE"),("legend2","LK CROSS RK CIRCLE"),
      ("legend3","H HOLD FAST QUICK > DELAY"),
      ("pnav","LEFT RIGHT PAGE CIRCLE BACK")]:
        labels[label]=DATA+len(b);b+=value.encode("ascii")+bytes(1)
    b+=bytes((-len(b))%2);labels["modes"]=DATA+len(b)
    b+=struct.pack("<3H",*(labels[k]-DATA for k in ("stand","back","cpu")))
    labels["counts"]=DATA+len(b);b+=bytes(counts)
    b+=bytes((-len(b))%4)
    labels["key"]=DATA+len(b);b+=bytes(4)
    labels["buffer"]=DATA+len(b);b+=bytes(RECORD)
    assert DATA+len(b)<=pp.CAVE_END
    return bytes(b),labels
def build_code(counts):
    data,l=build_data(counts);a=Asm(BASE)
    a.mark("start")
    a.addr("t0",STATE)
    for off in (MODE,P0,P1,PAGE,VIEW,CURSOR,DUMMY,RECOVERY):a.store(43,"zero","t0",off)
    a.imm(12,"t1","a1",1);a.beq("t1","zero","start_done")
    a.addr("t1",pp.GAME_BASE);a.load(37,"t1","t1",pp.PAIR_MODE)
    a.bne("t1","zero","start_done")
    a.addr("t1",PAD_RAW);a.load(37,"t1","t1",0);a.imm(12,"t1","t1",0x400)
    a.beq("t1","zero","start_done")
    a.li("t1",1);a.store(43,"t1","t0",0)
    a.mark("start_done");a.jump(GAME_START)
    a.mark("round")
    a.addr("t0",STATE);a.load(35,"t1","t0",0);a.beq("t1","zero","round_normal")
    a.store(43,"a0","t0",P0);a.store(43,"a1","t0",P1)
    for off in (PAGE,VIEW,CURSOR):a.store(43,"zero","t0",off)
    for arg in ("a0","a1"):
        a.load(35,"t2",arg,0x3d8);a.store(43,"t2",arg,0x3d0);a.store(43,"t2",arg,0x3d4)
    # Refill both teams' reserve data, so tags don't restore an old dead fighter.
    a.addr("t0",SELECT)
    for off in (0,4,8,12):
        a.load(35,"t1","t0",0x50+off)
        a.store(43,"t1","t0",0x30+off);a.store(43,"t1","t0",0x40+off)
    # The native phase routine subtracts one immediately after our return.
    a.addr("t0",TIMER);a.load(35,"t1","t0",0)
    a.imm(9,"t1","t1",1);a.store(43,"t1","t0",0);a.move("v0","zero");a.ret()
    a.mark("round_normal");a.jump(ROUND_END)
    a.mark("ai")
    a.addr("t0",STATE);a.load(35,"t1","t0",MODE);a.beq("t1","zero","ai_normal")
    a.load(35,"t1","t0",DUMMY)
    a.li("t2",2);a.beq("t1","t2","ai_normal")
    # Move attribute bit 4 is the engine's prone/grounded state.
    # The engine's own winner-rise routine uses direction 8 (UP).
    # Hold UP throughout prone states. The native cancel windows decide
    # when a recovery is legal (including landing/tech recovery).
    a.load(35,"t2","a0",0xbc);a.imm(12,"t2","t2",4);a.beq("t2","zero","ai_stand")
    # A delayed safety net for prolonged, uninterrupted ground stun.
    # Do not clear the engine's knock timer while airborne or being hit.
    a.load(36,"t2","a0",0x11a);a.bne("t2","zero","ai_reset_up")
    a.load(36,"t2","a0",0x114);a.bne("t2","zero","ai_reset_up")
    a.load(35,"t2","t0",RECOVERY);a.imm(9,"t2","t2",1);a.store(43,"t2","t0",RECOVERY)
    a.imm(11,"t2","t2",120);a.bne("t2","zero","ai_up")
    a.store(41,"zero","a0",0x140) # native winner-rise clears this too
    a.mark("ai_reset_up");a.store(43,"zero","t0",RECOVERY)
    a.mark("ai_up");a.li("t2",0x2000);a.go("ai_input")
    a.mark("ai_stand");a.store(43,"zero","t0",RECOVERY)
    a.beq("t1","zero","ai_idle")
    a.li("t2",0x0800);a.go("ai_input") # AI n=0 directions are relative; back is 0x800
    a.mark("ai_idle");a.move("t2","zero")
    a.mark("ai_input");a.store(41,"t2","a1",0);a.store(41,"t2","a2",0);a.ret()
    a.mark("ai_normal");a.jump(AI_PAD)
    a.mark("leave")
    a.addr("t0",STATE)
    for off in (MODE,P0,P1,PAGE,VIEW,CURSOR,DUMMY,RECOVERY):a.store(43,"zero","t0",off)
    a.lui("v0",0x801f);a.imm(9,"sp","sp",-24);a.jump(0x80091178)
    # Native pause drawing branch: normal code is resumed exactly when not training.
    a.mark("pause")
    a.addr("t0",STATE);a.load(35,"t1","t0",0);a.bne("t1","zero","draw")
    a.addr("v0",0x800abc00);a.lui("s0",0x800b);a.jump(PAUSE_NORMAL)
    a.mark("draw")
    regs=["ra","s0","s1","s2","s3","s4"];a.save(96,regs)
    a.addr("s4",STATE)
    a.addr("t0",PRESS);a.load(35,"s3","t0",0)
    a.load(35,"t1","s4",VIEW);a.bne("t1","zero","list_input")
    # Pause menu: cursor toggles between two rows on UP/DOWN.
    a.load(35,"s1","s4",CURSOR);a.imm(12,"t0","s3",0x3000);a.beq("t0","zero","cursor_done")
    a.imm(14,"s1","s1",1);a.store(43,"s1","s4",CURSOR)
    a.mark("cursor_done")
    a.bne("s1","zero","dummy_input")
    a.imm(12,"t0","s3",0x40);a.beq("t0","zero","main_draw")
    a.li("t0",1);a.store(43,"t0","s4",VIEW);a.store(43,"zero","s4",PAGE);a.go("list_draw")
    a.mark("dummy_input")
    a.imm(12,"t0","s3",0x0c40);a.beq("t0","zero","main_draw")
    a.load(35,"t1","s4",DUMMY);a.imm(12,"t0","s3",0x800);a.beq("t0","zero","next_dummy")
    a.imm(9,"t1","t1",-1);a.li("t2",-1);a.bne("t1","t2","save_dummy");a.li("t1",2);a.go("save_dummy")
    a.mark("next_dummy");a.imm(9,"t1","t1",1);a.li("t2",3);a.bne("t1","t2","save_dummy");a.move("t1","zero")
    a.mark("save_dummy");a.store(43,"t1","s4",DUMMY);a.store(43,"zero","s4",RECOVERY)
    a.mark("main_draw")
    def txt(label,x,y,pal=6):
        a.addr("a0",l[label]);a.li("a1",x);a.li("a2",y);a.li("a3",pal);a.jump("text",True)
    txt("main",64,92,5)
    a.addr("a0",l["list"]);a.li("a1",64);a.li("a2",174);a.li("a3",5)
    a.beq("s1","zero","main_row1");a.li("a3",6)
    a.mark("main_row1");a.jump("text",True)
    a.addr("a0",l["dummy"]);a.li("a1",64);a.li("a2",224);a.li("a3",6)
    a.beq("s1","zero","main_row2");a.li("a3",5)
    a.mark("main_row2");a.jump("text",True)
    a.load(35,"t0","s4",DUMMY);a.addr("t1",l["modes"]);a.jump("lookup",True)
    a.li("a1",316);a.li("a2",224);a.li("a3",3);a.jump("text",True)
    txt("nav",64,326,1)
    txt("change",64,352,1)
    txt("exit",64,394,6)
    a.go("panel")
    a.mark("list_input")
    a.imm(12,"t0","s3",0x20);a.beq("t0","zero","page_input")
    a.store(43,"zero","s4",VIEW);a.load(35,"s1","s4",CURSOR);a.go("main_draw")
    a.mark("page_input")
    a.mark("list_draw")
    # Resolve active move style. True Ogre shares table 14 but has a
    # separate guide section (character id 20). Mimics use current style.
    a.load(35,"t0","s4",P0);a.beq("t0","zero","no_table")
    a.load(37,"s2","t0",0x18);a.imm(11,"t1","s2",35);a.beq("t1","zero","no_table")
    a.li("t1",14);a.bne("s2","t1","style_ok")
    a.load(37,"t1","t0",0x1a);a.li("t2",20);a.bne("t1","t2","style_ok");a.li("s2",35)
    a.mark("style_ok");a.addr("t0",l["counts"]);a.op(33,"t0","t0","s2");a.load(36,"t2","t0",0)
    a.beq("t2","zero","no_table")
    a.load(35,"s1","s4",PAGE);a.op(43,"t0","s1","t2");a.bne("t0","zero","page_valid");a.move("s1","zero")
    a.mark("page_valid")
    a.imm(12,"t0","s3",0x2800);a.beq("t0","zero","page_next")
    a.bne("s1","zero","page_dec");a.move("s1","t2")
    a.mark("page_dec");a.imm(9,"s1","s1",-1);a.go("page_save")
    a.mark("page_next");a.imm(12,"t0","s3",0x1400);a.beq("t0","zero","page_save")
    a.imm(9,"s1","s1",1);a.bne("s1","t2","page_save");a.move("s1","zero")
    a.mark("page_save");a.store(43,"s1","s4",PAGE)
    # Cache exactly one page. All reads use the port's own CD driver.
    # MOVES.BIN is retained on original disc but unused at runtime.
    a.shift(0,"s2","s2",5);a.op(33,"s2","s2","s1");a.imm(9,"s2","s2",1)
    a.addr("t0",l["key"]);a.load(35,"t1","t0",0);a.beq("s2","t1","cached")
    a.imm(9,"a1","s2",-1);a.shift(0,"a1","a1",9);a.addr("t0",FILE_OFF);a.op(33,"a1","a1","t0")
    a.li("a0",4);a.jump(CD_SEEK,True)
    a.li("a0",4);a.li("a1",RECORD);a.addr("a2",l["buffer"]);a.jump(CD_READ,True)
    a.addr("t0",l["key"]);a.store(43,"s2","t0",0)
    a.mark("cached")
    txt("list",64,78,5)
    a.addr("a0",l["buffer"]);a.li("a1",64);a.li("a2",110);a.li("a3",3);a.jump("text",True)
    a.addr("s0",l["buffer"]+STRING);a.li("s1",0)
    a.mark("row")
    a.load(36,"t0","s0",0);a.beq("t0","zero","skip_row")
    a.move("a0","s0");a.li("a1",64)
    a.shift(0,"a2","s1",6);a.imm(9,"a2","a2",155)
    a.li("a3",3);a.jump("text",True)
    a.imm(9,"a0","s0",STRING);a.li("a1",76)
    a.shift(0,"a2","s1",6);a.imm(9,"a2","a2",181)
    a.li("a3",6);a.jump("text",True)
    a.mark("skip_row");a.imm(9,"s0","s0",STRING*2);a.imm(9,"s1","s1",1);a.li("t0",ROWS);a.bne("s1","t0","row");a.go("footer")
    a.mark("no_table");txt("list",64,78,5);txt("none",64,172)
    a.mark("footer")
    txt("legend",64,326)
    txt("legend2",64,348)
    txt("legend3",64,370,1)
    txt("pnav",64,420,6)
    a.mark("panel")
    # The service menu uses the very same OT bucket as text, so text is
    # drawn FRONT of the opaque panel (reverse ordering table traversal).
    a.addr("s0",pp.GAME_BASE)
    a.load(35,"a0","s0",-0x4084);a.load(35,"a1","s0",-0x4010)
    a.imm(9,"t0","a0",0x48);a.op(43,"t1","a1","t0");a.bne("t1","zero","draw_return")
    a.imm(9,"t0","a0",UI_BUDGET-16);a.op(43,"t1","t0","a1");a.bne("t1","zero","draw_return")
    a.imm(9,"a0","a0",0x1c)
    a.addr("a2",0x60302018);a.addr("a3",(60<<16)|40)
    a.addr("t0",(390<<16)|432);a.store(43,"t0","sp",16)
    a.jump(QUAD,True);a.store(43,"v0","s0",-0x4010)
    a.mark("draw_return");a.restore(96,regs);a.move("v0","zero");a.jump(PAUSE_EXIT)
    a.mark("lookup") # t0 index, t1 offset array => a0 string address
    a.shift(0,"t0","t0",1);a.op(33,"t0","t0","t1");a.load(37,"t0","t0",0)
    a.addr("a0",DATA);a.op(33,"a0","a0","t0");a.ret()
    # Only font 0 has a valid gameplay texture atlas. Larger font 1
    # can point at unrelated UV data during a fight.
    a.mark("text")
    a.move("t0","a0");a.li("t1",0);a.li("t2",40)
    a.mark("glyph_count");a.load(36,"t3","t0",0);a.beq("t3","zero","glyph_done")
    a.li("t4",32);a.beq("t3","t4","glyph_skip")
    a.imm(9,"t1","t1",20)
    a.mark("glyph_skip");a.imm(9,"t0","t0",1);a.imm(9,"t2","t2",-1);a.bne("t2","zero","glyph_count");a.go("text_skip")
    a.mark("glyph_done")
    a.addr("t0",pp.GAME_BASE);a.load(35,"t2","t0",-0x4084);a.load(35,"t3","t0",-0x4010)
    a.imm(9,"t4","t2",0x48);a.op(43,"t4","t3","t4");a.bne("t4","zero","text_skip")
    a.imm(9,"t4","t2",UI_BUDGET-16);a.op(43,"t5","t4","t3");a.bne("t5","zero","text_skip")
    a.imm(9,"t1","t1",12);a.op(33,"t3","t3","t1");a.op(43,"t5","t4","t3");a.bne("t5","zero","text_skip")
    a.save(32,["ra"]);a.store(43,"a0","sp",20);a.store(43,"a2","sp",16)
    a.move("t0","a1");a.move("a1","a3");a.move("a3","t0");a.move("a2","zero")
    a.addr("a0",0x800abbf4);a.jump(TEXT,True);a.restore(32,["ra"]);a.ret()
    a.mark("text_skip");a.ret()
    code=a.finish()
    assert BASE+len(code)<=DATA,(hex(BASE+len(code)),hex(DATA))
    return bytes(BASE-STATE)+code+bytes(DATA-BASE-len(code))+data,a.labels|l
def patch_exe(exe,digest,moveset,guide=None,old_pages=None):
    if digest==pp.ORIGINAL_SHA1:
        exe,_=pp.patch_exe(exe)
    elif digest in (V1_SHA1,V2_SHA1,V3_SHA1,V4_SHA1):
        # Digest is exact: restore the clean Pair Play hooks and unused zero block.
        old=bytearray(exe)
        old[exe_offset(STATE):exe_offset(pp.CAVE_END)]=bytes(pp.CAVE_END-STATE)
        for addr,w in [(0x80050c08,jj(3,GAME_START)),(0x800405a4,jj(3,ROUND_END)),(0x800342e0,jj(3,AI_PAD)),(0x8009134c,0x2442bc00),(0x80091170,0x3c02801f),(0x80091174,0x27bdffe8)]:
            struct.pack_into("<I",old,exe_offset(addr),w)
        if digest==V3_SHA1:old[exe_offset(EXTRA):exe_offset(EXTRA_END)]=bytes(EXTRA_END-EXTRA)
        exe=bytes(old)
    elif digest!=PAIR_SHA1:raise ValueError("Unsupported original/Pair Play build: "+digest)
    lists=extract_commands(exe,moveset)
    if digest==V4_SHA1:
        if old_pages is None:raise ValueError("Missing prior page data")
        pages,counts,rows=encode_pages(decode_v4(old_pages))
    else:
        if guide is None:raise ValueError("For an original/pre-v0.4 BIN, provide --guide with your saved HTML/TXT")
        pages,counts,rows=build_pages(guide,lists)
    code,labels=build_code(counts);b=bytearray(exe)
    def write(addr,old,new):
        off=exe_offset(addr)
        if b[off:off+len(old)]!=old:raise ValueError(f"Unexpected bytes at {addr:08x}")
        b[off:off+len(new)]=new
    def word(addr,old,new):write(addr,struct.pack("<I",old),struct.pack("<I",new))
    write(STATE,bytes(len(code)),code)
    for addr,target,name in [(0x80050c08,GAME_START,"start"),(0x800405a4,ROUND_END,"round"),(0x800342e0,AI_PAD,"ai")]:
        word(addr,jj(3,target),jj(3,labels[name]))
    word(0x8009134c,0x2442bc00,jj(2,labels["pause"]))
    word(0x80091170,0x3c02801f,jj(2,labels["leave"]))
    word(0x80091174,0x27bdffe8,0)
    return bytes(b),labels,rows,pages,counts
def apply(source,dest,guide):
    source,dest=Path(source),Path(dest);cue=dest.with_suffix(".cue")
    if source.resolve()==dest.resolve() or dest.exists() or cue.exists():raise ValueError("Choose a new output filename")
    if source.stat().st_size!=pp.SECTORS*pp.RAW_SECTOR:raise ValueError("Unexpected disc size")
    with source.open("rb") as f:
        exe,digest=pp.program_digest(f)
        if digest not in (pp.ORIGINAL_SHA1,PAIR_SHA1,V1_SHA1,V2_SHA1,V3_SHA1,V4_SHA1):raise ValueError("Unsupported build: "+digest)
        mse=pp.extract_data(f,MSE_LBA,MSE_SIZE)
        prior_pages=pp.extract_data(f,FILE_LBA+FILE_OFF//pp.DATA,N*PAGES*RECORD) if digest==V4_SHA1 else None
        new,labels,rows,pages,counts=patch_exe(exe,digest,mse,guide,prior_pages)
        changes=[]
        for k in range(0,len(exe),pp.DATA):
            if exe[k:k+pp.DATA]==new[k:k+pp.DATA]:continue
            lba=pp.EXE_LBA+k//pp.DATA
            f.seek(lba*pp.RAW_SECTOR);raw=f.read(pp.RAW_SECTOR)
            if pp.update_sector(raw,exe[k:k+pp.DATA])!=raw:raise ValueError("Damaged original sector")
            changes.append((lba,pp.update_sector(raw,new[k:k+pp.DATA])))
        # Exact hash of the unused MOVES.BIN tail prevents unintended writes
        # to a different disc layout. Preserve the remaining file and all other assets.
        first=FILE_LBA+FILE_OFF//pp.DATA
        f.seek(first*pp.RAW_SECTOR);original_tail=f.read(len(pages)//pp.DATA*pp.RAW_SECTOR)
        if digest!=V4_SHA1 and hashlib.sha256(original_tail).hexdigest()!=RAW_SHA256:raise ValueError("Unexpected MOVES.BIN tail; use original or v0.1-v0.3 image")
        for k in range(0,len(pages),pp.DATA):
            n=k//pp.DATA;raw=original_tail[n*pp.RAW_SECTOR:(n+1)*pp.RAW_SECTOR]
            if raw[15]!=2 or raw[18]&0x20 or pp.update_sector(raw,raw[24:2072])!=raw:raise ValueError("Invalid original move sector")
            changes.append((first+n,pp.update_sector(raw,pages[k:k+pp.DATA])))
    temp=dest.with_suffix(dest.suffix+".part")
    if temp.exists():raise ValueError("Temporary file already exists")
    try:
        shutil.copyfile(source,temp)
        with temp.open("r+b") as f:
            for lba,raw in changes:f.seek(lba*pp.RAW_SECTOR);f.write(raw)
            f.flush()
            assert pp.extract_data(f,pp.EXE_LBA,pp.EXE_SIZE)==new
            assert pp.extract_data(f,first,len(pages))==pages
            for lba,raw in changes:
                f.seek(lba*pp.RAW_SECTOR);assert f.read(pp.RAW_SECTOR)==raw
        temp.rename(dest)
        cue.write_text(f'FILE "{dest.name}" BINARY\n  TRACK 01 MODE2/2352\n    INDEX 01 00:00:00\n',encoding="ascii")
    except Exception:
        if temp.exists():temp.unlink()
        raise
    print(f"Created {dest.name}, {cue.name}. Changed {len(changes)} sectors; original unchanged.")
    print("Pair Play retained. Practice: set PAIR PLAY OFF, then hold L1 and press START on title.")
def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument("bin",type=Path);ap.add_argument("--output",type=Path);ap.add_argument("--guide",type=Path)
    args=ap.parse_args()
    try:apply(args.bin,args.output or args.bin.with_name("TTT-PS1-Practice-v0.4.1.bin"),args.guide)
    except (OSError,ValueError,AssertionError,struct.error) as e:
        print("Patch failed:",e,file=sys.stderr);return 1
    return 0
if __name__=="__main__":sys.exit(main())
