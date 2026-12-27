#!/usr/bin/env python3
"""User-installed TTT-PS1 1.0.0 mode selector. Patch only, no game assets."""
import argparse,hashlib,shutil,struct,sys
from pathlib import Path
import pairplay_patch as pp
import practice_patch as practice
from pairplay_patch import Asm,jj,exe_offset
V41="94b1f8e5dd7c00207cf28b9925e51220ea22f640"
STATE=0x80028e10
ENTRY=STATE+16
MAIN=0x80026330
START_CHECK=0x80050b68
SERVICE_CALL=0x8002d08c
SERVICE=0x80094bfc
SERVICE_ASKED=0x8008be04
SCENE_SET=0x8004fc7c
CREDIT=0x8004d5c8
SIDE_INIT=0x80075bd4
TEXT=0x80025dc4
START=0x80025630
RAW=practice.PAD_RAW
PRESS=practice.PRESS
ACTIVE,CURSOR,PREV,NO_CREDIT=0,4,8,12
SCENE=0x800ac00a
OPTIONS=0x800105b8
def build_code():
    a=Asm(ENTRY)
    a.addr("t0",STATE);a.load(35,"t1","t0",ACTIVE)
    a.bne("t1","zero","busy")
    a.addr("t0",PRESS);a.load(35,"t1","t0",0);a.load(35,"t2","t0",4)
    a.op(37,"t1","t1","t2");a.imm(12,"t1","t1",0x8000)
    a.beq("t1","zero","native")
    # The original service gesture retains priority.
    a.save(24,["ra"]);a.jump(SERVICE_ASKED,True)
    a.bne("v0","zero","service")
    a.addr("t0",STATE);a.li("t1",1);a.store(43,"t1","t0",ACTIVE)
    a.store(43,"zero","t0",CURSOR);a.store(43,"zero","t0",NO_CREDIT)
    a.li("t1",-1);a.store(43,"t1","t0",PREV)
    a.mark("service");a.li("a0",13);a.jump(SCENE_SET,True)
    a.li("v0",1);a.restore(24,["ra"]);a.ret()
    a.mark("busy");a.move("v0","zero");a.ret()
    a.mark("native");a.imm(9,"sp","sp",-40);a.store(43,"ra","sp",36);a.jump(0x80050b70)
    entry=a.finish()
    strs=bytearray();l={}
    for key,value in [("title","SELECT MODE"),("nav","UP DOWN SELECT"),("help","CROSS START ENTER"),("back","CIRCLE BACK"),("credit","INSERT COIN"),("arc","ARCADE"),("coop","PAIR PLAY 2P CO-OP"),("four","PAIR PLAY 4P MULTITAP"),("prac","PRACTICE"),("options","OPTIONS")]:
        l[key]=ENTRY+len(entry)+len(strs)
        strs+=value.encode("ascii")+b"\0"
    strs+=bytes((-len(strs))%4)
    l["rows"]=ENTRY+len(entry)+len(strs)
    strs+=struct.pack("<5I",*(l[x] for x in ("arc","coop","four","prac","options")))
    assert ENTRY+len(entry)+len(strs)<=practice.EXTRA_END,(len(entry),len(strs))
    b=Asm(MAIN)
    # Untouched normal service screen when the custom menu is not requested.
    b.addr("t0",STATE);b.load(35,"t1","t0",ACTIVE)
    b.bne("t1","zero","menu");b.jump(SERVICE)
    b.mark("menu")
    b.li("t2",2);b.bne("t1","t2","main_menu");b.jump(OPTIONS)
    b.mark("main_menu")
    regs=["ra","s0","s1","s2","s3"]
    b.save(64,regs);b.addr("s0",STATE)
    b.addr("t0",RAW);b.load(37,"t1","t0",0)
    # Other direct controller may also navigate, like the native service menu.
    b.load(37,"t2","t0",2);b.op(37,"t1","t1","t2")
    b.load(35,"t2","s0",PREV);b.store(43,"t1","s0",PREV)
    b.op(39,"t2","t2","zero");b.op(36,"s2","t1","t2")
    b.load(35,"s1","s0",CURSOR)
    b.imm(12,"t0","s2",0x10);b.beq("t0","zero","down")
    b.imm(9,"s1","s1",-1)
    b.mark("down");b.imm(12,"t0","s2",0x40);b.beq("t0","zero","save")
    b.imm(9,"s1","s1",1)
    b.mark("save")
    b.li("t0",-1);b.bne("s1","t0","wrap_down");b.li("s1",4)
    b.mark("wrap_down");b.li("t0",5);b.bne("s1","t0","cursor_save");b.move("s1","zero")
    b.mark("cursor_save");b.store(43,"s1","s0",CURSOR)
    b.imm(12,"t0","s2",0x2000);b.beq("t0","zero","enter")
    b.store(43,"zero","s0",ACTIVE);b.li("a0",2);b.jump(SCENE_SET,True);b.go("done")
    b.mark("enter");b.imm(12,"t0","s2",0x4008);b.beq("t0","zero","draw")
    b.li("t0",4);b.bne("s1","t0","play")
    b.li("t0",2);b.store(43,"t0","s0",ACTIVE);b.go("done")
    b.mark("play")
    # Reuse the native credit and side selection functions. No simulated
    # pad events, VRAM writes or UI allocations beyond the safe text helper.
    b.move("a0","zero");b.jump(CREDIT,True);b.bne("v0","zero","credits_ok")
    b.li("t0",1);b.store(43,"t0","s0",NO_CREDIT);b.go("draw")
    b.mark("credits_ok")
    b.addr("s3",pp.GAME_BASE)
    b.imm(11,"t0","s1",3);b.op(35,"t0","zero","t0");b.op(36,"t0","s1","t0")
    b.store(41,"t0","s3",pp.PAIR_MODE)
    b.op(43,"t1","zero","t0");b.store(41,"t1","s3",pp.PAIR_ACTIVE)
    b.li("s2",1)
    b.beq("t0","zero","launch")
    b.move("a0","zero");b.li("a1",1);b.jump(SIDE_INIT,True)
    # 4P starts both human teams if a second credit is available (free play).
    b.li("t0",2);b.bne("s1","t0","launch")
    b.li("a0",1);b.jump(CREDIT,True);b.beq("v0","zero","launch")
    b.li("a0",1);b.li("a1",1);b.jump(SIDE_INIT,True);b.li("s2",3)
    b.mark("launch");b.store(43,"zero","s0",ACTIVE)
    b.move("a0","zero");b.move("a1","s2");b.jump(START,True)
    # Existing Practice hook clears all session state. Explicitly choose
    # this mode after it returns, independently of the legacy L1 shortcut.
    b.addr("t0",practice.STATE);b.imm(14,"t1","s1",3);b.imm(11,"t1","t1",1)
    b.store(43,"t1","t0",practice.MODE);b.go("done")
    b.mark("draw")
    def txt(key,x,y,pal):
        b.addr("a0",l[key]);b.li("a1",x);b.li("a2",y);b.li("a3",pal);b.jump(TEXT,True)
    txt("title",64,64,5)
    b.move("s2","zero");b.addr("s3",l["rows"])
    b.mark("row")
    b.load(35,"a0","s3",0);b.li("a1",80)
    b.shift(0,"a2","s2",5);b.shift(0,"t0","s2",3);b.op(33,"a2","a2","t0");b.imm(9,"a2","a2",120)
    b.li("a3",6);b.bne("s1","s2","row_text");b.li("a3",5)
    b.mark("row_text");b.jump(TEXT,True)
    b.imm(9,"s3","s3",4);b.imm(9,"s2","s2",1);b.li("t0",5);b.bne("s2","t0","row")
    b.load(35,"t0","s0",NO_CREDIT);b.beq("t0","zero","nav")
    txt("credit",64,338,2)
    b.mark("nav");txt("nav",64,366,1);txt("help",64,394,6);txt("back",64,422,6)
    b.mark("panel")
    # Native UI renderer stores text and background in the same bucket.
    # Validate cursor before appending the 16-byte full-screen backdrop.
    b.addr("s3",pp.GAME_BASE);b.load(35,"a0","s3",-0x4084);b.load(35,"a1","s3",-0x4010)
    b.imm(9,"t0","a0",0x48);b.op(43,"t1","a1","t0");b.bne("t1","zero","done")
    b.imm(9,"t0","a0",practice.UI_BUDGET-16);b.op(43,"t1","t0","a1");b.bne("t1","zero","done")
    b.imm(9,"a0","a0",0x1c);b.addr("a2",0x60201810);b.move("a3","zero")
    b.addr("t0",0x01e00200);b.store(43,"t0","sp",16)
    b.jump(practice.QUAD,True);b.store(43,"v0","s3",-0x4010)
    b.mark("done");b.restore(64,regs);b.ret()
    main=b.finish()
    assert MAIN+len(main)<=pp.CAVE_END,(hex(MAIN+len(main)),hex(pp.CAVE_END))
    return bytes(16)+entry+strs,main,a.labels|b.labels|l
