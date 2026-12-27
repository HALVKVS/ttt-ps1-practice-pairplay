#!/usr/bin/env python3
"""Version-specific, reversible TTT-PS1 1.0.0 Pair Play patch.
No game files are included. Input: original generated BIN, MODE2/2352.
"""
import argparse
import hashlib
import shutil
import struct
import sys
from pathlib import Path

# Exact program build verified against installer/data/program.patch.
ORIGINAL_SHA1 = "48ad4d8403d0aeb09ba013bec1ca8ace58a9a7ba"
EXE_LBA, EXE_SIZE = 24, 641024
OVL_LBA, OVL_SIZE = 337, 118784
RAW_SECTOR, DATA = 2352, 2048
SECTORS = 162880
LOAD = 0x80010000
CAVE = 0x80025244
CAVE_END = 0x800266D8 # config/ttt.ld: explicit . += 0x1494 reservation
BRIDGE_CALL = 0x8008BDC4 # fake_h8: after physical controller words have been written
SOUND_STEP = 0x80091BC0 # original destination
PLAYER_WORD = 0x8008B588
STICK_BUTTONS = 0x8008B95C
SELECT_COIN = 0x800910C8
COIN_CALL = 0x8008BD70
BOOT_TAIL = 0x8002D1DC # loop_settings_load: tail-call h8_slots_init
H8_SLOTS_INIT = 0x80094BD4
OPTION = 0x80095100 # service option table entry index 12, original bounds 0..1
GAME_BASE = 0x800B0000
PAIR_MODE = -0x3FEA # D_80243576
PAIR_ACTIVE = -0x40A2 # D_802434BE
H8 = 0x8016CE78

REG = dict(zip("zero at v0 v1 a0 a1 a2 a3 t0 t1 t2 t3 t4 t5 t6 t7 s0 s1 s2 s3 s4 s5 s6 s7 t8 t9 k0 k1 gp sp fp ra".split(),range(32)))
def r(x): return REG[x]
def i(op,t,s,n): return op<<26 | r(s)<<21 | r(t)<<16 | (n&0xffff)
def rr(f,d,s,t): return r(s)<<21 | r(t)<<16 | r(d)<<11 | f
def jj(op,a): return op<<26 | ((a>>2)&0x3ffffff)
def shft(f,d,t,n): return r(t)<<16 | r(d)<<11 | n<<6 | f

class Asm:
    def __init__(self,base):
        self.base=base; self.words=[]; self.labels={}; self.fix=[]
    @property
    def pc(self): return self.base+4*len(self.words)
    def mark(self,n): self.labels[n]=self.pc
    def emit(self,w): self.words.append(w)
    def nop(self): self.emit(0)
    def imm(self,op,t,s,n): self.emit(i(op,t,s,n))
    def li(self,t,n): self.imm(9,t,"zero",n)
    def lui(self,t,n): self.imm(15,t,"zero",n)
    def addr(self,t,n):
        self.lui(t,n>>16); self.imm(13,t,t,n&65535)
    def move(self,t,s): self.emit(rr(37,t,s,"zero"))
    def op(self,f,d,s,t): self.emit(rr(f,d,s,t))
    def shift(self,f,d,t,n): self.emit(shft(f,d,t,n))
    def load(self,op,t,s,n): self.imm(op,t,s,n); self.nop() # R3000A load delay
    def store(self,op,t,s,n): self.imm(op,t,s,n)
    def branch(self,op,s,t,label):
        self.fix.append((len(self.words),"b",label,op,s,t));self.emit(0);self.nop()
    def beq(self,s,t,label): self.branch(4,s,t,label)
    def bne(self,s,t,label): self.branch(5,s,t,label)
    def go(self,label): self.beq("zero","zero",label)
    def jump(self,n,link=False):
        if isinstance(n,str):
            self.fix.append((len(self.words),"j",n,3 if link else 2));self.emit(0)
        else:self.emit(jj(3 if link else 2,n))
        self.nop()
    def ret(self): self.emit(r("ra")<<21|8);self.nop()
    def save(self,n,regs):
        self.imm(9,"sp","sp",-n)
        for j,t in enumerate(regs): self.store(43,t,"sp",n-4*(j+1))
    def restore(self,n,regs):
        for j,t in enumerate(regs): self.load(35,t,"sp",n-4*(j+1))
        self.imm(9,"sp","sp",n)
    def finish(self):
        for ix,kind,l,op,*args in self.fix:
            target=self.labels[l]
            if kind=="j": self.words[ix]=jj(op,target)
            else:
                disp=(target-(self.base+ix*4+4))//4
                assert -32768<=disp<=32767
                self.words[ix]=i(op,args[1],args[0],disp)
        return struct.pack("<%dI"%len(self.words),*self.words)

