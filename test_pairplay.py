"""Offline instruction-level tests against the exact user-supplied executable.
Not a PS1 emulator; tests the MIPS instructions, register preservation, pad
protocol transactions and arcade's original input_read with mocked hardware.
Run: python test_pairplay.py path/to/original/TTT-PS1.bin
"""
import sys,struct
import pairplay_patch as p

MASK=0xffffffff
def sx(x,n):return x-(1<<n) if x&(1<<(n-1)) else x
class Machine:
    def __init__(self,exe,slots=None,fail_rx=False):
        self.mem=bytearray(0x200000)
        self.mem[p.LOAD&0x1fffff:(p.LOAD&0x1fffff)+len(exe)-0x800]=exe[0x800:]
        self.r=[0]*32;self.r[29]=0x801ff000
        self.slots=slots or {};self.sel=0;self.reply=[];self.index=0;self.rx=255;self.ack=False
        self.transfers=[];self.selected=False;self.fail_rx=fail_rx
        self.reads=0;self.hooks={};self.scratch=bytearray(1024)
    def get(self,addr,n):
        if 0x1f800000<=addr<0x1f800400:
            a=addr-0x1f800000;return int.from_bytes(self.scratch[a:a+n],"little")
        if addr==0x1f801044:
            return (0 if self.fail_rx else 2)|(128 if self.ack else 0)
        if addr==0x1f801040:return self.rx
        if not 0x80000000<=addr<0x80200000:raise AssertionError(hex(addr))
        a=addr&0x1fffff;return int.from_bytes(self.mem[a:a+n],"little")
    def put(self,addr,n,val):
        val&=(1<<(n*8))-1
        if 0x1f800000<=addr<0x1f800400:
            a=addr-0x1f800000;self.scratch[a:a+n]=val.to_bytes(n,"little");return
        if addr==0x1f80104a:
            self.selected=bool(val&2);self.ack=False;self.index=0;self.reply=[]
            return
        if addr in (0x1f801048,0x1f80104e):return
        if addr==0x1f801040:
            assert self.selected
            if self.index==0:
                self.sel=val;self.reply=self.slots.get(val,[])
                self.transfers.append([val])
            else:self.transfers[-1].append(val)
            self.rx=self.reply[self.index] if self.index<len(self.reply) else 255
            self.index+=1
            self.ack=self.index<len(self.reply)
            return
        if not 0x80000000<=addr<0x80200000:raise AssertionError(hex(addr))
        a=addr&0x1fffff;self.mem[a:a+n]=val.to_bytes(n,"little")
    def run(self,pc,stop,limit=500000):
        r=self.r; branch=None;load=None
        for step in range(limit):
            if pc==stop:return step
            if pc in self.hooks:
                self.hooks[pc](self);pc=r[31];branch=None;load=None;continue
            w=self.get(pc,4);op=w>>26;s=(w>>21)&31;t=(w>>16)&31;d=(w>>11)&31
            sa=(w>>6)&31;f=w&63;im=w&65535;imm=sx(im,16)
            old_branch=branch;branch=None;newload=None;write=None
            a,b=r[s],r[t]
            def wr(reg,v):
                nonlocal write
                write=(reg,v&MASK)
            if w==0:pass
            elif op==0:
                if f in (0,2,3):wr(d,b<<sa if f==0 else b>>sa if f==2 else sx(b,32)>>sa)
                elif f==4:wr(d,b<<(a&31))
                elif f in (6,7):wr(d,(sx(b,32) if f==7 else b)>>(a&31))
                elif f==8:branch=a
                elif f in (32,33):wr(d,a+b)
                elif f in (34,35):wr(d,a-b)
                elif f==36:wr(d,a&b)
                elif f==37:wr(d,a|b)
                elif f==38:wr(d,a^b)
                elif f==39:wr(d,~(a|b))
                elif f==42:wr(d,int(sx(a,32)<sx(b,32)))
                elif f==43:wr(d,int(a<b))
                else:raise AssertionError(f"unknown R {f}: {pc:x}")
            elif op in (2,3):
                branch=((pc+4)&0xf0000000)|((w&0x3ffffff)<<2)
                if op==3:wr(31,pc+8)
            elif op in (1,4,5,6,7):
                cond={1:(sx(a,32)<0 if t==0 else sx(a,32)>=0),4:a==b,5:a!=b,6:sx(a,32)<=0,7:sx(a,32)>0}[op]
                if cond:branch=(pc+4+imm*4)&MASK
            elif op in (8,9):wr(t,a+imm)
            elif op==10:wr(t,int(sx(a,32)<imm))
            elif op==11:wr(t,int(a<(imm&MASK)))
            elif op==12:wr(t,a&im)
            elif op==13:wr(t,a|im)
            elif op==14:wr(t,a^im)
            elif op==15:wr(t,im<<16)
            elif op in (32,33,35,36,37):
                n={32:1,33:2,35:4,36:1,37:2}[op]
                v=self.get((a+imm)&MASK,n)
                if op in (32,33):v=sx(v,n*8)
                newload=(t,v&MASK)
            elif op in (34,38):
                # Little-endian unaligned load pair, with forwarding from
                # a preceding LWL/LWR to the same destination register.
                addr=(a+imm)&MASK;off=addr&3;base=addr&~3
                v=load[1] if load and load[0]==t else b
                if op==34:
                    for j in range(off+1):
                        sh=8*(3-off+j);v=(v&~(255<<sh))|(self.get(base+j,1)<<sh)
                else:
                    for j in range(4-off):
                        sh=8*j;v=(v&~(255<<sh))|(self.get(addr+j,1)<<sh)
                newload=(t,v&MASK)
            elif op in (40,41,43):self.put((a+imm)&MASK,{40:1,41:2,43:4}[op],b)
            elif op in (42,46):
                addr=(a+imm)&MASK;off=addr&3;base=addr&~3
                if op==42:
                    for j in range(off+1):self.put(base+j,1,b>>(8*(3-off+j)))
                else:
                    for j in range(4-off):self.put(addr+j,1,b>>(8*j))
            else:raise AssertionError(f"unknown op {op}: {pc:x} {w:x}")
            # R3000A load delay: the instruction after a load reads the older
            # register value; a direct write to same register wins.
            if load and load[0]:r[load[0]]=load[1]
            if write and write[0]:r[write[0]]=write[1]
            load=newload
            r[0]=0
            pc=old_branch if old_branch is not None else pc+4
        raise AssertionError(f"execution limit at {pc:x}")

