#!/usr/bin/env python3
"""TTT-PS1 v0.7 - options hub and native memory-card-backed controller layouts."""
import argparse,hashlib,shutil,struct,sys
from pathlib import Path
import pairplay_patch as pp
import practice_patch as practice
import mode_patch as legacy
import options_patch as old
from pairplay_patch import Asm,jj,exe_offset
V60="86c99a2eef006d054a3f4fa64260811936cd8ee6"
# Reliable, previously unused explicit linker gaps.
DECODE,DECODE_END=0x8001f61c,0x8001f6f4
BOOT,BOOT_END=0x80010694,0x80010730
LOADER,LOADER_END=0x80010f50,0x80011008
STATE,STATE_END=0x80029430,0x800294a8
# The ATTRACT overlay is exactly 0x56f8 bytes, the largest overlay
# (MATCH) 0x6674 bytes. This code is loaded only during the attract,
# into the unused part of that already allocated overlay window.
EXTENSION=0x801fce70  # overlay start 0x801f7770 + 0x5700
EXT_SIZE=0xf00
EXT_LBA=3598
EXT_SECTOR_HASH="5f215c002afd8fb8029e51dbdff5e794f2dd6d66fe830b38e5647e2ba1d177d1"
assert EXTENSION+EXT_SIZE <= 0x801fdde4
PAGE,ROW,AUTO,PENDING,LOADED,NOTICE,HUB_ROW=range(0,28,4)
EEPROM=0x8016e930 # H8 + 0x1900 + 2*0xdc, ends exactly at first records +0x200
CARD_STATUS=0x8016be21
CARD_DIRTY=0x8016be20
CARD_LOAD=0x80094bf4
CARD_PLUGGED=0x801fb78c
COLLECT=0x801fb6bc
TARGET_FIND=0x801fafb4
TARGET_WRITE=0x801fb34c
EEP_WRITE=0x80086e0c
SETTINGS_APPLY=0x801f8af0
DISPLAY=0x801f95ec
RANK_INIT=0x8004f6f8
OVL_CUR=0x800abbec
OVL_ASKED=0x800abbf0
OVL_REQUEST=0x80090d48
OVL_WAIT=0x80090f2c
CONFIG=0x80160e3f # D_803A66BB, actual gameplay option bytes
OPT_TABLE=0x80095198
BOOT_CALL=0x80087204
TEXT=legacy.TEXT
MENU_REGS=["ra","s0","s1","s2","s3"]

