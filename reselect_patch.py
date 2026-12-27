#!/usr/bin/env python3
"""v0.14: both teams can choose new fighters after a new Arcade challenge."""
import argparse,hashlib,shutil,struct,sys,tempfile
from pathlib import Path
import pairplay_patch as pp
import settings_patch as settings
import settings13
import timer_patch as old
import join_patch as join
import challenge_patch as challenge
from pairplay_patch import Asm,jj,rr,i,exe_offset

V13="30c3a5accfd7389c02b5d51ebe2fdcd4cfc03ac0"
EXE13="e65976c03376d7a68eeaa7a5d3ef24137b5d173d"
OVL13="e4bef9c9f89310bf89b86c56642739944a0eced28f263cf88dd982173407a082"
# The native states 13/14 evaluate game_mode.unk_03 at accepted challenge
# completion. The original branch clears both sel_chosen flags iff true.
CHECK_CALL=0x80050874
CHECK=0x80026320 # checked unused tail of JOIN's linker reservation
SYNC_CALL=0x80025f30 # bridge, before the existing PENDING check / join scan
SYNC=0x80028328 # config/ttt.ld: . += 0x40 after stage_vram_anim_update jump table
SYNC_END=0x80028368
SESSION=join.STATE+join.SESSION
CHOSEN=0x800ac000

def patch_exe(exe):
    assert hashlib.sha1(exe).hexdigest()==EXE13
    b=bytearray(exe)
    def words(addr,before,after):
        o=exe_offset(addr)
        assert struct.unpack_from("<"+"I"*len(before),b,o)==tuple(before),hex(addr)
        assert len(before)==len(after)
        struct.pack_into("<"+"I"*len(after),b,o,*after)
    def place(a,end):
        code=a.finish();assert a.base+len(code)<=end,(hex(a.base),len(code),end-a.base)
        o=exe_offset(a.base);assert b[o:o+len(code)]==bytes(len(code)),hex(a.base)
        b[o:o+len(code)]=code
    # OR the existing native option with the Arcade session flag. The
    # branch and its original delay slot remain intact. Outside our Arcade
    # session this preserves the original Service CHANGE AT VS behavior.
    # a0/s0 and winner/ladder/controller data are untouched.
    a=Asm(CHECK);a.lui("t0",0x8002)
    a.imm(35,"t0","t0",SESSION-0x80020000)
    a.ret();a.words[-1]=rr(37,"v0","v0","t0")
    place(a,0x80026330)
    words(CHECK_CALL,[0x92020003,0],[jj(3,CHECK),0x92020003])
    # The native input reader uses char_select.cur to select a physical
    # teammate's input lane. During fresh picks, use the real current pick
    # index, not the last fight's tag parity. In particular the second
    # player now receives the cursor after the first fighter is confirmed,
    # and pick undo routes back to the correct owner. Neither offsets nor
    # physical assignment maps are changed. Only run inside the custom
    # bridge on interactive character selection (scene 5, phase 4).
    a=Asm(SYNC)
    a.beq("s2","zero","tail");a.words[-1]=i(15,"t0","zero",0x800b)
    a.imm(37,"t1","t0",join.PHASE-0x800b0000)
    a.li("t2",4);a.bne("t1","t2","tail");a.words[-1]=i(15,"t3","zero",0x8014)
    a.imm(9,"t3","t3",join.CHAR_SELECT-0x80140000)
    a.imm(35,"t1","t3",0x78);a.imm(35,"t2","t3",0x7c)
    a.imm(12,"t1","t1",1);a.imm(12,"t2","t2",1)
    a.store(43,"t1","t3",0x20);a.store(43,"t2","t3",0x24)
    a.mark("tail");a.jump(challenge.PENDING)
    place(a,SYNC_END)
    words(SYNC_CALL,[jj(3,challenge.PENDING)],[jj(3,SYNC)])
    return bytes(b)

def apply(source,dest,guide=None):
    source,dest=Path(source),Path(dest);cue=dest.with_suffix(".cue")
    if source.resolve()==dest.resolve() or dest.exists() or cue.exists():raise ValueError("Choose a new output filename")
    if source.stat().st_size!=pp.SECTORS*pp.RAW_SECTOR:raise ValueError("Unexpected disc size")
    guide=Path(guide) if guide else Path(__file__).resolve().with_name("move-list-guide.html")
    with source.open("rb") as f:_,digest=pp.program_digest(f)
    with tempfile.TemporaryDirectory(prefix="ttt-v014-",dir=dest.parent) as td:
        base=source
        if digest!=V13:
            base=Path(td)/"base-v013.bin";old.apply(source,base,guide)
        with base.open("rb") as f:
            exe,digest=pp.program_digest(f)
            if digest!=V13:raise ValueError("Unexpected v0.13 executable digest: "+digest)
            ext=pp.extract_data(f,settings.EXT_LBA,2*pp.DATA)
            if ext!=settings13.build()[-1].ljust(2*pp.DATA,b"\0"):raise ValueError("Unexpected Options extension")
            ovl=pp.extract_data(f,pp.OVL_LBA,pp.OVL_SIZE)
            if hashlib.sha256(ovl).hexdigest()!=OVL13:raise ValueError("Unexpected overlay")
            new=patch_exe(exe);changes=[]
            for k in range(0,len(exe),pp.DATA):
                if exe[k:k+pp.DATA]==new[k:k+pp.DATA]:continue
                lba=pp.EXE_LBA+k//pp.DATA;f.seek(lba*pp.RAW_SECTOR);raw=f.read(pp.RAW_SECTOR)
                if raw[15]!=2 or raw[18]&0x20 or pp.update_sector(raw,raw[24:2072])!=raw:raise ValueError("Damaged sector")
                data=new[k:k+pp.DATA]
                if len(data)<pp.DATA:data+=raw[24+len(data):2072]
                changes.append((lba,pp.update_sector(raw,data)))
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
    try:apply(args.bin,args.output or args.bin.with_name("TTT-PS1-Practice-v0.14.bin"),args.guide)
    except Exception as e:print("Patch failed:",e,file=sys.stderr);return 1
    return 0
if __name__=="__main__":sys.exit(main())
