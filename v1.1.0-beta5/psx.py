#!/usr/bin/env python3
"""Small MIPS assembler and MODE2/2352 sector toolkit.
No game files are included. Input: original generated BIN, MODE2/2352.
"""
import argparse
import hashlib
import shutil
import struct
import sys
from pathlib import Path

RAW_SECTOR, DATA, LOAD = 2352, 2048, 0x80010000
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
