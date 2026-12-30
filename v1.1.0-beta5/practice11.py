#!/usr/bin/env python3
"""TTT-PS1 1.1.0 original extension, no base-game data distributed."""
import argparse,hashlib,struct,shutil,sys,zipfile
from pathlib import Path
from psx import Asm,jj,exe_offset,extract_data,update_sector,RAW_SECTOR
from commands import extract_commands,display_command
from named_moves import build_pages,encode_pages,N,PAGES,RECORD,STRING,ROWS,FILE_OFF
from packed_pages import pack_pages
STATE=0x801f8000
BASE=STATE+64
DATA=0x801f9018
BUFFER=0x801f9210
PACK=0x801f92e0
PAGE_RAM_BYTES=(1+2*ROWS)*STRING # only live decoded fields, not padded source records
# Largest sector-aligned payload that leaves at least 0x600 bytes
# before the original reserved stack bottom (0x801fde00).
CODE_SIZE=0x5800
CODE_OFF=FILE_OFF-CODE_SIZE
MODE,P0,P1,PAGE,VIEW,CURSOR,DUMMY,RECOVERY,PAIR_SAVED,PAIR_ACTIVE_SAVED,PAIR_USED_SAVED,SELECT_ROUTE=range(0,48,4)
COMBO_HITS,COMBO_DAMAGE,LAST_DAMAGE,COMBO_CHAIN=range(48,64,4)
ROUND_PHASE=0x80092440
PORT_PAUSED=0x801de9f8
FIGHT_HUD=0x8003ac18
RUMBLE_HIT=0x801e0bdc
UI_BUDGET=0x1000
CD_SEEK=0x8006f690
CD_READ=0x8006f6b0
ROUND_END=0x8003bf70
AI_PAD=0x801f5758
TEXT=0x800466a4
QUAD=0x800471d0
TIMER=0x80093300
SELECT=0x80109248
PRESS=0x80093360
SELECT_HELD=0x80093358
PAD_HELD=0x80093328
HUMANS=0x80093384
CHOSEN=0x80093380
SELECT_SIDE=0x801e2afc
SELECT_SAVE=0x801e32fc
SELECT_EDGES=0x80077774
FIX_COSTUMES=0x8007bf14
LADDER=0x8012b3e0
PAUSE_EXIT=0x8007795c
PAUSE_SET=0x8007782c
LEAVE=0x80077784
JOIN=0x80048bfc
def build_data(counts):
    b=bytearray();labels={}
    for label,value in [("main","PRACTICE"),("arcade","PAUSED"),("arcade_nav","X COMMAND LIST"),("arcade_exit","START RESUME   SELECT EXIT"),("list","COMMAND LIST"),("dummy","DUMMY ACTION"),
      ("stand","STAND"),("crouch","CROUCH"),("stand_guard","STAND GUARD"),("crouch_guard","CROUCH GUARD"),("cpu","CPU"),
      ("nav","UP DOWN SELECT   X ENTER"),("change","LEFT RIGHT CHANGE DUMMY"),
      ("exit","START RESUME   SELECT EXIT"),("none","NO COMMANDS ON PAGE"),
      ("legend","LP LEFT PUNCH  RP RIGHT PUNCH"),("legend2","LK LEFT KICK   RK RIGHT KICK"),
      ("legend3","H HOLD FAST QUICK > DELAY"),
      ("pnav","LEFT RIGHT PAGE CIRCLE BACK"),("combo_fmt","%c%f%H%VHITS %D  DAMAGE %D\nLAST HIT %D")]:
        labels[label]=DATA+len(b);b+=value.encode("ascii")+bytes(1)
    b+=bytes((-len(b))%2);labels["modes"]=DATA+len(b)
    b+=struct.pack("<5H",*(labels[k]-DATA for k in ("stand","crouch","stand_guard","crouch_guard","cpu")))
    labels["counts"]=DATA+len(b);b+=bytes(counts)
    b+=bytes((-len(b))%2)
    labels["first_page"]=DATA+len(b)
    b+=struct.pack("<%dH"%N,*(sum(counts[:i]) for i in range(N)))
    b+=bytes((-len(b))%4)
    labels["key"]=DATA+len(b);b+=bytes(4)
    labels["buffer"]=BUFFER
    assert DATA+len(b)<=STATE+CODE_SIZE
    return bytes(b),labels