def build():
    _,_,ml,_=old.build()
    chunks=[]
    def chunk(addr,end,code):
        assert addr+len(code)<=end,(hex(addr),len(code),end-addr)
        chunks.append((addr,bytes(len(code)),code))
    # Decode only fully validated layouts. Native card's checksum protects
    # this region too; magic/version distinguish older saves.
    d=Asm(DECODE)
    d.addr("t0",EEPROM)
    for off,expected in [(0,0x54),(2,0x43),(4,1)]:
        d.imm(36,"t1","t0",off);d.li("t2",expected);d.bne("t1","t2","invalid")
    d.load(36,"t1","t0",6);d.imm(11,"t2","t1",2);d.beq("t2","zero","invalid")
    d.move("a3","t1");d.imm(9,"t0","t0",8);d.li("t2",32);d.move("t3","t0")
    d.mark("validate");d.load(36,"t1","t3",0);d.imm(11,"t1","t1",old.N);d.beq("t1","zero","invalid")
    d.imm(9,"t3","t3",2);d.imm(9,"t2","t2",-1);d.bne("t2","zero","validate")
    d.addr("t3",old.DATA);d.li("t2",32)
    d.mark("copy");d.load(36,"t1","t0",0);d.store(40,"t1","t3",0)
    d.imm(9,"t0","t0",2);d.imm(9,"t3","t3",1);d.imm(9,"t2","t2",-1);d.bne("t2","zero","copy")
    d.addr("t0",STATE);d.store(43,"a3","t0",AUTO);d.li("v0",1);d.ret()
    d.mark("invalid");d.move("v0","zero");d.ret()
    chunk(DECODE,DECODE_END,d.finish())
    b=Asm(BOOT)
    b.save(24,["ra"]);b.jump(CARD_LOAD,True);b.beq("v0","zero","boot_done")
    b.jump(DECODE,True);b.li("v0",1)
    b.mark("boot_done");b.restore(24,["ra"]);b.ret()
    b.mark("init_hub");b.addr("t0",STATE)
    for off in (PAGE,ROW,PENDING,LOADED,NOTICE,HUB_ROW):b.store(43,"zero","t0",off)
    b.jump(ml["done"])
    b.mark("dispatch");b.addr("t0",legacy.STATE);b.load(35,"t1","t0",legacy.ACTIVE)
    b.li("t2",2);b.bne("t1","t2","go_loader");b.jump(old.NAV)
    b.mark("go_loader");b.jump(LOADER)
    chunk(BOOT,BOOT_END,b.finish())
    st=struct.pack("<7I",0,0,1,0,0,0,0)
    chunk(STATE,STATE_END,st)
    a=Asm(LOADER)
    a.addr("t0",STATE);a.load(35,"t1","t0",LOADED)
    a.bne("t1","zero","run")
    a.save(24,["ra"])
    a.addr("t0",OVL_CUR);a.load(35,"t1","t0",0);a.beq("t1","zero","read")
    a.move("a0","zero");a.jump(OVL_REQUEST,True);a.jump(OVL_WAIT,True)
    a.mark("read");a.li("a0",4);a.move("a1","zero");a.jump(practice.CD_SEEK,True)
    a.li("a0",4);a.li("a1",EXT_SIZE);a.addr("a2",EXTENSION);a.jump(practice.CD_READ,True)
    # Existing cache flush path: request current overlay ID (not a CD load).
    a.addr("t0",OVL_ASKED);a.store(43,"zero","t0",0);a.jump(OVL_WAIT,True)
    a.addr("t0",STATE);a.li("t1",1);a.store(43,"t1","t0",LOADED)
    a.restore(24,["ra"])
    a.mark("run");a.jump(EXTENSION)
    chunk(LOADER,LOADER_END,a.finish())

    # Build extension; labels and strings are placed at the end, fixed
    # addresses in the same dynamically loaded chunk. The first 0xC00
    # bytes are reserved for code, last 0x300 for tables and text.
    STR=EXTENSION+0xc00
    buf=bytearray();s={}
    def string(key,text):
        s[key]=STR+len(buf);buf.extend(text.encode("ascii")+b"\0")
    def align():buf.extend(bytes((-len(buf))%4))
    def ptr_table(key,keys):
        align();s[key]=STR+len(buf);buf.extend(struct.pack("<"+"I"*len(keys),*(s[k] for k in keys)))
    hub=["MATCH SETTINGS","CONTROLLER SETUP","RECORDS","DISPLAY ADJUST","MEMORY CARD","BACK TO MODES"]
    game=["DIFFICULTY","ARCADE ROUNDS","VS ROUNDS","ROUND TIME","CHANGE ON CONTINUE","GUARD DAMAGE","NEUTRAL GUARD"]
    game_idx=[0,1,2,5,8,6,7]
    memory=["CARD SAVE","CARD LOAD","AUTO SAVE","BACK"]
    for prefix,rows in [("hub",hub),("game",game),("card",memory)]:
        keys=[]
        for i,v in enumerate(rows):key=prefix+str(i);string(key,v);keys.append(key)
        ptr_table(prefix,keys)
    for k,v in [("title","OPTIONS"),("settings","MATCH SETTINGS"),("cardtitle","MEMORY CARD"),("help","UP DOWN SELECT   CROSS ENTER"),("change","LEFT RIGHT CHANGE   CIRCLE BACK"),("back","CIRCLE BACK"),("autos","ON"),("auton","OFF"),("cardnote","CONTROLS AND GAME SETTINGS"),("loaded","LOADED"),("saved","SAVED"),("nocard","NO CARD"),("unfmt","UNFORMATTED"),("full","CARD FULL"),("empty","NO SAVE"),("ready","READY"),("other","OTHER SAVE"),("damaged","DAMAGED SAVE"),("error","CARD ERROR"),("nodata","NO CONTROL DATA"),("nosave","AUTO SAVED OFF")]:
        string(k,v)
    ptr_table("status",["nocard","unfmt","full","empty","ready","loaded","saved","other","damaged","error","nodata"])
    align();s["game_idx"]=STR+len(buf);buf.extend(bytes(game_idx))
    assert len(buf)<=0x300,len(buf)

    x=Asm(EXTENSION)
    def txt(key,xp,y,pal):
        x.addr("a0",s[key]);x.li("a1",xp);x.li("a2",y);x.li("a3",pal);x.jump(TEXT,True)
    def state(off,reg):x.load(35,reg,"s0",off)
    def put(off,reg):x.store(43,reg,"s0",off)
    def active(v):
        x.addr("t0",legacy.STATE);x.li("t1",v);x.store(43,"t1","t0",legacy.ACTIVE)
    def enter_page(v):
        x.li("t0",v);put(PAGE,"t0");put(ROW,"zero");x.move("s1","zero")
    x.save(64,MENU_REGS);x.addr("s0",STATE)
    state(PENDING,"t0");x.beq("t0","zero","input");put(PENDING,"zero");state(AUTO,"t0");x.beq("t0","zero","input")
    x.move("a0","zero");x.jump("save",True)
    x.mark("input")
    x.addr("t0",practice.PAD_RAW);x.load(37,"t1","t0",0);x.load(37,"t2","t0",2);x.op(37,"t1","t1","t2")
    x.addr("t0",legacy.STATE);x.load(35,"t2","t0",legacy.PREV);x.store(43,"t1","t0",legacy.PREV)
    x.op(39,"t2","t2","zero");x.op(36,"s3","t1","t2")
    state(PAGE,"s2");state(ROW,"s1")
    x.imm(12,"t0","s3",0x2000);x.beq("t0","zero","dispatch")
    x.bne("s2","zero","backhub");active(1);x.jump(ml["done"])
    x.mark("backhub");put(PAGE,"zero");state(HUB_ROW,"s1");put(ROW,"s1");x.go("draw_hub")
    x.mark("dispatch")
    x.li("t0",2);x.bne("s2","t0","not_display")
    x.move("a0","s3");x.jump(DISPLAY,True);x.jump(ml["panel"])
    x.mark("not_display")
    x.li("a0",6);x.beq("s2","zero","navigate")
    x.li("a0",7);x.li("t0",1);x.beq("s2","t0","navigate");x.li("a0",4)
    x.mark("navigate")
    # Navigation uses a common bounded list cursor.
    x.imm(12,"t0","s3",0x10);x.beq("t0","zero","down");x.imm(9,"s1","s1",-1)
    x.mark("down");x.imm(12,"t0","s3",0x40);x.beq("t0","zero","wrap");x.imm(9,"s1","s1",1)
    x.mark("wrap");x.li("t0",-1);x.bne("s1","t0","wraphi");x.imm(9,"s1","a0",-1)
    x.mark("wraphi");x.bne("s1","a0","store");x.move("s1","zero")
    x.mark("store");put(ROW,"s1");x.bne("s2","zero","subpage")
    x.imm(12,"t0","s3",0x4008);x.beq("t0","zero","draw_hub")
    put(HUB_ROW,"s1")
    x.bne("s1","zero","hub1");enter_page(1);x.go("draw_game")
    x.mark("hub1");x.li("t0",1);x.bne("s1","t0","hub2");active(2);x.jump(ml["done"])
    x.mark("hub2");x.li("t0",2);x.bne("s1","t0","hub3")
    active(0);x.jump(RANK_INIT,True)
    # Native ranking update uses scene 7 immediately, as the attract does.
    x.addr("t0",legacy.SCENE);x.li("t1",7);x.store(41,"t1","t0",0);x.store(41,"zero","t0",0x16)
    x.jump(ml["done"])
    x.mark("hub3");x.li("t0",3);x.bne("s1","t0","hub4")
    enter_page(2);x.addr("t0",0x801f5bb8);x.store(40,"zero","t0",0);x.jump(ml["done"])
    x.mark("hub4");x.li("t0",4);x.bne("s1","t0","exit")
    enter_page(3);x.go("draw_card")
    x.mark("exit");active(1);x.jump(ml["done"])
    x.mark("subpage");x.li("t0",1);x.bne("s2","t0","card_input")
    x.imm(12,"t0","s3",0xa0);x.beq("t0","zero","draw_game")
    # Native option indices -> pointer, bounded min/max, setting byte.
    x.move("a0","s1");x.jump("game_entry",True)
    # returns v0 option pointer, v1 value byte address and a0 current value.
    x.load(36,"t1","v0",4);x.load(36,"t2","v0",5)
    x.imm(12,"t0","s3",0x80);x.beq("t0","zero","game_inc")
    x.bne("a0","t1","game_dec");x.move("a0","t2");x.go("game_set")
    x.mark("game_dec");x.imm(9,"a0","a0",-1);x.go("game_set")
    x.mark("game_inc");x.bne("a0","t2","game_next");x.move("a0","t1");x.go("game_set")
    x.mark("game_next");x.imm(9,"a0","a0",1)
    x.mark("game_set");x.store(40,"a0","v1",0);x.jump(SETTINGS_APPLY,True);x.go("draw_game")
    x.mark("card_input")
    x.imm(12,"t0","s3",0x4008);x.beq("t0","zero","card_toggle_lr")
    x.bne("s1","zero","load_choice");x.li("a0",1);x.jump("save",True);x.go("draw_card")
    x.mark("load_choice");x.li("t0",1);x.bne("s1","t0","toggle_choice")
    x.jump(CARD_PLUGGED,True);x.addr("t0",CARD_STATUS);x.load(36,"t1","t0",0);x.li("t2",5);x.bne("t1","t2","card_status")
    x.jump(DECODE,True);x.bne("v0","zero","card_status");x.li("t0",11);put(NOTICE,"t0");x.go("draw_card")
    x.mark("toggle_choice");x.li("t0",2);x.beq("s1","t0","toggle");x.go("backhub")
    x.mark("card_toggle_lr");x.li("t0",2);x.bne("s1","t0","draw_card");x.imm(12,"t0","s3",0xa0);x.beq("t0","zero","draw_card")
    x.mark("toggle");state(AUTO,"t0");x.imm(14,"t0","t0",1);put(AUTO,"t0");x.li("a0",1);x.jump("save",True);x.go("draw_card")
    x.mark("card_status");x.addr("t0",CARD_STATUS);x.load(36,"t1","t0",0);x.imm(9,"t1","t1",1);put(NOTICE,"t1");x.go("draw_card")

    x.mark("draw_hub")
    txt("title",48,40,5)
    x.addr("a0",s["hub"]);x.li("a1",6);x.move("a2","s1");x.li("a3",100);x.jump("draw_rows",True)
    state(NOTICE,"t0");x.beq("t0","zero","hubfooter")
    x.imm(9,"t0","t0",-1);x.shift(0,"t0","t0",2);x.addr("t1",s["status"]);x.op(33,"t0","t0","t1");x.load(35,"a0","t0",0)
    x.li("a1",48);x.li("a2",350);x.li("a3",3);x.jump(TEXT,True)
    x.mark("hubfooter");txt("help",48,400,1);txt("back",48,426,6);x.jump(ml["panel"])
    x.mark("draw_game")
    txt("settings",48,40,5)
    x.addr("a0",s["game"]);x.li("a1",7);x.move("a2","s1");x.li("a3",84);x.jump("draw_rows",True)
    # Values are the port's actual option text; longest 13 characters.
    x.move("s3","zero")
    x.mark("values");x.move("a0","s3");x.jump("game_entry",True)
    x.shift(0,"t0","a0",2);x.op(33,"t0","t0","v0");x.load(35,"a0","t0",12)
    x.li("a1",310);x.shift(0,"a2","s3",5);x.shift(0,"t0","s3",3);x.op(33,"a2","a2","t0");x.imm(9,"a2","a2",84)
    x.li("a3",3);x.bne("s3","s1","val");x.li("a3",7)
    x.mark("val");x.jump(TEXT,True);x.imm(9,"s3","s3",1);x.li("t0",7);x.bne("s3","t0","values")
    txt("change",48,426,1);x.jump(ml["panel"])
    x.mark("draw_card")
    txt("cardtitle",48,40,5);txt("cardnote",48,74,3)
    x.addr("a0",s["card"]);x.li("a1",4);x.move("a2","s1");x.li("a3",124);x.jump("draw_rows",True)
    x.addr("a0",s["auton"]);state(AUTO,"t0");x.beq("t0","zero","autotext");x.addr("a0",s["autos"])
    x.mark("autotext");x.li("a1",310);x.li("a2",204);x.li("a3",3);x.jump(TEXT,True)
    state(NOTICE,"t0");x.beq("t0","zero","cardfooter");x.imm(9,"t0","t0",-1);x.shift(0,"t0","t0",2);x.addr("t1",s["status"]);x.op(33,"t0","t0","t1");x.load(35,"a0","t0",0)
    x.li("a1",48);x.li("a2",322);x.li("a3",3);x.jump(TEXT,True)
    x.mark("cardfooter");txt("help",48,400,1);txt("back",48,426,6);x.jump(ml["panel"])
    # Plain selectable rows. Args table,count,selected,first y. All
    # register saves use an independent ABI-compatible local frame.
    x.mark("draw_rows");x.save(48,["ra","s4","s5","s6","s7"])
    x.move("s4","a0");x.move("s5","a1");x.move("s6","a2");x.move("s7","a3")
    x.mark("line");x.load(35,"a0","s4",0);x.li("a1",48);x.move("a2","s7");x.li("a3",6)
    x.bne("s6","zero","line_text");x.li("a3",5)
    x.mark("line_text");x.jump(TEXT,True);x.imm(9,"s4","s4",4);x.imm(9,"s5","s5",-1);x.imm(9,"s6","s6",-1);x.imm(9,"s7","s7",40);x.bne("s5","zero","line")
    x.restore(48,["ra","s4","s5","s6","s7"]);x.ret()
    x.mark("game_entry");x.addr("t0",s["game_idx"]);x.op(33,"t0","t0","a0");x.load(36,"t0","t0",0)
    x.addr("v1",CONFIG);x.op(33,"v1","v1","t0");x.shift(0,"t0","t0",2);x.addr("v0",OPT_TABLE);x.op(33,"v0","v0","t0");x.load(35,"v0","v0",0)
    x.load(36,"a0","v1",0);x.load(36,"t1","v0",5);x.op(43,"t1","t1","a0");x.beq("t1","zero","game_ret");x.load(36,"a0","v0",6)
    x.mark("game_ret");x.ret()
    # Called from the existing key configuration's Circle path.
    x.mark("key_exit");x.addr("t0",STATE);x.store(43,"zero","t0",PAGE);x.li("t1",1);x.store(43,"t1","t0",ROW);x.store(43,"t1","t0",PENDING);x.jump(ml["done"])
    # Save only after edits, or when explicitly requested. The existing
    # EEPROM writer sets card_dirty, native collect includes settings and
    # records, native target finder preserves the other valid copy.
    x.mark("save")
    x.save(64,["ra","s4","s5"]);x.move("s4","a0")
    x.addr("s5",STATE)
    # Contiguous 36-byte temporary buffer, 4-byte header plus 32 actions.
    x.li("t0",0x54);x.store(40,"t0","sp",16);x.li("t0",0x43);x.store(40,"t0","sp",17);x.li("t0",1);x.store(40,"t0","sp",18)
    x.load(35,"t0","s5",AUTO);x.store(40,"t0","sp",19)
    x.addr("t0",old.DATA);x.imm(9,"t1","sp",20);x.li("t2",32)
    x.mark("save_copy");x.load(36,"t3","t0",0);x.store(40,"t3","t1",0);x.imm(9,"t0","t0",1);x.imm(9,"t1","t1",1);x.imm(9,"t2","t2",-1);x.bne("t2","zero","save_copy")
    x.bne("s4","zero","stage_write")
    x.addr("t0",EEPROM);x.imm(9,"t1","sp",16);x.li("t2",36)
    x.mark("compare");x.load(36,"t3","t0",0);x.load(36,"t4","t1",0);x.bne("t3","t4","stage_write")
    x.imm(9,"t0","t0",2);x.imm(9,"t1","t1",1);x.imm(9,"t2","t2",-1);x.bne("t2","zero","compare")
    # Retry a previously staged failed save (native dirty flag).
    x.addr("t0",CARD_DIRTY);x.load(36,"t1","t0",0);x.beq("t1","zero","save_ret")
    x.go("commit")
    x.mark("stage_write");x.addr("a0",EEPROM);x.imm(9,"a1","sp",16);x.li("a2",36);x.jump(EEP_WRITE,True)
    x.mark("commit");x.jump(COLLECT,True);x.jump(TARGET_FIND,True);x.beq("v0","zero","save_status");x.jump(TARGET_WRITE,True)
    x.mark("save_status");x.addr("t0",CARD_STATUS);x.load(36,"t1","t0",0);x.imm(9,"t1","t1",1);x.store(43,"t1","s5",NOTICE)
    x.mark("save_ret");x.restore(64,["ra","s4","s5"]);x.ret()
    code=x.finish()
    assert len(code)<=0xc00,(len(code),0xc00)
    extension=code.ljust(0xc00,b"\0")+buf.ljust(0x300,b"\0")
    return chunks,b.labels,ml,x.labels,bytes(extension)