def build_code():
    a=Asm(CAVE)
    # Bridge called once per frame. It retains the original two-pad poll and the
    # original sound update. Existing native input_read routes H8 words to the
    # selected tag member. Layout: L lead, R lead, L partner, R partner.
    a.mark("bridge")
    a.save(40,["ra","s0","s1","s2"])
    a.addr("s0",GAME_BASE); a.addr("s2",H8)
    a.load(37,"s1","s0",PAIR_MODE)
    a.imm(11,"t0","s1",3)
    a.beq("t0","zero","off")
    a.beq("s1","zero","off")
    a.li("t0",1); a.store(41,"t0","s0",PAIR_ACTIVE)
    a.beq("s1","t0","coop")
    # Port 1 multitap, individual-address transactions: A is read by the
    # original driver; B/C/D are polled with access bytes 02/03/04.
    a.li("a0",2); a.jump("read_slot",True); a.store(41,"v0","s2",0x3144)
    a.li("a0",3); a.jump("read_slot",True); a.store(41,"v0","s2",0x3142)
    a.li("a0",4); a.jump("read_slot",True); a.store(41,"v0","s2",0x3146)
    a.go("done")
    a.mark("coop")
    a.load(37,"t0","s2",0x3142)
    a.store(41,"t0","s2",0x3144);a.store(41,"zero","s2",0x3142)
    a.store(41,"zero","s2",0x3146)
    a.go("done")
    a.mark("off")
    a.store(41,"zero","s0",PAIR_ACTIVE)
    a.store(41,"zero","s2",0x3144);a.store(41,"zero","s2",0x3146)
    a.mark("done")
    a.restore(40,["ra","s0","s1","s2"])
    a.jump(SOUND_STEP) # tail call: original caller receives original return

    # Boot with saved Pair Play enabled: the original H8 initialization sets
    # its link flag off (no physical arcade cabinet). Restore only the native
    # pair-routing flag before title/selection graphics are initialized.
    a.mark("boot_bridge")
    a.save(24,["ra"])
    a.jump(H8_SLOTS_INIT,True)
    a.addr("t0",GAME_BASE)
    a.load(37,"t1","t0",PAIR_MODE)
    a.imm(9,"t1","t1",-1)
    a.imm(11,"t1","t1",2) # true only for settings 1 or 2
    a.store(41,"t1","t0",PAIR_ACTIVE)
    a.restore(24,["ra"])
    a.ret()

    # For two-controller co-op, send Select events from either physical port
    # to the same left-side undo/pause handler. OFF and multitap use old path.
    a.mark("coin_bridge")
    a.addr("t0",GAME_BASE)
    a.load(37,"t1","t0",PAIR_MODE)
    a.li("t2",1)
    a.bne("t1","t2","coin_old")
    a.move("a0","zero")
    a.mark("coin_old"); a.jump(SELECT_COIN)

    # Poll Multitap subslot on hardware port 1 (PSX-SPX individual access).
    # Never wait unboundedly; invalid/unplugged controller is neutral.
    # Return already-mapped System 12 pad word. Digital and analog IDs.
    # s0=MMIO, s1=slot, s2=packet index, s3=length, s4=ID,
    # s5=active-low buttons, s6=left X, s7=left Y.
    a.mark("read_slot")
    regs=["ra","s0","s1","s2","s3","s4","s5","s6","s7"]
    a.save(56,regs)
    a.addr("s0",0x1f800000);a.move("s1","a0")
    a.li("t0",13);a.store(41,"t0","s0",0x1048)
    a.li("t0",0x88);a.store(41,"t0","s0",0x104e)
    a.li("t0",3);a.store(41,"t0","s0",0x104a)
    a.li("t0",0x40)
    a.mark("delay");a.imm(9,"t0","t0",-1);a.bne("t0","zero","delay")
    a.li("s2",0);a.li("s3",5);a.li("s4",0);a.li("s5",-1);a.li("s6",128);a.li("s7",128)
    a.mark("byte_loop")
    a.move("t0","zero")
    a.bne("s2","zero","command_test")
    a.move("t0","s1");a.go("send")
    a.mark("command_test");a.li("t1",1);a.bne("s2","t1","send");a.li("t0",0x42)
    a.mark("send");a.store(40,"t0","s0",0x1040)
    a.li("t1",0x2000)
    a.mark("wait_rx")
    a.load(37,"t2","s0",0x1044);a.imm(12,"t2","t2",2);a.bne("t2","zero","rx")
    a.imm(9,"t1","t1",-1);a.bne("t1","zero","wait_rx");a.go("invalid")
    a.mark("rx");a.load(36,"t0","s0",0x1040)
    a.li("t1",1);a.bne("s2","t1","check_header")
    a.move("s4","t0")
    a.li("t1",0x41);a.beq("s4","t1","next")
    a.li("t1",0x73);a.beq("s4","t1","analog")
    a.li("t1",0x53);a.bne("s4","t1","invalid")
    a.mark("analog");a.li("s3",9);a.go("next")
    a.mark("check_header")
    a.li("t1",2);a.bne("s2","t1","check_lo")
    a.li("t1",0x5a);a.beq("t0","t1","next");a.beq("t0","zero","next");a.go("invalid")
    a.mark("check_lo");a.li("t1",3);a.bne("s2","t1","check_hi")
    a.move("s5","t0");a.go("next")
    a.mark("check_hi");a.li("t1",4);a.bne("s2","t1","check_x")
    a.shift(0,"t0","t0",8);a.op(37,"s5","s5","t0");a.go("next")
    a.mark("check_x");a.li("t1",7);a.bne("s2","t1","check_y")
    a.move("s6","t0");a.go("next")
    a.mark("check_y");a.li("t1",8);a.bne("s2","t1","next")
    a.move("s7","t0")
    a.mark("next");a.imm(9,"s2","s2",1)
    a.beq("s2","s3","valid")
    a.li("t1",0x200)
    a.mark("wait_ack")
    a.load(37,"t2","s0",0x1044);a.imm(12,"t2","t2",0x80);a.bne("t2","zero","byte_loop")
    a.imm(9,"t1","t1",-1);a.bne("t1","zero","wait_ack");a.go("invalid")
    a.mark("valid")
    a.store(41,"zero","s0",0x104a)
    a.op(39,"s5","s5","zero");a.imm(12,"s5","s5",0xffff)
    a.imm(12,"t0","s5",0xf0);a.bne("t0","zero","convert")
    a.move("a0","s6");a.move("a1","s7");a.jump(STICK_BUTTONS,True)
    a.op(37,"s5","s5","v0")
    a.mark("convert")
    a.move("a0","s5");a.jump(PLAYER_WORD,True)
    a.go("poll_exit")
    a.mark("invalid");a.store(41,"zero","s0",0x104a);a.move("v0","zero")
    a.mark("poll_exit");a.restore(56,regs);a.ret()
    code=a.finish()
    # Labels for actual option text, stored in the same reserved region.
    labels={}
    for key,string in [("coop_text",b"2P CO-OP\0"),("tap_text",b"4P MULTITAP\0")]:
        labels[key]=CAVE+len(code)
        code+=string
        code+=bytes((-len(code))%4)
    if CAVE+len(code)>CAVE_END: raise ValueError("Injected code exceeds reserved space")
    return code,a.labels|labels

