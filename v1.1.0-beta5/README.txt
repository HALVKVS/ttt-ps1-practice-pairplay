TTT-PS1 1.1.0 — PRACTICE + COMMAND LISTS
Beta 5 | Haluk / HALVKVS and ChatGPT
=======================================

For Omarou's original experimental PS1 port, version 1.1.0 only.
This independent add-on is NOT the original port and is not endorsed
by its author. It contains no base disc image, game executables,
audio, stages, or character models.

WHAT'S NEW IN BETA 5
- Practice now shows a live combo meter below the health bars:
  HITS, DAMAGE (total for the current/last sequence), and LAST HIT.
- Reads the native post-scaling damage field once after the engine
  resolves hits. Health replenishment does not affect the meter.
  Normal guarded attacks, whiffs and damage received by P1 do not count.
- Keeps a chain while the dummy is in a hit reaction, held for a throw,
  or in an air-hit sequence. Once it recovers or guards, the previous
  result remains visible until the next damage event starts a new count.
  Several damage contributions in the same simulation frame form one
  counted event. This is a reaction-based combo tracker, not a
  frame-perfect test of every possible escape/cancel.
- The meter is visible only during Practice gameplay, not when paused.
  Native HUD and rumble still execute, and the meter checks the dynamic
  UI memory boundary before drawing. No additional disc reads.
- All earlier features and stage-camera fix are retained.

BETA 4 STAGE FIX
- Fixed a native stage-rendering calculation that treated the camera's
  signed 32-bit X/Z positions as signed 16-bit values. When the camera
  passes +/-32768 world units, the old calculation can displace the
  scenery by 65536 units, or multiples thereof. The renderer now reads
  both full-width positions, keeping the stage origin relative to the
  fighters. The fix also applies to stock modes and changes nothing
  while both coordinates are within the original signed-16 range.
- Beta 3's dummy actions, stick-click bindings, mode menu and RAM-only
  command lists remain unchanged.
- This fixes a demonstrated arithmetic defect; the reported long-session
  graphical glitches have not yet been reproduced in full gameplay.

FEATURES RETAINED
- PRACTICE directly next to ARCADE in the native main mode menu.
- Choose both your team and the dummy team with controller 1.
  The cursor switches sides after the first two picks; the chosen dummy
  team becomes CPU-controlled when the match starts.
- Practice freezes the character selection countdown and round timer.
- With team rules, active and standby life replenish continuously.
- Press Start mid-fight to pause; choose COMMAND LIST or DUMMY ACTION.
- Dummy settings: STAND, CROUCH, STAND GUARD, CROUCH GUARD, CPU.
  Non-CPU dummies recover from knockdowns. Stand Guard is neutral when
  the opponent is idle and holds relative back when the opponent is
  attacking; this replaces continuous Hold Back. Crouch Guard holds
  down/back; Crouch holds down without forced back input.
- Controller Setup accepts L3 and R3 (stick clicks) as sole bindings,
  including Tag, and no longer discards them when loading memory-card
  settings. Analog mode must be enabled on the DualShock/emulated pad.
- All 525 named command-list pages (with the compatible local guide)
  are compressed and loaded once at
  mode setup. No command-list CD seeks/reads occur during fights.
  This avoids a possible interaction with the port's streaming state.
- Move name and input pages for the current active fighter.
- Command lists also available from the native fight pause in other
  modes. The player who pauses determines which team's list opens.
- Native Arcade, VS, 1 ON 1, 1 ON 1 VS, Options, and native Pair Play
  remain available. Practice temporarily uses solo input and restores
  the Pair Play option when leaving.

INSTALL (WINDOWS)
1. Extract this ZIP into its own folder.
2. Install Python 3.10 or later if necessary. No extra Python packages
   are needed. For named moves, save the full local guide as
   move-list-guide.html beside the patcher (link under CREDITS).
   The guide is not included. Without it, the Windows launcher offers
   an unnamed, disc-derived command-hint mode.
3. Drag your CLEAN, unmodified TTT-PS1 1.1.0 BIN onto
   "Apply Practice Mode 1.1.0.cmd", or double-click the CMD and enter
   the path to that BIN when prompted.
4. A new BIN and matching CUE will appear beside your original.
5. Open the new CUE in DuckStation or your preferred PS1 emulator.
   Do not load an old save state from another version.
   The original BIN is never edited.

CLI (Windows/macOS/Linux)
  python practice11.py "TTT-PS1.bin" "TTT-PS1-Practice-1.1.0-beta5.bin"
