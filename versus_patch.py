#!/usr/bin/env python3
"""TTT-PS1 1.0.0 v0.8: separate local 2-player Versus, retaining v0.7."""
import hashlib, struct, sys
from pathlib import Path
import pairplay_patch as pp
import practice_patch as practice
import mode_menu6 as menu
import settings_patch as settings
from pairplay_patch import Asm,jj,exe_offset

V70 = "b8027485f09cfe20b396738f178d330e01f189b8"
OVL_HASH = "c99b41fc0d6c572cd8d66279171873d8f720d63021e7472dd36e623c60969fd3"
DISPATCH, DISPATCH_END=0x8001ed74,0x8001edf4
FLAG, RESULT, RESULT_END=0x80026694,0x80026698,0x800266d8
FREE_PLAY=0x800ac2d4
# Match overlay's event-mode check, after the native VS result is recorded.
RESULT_SITE=0x801f8400
RESULT_OFF=0xc000+RESULT_SITE-0x801f7770
EVENT_MODE=0x800abfc0
VERSUS_ROW=4
OPTIONS_ROW=5

def patch_exe(exe):
    b=bytearray(exe)
    _,_,l=menu.build_code()
    def write(addr,before,after):
        assert len(before)==len(after)
        off=exe_offset(addr)
        if b[off:off+len(before)]!=before:raise ValueError(f"Unexpected v0.7 bytes at {addr:08x}")
        b[off:off+len(after)]=after
    def word(addr,before,after):write(addr,struct.pack("<I",before),struct.pack("<I",after))
    word(0x800263e8,0x24110004,0x24110005)
    word(0x800263ec,0x24080005,0x24080006)
    word(0x80026430,0x24080004,0x24080005)
    word(0x80026574,0x24080005,0x24080006)
    rows=l["rows"]; label=rows+24; notice=label+len(b"VERSUS 2P\0")
    data=struct.pack("<6I",l["arc"],l["coop"],l["four"],l["prac"],label,l["options"])+b"VERSUS 2P\0CHECK FREE PLAY OR COINS\0"
    old=struct.pack("<5I",*(l[k] for k in ("arc","coop","four","prac","options")))
    assert rows+len(data)<=practice.EXTRA_END
    write(rows,old.ljust(len(data),b"\0"),data)
    word(0x80026594,0x34848f11,0x34840000|(notice&65535))
    # Keep all existing mode, options, and controller editor branch targets.
    # The new detour returns to the original instruction after credit_use
    # for the existing modes, and reuses the original launch path for VS.
    a=Asm(DISPATCH)
    a.addr("t1",FLAG);a.store(43,"zero","t1",0)
    a.li("t0",VERSUS_ROW);a.bne("s1","t0","native")
    a.addr("t0",FREE_PLAY);a.load(37,"t0","t0",0)
    a.beq("t0","zero","denied")
    a.li("t0",1);a.store(43,"t0","t1",0)
    a.addr("s3",pp.GAME_BASE)
    a.store(41,"zero","s3",pp.PAIR_MODE);a.store(41,"zero","s3",pp.PAIR_ACTIVE)
    a.li("s2",3);a.jump(l["launch"])
    a.mark("denied");a.jump(0x80026460)
    a.mark("native");a.move("a0","zero");a.jump(menu.CREDIT,True);a.jump(l["play"]+12)
    code=a.finish();assert DISPATCH+len(code)<=DISPATCH_END
    write(DISPATCH,bytes(len(code)),code)
    write(l["play"],struct.pack("<II",0x00002025,jj(3,menu.CREDIT)),struct.pack("<II",jj(2,DISPATCH),0))
    # A local-only flag selects the original event match-end branch once.
    # No changes to the saved Event Mode option or native Arcade result flow.
    h=Asm(RESULT);h.addr("t0",EVENT_MODE);h.load(37,"v0","t0",0)
    h.addr("t0",FLAG);h.load(35,"t1","t0",0);h.store(43,"zero","t0",0)
    h.op(37,"v0","v0","t1");h.jump(RESULT_SITE+8)
    code=h.finish();assert RESULT+len(code)<=RESULT_END
    write(FLAG,bytes(4+len(code)),bytes(4)+code)
    return bytes(b)

def patch_overlay(ovl):
    if hashlib.sha256(ovl).hexdigest()!=OVL_HASH:raise ValueError("Unexpected original match overlay")
    b=bytearray(ovl)
    assert b[RESULT_OFF:RESULT_OFF+8]==struct.pack("<II",0x3c02800b,0x9442bfc0)
    b[RESULT_OFF:RESULT_OFF+8]=struct.pack("<II",jj(2,RESULT),0)
    return bytes(b)

def main():
    import argparse,shutil
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument("bin",type=Path);ap.add_argument("--output",type=Path);ap.add_argument("--guide",type=Path)
    args=ap.parse_args()
    source=args.bin;dest=args.output or source.with_name("TTT-PS1-Practice-v0.8.bin");cue=dest.with_suffix(".cue")
    guide=args.guide or Path(__file__).resolve().with_name("move-list-guide.html")
    try:
        if source.resolve()==dest.resolve() or dest.exists() or cue.exists():raise ValueError("Choose a new output filename")
        if source.stat().st_size!=pp.SECTORS*pp.RAW_SECTOR:raise ValueError("Unexpected disc size")
        with source.open("rb") as f:_,digest=pp.program_digest(f)
        # Build earlier discs with the same verified v0.7 patcher and bundled guide.
        # Temporary intermediate is isolated and automatically removed.
        import tempfile
        with tempfile.TemporaryDirectory(prefix="ttt-v08-",dir=dest.parent) as td:
            base=source
            if digest!=V70:
                base=Path(td)/"base-v07.bin"
                settings.apply(source,base,guide)
            with base.open("rb") as f:
                exe,digest=pp.program_digest(f)
                if digest!=V70:raise ValueError("Unexpected v0.7 executable digest: "+digest)
                ovl=pp.extract_data(f,pp.OVL_LBA,pp.OVL_SIZE)
                ext=pp.extract_data(f,settings.EXT_LBA,2*pp.DATA)
                expected=settings.build()[-1].ljust(2*pp.DATA,b"\0")
                if ext!=expected:raise ValueError("Unexpected v0.7 Options extension")
                new=patch_exe(exe);patched=patch_overlay(ovl)
                changes=[]
                def add(lba,payload):
                    f.seek(lba*pp.RAW_SECTOR);raw=f.read(pp.RAW_SECTOR)
                    if raw[15]!=2 or raw[18]&0x20 or pp.update_sector(raw,raw[24:2072])!=raw:raise ValueError("Damaged sector")
                    changes.append((lba,pp.update_sector(raw,payload)))
                for old,newdata,lba in [(exe,new,pp.EXE_LBA),(ovl,patched,pp.OVL_LBA)]:
                    for k in range(0,len(old),pp.DATA):
                        if old[k:k+pp.DATA]!=newdata[k:k+pp.DATA]:add(lba+k//pp.DATA,newdata[k:k+pp.DATA])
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
    except (OSError,ValueError,AssertionError,struct.error) as e:
        print("Patch failed:",e,file=sys.stderr);return 1
    return 0
if __name__=="__main__":sys.exit(main())