def build_code(counts,packed):
    data,l=build_data(counts);a=Asm(BASE)
    a.mark("init")
    a.addr("t0",STATE)
    a.li("t1",4);a.bne("a0","t1","init_done")
    a.li("t1",1);a.store(43,"t1","t0",MODE)
    a.addr("t2",0x80093396);a.load(37,"t1","t2",0);a.store(43,"t1","t0",PAIR_SAVED);a.store(41,"zero","t2",0)
    a.addr("t2",0x800932de);a.load(37,"t1","t2",0);a.store(43,"t1","t0",PAIR_ACTIVE_SAVED);a.store(41,"zero","t2",0)
    a.addr("t2",0x80093398);a.load(37,"t1","t2",0);a.store(43,"t1","t0",PAIR_USED_SAVED);a.store(41,"zero","t2",0)
    a.mark("init_done");a.ret()
    a.mark("round")
    a.addr("t0",STATE);a.store(43,"a0","t0",P0);a.store(43,"a1","t0",P1)
    a.load(35,"t1","t0",MODE);a.beq("t1","zero","round_normal")
    for off in (PAGE,VIEW,CURSOR):a.store(43,"zero","t0",off)
    for arg in ("a0","a1"):
        a.load(35,"t2",arg,0x3d8);a.store(43,"t2",arg,0x3d0);a.store(43,"t2",arg,0x3d4)
    # Refill both teams' reserve data, so tags don't restore an old dead fighter.
    a.addr("t0",SELECT)
    for off in (0,4,8,12):
        a.load(35,"t1","t0",0x50+off)
        a.store(43,"t1","t0",0x30+off);a.store(43,"t1","t0",0x40+off)
    # The native phase routine subtracts one immediately after our return.
    a.addr("t0",TIMER);a.li("t1",3601);a.store(43,"t1","t0",0);a.move("v0","zero");a.ret()
    a.mark("round_normal");a.jump(ROUND_END)
    a.mark("ai")
    a.addr("t0",STATE);a.load(35,"t1","t0",MODE);a.beq("t1","zero","ai_normal")
    a.load(35,"t1","t0",DUMMY)
    a.li("t2",4);a.beq("t1","t2","ai_normal")
    # Move attribute bit 4 is the engine's prone/grounded state.
    # The engine's own winner-rise routine uses direction 8 (UP).
    # Hold UP throughout prone states. The native cancel windows decide
    # when a recovery is legal (including landing/tech recovery).
    a.load(35,"t2","a0",0xbc);a.imm(12,"t2","t2",4);a.beq("t2","zero","ai_stand")
    # A delayed safety net for prolonged, uninterrupted ground stun.
    # Do not clear the engine's knock timer while airborne or being hit.
    a.load(36,"t2","a0",0x11a);a.bne("t2","zero","ai_reset_up")
    a.load(36,"t2","a0",0x114);a.bne("t2","zero","ai_reset_up")
    a.load(35,"t2","t0",RECOVERY);a.imm(9,"t2","t2",1);a.store(43,"t2","t0",RECOVERY)
    a.imm(11,"t2","t2",120);a.bne("t2","zero","ai_up")
    a.store(41,"zero","a0",0x140) # native winner-rise clears this too
    a.mark("ai_reset_up");a.store(43,"zero","t0",RECOVERY)
    a.mark("ai_up");a.li("t2",0x2000);a.go("ai_input")
    a.mark("ai_stand");a.store(43,"zero","t0",RECOVERY)
    a.beq("t1","zero","ai_idle")
    # AI n=0 directions are relative: back 0x800, down 0x1000.
    a.li("t2",1);a.beq("t1","t2","ai_crouch")
    a.li("t2",2);a.beq("t1","t2","ai_guard")
    a.li("t2",0x1800);a.go("ai_input")
    a.mark("ai_crouch");a.li("t2",0x1000);a.go("ai_input")
    a.mark("ai_guard")
    # Guard high/mid attacks, but don't continuously retreat while idle.
    # The engine tests the signed attack_damage field (+0xba) even during
    # startup, ahead of active_start (fighter_motion_update).
    a.load(35,"t2","t0",P0);a.beq("t2","zero","ai_idle")
    a.load(33,"t2","t2",0xba);a.beq("t2","zero","ai_idle")
    a.li("t2",0x0800);a.go("ai_input")
    a.mark("ai_idle");a.move("t2","zero")
    a.mark("ai_input");a.store(41,"t2","a1",0);a.store(41,"t2","a2",0);a.ret()
    a.mark("ai_normal");a.jump(AI_PAD)
    a.mark("leave")
    a.addr("t0",STATE);a.load(35,"t1","t0",MODE);a.beq("t1","zero","leave_done")
    a.load(35,"t1","t0",PAIR_SAVED);a.addr("t2",0x80093396);a.store(41,"t1","t2",0)
    a.load(35,"t1","t0",PAIR_ACTIVE_SAVED);a.addr("t2",0x800932de);a.store(41,"t1","t2",0)
    a.load(35,"t1","t0",PAIR_USED_SAVED);a.addr("t2",0x80093398);a.store(41,"t1","t2",0)
    a.store(43,"zero","t0",MODE)
    a.mark("leave_done");a.jump(LEAVE)
    a.mark("join")
    a.addr("t0",STATE);a.load(35,"t1","t0",MODE);a.beq("t1","zero","join_native")
    a.move("v0","zero");a.ret()
    a.mark("join_native");a.jump(JOIN)
    # Character select: use the game's own two-side cursor and costume logic.
    # Right is temporarily human only while selecting. Route P1 to the right
    # *on the frame after* the left team completes, so its final pick cannot
    # accidentally confirm the first dummy.
    a.mark("select_side")
    a.addr("t0",STATE);a.load(35,"t1","t0",MODE);a.beq("t1","zero","select_side_native")
    a.bne("a1","zero","select_right")
    a.load(35,"t1","a0",0x14);a.bne("t1","zero","select_left_route")
    # First initialization of the left side. Both native selection states
    # must see the players as present before their case 0 is executed.
    a.addr("t2",HUMANS);a.li("t1",1);a.store(41,"t1","t2",0);a.store(41,"t1","t2",2)
    a.addr("t2",CHOSEN);a.store(41,"zero","t2",2)
    a.store(43,"zero","t0",SELECT_ROUTE);a.go("select_side_native")
    a.mark("select_left_route")
    a.addr("t2",SELECT);a.load(35,"t1","t2",0x78)
    a.li("t2",2);a.op(38,"t1","t1","t2");a.imm(11,"t1","t1",1)
    a.store(43,"t1","t0",SELECT_ROUTE)
    a.mark("select_side_native");a.jump(SELECT_SIDE)
    a.mark("select_right")
    # Temporarily substitute the right held and edge words only around the
    # native right-side update. Never duplicate the fight's actual controls.
    regs=["ra","s0","s1","s2","s3"];a.save(48,regs)
    a.addr("s0",SELECT_HELD);a.addr("s1",PRESS)
    a.load(35,"s2","s0",4);a.load(35,"s3","s1",4)
    a.load(35,"t1","t0",SELECT_ROUTE);a.beq("t1","zero","select_right_idle")
    a.load(35,"t1","s0",0);a.load(35,"t2","s1",0)
    a.store(43,"t1","s0",4);a.store(43,"t2","s1",4);a.go("select_right_call")
    a.mark("select_right_idle");a.store(43,"zero","s0",4);a.store(43,"zero","s1",4)
    a.mark("select_right_call");a.jump(SELECT_SIDE,True)
    a.store(43,"s2","s0",4);a.store(43,"s3","s1",4)
    a.restore(48,regs);a.ret()
    # Preserve native Select-to-undo and Start+Select-to-exit. In practice
    # P1 undoes a dummy pick first; if there are none, undo their own team.
    a.mark("select_edges")
    a.addr("t0",STATE);a.load(35,"t1","t0",MODE);a.bne("t1","zero","select_edges_practice")
    a.jump(SELECT_EDGES)
    a.mark("select_edges_practice");a.save(24,["ra"]);a.jump(SELECT_EDGES,True)
    a.imm(12,"v0","v0",1);a.beq("v0","zero","select_edges_done")
    a.addr("t0",PAD_HELD);a.load(35,"t1","t0",0);a.imm(12,"t1","t1",0x8000);a.bne("t1","zero","select_edges_done")
    a.addr("t0",0x801de9fc);a.load(36,"t1","t0",0);a.bne("t1","zero","select_edges_done")
    a.addr("t0",SELECT);a.load(35,"t1","t0",0x7c);a.beq("t1","zero","select_edges_done")
    a.li("v0",2)
    a.mark("select_edges_done");a.restore(24,["ra"]);a.ret()
    # Save picks with both sides present, then undo the temporary player 2
    # state before the arcade state machine builds its proper solo match.
    a.mark("select_save")
    a.addr("t0",STATE);a.load(35,"t1","t0",MODE);a.bne("t1","zero","select_save_practice")
    a.jump(SELECT_SAVE)
    a.mark("select_save_practice");a.save(24,["ra"]);a.jump(SELECT_SAVE,True)
    a.addr("t0",HUMANS);a.store(41,"zero","t0",2)
    a.addr("t0",CHOSEN);a.store(41,"zero","t0",2)
    a.addr("t0",0x80093348);a.store(41,"zero","t0",2)
    a.addr("t0",SELECT);a.li("t1",1);a.store(43,"t1","t0",0x74)
    a.restore(24,["ra"]);a.ret()
    # Arcade normally copies the ladder's CPU roster over char_select.
    # Substitute the four chosen roster/costume bytes in the current ladder
    # entry during that native call. This keeps its full costume-clash path,
    # CPU load flag and stage choice. Restore the ladder after the call.
    a.mark("fix_costumes")
    a.addr("t0",STATE);a.load(35,"t1","t0",MODE);a.beq("t1","zero","fix_costumes_native")
    a.load(35,"t0","a0",0x2c);a.imm(11,"t1","t0",8);a.beq("t1","zero","fix_costumes_native")
    a.shift(0,"t1","t0",2);a.op(33,"t1","t1","t0")
    regs=["ra","s0","s1","s2","s3","s4"];a.save(48,regs)
    a.addr("s0",LADDER);a.op(33,"s0","s0","t1")
    a.addr("t0",SELECT)
    for idx,off in enumerate((8,12,0x18,0x1c)):
        a.load(36,f"s{idx+1}","s0",idx)
        a.load(35,"t1","t0",off);a.store(40,"t1","s0",idx)
    a.jump(FIX_COSTUMES,True)
    for idx in range(4):a.store(40,f"s{idx+1}","s0",idx)
    a.restore(48,regs);a.ret()
    a.mark("fix_costumes_native");a.jump(FIX_COSTUMES)
    # SELECT overlay: suppress only Practice's countdown write.
    a.mark("select_clock")
    a.addr("t0",STATE);a.load(35,"t0","t0",MODE);a.bne("t0","zero","select_clock_done")
    a.emit(0xa843000b);a.emit(0xb8430008)  # original unaligned 32-bit store
    a.mark("select_clock_done");a.jump(0x801e0940+0x239a0-0x1f000)
    a.mark("pause_set")
    a.addr("t0",STATE)
    for k in (VIEW,PAGE,CURSOR):a.store(43,"zero","t0",k)
    a.jump(PAUSE_SET)
    a.mark("draw")
    regs=["ra","s0","s1","s2","s3","s4"];a.save(96,regs)
    a.addr("s4",STATE)
    a.addr("t0",0x801de9f8);a.load(36,"t1","t0",0)
    a.imm(9,"t1","t1",-1);a.imm(12,"t1","t1",1);a.shift(0,"t1","t1",2)
    a.addr("t0",PRESS);a.op(33,"t0","t0","t1");a.load(35,"s3","t0",0)
    a.load(35,"t1","s4",VIEW);a.bne("t1","zero","list_input")
    a.load(35,"t1","s4",MODE);a.bne("t1","zero","practice_input")
    a.imm(12,"t0","s3",0x40);a.beq("t0","zero","arcade_draw")
    a.li("t0",1);a.store(43,"t0","s4",VIEW);a.store(43,"zero","s4",PAGE);a.go("list_draw")
    a.mark("practice_input")
    # Pause menu: cursor toggles between two rows on UP/DOWN.
    a.load(35,"s1","s4",CURSOR);a.imm(12,"t0","s3",0x3000);a.beq("t0","zero","cursor_done")
    a.imm(14,"s1","s1",1);a.store(43,"s1","s4",CURSOR)
    a.mark("cursor_done")
    a.bne("s1","zero","dummy_input")
    a.imm(12,"t0","s3",0x40);a.beq("t0","zero","main_draw")
    a.li("t0",1);a.store(43,"t0","s4",VIEW);a.store(43,"zero","s4",PAGE);a.go("list_draw")
    a.mark("dummy_input")
    a.imm(12,"t0","s3",0x0c40);a.beq("t0","zero","main_draw")
    a.load(35,"t1","s4",DUMMY);a.imm(12,"t0","s3",0x800);a.beq("t0","zero","next_dummy")
    a.imm(9,"t1","t1",-1);a.li("t2",-1);a.bne("t1","t2","save_dummy");a.li("t1",4);a.go("save_dummy")
    a.mark("next_dummy");a.imm(9,"t1","t1",1);a.li("t2",5);a.bne("t1","t2","save_dummy");a.move("t1","zero")
    a.mark("save_dummy");a.store(43,"t1","s4",DUMMY);a.store(43,"zero","s4",RECOVERY);a.go("main_draw")
    def txt(label,x,y,pal=6):
        a.addr("a0",l[label]);a.li("a1",x);a.li("a2",y);a.li("a3",pal);a.jump("text",True)
    a.mark("arcade_draw")
    txt("arcade",64,92,5);txt("arcade_nav",64,174,3);txt("arcade_exit",64,394,6);a.go("panel")
    a.mark("main_draw")
    txt("main",64,92,5)
    a.addr("a0",l["list"]);a.li("a1",64);a.li("a2",174);a.li("a3",5)
    a.beq("s1","zero","main_row1");a.li("a3",6)
    a.mark("main_row1");a.jump("text",True)
    a.addr("a0",l["dummy"]);a.li("a1",64);a.li("a2",224);a.li("a3",6)
    a.beq("s1","zero","main_row2");a.li("a3",5)
    a.mark("main_row2");a.jump("text",True)
    a.load(35,"t0","s4",DUMMY);a.addr("t1",l["modes"]);a.jump("lookup",True)
    a.li("a1",272);a.li("a2",224);a.li("a3",3);a.jump("text",True)
    txt("nav",64,326,1)
    txt("change",64,352,1)
    txt("exit",64,394,6)
    a.go("panel")
    a.mark("list_input")
    a.imm(12,"t0","s3",0x20);a.beq("t0","zero","page_input")
    a.store(43,"zero","s4",VIEW);a.load(35,"s1","s4",CURSOR);a.load(35,"t1","s4",MODE);a.beq("t1","zero","arcade_draw");a.go("main_draw")
    a.mark("page_input")
    a.mark("list_draw")
    # Resolve active move style. True Ogre shares table 14 but has a
    # separate guide section (character id 20). Mimics use current style.
    a.addr("t0",0x801de9f8);a.load(36,"t1","t0",0);a.li("t2",2);a.bne("t1","t2","style_left")
    a.load(35,"t0","s4",P1);a.go("style_ptr")
    a.mark("style_left");a.load(35,"t0","s4",P0)
    a.mark("style_ptr");a.beq("t0","zero","no_table")
    a.load(37,"s2","t0",0x18);a.imm(11,"t1","s2",35);a.beq("t1","zero","no_table")
    a.li("t1",14);a.bne("s2","t1","style_ok")
    a.load(37,"t1","t0",0x1a);a.li("t2",20);a.bne("t1","t2","style_ok");a.li("s2",35)
    a.mark("style_ok");a.addr("t0",l["counts"]);a.op(33,"t0","t0","s2");a.load(36,"t2","t0",0)
    a.beq("t2","zero","no_table")
    a.load(35,"s1","s4",PAGE);a.op(43,"t0","s1","t2");a.bne("t0","zero","page_valid");a.move("s1","zero")
    a.mark("page_valid")
    a.imm(12,"t0","s3",0x0800);a.beq("t0","zero","page_next")
    a.bne("s1","zero","page_dec");a.move("s1","t2")
    a.mark("page_dec");a.imm(9,"s1","s1",-1);a.go("page_save")
    a.mark("page_next");a.imm(12,"t0","s3",0x0400);a.beq("t0","zero","page_save")
    a.imm(9,"s1","s1",1);a.bne("s1","t2","page_save");a.move("s1","zero")
    a.mark("page_save");a.store(43,"s1","s4",PAGE)
    # All pages were loaded with the mode's code before character selection.
    # Decode just the requested page in private RAM, never use CD during fights.
    a.shift(0,"t0","s2",1);a.addr("t1",l["first_page"]);a.op(33,"t0","t0","t1")
    a.load(37,"s2","t0",0);a.op(33,"s2","s2","s1");a.imm(9,"s2","s2",1)
    a.addr("t0",l["key"]);a.load(35,"t1","t0",0);a.beq("s2","t1","cached")
    a.imm(9,"a0","s2",-1);a.jump("decode_page",True)
    a.addr("t0",l["key"]);a.store(43,"s2","t0",0)
    a.mark("cached")
    txt("list",64,78,5)
    a.addr("a0",l["buffer"]);a.li("a1",64);a.li("a2",110);a.li("a3",3);a.jump("text",True)
    a.addr("s0",l["buffer"]+STRING);a.li("s1",0)
    a.mark("row")
    a.load(36,"t0","s0",0);a.beq("t0","zero","skip_row")
    a.move("a0","s0");a.li("a1",64)
    a.shift(0,"a2","s1",6);a.imm(9,"a2","a2",155)
    a.li("a3",3);a.jump("text",True)
    a.imm(9,"a0","s0",STRING);a.li("a1",76)
    a.shift(0,"a2","s1",6);a.imm(9,"a2","a2",181)
    a.li("a3",6);a.jump("text",True)
    a.mark("skip_row");a.imm(9,"s0","s0",STRING*2);a.imm(9,"s1","s1",1);a.li("t0",ROWS);a.bne("s1","t0","row");a.go("footer")
    a.mark("no_table");txt("list",64,78,5);txt("none",64,172)
    a.mark("footer")
    txt("legend",64,326)
    txt("legend2",64,348)
    txt("legend3",64,370,1)
    txt("pnav",64,420,6)
    a.mark("panel")
    # The service menu uses the very same OT bucket as text, so text is
    # drawn FRONT of the opaque panel (reverse ordering table traversal).
    a.addr("s0",0x80090000)
    a.load(35,"a0","s0",0x32fc);a.load(35,"a1","s0",0x3370)
    a.imm(9,"t0","a0",0x48);a.op(43,"t1","a1","t0");a.bne("t1","zero","draw_return")
    a.imm(9,"t0","a0",UI_BUDGET-16);a.op(43,"t1","t0","a1");a.bne("t1","zero","draw_return")
    a.nop()
    a.addr("a2",0x60302018);a.addr("a3",(60<<16)|40)
    a.addr("t0",(390<<16)|432);a.store(43,"t0","sp",16)
    a.jump(QUAD,True);a.store(43,"v0","s0",0x3370)
    a.mark("draw_return");a.restore(96,regs);a.move("v0","zero");a.jump(PAUSE_EXIT)
    a.mark("lookup") # t0 index, t1 offset array => a0 string address
    a.shift(0,"t0","t0",1);a.op(33,"t0","t0","t1");a.load(37,"t0","t0",0)
    a.addr("a0",DATA);a.op(33,"a0","a0","t0");a.ret()
    # Only font 0 has a valid gameplay texture atlas. Larger font 1
    # can point at unrelated UV data during a fight.
    a.mark("text")
    a.move("t0","a0");a.li("t1",0);a.li("t2",40)
    a.mark("glyph_count");a.load(36,"t3","t0",0);a.beq("t3","zero","glyph_done")
    a.li("t4",32);a.beq("t3","t4","glyph_skip")
    a.imm(9,"t1","t1",20)
    a.mark("glyph_skip");a.imm(9,"t0","t0",1);a.imm(9,"t2","t2",-1);a.bne("t2","zero","glyph_count");a.go("text_skip")
    a.mark("glyph_done")
    a.addr("t0",0x80090000);a.load(35,"t2","t0",0x32fc);a.load(35,"t3","t0",0x3370)
    a.imm(9,"t4","t2",0x48);a.op(43,"t4","t3","t4");a.bne("t4","zero","text_skip")
    a.imm(9,"t4","t2",UI_BUDGET-16);a.op(43,"t5","t4","t3");a.bne("t5","zero","text_skip")
    a.imm(9,"t1","t1",12);a.op(33,"t3","t3","t1");a.op(43,"t5","t4","t3");a.bne("t5","zero","text_skip")
    a.save(32,["ra"]);a.store(43,"a0","sp",20);a.store(43,"a2","sp",16)
    a.move("t0","a1");a.move("a1","a3");a.move("a3","t0");a.move("a2","zero")
    a.addr("a0",0x80092ec4);a.jump(TEXT,True);a.restore(32,["ra"]);a.ret()
    a.mark("text_skip");a.ret()
    # Called instead of P1 rumble, directly after the native hit resolver.
    # a0 is P1, the dummy is the adjacent Player (+0x1a60).
    # Do not use life delta: Practice refills it, while the resolver's
    # hit_damage_abs is actual scaled damage (including throw damage).
    # The native field is cleared/recomputed on each simulation step.
    # A reaction/held/air-hit flag keeps a sequence open; a recovery
    # or a guarded contact ends the chain but retains the last result.
    a.mark("combo_update")
    a.addr("t0",STATE);a.load(35,"t1","t0",MODE);a.beq("t1","zero","combo_native")
    a.addr("t1",ROUND_PHASE);a.load(35,"t1","t1",0);a.li("t2",1);a.bne("t1","t2","combo_native")
    a.imm(9,"t1","a0",0x1a60)
    a.load(36,"t2","t1",0xe2) # got_hit_move
    a.load(37,"t3","t1",0xd0) # held (throw)
    a.op(37,"t2","t2","t3")
    a.load(37,"t3","t1",0xec) # air_hits (including first air reaction)
    a.op(37,"t2","t2","t3")
    a.bne("t2","zero","combo_reacting");a.store(43,"zero","t0",COMBO_CHAIN)
    a.mark("combo_reacting")
    a.load(36,"t2","t1",0x115) # guarded contact
    a.beq("t2","zero","combo_damage_check");a.store(43,"zero","t0",COMBO_CHAIN)
    a.mark("combo_damage_check")
    a.load(37,"t2","t1",0x126)
    a.beq("t2","zero","combo_native")
    a.load(35,"t3","t0",COMBO_CHAIN)
    a.bne("t3","zero","combo_add")
    a.store(43,"zero","t0",COMBO_HITS);a.store(43,"zero","t0",COMBO_DAMAGE)
    a.mark("combo_add")
    a.store(43,"t2","t0",LAST_DAMAGE)
    a.load(35,"t3","t0",COMBO_DAMAGE);a.op(33,"t3","t3","t2");a.store(43,"t3","t0",COMBO_DAMAGE)
    a.load(35,"t3","t0",COMBO_HITS);a.imm(9,"t3","t3",1);a.store(43,"t3","t0",COMBO_HITS)
    a.li("t3",1);a.store(43,"t3","t0",COMBO_CHAIN)
    a.mark("combo_native");a.jump(RUMBLE_HIT)
    # Draw in both ordinary and frozen match frames, except while paused.
    # The normal native HUD still runs exactly once per frame.
    a.mark("combo_hud")
    a.addr("t0",STATE);a.load(35,"t1","t0",MODE);a.beq("t1","zero","hud_native")
    a.addr("t0",PORT_PAUSED);a.load(36,"t1","t0",0);a.bne("t1","zero","hud_native")
    a.save(48,["ra"]);a.jump(FIGHT_HUD,True)
    a.addr("t0",0x80090000)
    a.load(35,"t1","t0",0x32fc);a.load(35,"t2","t0",0x3370)
    a.imm(9,"t3","t1",0x48);a.op(43,"t3","t2","t3");a.bne("t3","zero","hud_done")
    # Each native round UI allocation is 8192 bytes, with the last
    # 3184 reserved for cached HUD pieces (dynamic limit 0x1390).
    # 46 glyphs + draw-mode words cost under 1 KiB; require another
    # 1 KiB for later writes/scaling, which has its own bounds check.
    a.imm(9,"t1","t1",0x0c00);a.op(43,"t3","t1","t2");a.bne("t3","zero","hud_done")
    a.addr("t0",STATE);a.addr("a0",l["combo_fmt"])
    a.li("a1",6);a.move("a2","zero");a.li("a3",32)
    a.li("t1",112);a.store(43,"t1","sp",16)
    for off,stack in ((COMBO_HITS,20),(COMBO_DAMAGE,24),(LAST_DAMAGE,28)):
        a.load(35,"t1","t0",off);a.store(43,"t1","sp",stack)
    a.jump(TEXT,True)
    a.mark("hud_done");a.restore(48,["ra"]);a.ret()
    a.mark("hud_native");a.jump(FIGHT_HUD)
    # Leaf decoder. a0 = valid absolute page number. Dictionary token
    # contains either ASCII+0, or a pair of earlier tokens; no recursion calls.
    # A 40-byte private stack is enough for any 39-character original field.
    a.mark("decode_page")
    a.imm(9,"sp","sp",-48)
    a.addr("t7",PACK)
    a.imm(9,"t0","t7",512);a.shift(0,"t1","a0",1);a.op(33,"t1","t1","t0")
    a.load(37,"t1","t1",0)
    a.imm(9,"t0","t0",2*sum(counts));a.op(33,"t0","t0","t1")
    a.addr("t1",BUFFER);a.imm(9,"t2","t1",STRING);a.li("t6",1+2*ROWS);a.move("t3","sp")
    a.mark("decode_next");a.load(36,"t5","t0",0);a.imm(9,"t0","t0",1)
    a.beq("t5","zero","decode_pad")
    a.mark("decode_token");a.shift(0,"t4","t5",1);a.op(33,"t4","t4","t7")
    a.load(37,"t4","t4",0);a.shift(2,"t5","t4",8);a.beq("t5","zero","decode_literal")
    a.store(40,"t5","t3",0);a.imm(9,"t3","t3",1)
    a.imm(12,"t5","t4",255);a.go("decode_token")
    a.mark("decode_literal");a.store(40,"t4","t1",0);a.imm(9,"t1","t1",1)
    a.beq("t3","sp","decode_next")
    a.imm(9,"t3","t3",-1);a.load(36,"t5","t3",0);a.go("decode_token")
    a.mark("decode_pad")
    a.store(40,"zero","t1",0);a.imm(9,"t1","t1",1);a.bne("t1","t2","decode_pad")
    a.imm(9,"t2","t2",STRING);a.imm(9,"t6","t6",-1);a.bne("t6","zero","decode_next")
    a.imm(9,"sp","sp",48);a.ret()
    machine=a.finish()
    assert BASE+len(machine)<=DATA and DATA+len(data)<=BUFFER-4 and BUFFER+PAGE_RAM_BYTES+4<=PACK, (hex(BASE+len(machine)),hex(DATA+len(data)),hex(BUFFER+PAGE_RAM_BYTES))
    if PACK+len(packed)>STATE+CODE_SIZE:
        raise ValueError(f'Command data needs {PACK+len(packed)-STATE} bytes; safe RAM limit is {CODE_SIZE}. Use --disc-commands or a shorter guide.')
    payload=bytearray(CODE_SIZE)
    payload[BASE-STATE:BASE-STATE+len(machine)]=machine
    payload[DATA-STATE:DATA-STATE+len(data)]=data
    payload[PACK-STATE:PACK-STATE+len(packed)]=packed
    return bytes(payload),a.labels|l