def packet(mask,id=0x41,x=128,y=128):
    inv=mask^65535
    out=[255,id,0x5a,inv&255,inv>>8]
    if id!=0x41:out += [128,128,x,y]
    return out
def setword(m,off,v):m.put(p.H8+off,2,v)
def getwords(m):return [m.get(p.H8+0x3140+2*j,2) for j in range(4)]
def runbridge(m,mode,left,right):
    m.put(p.GAME_BASE+p.PAIR_MODE,2,mode)
    for k,v in enumerate([left,right,0xffff,0xffff]):setword(m,0x3140+2*k,v)
    sp=m.r[29]; m.r[31]=0x80000100
    for i in range(16,24):m.r[i]=0x12340000+i
    m.run(p.CAVE,p.SOUND_STEP)
    assert m.r[29]==sp and m.r[31]==0x80000100
    assert all(m.r[i]==0x12340000+i for i in range(16,24))
def test_input_read(m,scene,cur_l,cur_r,mode_l,mode_r,order_l=0,order_r=0):
    # Exact relocated addresses from original input_read (8002feac..).
    m.put(0x800ac00a,2,scene)
    m.put(0x8013e7dc,4,cur_l);m.put(0x8013e7e0,4,cur_r)
    m.put(0x800ac680,4,order_l);m.put(0x800ac684,4,order_r)
    m.put(0x800ac688,4,mode_l);m.put(0x800ac68c,4,mode_r)
    m.r[31]=0x80000100
    m.run(0x8002feac,0x80000100)
    return m.get(0x800abfa8,4),m.get(0x800abfac,4)