def extract_data(f,lba,size):
    out=bytearray()
    f.seek(lba*RAW_SECTOR)
    for _ in range((size+DATA-1)//DATA):
        sec=f.read(RAW_SECTOR)
        if len(sec)!=RAW_SECTOR or sec[15]!=2 or (sec[18]&0x20) or sec[16:20]!=sec[20:24]:
            raise ValueError("Unexpected disc sector format")
        out.extend(sec[24:24+DATA])
    return bytes(out[:size])

def exe_offset(addr): return addr-LOAD+0x800
def patch_exe(exe):
    if len(exe)!=EXE_SIZE or exe[:8]!=b"PS-X EXE":
        raise ValueError("Unexpected executable")
    b=bytearray(exe); code,labels=build_code()
    def checkwrite(addr,old,new):
        off=exe_offset(addr)
        if b[off:off+len(old)]!=old: raise ValueError(f"Unexpected original bytes at {addr:08x}")
        b[off:off+len(old)]=new
    def word(addr,old,new): checkwrite(addr,struct.pack("<I",old),struct.pack("<I",new))
    checkwrite(CAVE,bytes(len(code)),code)
    word(BRIDGE_CALL,jj(3,SOUND_STEP),jj(3,labels["bridge"]))
    word(BOOT_TAIL,jj(2,H8_SLOTS_INIT),jj(2,labels["boot_bridge"]))
    word(COIN_CALL,jj(3,SELECT_COIN),jj(3,labels["coin_bridge"]))
    # Existing 0..1 option: broaden to 0..2; its original 16-entry labels array
    # has room. Defaults continue to be OFF; a previously saved ON becomes CO-OP.
    checkwrite(OPTION+5,b"\x01",b"\x02")
    word(OPTION+0x10,0x800ab0b0,labels["coop_text"])
    word(OPTION+0x14,0,labels["tap_text"])
    return bytes(b),labels

# Standard Mode 2 Form 1 error detection & correction, recomputed only for
# sectors whose data changed. Original addressing and subheaders are retained.
EDC=[]
FWD=[];BWD=[0]*256
for n in range(256):
    c=n
    for _ in range(8): c=(c>>1)^ (0xd8018001 if c&1 else 0)
    EDC.append(c)
    v=(n<<1) ^ (0x11d if n&128 else 0)
    FWD.append(v);BWD[n^v]=n

def ecc(src,major_count,minor_count,major_mult,minor_inc):
    size=major_count*minor_count; out=bytearray(major_count*2)
    for major in range(major_count):
        ix=(major>>1)*major_mult+(major&1);aa=bb=0
        for _ in range(minor_count):
            x=src[ix];ix=(ix+minor_inc)%size
            aa^=x;bb^=x;aa=FWD[aa]
        aa=BWD[FWD[aa]^bb]
        out[major]=aa;out[major+major_count]=aa^bb
    return out
def update_sector(raw,payload):
    s=bytearray(raw)
    s[24:2072]=payload
    c=0
    for x in s[16:2072]: c=(c>>8)^EDC[(c^x)&255]
    struct.pack_into("<I",s,2072,c)
    addr=s[12:16];s[12:16]=b"\0"*4
    s[2076:2248]=ecc(s[12:2076],86,24,2,86)
    s[2248:2352]=ecc(s[12:2248],52,43,86,88)
    s[12:16]=addr
    return bytes(s)
def program_digest(f):
    exe=extract_data(f,EXE_LBA,EXE_SIZE)
    ovl=extract_data(f,OVL_LBA,OVL_SIZE)
    return exe,hashlib.sha1(exe+ovl).hexdigest()

def apply_patch(source,destination):
    source=Path(source);destination=Path(destination)
    cue=destination.with_suffix(".cue")
    if source.resolve()==destination.resolve() or destination.exists() or cue.exists():
        raise ValueError("Choose a new output filename; existing files are never overwritten.")
    if source.stat().st_size!=SECTORS*RAW_SECTOR:
        raise ValueError("Input size does not match TTT-PS1 1.0.0.")
    with source.open("rb") as f:
        exe,digest=program_digest(f)
        if digest!=ORIGINAL_SHA1:
            raise ValueError("This is not the supported unmodified TTT-PS1 1.0.0 executable/overlay build: "+digest)
        new,labels=patch_exe(exe)
        changes=[]
        for k in range(0,len(exe),DATA):
            if exe[k:k+DATA]==new[k:k+DATA]:continue
            f.seek((EXE_LBA+k//DATA)*RAW_SECTOR);raw=f.read(RAW_SECTOR)
            if update_sector(raw,exe[k:k+DATA])!=raw:
                raise ValueError(f"Original sector {EXE_LBA+k//DATA} fails EDC/ECC verification")
            changes.append((EXE_LBA+k//DATA,update_sector(raw,new[k:k+DATA])))
    # Temp copy, original is always untouched. Verify before publishing.
    temp=destination.with_suffix(destination.suffix+".part")
    if temp.exists(): raise ValueError("Temporary output exists: "+str(temp))
    try:
        shutil.copyfile(source,temp)
        with temp.open("r+b") as f:
            for lba,raw in changes:f.seek(lba*RAW_SECTOR);f.write(raw)
            f.flush()
            assert extract_data(f,EXE_LBA,EXE_SIZE)==new
            for lba,raw in changes:
                f.seek(lba*RAW_SECTOR);assert f.read(RAW_SECTOR)==raw
        temp.rename(destination)
        cue.write_text(f'FILE "{destination.name}" BINARY\n  TRACK 01 MODE2/2352\n    INDEX 01 00:00:00\n',encoding="ascii")
    except Exception:
        if temp.exists():temp.unlink()
        raise
    print(f"Written {destination} and {cue}; {len(changes)} changed sectors.")
    print("Original disc not changed. Pair Play is OFF by default.")

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("bin",type=Path,help="Original TTT-PS1.bin")
    p.add_argument("--output",type=Path,help="new BIN filename")
    args=p.parse_args()
    dest=args.output or args.bin.with_name(args.bin.stem+"-PairPlay.bin")
    try:apply_patch(args.bin,dest)
    except (OSError,ValueError,AssertionError) as e:
        print("Patch failed:",e,file=sys.stderr);return 1
    return 0

if __name__=="__main__":sys.exit(main())