# The original 1.1.0 disc layout is intentionally checked before any edits.
FILES={
 'exe':(24,540672,'3c2353d60b675c200401f775945d6815d83be943'),
 'ovl':(288,245760,'a67dc818d08389b51bd5e4da0cb817efea70d6d5'),
 'moveset':(2116,2967552,'f25c8a716f692f6f75eec4d2b590871e2e468d0e'),
 'moves':(3565,1607680,'61540d86c8c894c1b8db821cde6b621bf32ff30d'),
 'range':(4350,20240384,'4dab8cf664a74438de5fca3d92605d18cffbe36e'),
}
OVL=0x801e0940
ATTRACT_END=0x59fc
ATTRACT_LIMIT=0x6000
def patch_images(images,guide):
    exe,ovl,moveset,moves,ranges=(images[k] for k in ('exe','ovl','moveset','moves','range'))
    lists=extract_commands(exe,moveset)
    if guide:
        pages,counts,rows=build_pages(guide,lists)
        # Mimics use the active style; True Ogre has a separate guide entry.
    else:
        rows=[]
        for t in range(N):
            source=lists[t if t<len(lists) else 14]
            entries=[]
            for g in source:
                for x in g:
                    cmd=display_command(x)
                    if len(cmd)>33:continue
                    name={'1':'LEFT PUNCH','2':'RIGHT PUNCH','3':'LEFT KICK','4':'RIGHT KICK'}.get(x,'ATTACK STRING' if ',' in x else 'DISC COMMAND')
                    if (name,cmd) not in entries:entries.append((name,cmd))
            rows.append(entries[:64] or [('NO COMMANDS','USE ACTIVE FIGHTER')])
        pages,counts,rows=encode_pages(rows)
    packed_data,page_count=pack_pages(pages,counts)
    payload,labels=build_code(counts,packed_data)
    e,o,m,rg=map(bytearray,(exe,ovl,moves,ranges))
    def ew(addr,old,new):
        off=exe_offset(addr);got=struct.unpack_from('<I',e,off)[0]
        if got!=old:raise ValueError(f'Unexpected executable at {addr:08X}: {got:08X}')
        struct.pack_into('<I',e,off,new)
    def ow(off,old,new):
        got=struct.unpack_from('<I',o,off)[0]
        if got!=old:raise ValueError(f'Unexpected overlay at {off:08X}: {got:08X}')
        struct.pack_into('<I',o,off,new)
    # New mode row in the original mode selector. No original row is removed.
    append=0x5a00
    table=OVL+append
    name=table+72
    assert not any(o[ATTRACT_END:ATTRACT_LIMIT])
    # Arcade, Practice, VS Battle, 1 on 1, 1 on 1 VS, Options.
    o[append:append+12]=o[0x2e40:0x2e4c]
    o[append+12:append+24]=struct.pack('<III',name,0x8cc0ae10,4)
    o[append+24:append+72]=o[0x2e4c:0x2e7c]
    o[append+72:append+84]=b'PRACTICE\0\0\0\0'
    boot=Asm(OVL+append+84)
    boot.mark('rules_bootstrap')
    boot.save(40,['ra','s0','s1'])
    boot.move('s0','a0')
    boot.li('a0',4);boot.addr('a1',CODE_OFF);boot.jump(CD_SEEK,True)
    boot.li('a0',4);boot.li('a1',CODE_SIZE);boot.addr('a2',STATE);boot.jump(CD_READ,True)
    # Flush I-cache using the native port's BIOS sequence, preventing stale instructions.
    boot.emit(0x40116000);boot.nop()
    boot.li('v0',-2);boot.op(36,'v0','s1','v0');boot.emit(0x40826000);boot.nop();boot.nop()
    boot.li('t1',0x44);boot.li('t2',0xa0);boot.emit(0x0140f809);boot.nop();boot.nop()
    boot.emit(0x40916000);boot.nop();boot.nop()
    # Copy the original rules exactly for all stock modes; practice uses team rules with records disabled.
    boot.addr('t0',0x801dea08)
    boot.li('t1',4);boot.beq('s0','t1','practice_rule')
    boot.imm(11,'t1','s0',4);boot.bne('t1','zero','known_rule');boot.move('s0','zero')
    boot.mark('known_rule')
    boot.shift(0,'t1','s0',1);boot.op(33,'t1','t1','s0');boot.shift(0,'t1','t1',2)
    boot.addr('t2',0x80092f00);boot.op(33,'t2','t2','t1')
    for i in (0,4,8):boot.load(35,'t1','t2',i);boot.store(43,'t1','t0',i)
    boot.go('rules_done')
    boot.mark('practice_rule')
    boot.addr('t1',0x80093274);boot.store(43,'t1','t0',0)
    boot.li('t1',1);boot.store(43,'t1','t0',4);boot.store(43,'zero','t0',8)
    boot.mark('rules_done')
    boot.move('a0','s0');boot.jump(labels['init'],True)
    boot.restore(40,['ra','s0','s1']);boot.ret()
    boot.mark('start_bridge')
    boot.addr('t0',0x801dea14);boot.load(36,'t0','t0',0);boot.li('t1',4)
    boot.bne('t0','t1','start_native');boot.li('a1',1)
    boot.mark('start_native');boot.jump(0x8007be24)
    bx=boot.finish();end=append+84+len(bx)
    assert end<=ATTRACT_LIMIT
    o[append+84:end]=bx
    # Preserve original overlay alignment (next overlay starts at 0x6000).
    ew(0x80093238,ATTRACT_END,end)
    ow(0x1f68,0x258c3780,0x258c0000|(table&65535))
    ow(0x2d6c,0x24843780,0x24840000|(table&65535))
    for off,old,new in [(0x2720,0x24120005,0x24120006),(0x2730,0x2484000a,0x2484000c),(0x2b68,0x24040005,0x24040006),(0x2b6c,0x24420005,0x24420006)]:
        ow(off,old,new)
    # Moving Practice beside Arcade changes only the VS badge condition
    # and the Options row index; rules IDs are still the stock ones.
    ow(0x2684,0x24030001,0x24030002)
    ow(0x2d54,0x24020004,0x24020005)
    ow(0x5990,0x00041040,jj(2,boot.labels['rules_bootstrap']))
    ow(0x5994,0x00442021,0)
    ow(0x2dd8,jj(2,0x8007be24),jj(2,boot.labels['start_bridge']))
    # Native setup used the range check "assignment < 256" to detect a
    # missing conventional button. Test all valid face/stick bits instead;
    # keep zero assignments rejected and permit R3/L3-only bindings.
    for off,old,new in [
        (0x17974,0x2c420100,0x3042ff06),(0x17978,0x10400002,0x14400002),
        (0x17aa4,0x2c420100,0x3042ff06),(0x17aa8,0x10400003,0x14400003),
        (0x17ae0,0x2c840100,0x3084ff06),(0x17ae4,0x10800004,0x14800004),
        # Card options validation uses a separate mask (AND of set and t7).
        (0x3928,0x240fff00,0x240fff06),
    ]:ow(off,old,new)
    # The native stage camera uses s32 positions at +0x14 and +0x1c,
    # but stage_camera_tiles_draw reduces them to s16 before subtracting
    # them from the full-width fighter midpoint. All three midpoint paths
    # converge here. Beyond +/-32768 this displaces the scenery by 65536
    # units (or a multiple thereof), potentially leaving the camera
    # outside the decor box. Reload both full words from aligned s2.
    # Preserve the two midpoint shifts and the R3000A load-delay slots.
    # This is identical to stock for coordinates within signed-16 range.
    for addr,old,new in [
        (0x8005392c,0x00031c00,0x8e430014),
        (0x80053930,0x00021400,0x8e42001c),
        (0x80053938,0x00031c03,0),
        (0x80053940,0x00021403,0),
    ]:ew(addr,old,new)
    # Hooks after the payload is loaded at game_start. No controller driver patch.
    ew(0x8003a538,jj(3,ROUND_END),jj(3,labels['round']))
    ow(0x8178,jj(3,AI_PAD),jj(3,labels['ai']))
    # Fight overlay: hit_resolve_pair(a,b) at 0x688c; the next native
    # call (P1 rumble) becomes the read-only damage tracking hook.
    ow(0x6894,jj(3,RUMBLE_HIT),jj(3,labels['combo_update']))
    # Both HUD call sites, including freezes. The hook suppresses the
    # added meter when port_paused is nonzero.
    for off in (0x6684,0x6a0c):ow(off,jj(3,FIGHT_HUD),jj(3,labels['combo_hud']))

    for addr in (0x800486c0,0x800486cc,0x80048744,0x80048750):ew(addr,jj(3,JOIN),jj(3,labels['join']))
    ow(0x218bc,jj(3,JOIN),jj(3,labels['join']))
    for off in (0x232f4,0x239cc,0x239d8):ow(off,jj(3,SELECT_SIDE),jj(3,labels['select_side']))
    ow(0x23a94,jj(3,SELECT_SAVE),jj(3,labels['select_save']))
    ew(0x8005e080,jj(3,SELECT_EDGES),jj(3,labels['select_edges']))
    ew(0x8004823c,jj(3,FIX_COSTUMES),jj(3,labels['fix_costumes']))
    ew(0x80077950,jj(3,LEAVE),jj(3,labels['leave']))
    ow(0x239b0,jj(3,LEAVE),jj(3,labels['leave']))
    ow(0x23998,0xa843000b,jj(2,labels["select_clock"]))
    ow(0x2399c,0xb8430008,0)
    ew(0x80077a28,jj(3,PAUSE_SET),jj(3,labels['pause_set']))
    ew(0x80077974,0x24422ed0,jj(2,labels['draw']))
    ew(0x80077978,0x3c108009,0)
    m[CODE_OFF:FILE_OFF]=payload
    # Synchronize every packed copy of patched overlay bytes, not just OVL.BIN.
    if rg[:4]!=b'RNG2':raise ValueError('Invalid range pack')
    np=struct.unpack_from('<I',rg,4)[0]
    assert np==164
    packed=0
    for sector in sorted(set(struct.unpack_from(f'<{np}H',rg,8))-{0}):
        h=sector*2048;count=struct.unpack_from('<I',rg,h)[0];assert count<=200
        pos=h+2048
        for i in range(count):
            start=struct.unpack_from('<I',rg,h+4+i*4)[0]
            size=struct.unpack_from('<H',rg,h+804+i*2)[0]*4
            fd,offset=start>>28,start&0x0fffffff
            assert pos+size<=len(rg)
            if fd==0:
                assert bytes(rg[pos:pos+size])==ovl[offset:offset+size],(sector,offset,size)
                if ovl[offset:offset+size]!=o[offset:offset+size]:
                    rg[pos:pos+size]=o[offset:offset+size];packed+=1
            if fd==4 and offset+size>CODE_OFF:raise ValueError('Unexpected packed overlap with new data')
            pos+=size
    print(f'Move entries: {sum(map(len,rows))}; packed overlays updated: {packed}; RAM payload: {len(payload)} bytes ({page_count} compressed pages; {len(packed_data)} bytes).')
    return {'exe':bytes(e),'ovl':bytes(o),'moves':bytes(m),'range':bytes(rg)},labels|boot.labels