def main():
    with open(sys.argv[1],"rb") as f:orig,digest=p.program_digest(f)
    assert digest==p.ORIGINAL_SHA1
    exe,labels=p.patch_exe(orig)
    m=Machine(exe)
    runbridge(m,0,0x200,0x100)
    assert getwords(m)==[0x200,0x100,0,0]
    assert not m.transfers and m.get(p.GAME_BASE+p.PAIR_ACTIVE,2)==0
    assert test_input_read(m,5,1,1,3,3)==(0x200,0x100)
    print("PASS: normal mode retains the two original controller words")
    m=Machine(exe)
    runbridge(m,1,0x200,0x100)
    assert getwords(m)==[0x200,0,0x100,0]
    assert m.get(p.GAME_BASE+p.PAIR_ACTIVE,2)==1 and not m.transfers
    assert test_input_read(m,5,0,0,3,1)==(0x200,0)
    assert test_input_read(m,5,1,0,3,1)==(0x100,0)
    assert test_input_read(m,5,1,0,1,1)==(0x200,0)
    print("PASS: co-op routes the second pad to the left partner, with existing native tag switching")
    m=Machine(exe,{2:packet(1<<12),3:packet(1<<14),4:packet(1<<13)})
    runbridge(m,2,0x200,0x8000)
    assert getwords(m)==[0x200,0x40,0x100,0x20]
    assert m.transfers==[[2,0x42,0,0,0],[3,0x42,0,0,0],[4,0x42,0,0,0]]
    assert test_input_read(m,5,0,0,3,3)==(0x200,0x40)
    assert test_input_read(m,5,1,1,3,3)==(0x100,0x20)
    assert test_input_read(m,5,0,1,3,3)==(0x200,0x20)
    assert test_input_read(m,5,1,0,3,3)==(0x100,0x40)
    assert test_input_read(m,5,0,0,3,3,1,1)==(0x100,0x20)
    print("PASS: all four digital pads route independently and tag changes switch controller ownership")
    m=Machine(exe,{2:packet(0,0x73,x=255,y=128),3:packet(1<<3),4:packet(1<<3)})
    runbridge(m,2,0,0)
    assert getwords(m)==[0,0x8000,0x400,0x8000]
    assert len(m.transfers[0])==9
    assert test_input_read(m,5,0,0,3,3)==(0,0x8000)
    assert m.get(0x800ac678,4)==0xa
    print("PASS: analog stick conversion and partner Start-bit propagation")
    m=Machine(exe,{2:[],3:packet(1<<11),4:[255,0x41,0x5a]})
    runbridge(m,2,0x200,0)
    assert getwords(m)==[0x200,0x80,0,0] and not m.selected
    print("PASS: unplugged/truncated packets neutralize inputs and release SIO")
    m=Machine(exe,{2:packet(1<<15)},fail_rx=True)
    runbridge(m,2,0,0)
    assert getwords(m)==[0,0,0,0] and not m.selected
    print("PASS: RX timeout remains bounded")
    # Bridge to Select handler preserves normal mapping and co-op routes to left.
    for mode,port,expected in [(0,1,1),(1,1,0),(2,1,1)]:
        m=Machine(exe);m.r[4]=port;m.put(p.GAME_BASE+p.PAIR_MODE,2,mode)
        m.run(labels["coin_bridge"],p.SELECT_COIN)
        assert m.r[4]==expected
    print("PASS: two-pad co-op Select handler is mapped to the left side")
    # The boot tail wrapper must return to loop_settings_load's caller and
    # re-enable the native flag after the original init disabled it.
    for mode in (0,1,2,3,65535):
        m=Machine(exe)
        # Model the original H8 init's effects (real routine is in an overlay).
        m.put(p.H8_SLOTS_INIT,4,0x03e00008) # jr ra
        m.put(p.H8_SLOTS_INIT+4,4,0) # delay slot
        m.put(p.GAME_BASE+p.PAIR_ACTIVE,2,0)
        m.put(p.GAME_BASE+p.PAIR_MODE,2,mode)
        m.r[31]=0x80000100
        m.run(labels["boot_bridge"],0x80000100)
        assert m.get(p.GAME_BASE+p.PAIR_ACTIVE,2)==int(mode in (1,2))
    print("PASS: saved options activate Pair Play during boot, invalid modes stay disabled")
    print("All offline MIPS/input tests passed.")
if __name__=="__main__":main()
