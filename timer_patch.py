#!/usr/bin/env python3
"""v0.13: one round count, selectable unlimited fight time, untimed Arcade selection."""
import sys,struct,hashlib,shutil,tempfile,argparse
from pathlib import Path
import pairplay_patch as pp
import practice_patch as practice
import settings_patch as settings
import settings13 as new_settings
import winner_patch as old
import join_patch as join
from pairplay_patch import Asm,jj,exe_offset,i,rr
V12="457a2bf741cb1ef2e8bcb8fd1814c77c79fb9cb6"
EXE12="be4fe9635ef8da63e5b4530c00371e439d6e7d29"
OVL12="1c092d0e4da36901a55c0d1e72c25081c5d1b220d31c7ef5747c2a93031711fa"
# All code lives in checked, previously reserved linker gaps. Each
# reservation preserves the preceding routine's return/jump delay slot.
CLAMP=0x8001edc8
LABEL=0x8001ede4
SELECT_DEC=0x80028f9c
FIGHT_DEC=0x8001e820
SELECT_DRAW=0x8001fbd0
DRAW_COMMON=SELECT_DRAW+12
FIGHT_DRAW=0x80025ff0
FIGHT_DRAW_TAIL=0x80010720
TIME_ENTRY=0x80094f84
TIME_CFG=settings.CONFIG+5
TIME_NATIVE=0x800abfd0
DIGITS=0x8007a74c
BOOT_CLAMP=0x8002d138
SERVICE_CLAMP=0x801f8b4c
SELECT_COUNT=0x801fcffc
SELECT_DRAW_CALL=0x801fc218
FIGHT_COUNT=0x800405cc
FIGHT_DRAW_CALL=0x80040eac
SESSION_ADDR=join.STATE+join.SESSION
SELECT_OFF=0x17000
OVL_BASE=0x801f7770

def patch_exe(exe):
    assert hashlib.sha1(exe).hexdigest()==EXE12
    b=bytearray(exe)
    def write(addr,before,after):
        o=exe_offset(addr);assert b[o:o+len(before)]==before,(hex(addr),b[o:o+len(before)].hex(),before.hex())
        assert len(before)==len(after);b[o:o+len(after)]=after
    def words(addr,before,after):
        write(addr,struct.pack("<"+"I"*len(before),*before),struct.pack("<"+"I"*len(after),*after))
    def place(a,end):
        code=a.finish();assert a.base+len(code)<=end,(hex(a.base),len(code),end-a.base)
        write(a.base,bytes(len(code)),code)
    # Native option descriptor has 16 label pointer slots, five in use.
    # Keep the original code (5) in the card-backed config, but clamp the
    # runtime score-table index to 4, the longest native round duration.
    write(TIME_ENTRY+5,b"\x04",b"\x05")
    words(TIME_ENTRY+32,[0],[LABEL])
    write(LABEL,bytes(9),b"INFINITE\0")
    a=Asm(CLAMP)
    a.lui("v1",0x800b) # load-delay instruction after caller's lbu
    a.imm(11,"t0","a0",5);a.bne("t0","zero","store")
    a.li("a0",4);a.mark("store");a.ret();a.words[-1]=i(41,"a0","v1",-0x4030)
    place(a,LABEL)
    words(BOOT_CLAMP,[0x90440038,0x3c03800b,0xa464bfd0],[jj(3,CLAMP),0x90440038,0])
    # Update the legacy stored VS count along with both native round counts.
    words(0x8002d0f8,[0x90440035],[i(40,"a0","v0",0x35)])
    # Scene 5: only the interactive pick timer. Do not touch the post-pick
    # automatic transition countdown, the native join path or CPU picks.
    a=Asm(SELECT_DEC)
    a.imm(35,"t0","t0",SESSION_ADDR-0x80020000)
    a.op(42,"t1","zero","v1") # load delay, positive clock check
    a.imm(11,"t0","t0",1);a.op(36,"t1","t1","t0")
    a.ret();a.words[-1]=rr(35,"v1","v1","t1")
    place(a,0x80028fb8)
    # Fight phase: the native KO check has already returned false here.
    # Practice already offsets the original decrement; keep that behavior.
    a=Asm(FIGHT_DEC)
    a.imm(36,"t0","t0",TIME_CFG-0x80160000)
    a.lui("t1",0x8002)
    a.imm(35,"t1","t1",practice.STATE-0x80020000)
    a.imm(14,"t0","t0",5)
    a.op(37,"t0","t0","t1")
    # Preserve native elapsed-time calculations through the first 99 s;
    # only floor the underlying clock at one tick for untimed fights.
    # The native round-end test has already excluded an expired clock.
    a.imm(9,"t1","v1",-1);a.op(37,"t0","t0","t1");a.op(43,"t0","zero","t0")
    a.op(35,"v1","v1","t0");a.ret();a.words[-1]=i(43,"v1","a0",-0x4080)
    place(a,0x8001e84c)
    words(FIGHT_COUNT,[0x2463ffff,0xac83bf80],[jj(3,FIGHT_DEC),0x3c088016])
    # Hide unused countdowns, rather than rendering fixed '99' or '39'.
    # Preserve native digits when finite. No new VRAM/text primitives.
    a=Asm(SELECT_DRAW);a.lui("t0",0x8002);a.load(35,"t0","t0",SESSION_ADDR-0x80020000)
    assert a.pc==DRAW_COMMON
    a.bne("t0","zero","ret");a.jump(DIGITS);a.mark("ret");a.ret()
    place(a,0x8001fbf4)
    a=Asm(FIGHT_DRAW);a.lui("t0",0x8016);a.imm(36,"t0","t0",TIME_CFG-0x80160000);a.jump(FIGHT_DRAW_TAIL)
    place(a,0x80026000)
    a=Asm(FIGHT_DRAW_TAIL);a.imm(14,"t0","t0",5);a.imm(11,"t0","t0",1);a.jump(DRAW_COMMON)
    place(a,0x80010730)
    words(FIGHT_DRAW_CALL,[jj(3,DIGITS)],[jj(3,FIGHT_DRAW)])
    return bytes(b)