def apply(source,dest,guide):
    source,dest=Path(source),Path(dest)
    cue=dest.with_suffix('.cue')
    if not source.is_file() or source.resolve()==dest.resolve() or dest.exists() or cue.exists():raise ValueError('Choose an existing clean input BIN and a new output BIN/CUE.')
    if source.stat().st_size%RAW_SECTOR:raise ValueError('Input is not a raw MODE2/2352 BIN.')
    with source.open('rb') as f:
        orig={}
        for key,(lba,size,sha) in FILES.items():
            orig[key]=extract_data(f,lba,size)
            if hashlib.sha1(orig[key]).hexdigest()!=sha:raise ValueError(f'{key}: not the exact unmodified 1.1.0 build.')
        after,labels=patch_images(orig,guide)
        changes=[]
        for key,new in after.items():
            old=orig[key];assert len(old)==len(new)
            lba=FILES[key][0]
            for pos in range(0,len(new),2048):
                if old[pos:pos+2048]==new[pos:pos+2048]:continue
                sec=lba+pos//2048;f.seek(sec*RAW_SECTOR);raw=f.read(RAW_SECTOR)
                if update_sector(raw,old[pos:pos+2048])!=raw:raise ValueError(f'Original sector {sec} fails EDC/ECC')
                changes.append((sec,update_sector(raw,new[pos:pos+2048])))
    temp=dest.with_suffix(dest.suffix+'.part')
    if temp.exists():raise ValueError(f'Temporary output already exists: {temp}')
    try:
        shutil.copyfile(source,temp)
        with temp.open('r+b') as f:
            for sec,raw in changes:f.seek(sec*RAW_SECTOR);f.write(raw)
            f.flush()
            for key,new in after.items():
                assert extract_data(f,*FILES[key][:2])==new,key
            for sec,raw in changes:
                f.seek(sec*RAW_SECTOR);assert f.read(RAW_SECTOR)==raw
        temp.rename(dest)
        cue.write_text(f'FILE "{dest.name}" BINARY\n  TRACK 01 MODE2/2352\n    INDEX 01 00:00:00\n',encoding='ascii')
    finally:
        if temp.exists():temp.unlink()
    print(f'Patched and verified {len(changes)} sectors. Original BIN untouched.\nOpen: {cue}')

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('input',type=Path);p.add_argument('output',type=Path)
    p.add_argument('--guide',type=Path,default=Path(__file__).with_name('move-list-guide.html'))
    p.add_argument('--disc-commands',action='store_true',help='Use only commands extracted from your disc, without the local guide.')
    args=p.parse_args()
    try:
        guide=None if args.disc_commands else args.guide
        if guide is not None and not guide.is_file():raise ValueError('Local move-list guide missing. Supply --guide or use --disc-commands.')
        apply(args.input,args.output,guide)
    except (ValueError,OSError,AssertionError) as exc:
        print(f'Patch failed: {exc}',file=sys.stderr);return 1
    return 0
if __name__=='__main__':raise SystemExit(main())
