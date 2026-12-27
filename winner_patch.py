#!/usr/bin/env python3
"""v0.12: restore native arcade winner-stays result and release only defeated team."""
import sys,struct,hashlib,shutil,tempfile,argparse
from pathlib import Path
import pairplay_patch as pp
import practice_patch as practice
import mode_menu6 as menu
import settings_patch as settings
import versus_patch as vs
import arcade_patch as old
import challenge_patch as v11
from pairplay_patch import Asm,jj,exe_offset,i,rr
from join_patch import STATE,PHYS,PREV,ASSIGN,MAP,SESSION,TAP_B,TAP_NEED,NOTICE,HEAD,BRIDGE,JOIN,ENTRY,START_ARCADE,START_TAIL,HUMAN,LOCK,PHASE,PAIR_STATE,CHAR_SELECT,CUR,PICKS
V11="c557edd614f43783d86de4209fd895d6ae498e36"
EXE11="bb1155bfb3125e3d74aab458c38f39114482c175"
GATE=v11.GATE
LEAD=v11.LEAD
PARTNER=LEAD+0x30 # spare 20 bytes at end of verified v0.11 helper
RELEASE=vs.RESULT
RELEASE_LOOP=v11.PARTNER
RELEASE_END=v11.PENDING+0x7c
GAMEMODE=v11.GAMEMODE
PAUSED=v11.PAUSED
NATIVE_TIMER=0x801f7ea8
TIMER_CALL=0x801f85c4
TIMER_OFF=0xc000+TIMER_CALL-0x801f7770

def patch_exe(exe):
    assert hashlib.sha1(exe).hexdigest()==EXE11
    b=bytearray(exe)
    def place(addr,end,code):
        assert addr+len(code)<=end,(hex(addr),len(code),end-addr)
        off=exe_offset(addr);b[off:exe_offset(end)]=code.ljust(end-addr,b"\0")
    a=Asm(JOIN);a.lui("t8",0x800b)
    a.load(37,"t0","t8",LOCK-0x800b0000);a.bne("t0","zero","ret")
    a.load(37,"t0","t8",PHASE-0x800b0000);a.bne("s2","zero","select")
    a.jump(GATE)
    a.mark("select");a.li("t1",4);a.bne("t0","t1","ret")
    a.mark("scan");a.addr("t9",CHAR_SELECT);a.move("t0","zero")
    a.mark("pad")
    a.op(33,"t2","s0","t0");a.load(36,"t1","t2",ASSIGN);a.bne("t1","zero","next")
    a.shift(0,"t1","t0",1);a.op(33,"t1","t1","s0");a.load(37,"t1","t1",PHYS)
    # A former losing controller must release its old Start before it can
    # challenge again. Teammate join suppression for mapped pads is unchanged.
    a.load(36,"t6","t2",PREV);a.beq("t6","zero","fresh")
    a.imm(12,"t3","t1",0x8000);a.bne("t3","zero","next")
    a.store(40,"zero","t2",PREV)
    a.mark("fresh");a.imm(12,"t3","t1",0x8000);a.beq("t3","zero","next")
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
    place(PARTNER,0x800290f4,a.finish())
    # For a CPU-side challenger use the native pending Start field as well
    # as the real Start edge. The native routine alone changes human flags.
    # A pending reservation is rolled back if the native routine refuses.
    a=Asm(LEAD);a.store(40,"t0","t5",MAP);a.bne("s2","zero","assign")
    a.imm(9,"t6","t0",1);a.store(43,"t6","s0",NOTICE)
    a.lui("t6",0x8013);a.shift(0,"t7","t3",1);a.op(33,"t6","t6","t7")
    a.li("t7",1);a.store(40,"t7","t6",(GAMEMODE+0x18)-0x80130000)
    a.mark("assign");a.jump(labels["assign"])
    place(LEAD,PARTNER,a.finish())
    # The MATCH overlay calls this only on a human-vs-human result,
    # where native Arcade starts the defeated side's join timer. Do not
    # disturb ordinary CPU wins/losses or the solo continue screen.
    # a0 = defeated side; leave it and ra untouched for native tail call.
    a=Asm(RELEASE);a.addr("t0",STATE);a.load(35,"t1","t0",SESSION);a.beq("t1","zero","native")
    a.words[-1]=rr(33,"t1","t0","a0")
    a.li("t2",-1);a.li("t3",1);a.li("t4",2)
    a.lui("t8",0x800b);a.shift(0,"t6","a0",2);a.op(33,"t6","t8","t6")
    a.store(43,"zero","t6",PAIR_STATE-0x800b0000)
    a.jump(RELEASE_LOOP);a.words[-1]=i(43,"t3","t6",PAIR_STATE+8-0x800b0000)
    a.labels["native"]=RELEASE_END+36 # checked against END below
    place(RELEASE,vs.RESULT_END,a.finish())
    # Two logical lanes per team: lead MAP[side], partner MAP[side+2].
    a=Asm(RELEASE_LOOP)
    a.mark("loop");a.load(36,"t5","t1",MAP);a.imm(11,"t6","t5",4)
    a.beq("t6","zero","next");a.words[-1]=i(40,"t2","t1",MAP) # delay: clear lane even if already empty
    # Set Start suppression only if it was actually held at defeat.
    a.shift(0,"t7","t5",1);a.op(33,"t7","t7","t0");a.imm(36,"t7","t7",PHYS+1)
    a.op(33,"t5","t5","t0");a.shift(2,"t7","t7",7)
    a.store(40,"zero","t5",ASSIGN);a.store(40,"t7","t5",PREV)
    a.mark("next");a.imm(9,"t4","t4",-1);a.bne("t4","zero","loop");a.words[-1]=i(9,"t1","t1",2)
    a.jump(RELEASE_END)
    place(RELEASE_LOOP,0x800102a0,a.finish())
    # The winning team keeps its lane maps and original tag parity. Pair
    # routing remains enabled only if the winning side has a partner.
    a=Asm(RELEASE_END);a.imm(14,"t6","a0",1);a.op(33,"t6","t0","t6");a.load(36,"t6","t6",MAP+2)
    a.imm(11,"t6","t6",4);a.store(41,"t6","t8",pp.PAIR_ACTIVE);a.shift(0,"t6","t6",1);a.store(41,"t6","t8",pp.PAIR_MODE)
    a.store(43,"zero","t0",NOTICE);assert a.pc==RELEASE_END+36;a.jump(NATIVE_TIMER)
    place(RELEASE_END,0x800225fc,a.finish())
    return bytes(b)