def patch_overlay(ovl):
    assert hashlib.sha256(ovl).hexdigest()==OVL12
    b=bytearray(ovl)
    def words(addr,before,after,off=0):
        o=off+addr-OVL_BASE;assert struct.unpack_from("<"+"I"*len(before),b,o)==tuple(before),hex(addr)
        assert len(before)==len(after)
        struct.pack_into("<"+"I"*len(after),b,o,*after)
    # settings_apply is a leaf; preserve its original return in t9.
    words(SERVICE_CLAMP,[0x90440038,0x3c03800b,0xa464bfd0],[rr(37,"t9","ra","zero"),jj(3,CLAMP),0x90440038])
    words(0x801f8bd0,[0x03e00008],[0x03200008]) # jr t9
    words(0x801f8b10,[0x90440035],[i(40,"a0","v0",0x35)])
    words(SELECT_COUNT,[0x18600003,0x2463ffff],[jj(3,SELECT_DEC),0x3c088002],SELECT_OFF)
    words(SELECT_DRAW_CALL,[jj(3,DIGITS)],[jj(3,SELECT_DRAW)],SELECT_OFF)
    return bytes(b)

def apply(source,dest,guide=None):
    source,dest=Path(source),Path(dest);cue=dest.with_suffix(".cue")
    if source.resolve()==dest.resolve() or dest.exists() or cue.exists():raise ValueError("Choose a new output filename")
    if source.stat().st_size!=pp.SECTORS*pp.RAW_SECTOR:raise ValueError("Unexpected disc size")
    guide=Path(guide) if guide else Path(__file__).resolve().with_name("move-list-guide.html")
    with source.open("rb") as f:_,digest=pp.program_digest(f)
    with tempfile.TemporaryDirectory(prefix="ttt-v013-",dir=dest.parent) as td:
        base=source
        if digest!=V12:
            base=Path(td)/"base-v012.bin";old.apply(source,base,guide)
        with base.open("rb") as f:
            exe,digest=pp.program_digest(f)
            if digest!=V12:raise ValueError("Unexpected v0.12 executable digest: "+digest)
            ext=pp.extract_data(f,settings.EXT_LBA,2*pp.DATA)
            if ext!=settings.build()[-1].ljust(2*pp.DATA,b"\0"):raise ValueError("Unexpected Options extension")
            ovl=pp.extract_data(f,pp.OVL_LBA,pp.OVL_SIZE)
            new=patch_exe(exe);patched=patch_overlay(ovl)
            new_ext=new_settings.build()[-1].ljust(2*pp.DATA,b"\0");changes=[]
            for prior,current,base_lba in [(exe,new,pp.EXE_LBA),(ovl,patched,pp.OVL_LBA),(ext,new_ext,settings.EXT_LBA)]:
                for k in range(0,len(prior),pp.DATA):
                    if prior[k:k+pp.DATA]==current[k:k+pp.DATA]:continue
                    lba=base_lba+k//pp.DATA;f.seek(lba*pp.RAW_SECTOR);raw=f.read(pp.RAW_SECTOR)
                    if raw[15]!=2 or raw[18]&0x20 or pp.update_sector(raw,raw[24:2072])!=raw:raise ValueError("Damaged sector")
                    # Final partial executable/overlay sector may contain
                    # unrelated trailing padding; preserve unmodified bytes.
                    data=current[k:k+pp.DATA].ljust(pp.DATA,b"\0")
                    if len(current[k:k+pp.DATA])<pp.DATA:
                        n=len(current[k:k+pp.DATA]);data=data[:n]+raw[24+n:2072]
                    changes.append((lba,pp.update_sector(raw,data)))
        tmp=Path(td)/"output.bin"
        if base==source:shutil.copyfile(source,tmp)
        else:base.rename(tmp)
        with tmp.open("r+b") as f:
            for lba,raw in changes:f.seek(lba*pp.RAW_SECTOR);f.write(raw)
            f.flush()
            assert pp.extract_data(f,pp.EXE_LBA,pp.EXE_SIZE)==new
            assert pp.extract_data(f,pp.OVL_LBA,pp.OVL_SIZE)==patched
            assert pp.extract_data(f,settings.EXT_LBA,2*pp.DATA)==new_ext
            for lba,raw in changes:f.seek(lba*pp.RAW_SECTOR);assert f.read(pp.RAW_SECTOR)==raw
        tmp.rename(dest)
        cue.write_text(f'FILE "{dest.name}" BINARY\n  TRACK 01 MODE2/2352\n    INDEX 01 00:00:00\n',encoding="ascii")
        print(f"Created {dest.name}, {cue.name}. Changed {len(changes)} additional sectors; original unchanged.")

def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument("bin",type=Path);ap.add_argument("--output",type=Path);ap.add_argument("--guide",type=Path)
    args=ap.parse_args()
    try:apply(args.bin,args.output or args.bin.with_name("TTT-PS1-Practice-v0.13.bin"),args.guide)
    except Exception as e:print("Patch failed:",e,file=sys.stderr);return 1
    return 0
if __name__=="__main__":sys.exit(main())
