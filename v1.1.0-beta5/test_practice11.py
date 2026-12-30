"""Instruction-level smoke tests with simulated engine/CD/UI calls; not an emulator."""
import sys,struct
from pathlib import Path
import practice11 as p
from psx import LOAD,extract_data
MASK=0xffffffff
def sx(x,n):return x-(1<<n) if x&(1<<(n-1)) else x
class Machine:
    def __init__(self,exe,slots=None,fail_rx=False):
        self.mem=bytearray(0x200000)
        self.mem[LOAD&0x1fffff:(LOAD&0x1fffff)+len(exe)-0x800]=exe[0x800:]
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
                elif f==9:branch=a;wr(d,pc+8)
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
            elif op==16: # BIOS cache sequence, simulated COP0 status
                if s==0:wr(t,0x401)
                elif s!=4:raise AssertionError("Unsupported COP0 operation")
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


def test(path):
    with open(path,'rb') as f:
        images={k:extract_data(f,lba,size) for k,(lba,size,sha) in p.FILES.items()}
    out,labels=p.patch_images(images,Path(__file__).with_name('move-list-guide.html'))
    stop=0x80010000
    def fresh():
        m=Machine(out['exe'])
        m.mem[p.OVL&0x1fffff:(p.OVL&0x1fffff)+0x6000]=out['ovl'][:0x6000]
        m.r[31]=stop
        return m
    def load(m):
        m.mem[p.STATE&0x1fffff:(p.STATE&0x1fffff)+p.CODE_SIZE]=out['moves'][p.CODE_OFF:p.FILE_OFF]
    def start(m,name,*args):
        m.r[31]=stop;m.r[4:4+len(args)]=args
        m.run(labels[name],stop)
    # Execute the original and amended native stage camera midpoint code
    # including real load-delay semantics. Both axes are tested in both
    # directions at the boundaries and after multiple 16-bit wraps.
    # Verify exactly identical results to stock in its valid range, and
    # then verify the patched result instead of the original wrap error.
    old_cam=Machine(images['exe'])
    new_cam=Machine(out['exe'])
    coords=[-196609,-131072,-65537,-65536,-32769,-32768,-32767,-4096,
            -1,0,1,4096,32766,32767,32768,32769,65535,65536,131072,196609]
    def camera_delta(m,x,z,dx,dz,parity):
        camera=0x800f1428
        m.put(camera+0x14,4,x);m.put(camera+0x1c,4,z)
        m.r[18]=camera
        m.r[16]=(2*(x+dx)+parity)&MASK
        m.r[17]=(2*(z+dz)+parity)&MASK
        m.r[3]=x&65535;m.r[2]=z&65535
        m.run(0x8005392c,0x8005394c)
        return sx(m.r[16],32),sx(m.r[17],32)
    for x in coords:
        for z in coords:
            for dx,dz,parity in ((1234,-987,0),(-2049,3145,1)):
                expected=dx,dz
                assert camera_delta(new_cam,x,z,dx,dz,parity)==expected
                old=camera_delta(old_cam,x,z,dx,dz,parity)
                assert old==(x+dx-sx(x&65535,16),z+dz-sx(z&65535,16))
                if -32768<=x<=32767 and -32768<=z<=32767:
                    assert old==expected
                else:assert old!=expected
    print('PASS: 800 native stage-camera coordinate cases, including signed boundaries and repeated wraps.')
    # Bootstrap: stock modes must exactly retain native rule structure, and
    # practice loads team+AI, disables record writes, and temporarily disables Pair Play.
    for mode in range(5):
        m=fresh()
        m.put(0x80093396,2,2);m.put(0x800932de,2,1);m.put(0x80093398,2,2)
        def seek(m):assert m.r[4]==4 and m.r[5]==p.CODE_OFF
        def read(m):assert m.r[4:7]==[4,p.CODE_SIZE,p.STATE];load(m)
        m.hooks[p.CD_SEEK]=seek;m.hooks[p.CD_READ]=read;m.hooks[0xa0]=lambda m:None
        start(m,'rules_bootstrap',mode)
        result=tuple(m.get(0x801dea08+i,4) for i in (0,4,8))
        expect=tuple(m.get(0x80092f00+12*mode+i,4) for i in (0,4,8)) if mode<4 else (0x80093274,1,0)
        assert result==expect,(mode,result,expect)
        assert m.get(p.STATE,4)==int(mode==4)
        assert m.get(0x80093396,2)==(0 if mode==4 else 2)
        if mode==4:
            m.hooks[p.LEAVE]=lambda m:None
            start(m,'leave')
            assert m.get(0x80093396,2)==2 and m.get(0x800932de,2)==1 and m.get(0x80093398,2)==2
            assert m.get(p.STATE,4)==0
    # Real native memory-card button loader, including the original
    # byte-copy leaf. All stick-only mappings must survive an options load.
    # Zero assignments still restore the game's stock map.
    for wanted in (0,2,4,6,0x0804,0x0800):
        m=fresh()
        opts=0x80112000
        mapped=0x80139370
        default=m.get(0x80092c18+12+2*2,2)
        assert default==0x0800
        m.put(opts+12+2*2,2,default^wanted)
        m.r[4]=opts;m.r[31]=stop
        m.run(p.OVL+0x3900,stop)
        actual=m.get(mapped+2*2,2)^default
        assert actual==(wanted or default),(wanted,actual)
    # Actual setup validator and both repair loops test valid bits rather
    # than requiring a digital face/shoulder button. Verify the instruction
    # encodings and branch sense, including the packed MENUS overlay.
    for off,mask,branch in [(0x17974,0x3042ff06,0x14400002),
                            (0x17aa4,0x3042ff06,0x14400003),
                            (0x17ae0,0x3084ff06,0x14800004)]:
        assert struct.unpack_from('<II',out['ovl'],off)==(mask,branch)
    # Mode selector preserves stock sides and forces a solo practice session.
    for mode in range(5):
        m=fresh();m.put(0x801dea14,1,mode)
        m.hooks[0x8007be24]=lambda m:None
        start(m,'start_bridge',0,3)
        assert m.r[5]==(1 if mode==4 else 3)
    m=fresh();load(m);start(m,'init',4)
    l,r=0x800e1000,0x800e3000
    m.put(l+0x3d8,4,120);m.put(r+0x3d8,4,144)
    for i in range(4):m.put(p.SELECT+0x50+i*4,4,100+i)
    start(m,'round',l,r)
    assert m.r[2]==0 and m.get(p.TIMER,4)==3601
    for addr,life in [(l,120),(r,144)]:
        assert m.get(addr+0x3d0,4)==life and m.get(addr+0x3d4,4)==life
    for i in range(4):assert m.get(p.SELECT+0x30+i*4,4)==100+i and m.get(p.SELECT+0x40+i*4,4)==100+i
    pressed,held=0x80110000,0x80110002
    start(m,'ai',r,pressed,held);assert m.get(pressed,2)==0
    for mode,pad in [(1,0x1000),(2,0),(3,0x1800)]:
        m.put(p.STATE+p.DUMMY,4,mode);start(m,'ai',r,pressed,held);assert m.get(held,2)==pad
    # Stand guard is neutral while opponent is not attacking; it uses the
    # engine's relative back command when an attack is underway.
    m.put(p.STATE+p.DUMMY,4,2);m.put(l+0xba,2,16)
    start(m,'ai',r,pressed,held);assert m.get(held,2)==0x800
    m.put(l+0xba,2,0);start(m,'ai',r,pressed,held);assert m.get(held,2)==0
    m.put(r+0xbc,4,4);m.put(r+0x140,2,500)
    for _ in range(120):start(m,'ai',r,pressed,held)
    assert m.get(held,2)==0x2000 and m.get(r+0x140,2)==0
    m.put(p.STATE+p.DUMMY,4,4)
    m.hooks[p.AI_PAD]=lambda m:m.put(held,2,0x1234)
    start(m,'ai',r,pressed,held);assert m.get(held,2)==0x1234
    start(m,'join');assert m.r[2]==0
    menu=0x80112000
    m.put(menu+8,4,2400);m.r[2]=menu;m.r[3]=2399
    m.run(labels['select_clock'],0x801e0940+0x239a0-0x1f000)
    assert m.get(menu+8,4)==2400
    m.put(p.STATE+p.MODE,4,0);m.r[2]=menu;m.r[3]=2399
    m.run(labels['select_clock'],0x801e0940+0x239a0-0x1f000)
    assert m.get(menu+8,4)==2399
    m.put(p.STATE+p.MODE,4,1)
    # Run the hooks through the real overlay call instructions and delay
    # slots. Mock only native rumble/HUD/text functions. The P1/P2 layout
    # matches the executable (Player stride 0x1a60).
    q=fresh();load(q);start(q,'init',4)
    # The FIGHT overlay starts at the same address as the attract overlay.
    fight_ovl=out['ovl'][0x6000:0x13800]
    q.mem[p.OVL&0x1fffff:(p.OVL&0x1fffff)+len(fight_ovl)]=fight_ovl
    left=0x800e3bc8;right=left+0x1a60
    calls=[]
    q.hooks[p.RUMBLE_HIT]=lambda q:calls.append(('rumble',q.r[4]))
    q.put(p.ROUND_PHASE,4,1)
    def combo():
        return tuple(q.get(p.STATE+off,4) for off in (p.COMBO_HITS,p.COMBO_DAMAGE,p.LAST_DAMAGE,p.COMBO_CHAIN))
    def resolved(dmg=0,reaction=0,held=0,air=0,guard=0,p1damage=0):
        # These are the native resolver's output and the victim's
        # motion/throw state on the same simulation frame.
        q.put(left+0x126,2,p1damage)
        q.put(right+0x126,2,dmg)
        q.put(right+0xe2,1,reaction);q.put(right+0xd0,2,held)
        q.put(right+0xec,2,air);q.put(right+0x115,1,guard)
        q.r[19]=0x800e0000 # s3 used by original delay slot: +0x3bc8
        call=p.OVL+0x6894-0x6000
        q.run(call,call+8)
        assert calls[-1]==('rumble',left)
        return combo()
    assert resolved(p1damage=35)==(0,0,0,0)
    assert resolved(25)==(1,25,25,1)
    assert resolved(reaction=1)==(1,25,25,1)
    assert resolved(14,reaction=1,air=-1)==(2,39,14,1)
    assert resolved(9,air=2)==(3,48,9,1)
    assert resolved()==(3,48,9,0) # dummy recovers, retain the result
    assert resolved()==(3,48,9,0) # do not count idle frames
    assert resolved(21)==(1,21,21,1)
    assert resolved(reaction=1,guard=1)==(1,21,21,0)
    assert resolved(17)==(1,17,17,1)
    assert resolved(33,held=1)==(2,50,33,1) # throw damage phase
    assert resolved(held=1)==(2,50,33,1)
    assert resolved(18,held=1)==(3,68,18,1)
    # Advancing and freeze HUD callsites preserve native HUD and only
    # add the meter in practice, unpaused and within actual dynamic RAM.
    base=0x80115000
    def native_hud(q):calls.append(('hud',q.r[4],q.r[5]))
    def meter_text(q):
        at=q.r[4]
        fmt=bytes(q.get(at+i,1) for i in range(38)).split(b'\0',1)[0]
        assert fmt==b'%c%f%H%VHITS %D  DAMAGE %D\nLAST HIT %D'
        assert q.r[5:8]==[6,0,32]
        assert q.get(q.r[29]+16,4)==112
        stats=tuple(q.get(q.r[29]+i,4) for i in (20,24,28))
        calls.append(('text',*stats))
        q.put(0x80093370,4,q.get(0x80093370,4)+840)
        assert q.get(0x80093370,4)<=base+0x1390
    q.hooks[p.FIGHT_HUD]=native_hud;q.hooks[p.TEXT]=meter_text
    q.put(0x800932fc,4,base)
    def hud(off,ptr,paused=0):
        before=len(calls);q.put(p.PORT_PAUSED,1,paused);q.put(0x80093370,4,ptr)
        q.r[16]=left;q.r[17]=0x800e0000
        # a1 is set just before the call in native code, a0 in its delay slot.
        q.r[5]=right
        call=p.OVL+off-0x6000
        q.run(call,call+8)
        return calls[before:]
    assert hud(0x6684,base+0x48)==[('hud',left,right),('text',3,68,18)]
    # The freeze call sets a0 immediately before jal (rather than in its
    # delay slot); preserve that observed argument in the test.
    q.r[4]=left
    assert hud(0x6a0c,base+0x48)==[('hud',left,right),('text',3,68,18)]
    assert hud(0x6684,base+0xc04)==[('hud',left,right)]
    assert hud(0x6684,base+0x44)==[('hud',left,right)]
    assert hud(0x6684,base+0x48,paused=1)==[('hud',left,right)]
    before=combo()
    q.put(p.ROUND_PHASE,4,0);assert resolved(99)==before
    q.put(p.ROUND_PHASE,4,1);q.put(p.STATE+p.MODE,4,0)
    assert resolved(99)==before
    assert hud(0x6684,base+0x48)==[('hud',left,right)]
    # No repeated counting when rendering the same frame. No damage
    # state or gameplay values are modified by the meter itself.
    q.put(p.STATE+p.MODE,4,1);q.put(p.PORT_PAUSED,1,0)
    assert hud(0x6684,base+0xc00)==[('hud',left,right),('text',3,68,18)]
    assert combo()==before and q.get(right+0x126,2)==99
    print('PASS: native fight callsites, hit/throw/juggle totals, combo recovery, guard, no P1 damage, pause/freeze and HUD allocation.')
    # Menu table: Practice is directly beside Arcade; all existing modes
    # still resolve to their original rules. Options is separately handled.
    table=0x5a00
    expected=["ARCADE","PRACTICE","VS BATTLE","1 ON 1","1 ON 1 VS","OPTIONS"]
    actual=[];rules=[]
    for i in range(6):
        addr,col,rule=struct.unpack_from('<III',out['ovl'],table+i*12)
        pos=addr-p.OVL;end=out['ovl'].index(0,pos)
        actual.append(out['ovl'][pos:end].decode('ascii'));rules.append(rule)
    assert actual==expected,(actual,expected)
    assert rules==[0,4,2,1,3,0],rules
    assert struct.unpack_from('<I',out['ovl'],0x2684)[0]==0x24030002
    assert struct.unpack_from('<I',out['ovl'],0x2d54)[0]==0x24020005

    # Native selection call is simulated here; verify the right side sees
    # exactly one controller only after both left picks, including the frame
    # that completes the left team. Verify right inputs are restored.
    q=fresh();load(q);start(q,'init',4)
    ctl=0x80112000
    q.put(p.HUMANS,2,1);q.put(p.HUMANS+2,2,0)
    q.put(p.CHOSEN+2,2,0)
    q.put(p.SELECT_HELD,4,0x400);q.put(p.PRESS,4,0x40)
    q.put(p.SELECT_HELD+4,4,0x800);q.put(p.PRESS+4,4,0x20)
    observed=[]
    def side_native(q):
        side=q.r[5];assert q.r[4]==ctl
        st=ctl+0x14+side*0x24
        observed.append((side,q.get(p.SELECT_HELD+4*side,4),q.get(p.PRESS+4*side,4)))
        if q.get(st,4)==0:
            assert q.get(p.HUMANS+2*side,2)==1
            q.put(st,4,1);q.put(p.SELECT+0x78+4*side,4,0)
        elif q.get(p.PRESS+4*side,4)&0x40:
            k=q.get(p.SELECT+0x78+4*side,4)
            if k<2:
                q.put(p.SELECT+8*side+4*k,4,7+3*side+k)
                q.put(p.SELECT+0x78+4*side,4,k+1)
                if k==1:q.put(st,4,3)
    q.hooks[p.SELECT_SIDE]=side_native
    start(q,'select_side',ctl,0);start(q,'select_side',ctl,1)
    assert q.get(p.HUMANS+2,2)==1 and observed[-1]==(1,0,0)
    assert q.get(p.SELECT_HELD+4,4)==0x800 and q.get(p.PRESS+4,4)==0x20
    for i in range(2):
        start(q,'select_side',ctl,0);start(q,'select_side',ctl,1)
        assert observed[-1]==(1,0,0) # don't leak the final left pick
        assert q.get(p.SELECT+0x7c,4)==0
    assert q.get(p.SELECT+0x78,4)==2
    # Next frame only: route P1 to the dummy. Select two opponents.
    for i in range(2):
        start(q,'select_side',ctl,0);start(q,'select_side',ctl,1)
        assert observed[-1]==(1,0x400,0x40)
        assert q.get(p.PRESS+4,4)==0x20
    assert q.get(p.SELECT+0x7c,4)==2
    assert [q.get(p.SELECT+4*i,4) for i in range(4)]==[7,8,10,11]
    q.hooks[p.SELECT_EDGES]=lambda q:q.r.__setitem__(2,1)
    start(q,'select_edges');assert q.r[2]==2
    q.put(p.PAD_HELD,4,0x8000);start(q,'select_edges');assert q.r[2]==1
    q.put(p.PAD_HELD,4,0);q.put(p.SELECT+0x7c,4,0);start(q,'select_edges');assert q.r[2]==1
    q.put(p.SELECT+0x7c,4,2)
    def save_native(q):
        assert q.get(p.HUMANS+2,2)==1
        assert [q.get(p.SELECT+4*i,4) for i in range(4)]==[7,8,10,11]
        q.put(p.CHOSEN+2,2,1)
    q.hooks[p.SELECT_SAVE]=save_native
    start(q,'select_save',0x800f0000,ctl)
    assert q.get(p.HUMANS+2,2)==0 and q.get(p.CHOSEN+2,2)==0
    assert q.get(p.SELECT+0x74,4)==1
    # Model the original native roster copy using the temporarily changed
    # ladder entry, and check stage and unrelated ladder data are untouched.
    g=0x800f0000
    q.put(g+0x2c,4,2)
    ladder=p.LADDER+10
    for i,v in enumerate((17,19,3,4,8)):q.put(ladder+i,1,v)
    q.put(p.SELECT+0x18,4,1);q.put(p.SELECT+0x1c,4,3)
    def fix_native(q):
        assert q.get(p.SELECT+0x74,4)==1
        assert [q.get(ladder+i,1) for i in range(5)]==[10,11,1,3,8]
        for i,off in enumerate((8,12,0x18,0x1c)):q.put(p.SELECT+off,4,q.get(ladder+i,1))
        q.put(p.SELECT+0x18,4,2) # model native costume collision adjustment
    q.hooks[p.FIX_COSTUMES]=fix_native
    start(q,'fix_costumes',g)
    assert q.get(p.SELECT+0x74,4)==1 and q.get(p.SELECT+0x18,4)==2
    assert [q.get(p.SELECT+4*i,4) for i in range(4)]==[7,8,10,11]
    assert [q.get(ladder+i,1) for i in range(5)]==[17,19,3,4,8]
    # Execute the real native costume/ladder routine from the supplied
    # MENUS overlay (only the thunk's CD load is mocked). Unlike the
    # preceding isolated test, this runs the actual native roster copy,
    # stage selection and CPU-side load flag instructions.
    menu_overlay=out['ovl'][0x13800:0x19800]
    q.mem[p.OVL&0x1fffff:(p.OVL&0x1fffff)+len(menu_overlay)]=menu_overlay
    q.put(g+0x22,1,1);q.put(g+0x25,1,1)
    q.put(p.SELECT+0x70,4,0);q.put(p.SELECT+0x74,4,1)
    def native_thunk(q):
        ret=q.r[31];q.run(p.OVL,ret)
    q.hooks[p.FIX_COSTUMES]=native_thunk
    start(q,'fix_costumes',g)
    assert [q.get(p.SELECT+4*i,4) for i in range(4)]==[7,8,10,11]
    assert q.get(0x80093304,2)==8 and q.get(0x800932ee,2)==1
    assert [q.get(ladder+i,1) for i in range(5)]==[17,19,3,4,8]
    # Stock modes take the untouched native calls, including right input.
    q.put(p.STATE+p.MODE,4,0);observed.clear()
    q.put(ctl+0x38,4,3)
    start(q,'select_side',ctl,1);assert observed[-1]==(1,0x800,0x20)
    q.hooks[p.FIX_COSTUMES]=lambda q:None
    start(q,'fix_costumes',0x800f0000);assert q.get(p.SELECT+0x74,4)==1
    q.hooks[p.SELECT_EDGES]=lambda q:q.r.__setitem__(2,3)
    start(q,'select_edges');assert q.r[2]==3

    # Exercise all 525 decoded pages against the uncompressed source.
    # Ensure decompression stays within the private page buffer.
    pages,counts,_=p.build_pages(Path(__file__).with_name('move-list-guide.html'),p.extract_commands(images['exe'],images['moveset']))
    q=fresh();load(q);i=0
    for style,count in enumerate(counts):
        for pg in range(count):
            q.put(p.BUFFER-4,4,0x12345678);q.put(p.BUFFER+p.PAGE_RAM_BYTES,4,0x87654321)
            start(q,'decode_page',i)
            off=(style*p.PAGES+pg)*p.RECORD
            b=q.mem[p.BUFFER&0x1fffff:(p.BUFFER&0x1fffff)+5*p.STRING]
            assert b==pages[off:off+5*p.STRING],(style,pg,b,pages[off:off+5*p.STRING])
            assert q.get(p.BUFFER-4,4)==0x12345678 and q.get(p.BUFFER+p.PAGE_RAM_BYTES,4)==0x87654321
            i+=1
    # Simulate pause rendering with bounded primitive writes and no CD reads.
    # The native functions are mocked; this verifies the new logic, not GPU visuals.
    m.put(p.STATE+p.DUMMY,4,0);m.put(l+0x18,2,4);m.put(r+0x18,2,9)
    m.put(0x801de9f8,1,1)
    m.put(0x800932fc,4,0x80115000)
    seen=[];positions=[];cd=[0]
    def seek_page(m):raise AssertionError("Unexpected disc seek during pause")
    def read_page(m):raise AssertionError("Unexpected disc read during pause")
    def text_draw(m):
        addr=m.get(m.r[29]+20,4);s=bytearray()
        for i in range(40):
            x=m.get(addr+i,1)
            if not x:break
            s.append(x)
        seen.append(s.decode('ascii'));m.put(0x80093370,4,m.get(0x80093370,4)+20*sum(x!=32 for x in s)+12)
    def panel(m):m.r[2]=m.r[5]+16
    m.hooks.update({p.CD_SEEK:seek_page,p.CD_READ:read_page,p.TEXT:text_draw,p.QUAD:panel})
    def frame(bits):
        m.put(p.PRESS,4,bits);m.put(0x80093370,4,0x80115048);seen.clear()
        m.run(labels['draw'],p.PAUSE_EXIT)
        assert m.get(0x80093370,4)<=0x80116000
        return list(seen)
    assert 'PRACTICE' in frame(0)
    # Dummy row: all five states, forward/back wrap; labels remain legible.
    assert 'STAND' in frame(0x1000)
    for name in ('CROUCH','STAND GUARD','CROUCH GUARD','CPU','STAND'):
        assert name in (got:=frame(0x400)),(name,got,m.get(p.STATE+p.DUMMY,4),m.get(p.STATE+p.CURSOR,4))
    assert 'CPU' in frame(0x800)
    assert 'STAND' in frame(0x400)
    frame(0x1000)
    page=frame(0x40);assert 'COMMAND LIST' in page and any('YOSHIMITSU 1/' in x for x in page),page
    n=len(positions);frame(0);assert len(positions)==n
    page=frame(0x400);assert any('YOSHIMITSU 2/' in x for x in page),page
    assert 'PRACTICE' in frame(0x20)
    m.put(p.STATE+p.MODE,4,0);assert 'PAUSED' in frame(0)
    page=frame(0x40);assert 'COMMAND LIST' in page
    m.put(0x801de9f8,1,2);m.put(p.PRESS+4,4,0);page=frame(0)
    assert any('JIN ' in x for x in page),page
    m.hooks[p.ROUND_END]=lambda m:setattr(m,'native_round',True)
    start(m,'round',l,r);assert m.native_round
    m.hooks[p.JOIN]=lambda m:setattr(m,'native_join',True)
    start(m,'join');assert m.native_join
    print('PASS: native R3/L3 save validation, all stock rules, practice rules, pair restoration, mode dispatch, timer, active/reserve life, dummy/recovery, CPU fallback, join guard, pause navigation, RAM-only page cache, all packed pages, five dummy choices, two-side lists, menu ordering, sequential practice selection, undo, chosen CPU roster retention and stock-mode fallback.')
if __name__=='__main__':test(sys.argv[1])