def patch_exe(exe):
    c,boot,ml,xl,ext=build();b=bytearray(exe)
    def write(addr,before,after):
        off=exe_offset(addr)
        if b[off:off+len(before)]!=before:raise ValueError(f"Unexpected bytes at {addr:08x}")
        b[off:off+len(after)]=after
    def word(addr,before,after):write(addr,struct.pack("<I",before),struct.pack("<I",after))
    for addr,before,after in c:write(addr,before,after)
    word(BOOT_CALL,jj(3,CARD_LOAD),jj(3,BOOT))
    # Existing main menu dispatch: 1 -> mode, 2 -> key config, 3 -> hub.
    addr=ml["menu"]
    word(addr,0x240a0002,0x240a0001)
    off=exe_offset(addr+4);w=struct.unpack_from("<I",b,off)[0]
    assert w>>26==5
    word(addr+4,w,(4<<26)|(w&0x3ffffff))
    word(addr+12,jj(2,old.NAV),jj(2,boot["dispatch"]))
    # The options selection already uses the mode selector's stack frame.
    addr=ml["play"]-16
    # Locate the precise active=2 assignment then replace its branch with init.
    pat=struct.pack("<II",0x24080002,0xae080000)
    m=b.find(pat,exe_offset(ml["enter"]),exe_offset(ml["play"]))
    assert m>=0
    pos=0x80010000+m-0x800
    word(pos,0x24080002,0x24080003)
    w=struct.unpack_from("<I",b,m+8)[0];assert w>>26==4
    word(pos+8,w,jj(2,boot["init_hub"]))
    # Exit key config to options, with autosave pending.
    pat=struct.pack("<III",0x24090001,0xad090000,jj(2,ml["done"]))
    m=b.find(pat,exe_offset(old.NAV),exe_offset(old.NAV_END));assert m>=0
    pos=0x80010000+m-0x800
    word(pos,0x24090001,0x24090003);word(pos+8,jj(2,ml["done"]),jj(2,xl["key_exit"]))
    return bytes(b),ext,boot|ml|xl

