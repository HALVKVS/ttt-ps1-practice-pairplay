#!/usr/bin/env python3
"""v0.15: freeze both clocks and synchronize packed copies of overlays."""
import argparse,hashlib,shutil,struct,sys,tempfile
from pathlib import Path
import pairplay_patch as pp
import settings_patch as settings
import settings13
import timer_patch as timer
import reselect_patch as old
import practice_patch as practice
from pairplay_patch import Asm,jj,rr,i,exe_offset

V14="e2c54922c817f0ff5f006762bc96c964d29b4ee5"
EXE14="43815222a41b20175c22629599670600ffd65e2b"
OVL14=old.OVL13
ROUND_INIT=0x8002d5dc
INIT_HELPER=0x800102b8 # exact unused . += 0x20 linker gap
ROUND_TIMEOUT=0x80041d58
TIMEOUT_HELPER=timer.SELECT_DEC # former session-only selector decrement
FIGHT_TICKS=0x1b30 # exact native 99-second timer table value
SELECT_TICKS=0x960 # exact native selector initializer
# The on-disc loader redirects overlay reads into RANGE.BIN. Verify every
# packed copy, and update it as well as OVL.BIN. No other bytes are touched.
RANGE_LBA=4383
RANGE_SIZE=16334848
RANGES={
    (0,8980480,0,22264):"fa634a1095aa632009c652e6aff40b418acc3f795452331f722f561e91b37c1a",
    (1,9277440,0x5800,26228):"faef9ea56ac70124fec4283a0669da638eba9fed8e0cc91988c2d683d82acc37",
    (2,9330688,0xc000,17520):"a14c3c4777c63574ae8d8691d86553110745f45ae3a201bac12e0c05e1e28173",
    (4,10975232,0x17000,23048):"42d69dc2ec2ba99239c3a85587b41df75bc074d17673449306552e4a032fd4be",
}
def patch_exe(exe):
    assert hashlib.sha1(exe).hexdigest()==EXE14
    b=bytearray(exe)
    def words(addr,before,after):
        o=exe_offset(addr)
        assert struct.unpack_from("<"+"I"*len(before),b,o)==tuple(before),hex(addr)
        assert len(before)==len(after)
        struct.pack_into("<"+"I"*len(after),b,o,*after)
    def code(a,end,replace=False):
        new=a.finish();n=end-a.base
        assert len(new)<=n,(hex(a.base),len(new),n)
        o=exe_offset(a.base)
        if not replace:assert b[o:o+n]==bytes(n),hex(a.base)
        b[o:o+n]=new.ljust(n,b"\0")
    # The native initialization switch only accepts indices 0..4. Read
    # the authoritative settings byte each round, clamp 5 to native 4,
    # and store the safe index for later native scoring table lookups.
    a=Asm(INIT_HELPER);a.imm(36,"v0","t0",timer.TIME_CFG-0x80160000)
    a.lui("t0",0x800b);a.imm(11,"t1","v0",5);a.bne("t1","zero","store")
    a.li("v0",4);a.mark("store");a.ret()
    a.words[-1]=i(41,"v0","t0",-0x4030)
    code(a,INIT_HELPER+0x20)
    words(ROUND_INIT,[0x3c02800b,0x9442bfd0],[jj(3,INIT_HELPER),0x3c088016])
    # Native KO checks have already returned for either zero-health side.
    # Filter only the remaining timeout result. Preserve their return path.
    a=Asm(TIMEOUT_HELPER);a.lui("t0",0x8016)
    a.load(36,"t0","t0",timer.TIME_CFG-0x80160000)
    a.imm(14,"t0","t0",5);a.op(43,"t0","zero","t0")
    a.ret();a.words[-1]=rr(36,"v0","v0","t0")
    code(a,TIMEOUT_HELPER+0x1c,True)
    words(ROUND_TIMEOUT,[0,0x28420001],[jj(2,TIMEOUT_HELPER),0x28420001])
    # Always hold the 99-second timer, even after an unexpected stale zero.
    # Practice offsets the native decrement itself; leave its path alone.
    a=Asm(timer.FIGHT_DEC)
    a.imm(36,"t0","t0",timer.TIME_CFG-0x80160000)
    a.lui("t1",0x8002)
    a.imm(35,"t1","t1",practice.STATE-0x80020000)
    a.imm(14,"t0","t0",5);a.op(37,"t0","t0","t1")
    a.bne("t0","zero","store");a.words[-1]=i(9,"v1","v1",-1)
    a.li("v1",FIGHT_TICKS);a.mark("store");a.ret()
    a.words[-1]=i(43,"v1","a0",-0x4080)
    code(a,0x8001e84c,True)
    # Show native digits so the player can verify that 99 does not tick.
    words(timer.FIGHT_DRAW_CALL,[jj(3,timer.FIGHT_DRAW)],[jj(3,timer.DIGITS)])
    return bytes(b)

