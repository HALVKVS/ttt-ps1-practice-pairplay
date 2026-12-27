#!/usr/bin/env python3
"""v0.16: open the existing named command list while Arcade is paused."""
import argparse,hashlib,shutil,struct,sys,tempfile
from pathlib import Path
import pairplay_patch as pp
import practice_patch as practice
import clock_patch as old
import settings_patch as settings
import settings13
from pairplay_patch import Asm,jj,rr,i,exe_offset

V15="83d09aa2c4111a6aad4562821798ea0a25eac9d9"
EXE15="e139993280e7be4aecbbb8a68f3cd9426e2bbcef"
OVL15="e60bcf18785478054ebc933ec434d929ce9a485c4eb723b848a5a059717ae5af"
PORT_PAUSE=0x8009127c
PAUSE_SET_HOOK=0x80091258
RESET=0x8001fbd0 # retired v0.13 timer-draw helper, unused in v0.15
DISPATCH=0x80025864 # replaces previous practice-only pause dispatcher
DRAW=0x80025890
DISPATCH_CALL=0x800258c4
PRACTICE_BRANCH=0x800258cc
ARCADE=0x80091354 # replaced original native pause drawing body
ARCADE_END=0x800913f4 # native shared return branch is preserved
OPEN_LABEL=0x80025ff0 # retired v0.13 fight-timer draw helper
LIST_DRAW=0x80025a84
PANEL=0x80025cfc
TEXT=0x80025dc4
PAUSED=0x801f5bac
PLAYERS=(0x800fc848,0x800fe2a8) # native players[0] and [1], stride 0x1a60
CACHE_KEY=pp.H8+0x2400 # card.c temporary card_data buffer, title-only
CACHE_BUFFER=CACHE_KEY+4
NATIVE_STRINGS=[0x800abc00,OPEN_LABEL,0x800abc08,0x800abc1c]
# Font 0, the existing bounded glyph/quad renderer, the real named-move
# page data, and its 512-byte cache are shared with Practice. No extra
# texture atlas, controller routing or fight state is added. The page cache
# moves to the existing title-only card scratch buffer during pauses.

def patch_exe(exe):
    assert hashlib.sha1(exe).hexdigest()==EXE15
    b=bytearray(exe)
    def words(addr,before,after):
        o=exe_offset(addr)
        assert struct.unpack_from("<"+"I"*len(before),b,o)==tuple(before),hex(addr)
        assert len(before)==len(after)
        struct.pack_into("<"+"I"*len(after),b,o,*after)
    def place(addr,end,data):
        assert addr+len(data)<=end,(hex(addr),len(data),end-addr)
        b[exe_offset(addr):exe_offset(end)]=data.ljust(end-addr,b"\0")
    # Only the native pause drawing entry is changed; Start resume,
    # Select leave, pause music and demo/round locks still run natively.
    words(0x8009134c,[jj(2,DISPATCH)],[jj(2,DRAW)])
    # Common frame prologue saves exactly the same registers as Practice.
    # For Practice retrieve original VIEW and resume its existing branch.
    # For Arcade select the native pausing side's pressed-button word.
    words(DISPATCH_CALL,[0x8e890010,0],[jj(2,DISPATCH),i(35,"t1","s4",practice.MODE)])
    a=Asm(DISPATCH);a.imm(35,"t0","s4",practice.VIEW)
    a.bne("t1","zero","training");a.words[-1]=i(15,"t2","zero",0x801f)
    a.imm(36,"t2","t2",0x5bac);a.lui("t3",0x800b)
    a.shift(0,"t2","t2",2);a.op(33,"t3","t3","t2")
    a.jump(ARCADE);a.words[-1]=i(35,"s3","t3",-0x4024)
    a.mark("training");a.jump(PRACTICE_BRANCH);a.words[-1]=rr(37,"t1","t0","zero")
    place(DISPATCH,DRAW,a.finish())
    # In every new pause session start at the main pause menu. The native
    # pause_set stores port_paused first in the jump delay slot, and its
    # music/return sequence is otherwise kept intact.
    words(PAUSE_SET_HOOK,[0xa0505bac,0x3c02801f],[jj(2,RESET),0xa0505bac])
    a=Asm(RESET);a.addr("t0",practice.STATE)
    a.store(43,"zero","t0",practice.VIEW);a.store(43,"zero","t0",practice.PAGE)
    a.lui("t0",0x8017);a.store(43,"zero","t0",CACHE_KEY-0x80170000)
    a.jump(0x80091260);a.words[-1]=i(15,"v0","zero",0x801f)
    place(RESET,0x8001fbf4,a.finish())
    place(OPEN_LABEL,0x80026000,b"X COMMAND LIST\0")
    # v0.9+ reused the old 516-byte page cache for JOIN executable
    # instructions. Reading a page there overwrote code. Reuse the
    # port's documented card_data (h8_ram+0x2400, 1408 bytes), which
    # is unused in fights and fully rebuilt before any card write/read.
    # Invalidate the cache on every pause_set transition, so no card
    # scratch contents are ever mistaken for a cached command page.
    assert CACHE_BUFFER+practice.RECORD<=pp.H8+0x2400+1408
    for addr,reg,prior,target in [
        (0x80025b50,"t0",0x80026120,CACHE_KEY),
        (0x80025b90,"a2",0x80026124,CACHE_BUFFER),
        (0x80025ba0,"t0",0x80026120,CACHE_KEY),
        (0x80025bc8,"a0",0x80026124,CACHE_BUFFER),
        (0x80025be4,"s0",0x8002614c,CACHE_BUFFER+practice.STRING),
    ]:
        words(addr,[i(15,reg,"zero",prior>>16),i(13,reg,reg,prior&65535)],
              [i(15,reg,"zero",target>>16),i(13,reg,reg,target&65535)])
    # Arcade: bind the existing viewer's P0 pointer to the actively
    # controlled fighter on the pausing side. The native tag swap
    # updates the real player structure, so changing fighters in battle
    # and pausing again automatically displays the new style.
    a=Asm(ARCADE)
    a.imm(12,"t2","t2",4);a.lui("t3",0x8010)
    a.beq("t2","zero","pointer");a.words[-1]=i(9,"t3","t3",-0x1d58)
    a.imm(9,"t3","t3",-0x1a60)
    a.mark("pointer");a.store(43,"t3","s4",practice.P0)
    # The load to s3 in the dispatch jump delay has now settled.
    a.beq("t0","zero","root");a.words[-1]=i(12,"t1","s3",0x20)
    a.beq("t1","zero","list")
    a.go("main");a.words[-1]=i(43,"zero","s4",practice.VIEW)
    a.mark("root");a.imm(12,"t1","s3",0x40);a.beq("t1","zero","main")
    a.li("t1",1);a.store(43,"t1","s4",practice.VIEW)
    a.store(43,"zero","s4",practice.PAGE)
    a.mark("list");a.jump(LIST_DRAW)
    # Existing practice text helper, identical packet cap. Table-driven
    # rows fit in the original pause drawing space; old native strings
    # remain in their original locations.
    a.mark("main")
    table_pos=len(a.words)
    a.addr("s0",0);a.li("s1",92);a.li("s2",4)
    a.mark("row");a.imm(35,"a0","s0",0);a.li("a1",64);a.move("a2","s1")
    a.jump(TEXT,True);a.words[-1]=i(9,"a3","zero",6)
    a.imm(9,"s0","s0",4);a.imm(9,"s2","s2",-1)
    a.bne("s2","zero","row");a.words[-1]=i(9,"s1","s1",64)
    a.jump(PANEL)
    table_addr=a.pc
    a.words[table_pos]=i(15,"s0","zero",table_addr>>16)
    a.words[table_pos+1]=i(13,"s0","s0",table_addr&65535)
    for ptr in NATIVE_STRINGS:a.emit(ptr)
    place(ARCADE,ARCADE_END,a.finish())
    return bytes(b)