def apply(source,dest,guide=None):
    source,dest=Path(source),Path(dest);cue=dest.with_suffix(".cue")
    if source.resolve()==dest.resolve() or dest.exists() or cue.exists():raise ValueError("Choose a new output filename")
    if source.stat().st_size!=pp.SECTORS*pp.RAW_SECTOR:raise ValueError("Unexpected disc size")
    with source.open("rb") as f:
        exe,digest=pp.program_digest(f)
        if digest in (V60,old.V50,legacy.V41):
            base=exe
            pages=None
        else:
            supported=(pp.ORIGINAL_SHA1,practice.PAIR_SHA1,practice.V1_SHA1,practice.V2_SHA1,practice.V3_SHA1,practice.V4_SHA1)
            if digest not in supported:raise ValueError("Unsupported disc build: "+digest)
            mse=pp.extract_data(f,practice.MSE_LBA,practice.MSE_SIZE)
            from named_moves import FILE_LBA,FILE_OFF,N,PAGES,RECORD,RAW_SHA256
            first=FILE_LBA+FILE_OFF//pp.DATA
            old_pages=pp.extract_data(f,first,N*PAGES*RECORD) if digest==practice.V4_SHA1 else None
            base,_,_,pages,_=practice.patch_exe(exe,digest,mse,guide,old_pages)
        if digest!=V60:
            if digest!=old.V50:base,_=legacy.patch_exe(base)
            base,_=old.patch_exe(base)
        new,ext,labels=patch_exe(base)
        changes=[]
        def add(lba,payload):
            f.seek(lba*pp.RAW_SECTOR);raw=f.read(pp.RAW_SECTOR)
            if raw[15]!=2 or raw[18]&0x20 or pp.update_sector(raw,raw[24:2072])!=raw:raise ValueError("Damaged original sector")
            changes.append((lba,pp.update_sector(raw,payload)))
        for k in range(0,len(exe),pp.DATA):
            if exe[k:k+pp.DATA]!=new[k:k+pp.DATA]:add(pp.EXE_LBA+k//pp.DATA,new[k:k+pp.DATA])
        f.seek(EXT_LBA*pp.RAW_SECTOR)
        if hashlib.sha256(f.read(2*pp.RAW_SECTOR)).hexdigest()!=EXT_SECTOR_HASH:
            raise ValueError("Unexpected unused MOVES.BIN extension area")
        ext=ext.ljust(2*pp.DATA,b"\0")
        for k in range(2):add(EXT_LBA+k,ext[k*pp.DATA:(k+1)*pp.DATA])
        if pages is not None:
            f.seek(first*pp.RAW_SECTOR);raw=f.read(len(pages)//pp.DATA*pp.RAW_SECTOR)
            if digest!=practice.V4_SHA1 and hashlib.sha256(raw).hexdigest()!=RAW_SHA256:raise ValueError("Unexpected MOVES.BIN tail; use original or v0.1-v0.3")
            for k in range(0,len(pages),pp.DATA):add(first+k//pp.DATA,pages[k:k+pp.DATA])
    temp=dest.with_suffix(dest.suffix+".part")
    if temp.exists():raise ValueError("Temporary file already exists")
    try:
        shutil.copyfile(source,temp)
        with temp.open("r+b") as f:
            for lba,raw in changes:f.seek(lba*pp.RAW_SECTOR);f.write(raw)
            f.flush()
            assert pp.extract_data(f,pp.EXE_LBA,pp.EXE_SIZE)==new
            assert pp.extract_data(f,EXT_LBA,len(ext))==ext
            if pages is not None:assert pp.extract_data(f,first,len(pages))==pages
            for lba,raw in changes:
                f.seek(lba*pp.RAW_SECTOR);assert f.read(pp.RAW_SECTOR)==raw
        temp.rename(dest)
        cue.write_text(f'FILE "{dest.name}" BINARY\n  TRACK 01 MODE2/2352\n    INDEX 01 00:00:00\n',encoding="ascii")
    except Exception:
        if temp.exists():temp.unlink()
        raise
    print(f"Created {dest.name}, {cue.name}. Changed {len(changes)} sectors; original unchanged.")
def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument("bin",type=Path);ap.add_argument("--output",type=Path);ap.add_argument("--guide",type=Path)
    args=ap.parse_args()
    if args.guide is None:
        bundled=Path(__file__).resolve().parent / "move-list-guide.html"
        if bundled.is_file():args.guide=bundled
        else:
            for path in Path(__file__).resolve().parent.glob("*.html"):
                args.guide=path;break
    try:apply(args.bin,args.output or args.bin.with_name("TTT-PS1-Practice-v0.7.bin"),args.guide)
    except (OSError,ValueError,AssertionError,struct.error) as e:
        print("Patch failed:",e,file=sys.stderr);return 1
    return 0
if __name__=="__main__":sys.exit(main())
