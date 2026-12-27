#!/usr/bin/env python3
"""v0.11: native arcade challenges during a match and late partner joining."""
import sys,struct,hashlib,shutil,tempfile,argparse
from pathlib import Path
import pairplay_patch as pp
import practice_patch as practice
import mode_menu6 as menu
import settings_patch as settings
import versus_patch as vs
import arcade_patch as old
import join_patch as v10
from pairplay_patch import Asm,jj,exe_offset,i,rr
from join_patch import STATE,PHYS,PREV,ASSIGN,MAP,SESSION,TAP_B,TAP_NEED,NOTICE,HEAD,BRIDGE,JOIN,ENTRY,START_ARCADE,START_TAIL,HUMAN,LOCK,PHASE,PAIR_STATE,CHAR_SELECT,CUR,PICKS
V10="47b42c529091bef7742ceb6309a726d26d53cc60"
GATE=old.TAIL
PARTNER=old.FINAL1
LEAD=old.FOOT
PENDING=old.TEXT
GAMEMODE=0x8012f35c
PAUSED=0x801f5bac

def patch_exe(exe):
    assert hashlib.sha1(exe).hexdigest()=="abd79dbf3e888e2298a0c503848529a0f5391371"
    b=bytearray(exe)
    _,pl=pp.build_code()
    _,_,ml=menu.build_code()
    def place(addr,end,code):
        assert addr+len(code)<=end,(hex(addr),len(code),end-addr)
        off=exe_offset(addr);b[off:exe_offset(end)]=code.ljust(end-addr,b"\0")
    # Clear join-edge suppression and pending native challenge at launch.
    a=Asm(START_TAIL);a.store(43,"zero","s3",PREV);a.store(43,"zero","s3",PREV+4);a.store(43,"zero","s3",NOTICE)
    a.move("a0","zero");a.move("a1","s2");a.jump(menu.START,True)
    a.addr("t0",practice.STATE);a.store(43,"zero","t0",practice.MODE);a.jump(ml["done"])
    place(START_TAIL,0x80028fb8,a.finish())
    a=Asm(BRIDGE);regs=["ra","s0","s1","s2","s3"];a.save(40,regs)
    a.addr("s0",STATE);a.addr("s1",old.H8_WORDS);a.move("s2","t2")
    a.load(35,"t0","s1",0);a.store(43,"t0","s0",PHYS);a.store(43,"zero","s0",PHYS+4)
    
    a.mark("poll");a.li("a0",2);a.jump(pl["read_slot"],True)
    a.load(36,"t0","s0",ASSIGN+1);a.bne("t0","zero","use_b")
    a.store(43,"v1","s0",TAP_B)
    a.mark("use_b");a.load(35,"t0","s0",TAP_B);a.beq("t0","zero","poll_c");a.store(41,"v0","s0",PHYS+2)
    a.mark("poll_c");a.li("a0",3);a.jump(pl["read_slot"],True);a.store(41,"v0","s0",PHYS+4)
    a.li("a0",4);a.jump(pl["read_slot"],True);a.store(41,"v0","s0",PHYS+6)
    a.mark("route");a.jump(PENDING,True);a.jump(JOIN,True)
    a.mark("mapped");a.move("t0","zero");a.li("t4",4)
    a.mark("slot");a.op(33,"t1","s0","t0");a.load(36,"t2","t1",MAP)
    a.move("t3","zero");a.imm(11,"t1","t2",4);a.beq("t1","zero","put")
    a.op(33,"t5","s0","t2");a.shift(0,"t2","t2",1);a.op(33,"t2","t2","s0");a.load(37,"t3","t2",PHYS)
    # Suppress the Start used to join a human teammate until released.
    a.load(36,"t6","t5",PREV);a.beq("t6","zero","put")
    a.imm(12,"t6","t3",0x8000);a.beq("t6","zero","released")
    a.imm(12,"t3","t3",0x7fff);a.go("put")
    a.mark("released");a.store(40,"zero","t5",PREV)
    a.mark("put");a.shift(0,"t1","t0",1);a.op(33,"t1","t1","s1");a.store(41,"t3","t1",0)
    a.imm(9,"t0","t0",1);a.bne("t0","t4","slot")
    a.restore(40,regs);a.jump(pp.SOUND_STEP)
    place(BRIDGE,0x80026000,a.finish())
    # Native select (scene 5, phase 4) and unlocked match (scene 4,
    # phases 7/8). Native opponent join owns the human flags and transition.
    # Existing human fighters are never erased by our routing.
    a=Asm(JOIN);a.lui("t8",0x800b)
    a.load(37,"t0","t8",HUMAN-0x800b0000);a.load(37,"t1","t8",HUMAN+2-0x800b0000)
    a.op(43,"t0","zero","t0");a.op(43,"t1","zero","t1");a.op(36,"t0","t0","t1")
    a.addr("t1",vs.FLAG);a.store(43,"t0","t1",0)
    a.load(37,"t0","t8",LOCK-0x800b0000);a.bne("t0","zero","ret")
    a.load(37,"t0","t8",PHASE-0x800b0000);a.bne("s2","zero","select")
    a.jump(GATE)
    a.mark("select");a.li("t1",4);a.bne("t0","t1","ret")
    a.mark("scan");a.addr("t9",CHAR_SELECT);a.move("t0","zero")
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
    # A partner cannot join a CPU side until the native lead has joined.
    # During selection do not force a repick; during a match take the
    # inactive fighter and leave the active fighter with the old pad.
    a.shift(0,"a0","t3",1);a.op(33,"a0","a0","t8");a.load(37,"a1","a0",HUMAN-0x800b0000)
    a.beq("a1","zero","fallback")
    a.load(36,"t6","t5",MAP+2);a.imm(11,"t7","t6",4);a.bne("t7","zero","fallback")
    a.shift(0,"a0","t3",2);a.op(33,"a1","t9","a0");a.bne("s2","zero","select_partner");a.jump(PARTNER)
    a.mark("select_partner");a.load(35,"a2","a1",0x78);a.imm(11,"t7","a2",2);a.beq("t7","zero","fallback")
    a.store(43,"a2","a1",0x20)
    a.move("a2","zero")
    a.mark("pair_setup");a.store(40,"t0","t5",MAP+2)
    a.op(33,"a0","a0","t8");a.store(43,"a2","a0",PAIR_STATE-0x800b0000)
    a.li("t6",3);a.store(43,"t6","a0",PAIR_STATE+8-0x800b0000)
    a.li("t6",1);a.store(40,"t6","t2",PREV);a.store(41,"t6","t8",pp.PAIR_ACTIVE)
    a.li("t6",2);a.store(41,"t6","t8",pp.PAIR_MODE)
    a.go("assign")
    a.mark("lead");a.jump(LEAD)
    a.mark("assign");a.imm(9,"t6","t3",1);a.store(40,"t6","t2",ASSIGN);a.go("next")
    a.mark("fallback");a.beq("t4","zero","next");a.move("t4","zero");a.imm(14,"t3","t3",1);a.go("candidate")
    a.mark("next");a.imm(9,"t0","t0",1);a.li("t1",4);a.bne("t0","t1","pad")
    # Retain labelling of the detected/assigned extra transport slots.
    a.load(35,"t0","s0",TAP_B);a.load(37,"t1","s0",ASSIGN+2);a.op(37,"t0","t0","t1");a.store(43,"t0","s0",TAP_NEED)
    a.mark("ret");a.ret()
    labels=a.labels.copy();place(JOIN,0x80026330,a.finish())
    # Match-specific guard: allow native states 7 (round intro) and 8
    # (fight), including native lock check in JOIN. Pause and other scenes
    # must not allow a late challenger. GameMode.unk_02 is native join enable.
    a=Asm(GATE);a.imm(9,"t1","t0",-7);a.imm(11,"t1","t1",2);a.beq("t1","zero","ret")
    a.addr("t1",PAUSED);a.load(36,"t1","t1",0);a.bne("t1","zero","ret")
    a.addr("t1",GAMEMODE);a.load(36,"t1","t1",2);a.beq("t1","zero","ret")
    a.jump(labels["scan"]);a.mark("ret");a.jump(labels["ret"])
    place(GATE,0x800294a8,a.finish())
    # Current parity is the active fighter: make that lane remain with the
    # original controller, without altering char_select, health or round.
    a=Asm(PARTNER);a.load(35,"a2","a1",0x20);a.imm(12,"a2","a2",1);a.jump(labels["pair_setup"])
    place(PARTNER,0x800102a0,a.finish())
    # For a CPU-side challenger use the native pending Start field as well
    # as the real Start edge. The native routine alone changes human flags.
    # A pending reservation is rolled back if the native routine refuses.
    a=Asm(LEAD);a.store(40,"t0","t5",MAP);a.bne("s2","zero","assign")
    a.imm(9,"t6","t0",1);a.store(43,"t6","s0",NOTICE)
    a.lui("t6",0x8013);a.shift(0,"t7","t3",1);a.op(33,"t6","t6","t7")
    a.li("t7",1);a.store(40,"t7","t6",(GAMEMODE+0x18)-0x80130000)
    a.mark("assign");a.jump(labels["assign"])
    place(LEAD,0x800290f4,a.finish())
    # Native join confirmation happens after frame input. On the next poll,
    # keep an accepted assignment; keep waiting while the pending flag is
    # still set; release the reservation if native join cleared it without
    # making the team human. No forced credits, no phantom human side.
    a=Asm(PENDING);a.load(35,"t0","s0",NOTICE);a.beq("t0","zero","ret")
    a.imm(9,"t0","t0",-1);a.op(33,"t1","s0","t0");a.load(36,"t2","t1",ASSIGN);a.beq("t2","zero","clear")
    a.imm(9,"t2","t2",-1);a.shift(0,"t3","t2",1);a.lui("t4",0x800b);a.op(33,"t4","t4","t3")
    a.load(37,"t5","t4",HUMAN-0x800b0000);a.bne("t5","zero","clear")
    a.lui("t4",0x8013);a.op(33,"t4","t4","t3");a.load(37,"t5","t4",GAMEMODE+0x18-0x80130000)
    a.bne("t5","zero","ret")
    a.store(40,"zero","t1",ASSIGN);a.op(33,"t2","s0","t2");a.li("t3",-1);a.store(40,"t3","t2",MAP)
    a.mark("clear");a.store(43,"zero","s0",NOTICE)
    a.mark("ret");a.ret()
    place(PENDING,0x800225fc,a.finish())
    return bytes(b)

def apply(source,dest,guide=None):
    source,dest=Path(source),Path(dest);cue=dest.with_suffix(".cue")
    if source.resolve()==dest.resolve() or dest.exists() or cue.exists():raise ValueError("Choose a new output filename")
    if source.stat().st_size!=pp.SECTORS*pp.RAW_SECTOR:raise ValueError("Unexpected disc size")
    guide=Path(guide) if guide else Path(__file__).resolve().with_name("move-list-guide.html")
    with source.open("rb") as f:_,digest=pp.program_digest(f)
    with tempfile.TemporaryDirectory(prefix="ttt-v011-",dir=dest.parent) as td:
        base=source
        if digest!=V10:
            base=Path(td)/"base-v010.bin";v10.apply(source,base,guide)
        with base.open("rb") as f:
            exe,digest=pp.program_digest(f)
            if digest!=V10:raise ValueError("Unexpected v0.10 executable digest: "+digest)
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
    try:apply(args.bin,args.output or args.bin.with_name("TTT-PS1-Practice-v0.11.bin"),args.guide)
    except Exception as e:print("Patch failed:",e,file=sys.stderr);return 1
    return 0
if __name__=="__main__":sys.exit(main())