def apply(source,dest,guide=None):
    source,dest=Path(source),Path(dest);cue=dest.with_suffix(".cue")
    if source.resolve()==dest.resolve() or dest.exists() or cue.exists():raise ValueError("Choose a new output filename")
    if source.stat().st_size!=pp.SECTORS*pp.RAW_SECTOR:raise ValueError("Unexpected disc size")
    guide=Path(guide) if guide else Path(__file__).resolve().with_name("move-list-guide.html")
    with source.open("rb") as f:_,digest=pp.program_digest(f)
    with tempfile.TemporaryDirectory(prefix="ttt-v016-",dir=dest.parent) as td:
        base=source
        if digest!=V15:
            base=Path(td)/"base-v015.bin";old.apply(source,base,guide)
        with base.open("rb") as f:
            exe,digest=pp.program_digest(f)
            if digest!=V15:raise ValueError("Unexpected v0.15 program digest: "+digest)
            ovl=pp.extract_data(f,pp.OVL_LBA,pp.OVL_SIZE)
            assert hashlib.sha256(ovl).hexdigest()==OVL15
            for _,at,off,n in old.overlay_ranges(f):
                if old.read_at(f,at,n)!=ovl[off:off+n]:raise ValueError("Stale packed overlay; use the original disc")
            ext=pp.extract_data(f,settings.EXT_LBA,2*pp.DATA)
            assert ext==settings13.build()[-1].ljust(2*pp.DATA,b"\0")
            new=patch_exe(exe);changes=[]
            for k in range(0,len(exe),pp.DATA):
                before=exe[k:k+pp.DATA];after=new[k:k+pp.DATA]
                if before==after:continue
                lba=pp.EXE_LBA+k//pp.DATA;f.seek(lba*pp.RAW_SECTOR);raw=f.read(pp.RAW_SECTOR)
                if raw[15]!=2 or raw[18]&0x20 or pp.update_sector(raw,raw[24:2072])!=raw:raise ValueError("Damaged sector")
                data=after+raw[24+len(after):2072]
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
    try:apply(args.bin,args.output or args.bin.with_name("TTT-PS1-Practice-v0.16.bin"),args.guide)
    except Exception as e:print("Patch failed:",e,file=sys.stderr);return 1
    return 0
if __name__=="__main__":sys.exit(main())