def patch_overlay(ovl):
    b=bytearray(ovl)
    assert b[vs.RESULT_OFF:vs.RESULT_OFF+8]==struct.pack("<II",jj(2,vs.RESULT),0)
    b[vs.RESULT_OFF:vs.RESULT_OFF+8]=struct.pack("<II",0x3c02800b,0x9442bfc0)
    assert hashlib.sha256(b).hexdigest()==vs.OVL_HASH
    assert b[TIMER_OFF:TIMER_OFF+8]==struct.pack("<II",jj(3,NATIVE_TIMER),0)
    b[TIMER_OFF:TIMER_OFF+4]=struct.pack("<I",jj(3,RELEASE))
    return bytes(b)

def apply(source,dest,guide=None):
    source,dest=Path(source),Path(dest);cue=dest.with_suffix(".cue")
    if source.resolve()==dest.resolve() or dest.exists() or cue.exists():raise ValueError("Choose a new output filename")
    if source.stat().st_size!=pp.SECTORS*pp.RAW_SECTOR:raise ValueError("Unexpected disc size")
    guide=Path(guide) if guide else Path(__file__).resolve().with_name("move-list-guide.html")
    with source.open("rb") as f:_,digest=pp.program_digest(f)
    with tempfile.TemporaryDirectory(prefix="ttt-v012-",dir=dest.parent) as td:
        base=source
        if digest!=V11:
            base=Path(td)/"base-v011.bin";v11.apply(source,base,guide)
        with base.open("rb") as f:
            exe,digest=pp.program_digest(f)
            if digest!=V11:raise ValueError("Unexpected v0.11 executable digest: "+digest)
            ext=pp.extract_data(f,settings.EXT_LBA,2*pp.DATA)
            if ext!=settings.build()[-1].ljust(2*pp.DATA,b"\0"):raise ValueError("Unexpected Options extension")
            ovl=pp.extract_data(f,pp.OVL_LBA,pp.OVL_SIZE)
            new=patch_exe(exe);patched=patch_overlay(ovl);changes=[]
            for prior,current,base_lba in [(exe,new,pp.EXE_LBA),(ovl,patched,pp.OVL_LBA)]:
                for k in range(0,len(prior),pp.DATA):
                    if prior[k:k+pp.DATA]==current[k:k+pp.DATA]:continue
                    lba=base_lba+k//pp.DATA;f.seek(lba*pp.RAW_SECTOR);raw=f.read(pp.RAW_SECTOR)
                    if raw[15]!=2 or raw[18]&0x20 or pp.update_sector(raw,raw[24:2072])!=raw:raise ValueError("Damaged sector")
                    changes.append((lba,pp.update_sector(raw,current[k:k+pp.DATA])))
        tmp=Path(td)/"output.bin"
        if base==source:shutil.copyfile(source,tmp)
        else:base.rename(tmp)
        with tmp.open("r+b") as f:
            for lba,raw in changes:f.seek(lba*pp.RAW_SECTOR);f.write(raw)
            f.flush()
            assert pp.extract_data(f,pp.EXE_LBA,pp.EXE_SIZE)==new
            assert pp.extract_data(f,pp.OVL_LBA,pp.OVL_SIZE)==patched
            assert pp.extract_data(f,settings.EXT_LBA,2*pp.DATA)==ext
            for lba,raw in changes:f.seek(lba*pp.RAW_SECTOR);assert f.read(pp.RAW_SECTOR)==raw
        tmp.rename(dest)
        cue.write_text(f'FILE "{dest.name}" BINARY\n  TRACK 01 MODE2/2352\n    INDEX 01 00:00:00\n',encoding="ascii")
    print(f"Created {dest.name}, {cue.name}. Changed {len(changes)} additional sectors; original unchanged.")

def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument("bin",type=Path);ap.add_argument("--output",type=Path);ap.add_argument("--guide",type=Path)
    args=ap.parse_args()
    try:apply(args.bin,args.output or args.bin.with_name("TTT-PS1-Practice-v0.12.bin"),args.guide)
    except Exception as e:print("Patch failed:",e,file=sys.stderr);return 1
    return 0
if __name__=="__main__":sys.exit(main())
