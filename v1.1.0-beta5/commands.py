"""Derive training hints from the player's own MSE4 moves and executable.
No copyrighted move database is distributed with the patch.
"""
import struct
from psx import exe_offset
DIRS = ("", "DB","D","DF","B","N","F","UB","U","UF")
SLOTS = 24

def buttons(mask):
    return "".join(str(n+1) for n in range(4) if mask & (1<<n))

def display_command(s):
    """Reference form of the runtime formatter (LP/RP/LK/RK)."""
    labels={"1":"LP","2":"RP","3":"LK","4":"RK"}
    out=[]
    for i,c in enumerate(s):
        out.append(labels.get(c,c))
        if c in labels and i+1<len(s) and s[i+1] in labels:out.append("+")
        if c==",":out.append(" ")
    return "".join(out)

def extract_commands(exe, moveset):
    h=struct.unpack_from("<4s17I",moveset)
    magic,tables,nmoves,nc,nh,*_=h
    if magic!=b"MSE4" or tables not in (33,35) or nmoves!=8472 or nc!=32990:
        raise ValueError("Unsupported moveset data")
    index,move_start,cancel_start,hit_start=h[8],h[11],h[12],h[13]
    shared=exe[exe_offset(0x80088ba0):exe_offset(0x80088ba0)+782*14]
    codes=struct.unpack_from("<322H",exe,exe_offset(0x800105c8))
    mask_table=exe[exe_offset(0x800102e4):exe_offset(0x800102e4)+9]
    def move(t,k):
        p=struct.unpack_from("<H",moveset,index+2*(t*5792+k))[0]
        if p>=nmoves: raise ValueError("Unexpected move index")
        return moveset[move_start+p*52:move_start+(p+1)*52]
    def entries(first):
        stack=[]; data=moveset; at=cancel_start+first*14
        for _ in range(2000):
            v=struct.unpack_from("<HBB3H4B",data,at);at+=14
            if v[0]==0x8000:return
            if v[0]==0x800D:
                stack.append((data,at))
                n=v[4]
                data,at=(shared,n*14) if n<782 else (moveset,cancel_start+(n-782)*14)
            elif v[0]==0x800E:
                if not stack:return
                data,at=stack.pop()
            else:yield v
        raise ValueError("Long cancel list")
    def format_command(v,mask):
        if v<0x8000:
            bm=v&15
            if not bm or v&0x4010:return None
            choices=[n for n in (5,6,3,2,4,1,9,8,7) if (not v&0x3fe0 or v&(1<<(n+4))) and mask&(mask_table[n-1]|0x20)]
            if not choices:return None
            n=choices[0];return (DIRS[n]+"+" if n!=5 else "")+buttons(bm)
        return None # The native 1.1 command sequence table is not used by this conservative extractor.
        i=v-0x800f
        if not 0<=i<len(codes):return None
        if not 0<codes[i]<=60:return None
        steps=[]
        for x in codes[i+1:]:
            if not x:break
            n=x&15;bm=x>>8
            if not 1<=n<=9 or bm&~15:return None
            steps.append(DIRS[n]+("+"+buttons(bm) if bm else ""))
        else:return None
        if not steps or "+" not in steps[-1] or len(steps)>8:return None
        return " ".join(steps)
    lines=[]
    for t in range(tables):
        base=t if t<33 else 127
        found={}
        destinations={}
        def allowed(key):
            return key==0 or 1<=key<=33 and key==base+1 or 0x22<=key<=0x42 and key!=base+0x22
        def is_attack(k):
            dest=move(t,k)
            hit=struct.unpack_from("<H",dest,20)[0]
            return bool(hit and hit<nh)
        first=struct.unpack_from("<I",move(t,56),12)[0]
        for row in entries(first):
            v,key,cond,value,k,kind,mask,fmin,fmax,count=row
            if cond or k>=5792 or not allowed(key):continue
            line=format_command(v,mask)
            if not line or len(display_command(line))>31:continue
            if line not in destinations:destinations[line]=(k,key!=0 or v>=0x800f)
            if is_attack(k) and line not in found:found[line]=key!=0 or v>=0x800f
        combos={}
        for line,(k,specific) in destinations.items():
            if not is_attack(k):continue
            dist=move(t,k); first=struct.unpack_from("<I",dist,12)[0]
            frames=dist[0x18]
            for v,key,cond,value,k2,kind,mask,fmin,fmax,count in entries(first):
                if cond or k2>=5792 or k2==k or not allowed(key) or fmin>frames or not is_attack(k2):continue
                # Attack continuation, not an unrelated movement or a broad cancel back to idle.
                if kind not in (6,11,12,14,0x800c,0x800e):continue
                if v>=0x8000 or not v&15:continue
                nxt=format_command(v,mask)
                if nxt is None:continue
                full=line+","+nxt
                if len(display_command(full))>31:continue
                combos[full]=specific or key!=0
        # Put characteristic directional techniques before generic jabs.
        # Keep four neutral limb attacks, when available, on the second
        # starter page. Diversify directions before repeating them.
        unique=sorted(found,key=lambda x:(not found[x],len(x),x))
        basics=[x for x in "1234" if x in found]
        priority=[x for x in unique if x not in basics and found[x]]
        remaining=[x for x in unique if x not in basics and not found[x]]
        chosen=priority[:8]
        for n,direction in enumerate(("F","DF","D","DB","B","UF","U","UB")):
            if len(chosen)>=8:break
            options=[x for x in remaining if x.startswith(direction+"+") and x not in chosen]
            # Prefer various limbs and avoid repeated destination moves
            # when the table provides a distinct alternative.
            used={destinations[x][0] for x in chosen}
            options.sort(key=lambda x:(destinations[x][0] in used,
                x!=direction+"+"+str(n%4+1),len(x),x))
            if options:chosen.append(options[0])
        chosen.extend(x for x in unique if x not in chosen and x not in basics)
        starters=chosen[:12-len(basics)]+basics
        chains=sorted(combos,key=lambda x:(not combos[x],len(x),x))
        lines.append((starters,chains))
    return lines