Use python3 instead of python where your system requires it.
A different local guide can be supplied with --guide FILE.
For disc-derived unnamed command hints instead: --disc-commands.

CONTROLS
- From the title, press Start. In the native scrolling mode menu,
  PRACTICE is one position below ARCADE. Press a selection button.
- With P1, choose the two fighters on the left, then the two fighters
  on the right. P1 automatically takes over the right cursor after
  finishing its own team. Use the normal character/costume buttons.
  No second controller is required. Select undoes the last dummy pick
  (or your own pick if there are no dummy picks yet). Start+Select
  leaves the selection screen, as in the original port.
- The opponent is CPU-controlled in the fight, with the selected
  dummy action. The stage is still chosen by the game.
- Start: pause/resume; Select while paused: return to mode menu.
- Up/Down: choose practice option; Cross (LK): enter a command list.
- Left/Right: change dummy action or page through the command list.
- Circle (RK): return from the list.
- Other modes: Start, then Cross (LK) to view command list.
- LP/RP/LK/RK stand for left punch/right punch/left kick/right kick.
  Use your own native controller mapping; the physical buttons named
  above are the default mapping.

COMPATIBILITY AND TESTING
Apply Beta 5 to a clean, unmodified 1.1.0 BIN, not to earlier betas.
This beta patch was successfully applied to the uploaded 1.1.0 disc
(395,488,800 bytes; original SHA-256:
1a9e41a08b71698ce0ae5dd89a3cde1add4fda23367b68eff59b6b805b0721b9).
It verifies five original file hashes before writing, refreshes packed
overlay copies and EDC/ECC of each modified sector, verifies every
changed sector, and writes a new image. 41 sectors were changed in the
tested build with the supplied guide.

The 1.1.0 overlay architecture required a new implementation. The
22-KiB payload (code + compressed command list) is loaded above the
original static allocations and ends 1.5 KiB below the linker-defined
stack bottom. The command-list page decoder writes only into a private
200-byte RAM buffer (five 40-byte strings; the source records remain 512 bytes). Every page is verified against the source before
installation; no pause-time CD I/O is used. UI primitives retain a strict
upper byte budget and do not borrow stage buffers. Background disappearance has not been reproduced in a full emulator
here; these are targeted fixes, not a verified resolution of all symptoms.
The project owner reported Beta 5 working in live playtesting.
The source package includes a small instruction-level regression test
(requires the local compatible guide saved as move-list-guide.html):
  python test_practice11.py "TTT-PS1.bin"
It executes 800 old/new native camera-coordinate cases across signed
16-bit boundaries and multiple wraps, preserving stock results within
range. It also tests the bootstrap, original rules, controls restoration, timers,
health, all five dummy actions, native stick-only save validation,
native fallback, joins, pause and all 525 decoded pages with no CD reads,
menu ordering, controller-1 handover, undo, and dummy roster retention.
Beta 5 also executes the patched native fight call sites and tests
counting, damage accumulation, recovery, blocked attacks, throws,
P1 damage exclusion, pause/freeze behavior and HUD bounds with mocked
engine calls. The GPU text itself has not been inspected in gameplay.
Also executes the actual original costume/ladder routine with a mocked
overlay-loading thunk to verify the selected team and stage survive. It does not emulate the GPU, CD drive,
audio or full PS1. This beta has NOT been played in an emulator or on
hardware here. Please test entering Practice from the mode menu, choosing all four
fighters with P1, tagging, knockdown recovery, page changes, repeated
pause/resume, long practice sessions with and without opening the list,
single hits and juggles (including tags), guarding, the combo reset and
damage display, exiting Practice, R3 as the sole Tag mapping (including save and reload),
and native Pair Play. For the background bug, try the same team and stage
as before for at least 10 minutes, with attacks and movement but no
command-list opening. If it returns, note the stage, fighters, time,
whether the floor and UI are affected, and whether idle practice also
triggers it.
The command guide describes arcade moves; port differences and omitted
stance-specific entries are possible. The stage is still chosen automatically.

CREDITS
Original TTT-PS1 port: Omarou. This patch is a separate extension.
Practice/command-list extension: HALVKVS and ChatGPT, adapted from our
earlier 1.0.0 mod. For named moves, supply a locally saved full HTML or TXT guide,
credited to its author Kittylord:
https://gamefaqs.gamespot.com/arcade/562873-tekken-tag-tournament/faqs/497
It is used as input to the parser for move names and command notation.
The optional third-party guide is not included in this public package.
