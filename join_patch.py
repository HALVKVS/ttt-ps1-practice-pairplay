#!/usr/bin/env python3
"""v0.10 - join directly at native character selection, no separate lobby."""
import sys,struct,hashlib,shutil,tempfile,argparse
from pathlib import Path
import pairplay_patch as pp
import practice_patch as practice
import mode_menu6 as menu
import settings_patch as settings
import versus_patch as vs
import arcade_patch as old
from pairplay_patch import Asm,jj,exe_offset,i,rr
V90="feea0576b97e0d590bb1d6e15a13a9311b1494c2"
STATE=old.STATE
PHYS,PREV,ASSIGN,MAP,SESSION,TAP_B,TAP_NEED,NOTICE=0,8,16,20,24,28,32,36
HEAD=old.HEAD
BRIDGE=old.BRIDGE
JOIN=old.LOBBY
ENTRY=old.ENTRY
START_ARCADE=old.DRAW
START_TAIL=old.FINAL2
HUMAN=0x800ac004
LOCK=0x800ac014
PHASE=0x800ac020
PAIR_STATE=old.PAIR_STATE
CHAR_SELECT=0x8013e7bc
CUR=CHAR_SELECT+0x20
PICKS=CHAR_SELECT+0x78

def patch_exe(exe):
    b=bytearray(exe)
    _,_,ml=menu.build_code()
    _,pl=pp.build_code()
    def place(addr,end,code):
        assert addr+len(code)<=end,(hex(addr),len(code),end-addr)
        off=exe_offset(addr);b[off:exe_offset(end)]=code.ljust(end-addr,b"\0")
    def word(addr,before,new):
        off=exe_offset(addr);oldword=struct.unpack_from("<I",b,off)[0]
        assert oldword==before,(hex(addr),hex(oldword),hex(before))
        struct.pack_into("<I",b,off,new)
    # Disable the old team-lobby dispatcher. The direct Select-to-team
    # translation below it stays intact at its original address.
    # The dispatch entry is ALSO the delay slot of the controller editor
    # draw routine's preceding jump; keep that harmless li instruction.
    word(old.DISPATCH+4,0x152a0003,jj(2,0x800106f4))
    # Arcade's guard displays the existing setting notice, not "insert coin".
    word(0x80026594,0x34848f11,0x34840000|(ml["coop"]&65535))
    # The native Start screen determines which of the two ordinary pads
    # confirmed Arcade. The other pads join later at the fighter screen.
    a=Asm(ENTRY)
    a.bne("s1","zero","practice")
    a.addr("t0",vs.EVENT_MODE);a.load(37,"t0","t0",0);a.bne("t0","zero","denied")
    a.addr("t0",vs.FREE_PLAY);a.load(37,"t0","t0",0);a.beq("t0","zero","denied")
    a.jump(START_ARCADE)
    a.mark("practice");a.move("a0","zero");a.jump(menu.CREDIT,True);a.bne("v0","zero","credit")
    a.mark("denied");a.li("t0",1);a.store(43,"t0","s0",menu.NO_CREDIT);a.jump(ml["draw"])
    a.mark("credit");a.jump(old.PRACTICE_START)
    place(ENTRY,0x8001fbf4,a.finish())
    a=Asm(START_ARCADE);a.addr("s3",STATE)
    a.store(43,"zero","s3",ASSIGN);a.li("t0",-1);a.store(43,"t0","s3",MAP)
    a.store(43,"zero","s3",TAP_B);a.store(43,"zero","s3",TAP_NEED)
    a.addr("t0",practice.PAD_RAW);a.load(37,"t1","t0",0);a.imm(12,"t1","t1",0x4008);a.bne("t1","zero","p1")
    a.load(37,"t1","t0",2);a.imm(12,"t1","t1",0x4008);a.beq("t1","zero","p1")
    a.li("t0",2);a.store(40,"t0","s3",ASSIGN+1);a.li("t1",1);a.store(40,"t1","s3",MAP+1);a.li("s2",2);a.go("set")
    a.mark("p1");a.li("t0",1);a.store(40,"t0","s3",ASSIGN);a.store(40,"zero","s3",MAP);a.li("s2",1)
    a.mark("set");a.li("t0",1);a.store(43,"t0","s3",SESSION)
    a.lui("t0",0x800b);a.store(41,"zero","t0",pp.PAIR_MODE);a.store(41,"zero","t0",pp.PAIR_ACTIVE)
    a.imm(9,"t0","t0",PAIR_STATE-0x800b0000);a.store(43,"zero","t0",0);a.store(43,"zero","t0",4)
    a.li("t1",1);a.store(43,"t1","t0",8);a.store(43,"t1","t0",12)
    a.addr("t0",vs.FLAG);a.store(43,"zero","t0",0);a.store(43,"zero","s0",0)
    a.jump(START_TAIL)
    place(START_ARCADE,0x80026510,a.finish())
    a=Asm(START_TAIL);a.move("a0","zero");a.move("a1","s2");a.jump(menu.START,True)
    a.addr("t0",practice.STATE);a.store(43,"zero","t0",practice.MODE);a.jump(ml["done"])
    place(START_TAIL,0x80028fb8,a.finish())
    # Poll all potential multitap slots during character selection, even
    # when only the first controller was present at Arcade launch.
    a=Asm(HEAD);a.addr("t0",STATE);a.load(35,"t1","t0",SESSION);a.beq("t1","zero","old")
    a.addr("t1",menu.SCENE);a.load(37,"t1","t1",0);a.imm(9,"t2","t1",-4)
    a.imm(11,"t1","t2",2);a.bne("t1","zero","game")
    a.store(43,"zero","t0",SESSION);a.lui("t0",0x800b);a.store(41,"zero","t0",pp.PAIR_MODE)
    a.mark("old");a.jump(pl["bridge"])
    a.mark("game");a.jump(BRIDGE)
    place(HEAD,0x8001edf4,a.finish())
    a=Asm(BRIDGE);regs=["ra","s0","s1","s2","s3"];a.save(40,regs)
    a.addr("s0",STATE);a.addr("s1",old.H8_WORDS);a.move("s2","t2")
    a.load(35,"t0","s1",0);a.store(43,"t0","s0",PHYS);a.store(43,"zero","s0",PHYS+4)
    a.bne("s2","zero","poll");a.load(35,"t0","s0",TAP_NEED);a.beq("t0","zero","route")
    a.mark("poll");a.li("a0",2);a.jump(pl["read_slot"],True)
    a.beq("s2","zero","use_b");a.load(36,"t0","s0",ASSIGN+1);a.bne("t0","zero","use_b")
    a.store(43,"v1","s0",TAP_B)
    a.mark("use_b");a.load(35,"t0","s0",TAP_B);a.beq("t0","zero","poll_c");a.store(41,"v0","s0",PHYS+2)
    a.mark("poll_c");a.li("a0",3);a.jump(pl["read_slot"],True);a.store(41,"v0","s0",PHYS+4)
    a.li("a0",4);a.jump(pl["read_slot"],True);a.store(41,"v0","s0",PHYS+6)
    a.mark("route");a.beq("s2","zero","mapped");a.jump(JOIN,True)
    a.mark("mapped");a.move("t0","zero");a.li("t4",4)
    a.mark("slot");a.op(33,"t1","s0","t0");a.load(36,"t2","t1",MAP)
    a.move("t3","zero");a.imm(11,"t1","t2",4);a.beq("t1","zero","put")
    a.shift(0,"t2","t2",1);a.op(33,"t2","t2","s0");a.load(37,"t3","t2",PHYS)
    a.mark("put");a.shift(0,"t1","t0",1);a.op(33,"t1","t1","s1");a.store(41,"t3","t1",0)
    a.imm(9,"t0","t0",1);a.bne("t0","t4","slot")
    a.restore(40,regs);a.jump(pp.SOUND_STEP)
    place(BRIDGE,0x80026000,a.finish())
    # Only while the native selector is interactive (scene 5, phase 4,
    # join-lock clear). Native opponent joining uses the real Start edge
    # in the empty H8 lead lane, so the original player_join_with_credit
    # transitions the CPU cursor into an actual human cursor.
    # Existing fighters are never erased by our join routine.
    a=Asm(JOIN);a.lui("t8",0x800b)
    a.load(37,"t0","t8",HUMAN-0x800b0000);a.load(37,"t1","t8",HUMAN+2-0x800b0000)
    a.op(43,"t0","zero","t0");a.op(43,"t1","zero","t1");a.op(36,"t0","t0","t1")
    a.addr("t1",vs.FLAG);a.store(43,"t0","t1",0)
    a.load(37,"t0","t8",PHASE-0x800b0000);a.li("t1",4);a.bne("t0","t1","ret")
    a.load(37,"t0","t8",LOCK-0x800b0000);a.bne("t0","zero","ret")
    a.addr("t9",CHAR_SELECT);a.move("t0","zero")
    a.mark("pad")
    a.op(33,"t2","s0","t0");a.load(36,"t1","t2",ASSIGN);a.bne("t1","zero","next")
    a.shift(0,"t1","t0",1);a.op(33,"t1","t1","s0");a.load(37,"t1","t1",PHYS)
    a.imm(12,"t3","t1",0x8000);a.beq("t3","zero","next")
    a.move("t4","zero") # explicit side request: never silently change it
    a.imm(12,"t3","t1",0x800);a.bne("t3","zero","left")
    a.imm(12,"t3","t1",0x400);a.bne("t3","zero","right")
    # Plain Start: take an empty opposing team first, then prefer slot parity.
    a.li("t4",1)
    a.load(36,"t3","s0",MAP);a.imm(11,"t3","t3",4);a.beq("t3","zero","left")
    a.load(36,"t3","s0",MAP+1);a.imm(11,"t3","t3",4);a.beq("t3","zero","right")
    a.imm(12,"t3","t0",1);a.go("candidate")
    a.mark("left");a.move("t3","zero");a.go("candidate")
    a.mark("right");a.li("t3",1)
    a.mark("candidate");a.op(33,"t5","s0","t3");a.load(36,"t6","t5",MAP)
    a.imm(11,"t7","t6",4);a.beq("t7","zero","lead")
    # A partner cannot join a side whose lead hasn't completed native join
    # yet, or whose second fighter is already chosen; never force a repick.
    a.shift(0,"a0","t3",1);a.op(33,"a0","a0","t8");a.load(37,"a1","a0",HUMAN-0x800b0000)
    a.beq("a1","zero","fallback")
    a.load(36,"t6","t5",MAP+2);a.imm(11,"t7","t6",4);a.bne("t7","zero","fallback")
    a.shift(0,"a0","t3",2);a.op(33,"a1","t9","a0");a.load(35,"a2","a1",0x78);a.imm(11,"t7","a2",2);a.beq("t7","zero","fallback")
    a.store(40,"t0","t5",MAP+2)
    # Native port selector uses lead first, then partner. Sync the current
    # pick parity if the first character was already confirmed.
    a.store(43,"a2","a1",0x20)
    a.op(33,"a0","a0","t8");a.store(43,"zero","a0",PAIR_STATE-0x800b0000)
    a.li("t6",3);a.store(43,"t6","a0",PAIR_STATE+8-0x800b0000)
    a.li("t6",1);a.store(41,"t6","t8",pp.PAIR_ACTIVE)
    a.li("t6",2);a.store(41,"t6","t8",pp.PAIR_MODE)
    a.go("assign")
    a.mark("lead");a.store(40,"t0","t5",MAP)
    a.mark("assign");a.imm(9,"t6","t3",1);a.store(40,"t6","t2",ASSIGN);a.go("next")
    a.mark("fallback");a.beq("t4","zero","next");a.move("t4","zero");a.imm(14,"t3","t3",1);a.go("candidate")
    a.mark("next");a.imm(9,"t0","t0",1);a.li("t1",4);a.bne("t0","t1","pad")
    # During fights, poll extra slots only if actually assigned.
    a.load(35,"t0","s0",TAP_B);a.load(36,"t1","s0",ASSIGN+1);a.op(43,"t1","zero","t1");a.op(36,"t0","t0","t1")
    a.load(37,"t1","s0",ASSIGN+2);a.op(37,"t0","t0","t1");a.store(43,"t0","s0",TAP_NEED)
    a.mark("ret");a.ret()
    place(JOIN,0x80026330,a.finish())
    return bytes(b)