def patch_overlay(ovl):
    assert hashlib.sha256(ovl).hexdigest()==OVL14
    b=bytearray(ovl)
    def words(addr,before,after):
        o=timer.SELECT_OFF+addr-timer.OVL_BASE
        assert struct.unpack_from("<"+"I"*len(before),b,o)==tuple(before),hex(addr)
        struct.pack_into("<"+"I"*len(after),b,o,*after)
    # Phase 4 always holds the original 40-second starting pick value.
    # Continue through the original unaligned stores; no session flag.
    # Native end-of-selection transition countdown is separate, untouched.
    words(timer.SELECT_COUNT,[jj(3,timer.SELECT_DEC),0x3c088002],
          [i(9,"v1","zero",SELECT_TICKS),0])
    words(timer.SELECT_DRAW_CALL,[jj(3,timer.SELECT_DRAW)],[jj(3,timer.DIGITS)])
    return bytes(b)

def read_at(f,at,size):
    return pp.extract_data(f,at//pp.DATA,size+at%pp.DATA)[at%pp.DATA:]

def overlay_ranges(f):
    root=pp.extract_data(f,22,pp.DATA);p=0;loc=None
    while p<len(root) and root[p]:
        length=root[p]
        assert length>=34 and p+length<=len(root)
        if root[p+33:p+33+root[p+32]]==b"RANGE.BIN;1":
            loc=struct.unpack_from("<I",root,p+2)[0],struct.unpack_from("<I",root,p+10)[0]
        p+=length
    if loc!=(RANGE_LBA,RANGE_SIZE):raise ValueError("Unexpected RANGE.BIN location")
    head=pp.extract_data(f,RANGE_LBA,pp.DATA)
    if head[:4]!=b"RNG2":raise ValueError("Unexpected range file magic")
    n=struct.unpack_from("<I",head,4)[0];assert n==149
    found=[]
    for k,pos in enumerate(struct.unpack_from("<%dH"%n,head,8)):
        if not pos:continue
        assert pos*pp.DATA<RANGE_SIZE
        tab=pp.extract_data(f,RANGE_LBA+pos,pp.DATA)
        count=struct.unpack_from("<I",tab)[0];assert 0<count<=200
        at=(RANGE_LBA+pos+1)*pp.DATA
        for j in range(count):
            start=struct.unpack_from("<I",tab,4+j*4)[0]
            z=struct.unpack_from("<H",tab,804+j*2)[0]*4
            assert z>0 and at+z<=(RANGE_LBA*pp.DATA+RANGE_SIZE)
            if start>>28==0:found.append((k,at,start&0xfffffff,z))
            at+=z
    if set(found)!=set(RANGES) or len(found)!=len(RANGES):raise ValueError("Unexpected packed overlays")
    return found

def packed_pieces(f,ovl,new):
    for key in overlay_ranges(f):
        k,at,off,n=key
        before=read_at(f,at,n);after=new[off:off+n]
        if (hashlib.sha256(before).hexdigest()!=RANGES[key] and
            before!=ovl[off:off+n] and before!=after):
            raise ValueError("Unexpected packed overlay "+str(k))
        assert len(before)==len(after)==n
        yield at,before,after

def apply(source,dest,guide=None):
    source,dest=Path(source),Path(dest);cue=dest.with_suffix(".cue")
    if source.resolve()==dest.resolve() or dest.exists() or cue.exists():raise ValueError("Choose a new output filename")
    if source.stat().st_size!=pp.SECTORS*pp.RAW_SECTOR:raise ValueError("Unexpected disc size")
    guide=Path(guide) if guide else Path(__file__).resolve().with_name("move-list-guide.html")
    with source.open("rb") as f:_,digest=pp.program_digest(f)
    with tempfile.TemporaryDirectory(prefix="ttt-v015-",dir=dest.parent) as td:
        base=source
        if digest!=V14:
            base=Path(td)/"base-v014.bin";old.apply(source,base,guide)
        with base.open("rb") as f:
            exe,digest=pp.program_digest(f)
            if digest!=V14:raise ValueError("Unexpected v0.14 executable digest: "+digest)
            ext=pp.extract_data(f,settings.EXT_LBA,2*pp.DATA)
            if ext!=settings13.build()[-1].ljust(2*pp.DATA,b"\0"):raise ValueError("Unexpected Options extension")
            ovl=pp.extract_data(f,pp.OVL_LBA,pp.OVL_SIZE)
            if hashlib.sha256(ovl).hexdigest()!=OVL14:raise ValueError("Unexpected overlay")
            new=patch_exe(exe);patched=patch_overlay(ovl)
            regions=[(pp.EXE_LBA*pp.DATA,exe,new),(pp.OVL_LBA*pp.DATA,ovl,patched)]
            regions.extend(packed_pieces(f,ovl,patched))
            sectors={}
            # Preserve shared sector padding and all neighbouring data.
            for at,prior,current in regions:
                for k in range(0,len(prior)):
                    if prior[k]==current[k]:continue
                    lba,offset=divmod(at+k,pp.DATA)
                    if lba not in sectors:
                        f.seek(lba*pp.RAW_SECTOR);raw=f.read(pp.RAW_SECTOR)
                        if raw[15]!=2 or raw[18]&0x20 or pp.update_sector(raw,raw[24:2072])!=raw:
                            raise ValueError("Damaged sector "+str(lba))
                        sectors[lba]=(raw,bytearray(raw[24:2072]))
                    raw,data=sectors[lba]
                    assert data[offset]==prior[k]
                    data[offset]=current[k]
            changes=[(lba,pp.update_sector(raw,bytes(data))) for lba,(raw,data) in sorted(sectors.items())]
        tmp=Path(td)/"output.bin"
        if base==source:shutil.copyfile(source,tmp)
        else:base.rename(tmp)
        with tmp.open("r+b") as f:
            for lba,raw in changes:f.seek(lba*pp.RAW_SECTOR);f.write(raw)
            f.flush()
            assert pp.extract_data(f,pp.EXE_LBA,pp.EXE_SIZE)==new
            assert pp.extract_data(f,pp.OVL_LBA,pp.OVL_SIZE)==patched
            for k,at,off,n in overlay_ranges(f):assert read_at(f,at,n)==patched[off:off+n]
            assert pp.extract_data(f,settings.EXT_LBA,2*pp.DATA)==ext
            for lba,raw in changes:f.seek(lba*pp.RAW_SECTOR);assert f.read(pp.RAW_SECTOR)==raw
        tmp.rename(dest)
        cue.write_text(f'FILE "{dest.name}" BINARY\n  TRACK 01 MODE2/2352\n    INDEX 01 00:00:00\n',encoding="ascii")
        print(f"Created {dest.name}, {cue.name}. Changed {len(changes)} additional sectors; original unchanged.")

def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument("bin",type=Path);ap.add_argument("--output",type=Path);ap.add_argument("--guide",type=Path)
    args=ap.parse_args()
    try:apply(args.bin,args.output or args.bin.with_name("TTT-PS1-Practice-v0.15.bin"),args.guide)
    except Exception as e:print("Patch failed:",e,file=sys.stderr);return 1
    return 0
if __name__=="__main__":sys.exit(main())