def apply(source,dest,guide=None):
    source,dest=Path(source),Path(dest);cue=dest.with_suffix(".cue")
    if source.resolve()==dest.resolve() or dest.exists() or cue.exists():raise ValueError("Choose a new output filename")
    if source.stat().st_size!=pp.SECTORS*pp.RAW_SECTOR:raise ValueError("Unexpected disc size")
    guide=Path(guide) if guide else Path(__file__).resolve().with_name("move-list-guide.html")
    with source.open("rb") as f:_,digest=pp.program_digest(f)
    with tempfile.TemporaryDirectory(prefix="ttt-v010-",dir=dest.parent) as td:
        base=source
        if digest!=V90:
            base=Path(td)/"base-v09.bin";old.apply(source,base,guide)
        with base.open("rb") as f:
            exe,digest=pp.program_digest(f)
            if digest!=V90:raise ValueError("Unexpected v0.9 executable digest: "+digest)
            ext=pp.extract_data(f,settings.EXT_LBA,2*pp.DATA)
            if ext!=settings.build()[-1].ljust(2*pp.DATA,b"\0"):raise ValueError("Unexpected Options extension")
            ovl=pp.extract_data(f,pp.OVL_LBA,pp.OVL_SIZE)
            restored=bytearray(ovl)
            if restored[vs.RESULT_OFF:vs.RESULT_OFF+8]!=struct.pack("<II",jj(2,vs.RESULT),0):raise ValueError("Missing v0.8 result hook")
            restored[vs.RESULT_OFF:vs.RESULT_OFF+8]=struct.pack("<II",0x3c02800b,0x9442bfc0)
            if hashlib.sha256(restored).hexdigest()!=vs.OVL_HASH:raise ValueError("Unexpected overlay")
            new=patch_exe(exe);changes=[]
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
    try:apply(args.bin,args.output or args.bin.with_name("TTT-PS1-Practice-v0.10.bin"),args.guide)
    except Exception as e:print("Patch failed:",e,file=sys.stderr);return 1
    return 0
if __name__=="__main__":sys.exit(main())
