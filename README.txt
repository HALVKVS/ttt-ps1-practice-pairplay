TTT-PS1 Practice + Pair Play v0.16 - Technical notes
================================================================

NEW: COMMAND LIST FROM THE ARCADE PAUSE MENU
------------------------------------------------
Press START during a normal Arcade fight to pause. The pause screen
now includes X COMMAND LIST. Press CROSS to open the existing named
move list for the active fighter on the side that paused. LEFT/RIGHT
changes page; CIRCLE returns to the pause menu. START continues the
match and SELECT returns to the main menu, as in the original port.
This works for a left or right player, including normal Pair Play
and challenger matches. Tag to the other fighter and pause again to
see that fighter's list. Only the current active fighter's list is
shown; there is no separate standby fighter selector.

Practice retains its original command list and dummy action menu.
The list cache formerly overlapped resident JOIN code after v0.9.
It is now temporarily stored in the port's existing card_data
scratch buffer (unused during fights, rebuilt before card I/O).
Every pause starts with an invalidated page cache, and opening a
page no longer writes over join code. The actual memory-card data,
control mappings, match timer and fighter data are not modified.
No additional texture allocations or overlay files are necessary.

TIMER HOTFIX: FREEZE, DO NOT COUNT DOWN
------------------------------------------------
The real CD reader prefers packed copies of overlays inside RANGE.BIN.
Older patches modified OVL.BIN but missed these duplicates. This meant
the runtime could still load the original settings_apply and selector,
so INFINITE could skip the round timer initialization and the selector
could continue counting down. All packed overlays are now verified
and synchronized, including previous menu and winner-stays fixes.

With ROUND TIME = INFINITE, the native 99-second clock is initialized
and held at its valid starting value every fight frame. The native
KO checks remain intact; the timeout-only check is disabled for this
setting. Elapsed-match statistics continue advancing normally.
The interactive character select clock is held at its starting value
(39 displayed), regardless of controller assignments or round time.
This also makes the Practice selector untimed. The visible digits stay
in place to demonstrate that time is not counting down. The brief
post-confirmation transition remains unchanged.

WINNING TEAM CAN RESELECT (v0.14 FEATURE)
------------------------------------------------
When a new opposing player challenges during an Arcade round intro
or fight, both teams now return to editable character selection.
The defending team can change either or both fighters, or reselect
the same ones. This is always enabled in Arcade, regardless of the
old service-menu CHANGE AT VS setting; the native option continues
to operate as before outside the custom Arcade session.

The winner's team assignment, lead/partner ownership, win streak and
interrupted ladder stage are unchanged. No repick is forced after a
normal CPU win or merely when an additional teammate joins mid-fight.
The selector is now truly unlimited. For a two-controller team,
its first/second fighter owners receive the cursor in order, based on
the actual native pick counter, including when a selection is undone.
Existing inverted tag ownership from a previous mid-match join is
preserved. This fixes the old reliance on the last-fight tag parity
during the character selector; the ordinary match tag routing is
unchanged. All prior game settings and card data formats are retained.

MATCH SETTINGS AND UNLIMITED TIME
------------------------------------------------
OPTIONS > MATCH SETTINGS now has six rows. ROUNDS TO WIN replaces
separate Arcade/VS round counts. It controls regular CPU and human
Arcade matches alike, including co-op and all challenger configurations.
The original Arcade final-boss one-round exception is unchanged. An
older card's Arcade round count wins if its two settings differ. The
legacy advanced service menu may still show VS ROUNDS, but that old
setting is synchronized to ROUNDS TO WIN and no longer independent.

ROUND TIME now cycles through 30, 40, 60, 80, 99 seconds and INFINITE.
The Infinite clock displays a fixed 99, with no time-up. Finite
time choices display and expire normally. Character selection has
a fixed 39 independently of this setting. Unfinished human picks
are not forced by a timeout. Once all fighters are confirmed, the
original short transition starts the fight. No new textures or RAM
allocations were introduced.

Use OPTIONS > MEMORY CARD > CARD SAVE to persist your new settings.
The existing native card layout and controller save format are unchanged.
Keep a backup if using older patches: a saved INFINITE value is not
understood by older builds. Set a finite round time and save first
if you plan to return to one of them.

ARCADE WINNER STAYS
-------------------------
After any human-versus-human Arcade match, the winning side keeps its
fighters, controllers, tag ownership and the current Arcade ladder.
The original arcade match-result routine resumes the CPU ladder at
the interrupted stage. A human win does NOT consume a CPU ladder stage.
The challenger can win and inherit the run; the original player is
not permanently designated as host.

The defeated side's controller slots become available immediately
after the native result. It can rejoin with a fresh START press when
the next fight allows joining, or other controllers can challenge.
A Start button held during defeat must first be released. Native
loser rejoin timer, win streak and record bookkeeping remain intact.
The native CPU-loss continue screen retains the player's assignments
as before. Winner-stays applies to all Arcade human match sizes,
including 1v1, 2v1, 1v2 and 2v2, rather than ending at the title.
The normal final Arcade ending and Game Over flow remain native.

JOIN DURING AN ARCADE MATCH
--------------------------------
During the round intro or a normal Arcade fight, a controller that has
not joined yet may press START. The default is an empty opposing team.
The original arcade challenger handler stops the current CPU match,
plays the existing challenger sound/message, and returns to the
native character selection screen. Both the new side and defending
team can choose their fighters, including choosing the same pair again.
Then fight the new opponent. This is not a live CPU-to-human fighter swap.

Hold LEFT or RIGHT while pressing START to request a particular team.
On a human team with only one controller, the incoming partner gets
the inactive fighter. The active controller keeps playing until the
next tag; there is no forced tag, round reset or automatic pause.
The join Start is suppressed until released, then normal Start resumes.
Up to four controllers may join, with a maximum of two on each side.
For simultaneous requests to a CPU side, wait until the native
challenger is accepted before the second teammate joins.

The join poll respects original native locks: no new join while
paused, loading, during the challenger transition, at a continue
screen, or during the final locked round-end sequence. Practice
is unchanged. A native rejection releases the reserved controller.
Once a controller has joined, START still pauses normally.

JOIN DIRECTLY ON THE CHARACTER SELECT SCREEN
-------------------------------------------------
Title menu: ARCADE, PRACTICE, OPTIONS.
Selecting ARCADE now goes straight into the original fighter-selection
screen, without the v0.9 team lobby. The pad that confirms Arcade gets
its normal team: direct pad 1 left, direct pad 2 right.

On the fighter-selection screen, an unjoined player can:
  START                 Join an empty opposing team if available,
                        otherwise prefer the physical pad's usual side
  LEFT + START          Join the left team
  RIGHT + START         Join the right team
Hold the direction while pressing START. The limit is two players per
team. Once joined, the controller's assignment is fixed until that
team loses to a human or the session ends. If a team is full, hold
the other side and press START.
If two players request the same previously-empty team simultaneously,
the lead joins through the native game first; hold START for another
frame or press it again so the partner can join after the team is human.

One player controls both fighters. A teammate who joins before the
second fighter is locked chooses that remaining fighter; if neither
has been picked, each fighter's current owner chooses in order.
Existing confirmed first picks are preserved. A CPU side accepts a
human lead through the original join routine and opens its cursor.
If both fighters on a human team are already confirmed, that team
does not accept a new partner. Join while the selector is interactive
and before its final lock. Already-joined players cannot change teams.
Return to Arcade to rearrange existing players.

Examples:
  P2 START: normally standard local Versus
  P2 LEFT+START: two-pad co-op with P1 against CPU
  P2 RIGHT+START, P3 LEFT+START: 2v1 local Versus
  Add P4 RIGHT+START: 2v2 local Versus
Right-only and right-side co-op also work.

If both teams become human, the native Arcade winner-stays result
resumes the ladder. Joined players press START during battle to pause
as usual.

For 1-2 pads: use the two ordinary console ports.
For 3-4: enable a multitap on port 1 (slots A/B/C/D).
During Arcade and character selection the port polls potential multitap
slots, including ones not previously joined. B is preferred over the
ordinary port 2 until physical controller 2 joins; after that its
transport stays fixed. Physical controller profiles remain independent.
Leave and re-enter Arcade if changing hardware.

Use FREE PLAY ON and EVENT MODE OFF (original defaults). If Arcade does
not launch and shows FREE PLAY ON EVENT MODE OFF, correct those settings
in the native service menu (hold L2+R2 at the title, then START).
No saved Event Mode or Free Play settings are overwritten. No new
textures, custom in-match VRAM resources or RAM reservations are needed.

OPTIONS AND MEMORY CARD
-----------------------
At the title, press START, choose OPTIONS. The new settings hub uses
the port's own font and a new layout; no Tekken 3 graphics or audio
are included.

MATCH SETTINGS
  Difficulty (the native 9 difficulty levels)
  Rounds to win (1-5)
  Round time (30/40/60/80/99/Infinite)
  Change on continue (No/Yes)
  Guard damage (Off/On)
  Neutral guard (Off/On)

These are the original port's real settings, not cosmetic switches.
UP/DOWN selects; LEFT/RIGHT changes. The rounds-to-win setting is shared by CPU and human matches.
CIRCLE returns. Other settings remain available in the
original service menu, entered with L2+R2 held at the title.

CONTROLLER SETUP
  Square, Cross, Circle, Triangle, R1/L1/R2/L2 are independently
  configurable for pads 1-4. UP/DOWN selects a button; LEFT/RIGHT
  or CROSS changes the action; L1/R1 switches pad; TRIANGLE resets
  the visible pad; CIRCLE returns to Options.
  OFF, LP, RP, LK, RK, TAG, LP+RP, LK+RK, LP+LK, RP+RK, LP+RK,
  RP+LK, ALL available. Shortcuts are simultaneous inputs, not
  automated combos. Menu navigation, directions, Start and Select
  stay native. Custom controls apply during actual fights.

RECORDS
  Opens the port's existing native ranking screen. START returns to
  the mode selector; it can also finish its normal attract cycle.

DISPLAY ADJUST
  Native display adjustment: UP/DOWN moves the vertical picture;
  CROSS/LEFT/RIGHT cycles the grid and colour-ramp screens.
  CIRCLE returns to Options.

MEMORY CARD
  CARD SAVE: write current controls and gameplay/port settings and
  the existing records to the native memory card save.
  CARD LOAD: read an existing save, including controls, options and
  records. Older saves without controls are accepted; NO CONTROL DATA
  is displayed and the current controller assignments remain.
  AUTO SAVE: default ON, saves changed controller assignments when
  leaving Controller Setup; toggling this choice also explicitly saves
  the current layouts and the auto-save setting.
  BACK: return to options. CIRCLE also goes back.

All four controller profiles load automatically on a clean boot when
the compatible saved memory card is present. Manual Card Load can load
a card inserted later. This setting controls auto-saving of CONTROLS;
the original port's automatic gameplay/record save at the title
transition remains in place. With auto-save OFF, use CARD SAVE after
editing bindings. SAVED/LOADED status confirms success; NO CARD,
CARD FULL, OTHER SAVE or CARD ERROR reports failure.

The new fields are in a previously unused 36-byte logical EEPROM
range, after settings and before the first records. A magic/version,
auto-save flag, and 32 validated button assignments are protected by
the original card save checksum and its two-copy commit routine.
The original save filename and one-block layout are unchanged.
No new file is created just for controls, and the original native
protection from overwriting a different card save stays active.

INSTALL
-------
1. Back up your current memory card and BIN. Close DuckStation.
2. Extract ZIP.
3. Drag your ORIGINAL TTT-PS1.bin or existing v0.15 BIN onto
   Apply Arcade Command List Update.cmd. For a fresh original BIN, first
   save the full Kittylord arcade move-list guide locally as
   move-list-guide.html next to the patch scripts (see README.md).
   Earlier supported patches are also accepted when their digests match.
4. Open TTT-PS1-Practice-v0.16.cue with a clean boot (no older state).
   Allow about 366 MiB additional space. The original BIN is unchanged.
5. Make sure the desired memory card is actually inserted in
   DuckStation. A new disc filename may use a different per-game
   card. For the first test use a copy of your card, or a new card.
   Change a binding, go back, check SAVED, then close and cold boot
   again to verify the binding reloads.

CLI:
  python arcade_list_patch.py "path-to-v0.15.bin"
  python arcade_list_patch.py "path-to-original.bin" --guide "path-to-guide.html"
Python 3.10+ is required; it is not distributed here.

PREVIOUS FEATURES
-----------------
Arcade, Practice (named lists, dummy actions, more reliable recovery,
UI safety hotfix), pair play 2P local co-op and 4P Multitap are retained.
Join directly on the original character selection screen.

VALIDATION
----------
- v0.16: actual native pause-step and pause-set routines tested for
  both sides at both display heights, using real move-page bytes and
  actual native text/quad emitters. Checked correct style/page, cache
  hits, Circle return, Start resume, Select leave, new style after tag,
  native Practice menu and dummy controls, and sentinels around the
  old JOIN code, new cache and UI packet budget. Tested the twelve
  largest named-guide pages against their actual glyph positions.
- Timer, winner-reselect, winner-stays, challenge/join and memory-card
  regression suites passed. Original disc and v0.15 upgrade produced
  byte-identical v0.16 BINs, with three additional validated sectors
  changed from v0.15. Not tested in a live emulator or on hardware.

- v0.15: verified every packed overlay matches the canonical disc
  overlay. Ran the actual native clock initializer (including stale
  invalid index and zero clock), six settings values, saved options,
  freeze for 8,000 fight ticks and 3,000 select frames per session
  state, zero clock recovery, both KOs, finite time-up, Practice
  decrement, original digits and normal confirmed-pick transition.
- Re-ran current join, challenge, winner-stays, reselect and settings
  suites. The historical v0.9 lobby test expects a removed lobby;
  it is not a current-version regression suite.
- Original, v0.13 and v0.14 routes all produce byte-identical v0.15
  images. Eleven additional checked sectors changed from v0.14.
  Tests are instruction-level, not a live emulator/console playtest.
  The packed copies explain why older offline overlay tests could
  pass even though the actual game loaded stale instructions.

- v0.14: tested native accepted challenges in round intro and fight,
  on either side, with previous native Change at VS set OFF. Both
  original side init routines enter editable state and clear their
  previous picks. Native match result -> CPU ladder reload -> another
  challenge preserves ownership and interrupted stage for 2v2 winners
  on both sides. The actual native pick increment routes the next
  cursor to the correct existing fighter owner; undo routing and
  native live-match tag parity remain intact. Non-session native
  Change at VS still applies. Re-ran all v0.13 settings, timers,
  join/challenge and winner-stays checks. Four checked sectors changed;
  both original and v0.13 input paths produced identical v0.14 images.
  No live DuckStation or physical PS1 runtime test.

- v0.13: tested the actual six-row menu, both original runtime round
  count variables, all six time values and wraparound, native font
  primitives in both display resolutions, and saved settings reload
  with simulated card transport. The 5th native time index stays in
  bounds and the infinite setting is stored separately in config.
- Executed the native countdown instruction blocks, verified 1-tick
  floor, finite expiry, elapsed frames, actual native KO test, preserved
  Practice decrement, Arcade selection lockout of timeout, preserved
  confirmed-pick transition and finite-only native countdown sprites.
- Re-ran settings, character-select join, mid-fight challenge and
  winner-stays regression tests. Original and v0.12 upgrade routes
  produce byte-identical v0.13 BIN files. Fourteen additional checked
  sectors. No live emulator or physical PS1 playtest was performed.

- v0.12: executed actual native MATCH overlay result mode 2, loser
  timer and win streak update for both winning sides. The winning
  team persists and native state 2 with actual fix_costume_clash
  loads the CPU pair at the interrupted ladder stage.
- Tested 1v1, 2v2, asymmetric teams, winner/loser on either side,
  nonstandard physical assignments, tag parity, freed slots joining
  again, held START suppression, CPU victory/continue and native Event
  Mode. No profile data was changed. Non-session native timer intact.
- Re-ran mid-fight challenger, character select, Practice, Options and
  simulated memory card save/load regression tests.
- Five additional checked sectors; restored the original native
  Event Mode branch in MATCH and hooked the existing loser timer call.
  No new RAM/VRAM reservations or game assets.
- Original-disc and v0.11 upgrade produced byte-identical v0.12 discs.

- v0.11: executed the original arcade_state_step through native
  round intro/fight states 7 and 8, player_join_with_credit, state
  13/14 challenger transition, then native scene 5 selection. Both
  sides tested with actual resident code and mocked graphics/audio.
- Tested late partner assignments for both active fighter parities,
  tag handoffs, join Start release/repress, 1v1 to 2v2, simultaneous
  partner + CPU challenger, native rejection, locked/paused scenes.
- Re-ran v0.10 character-select and v0.7 settings/save tests.
- Six additional executable sectors; no additional game assets,
  overlay changes, RAM/VRAM reservations or memory card writes.
- Existing extra-pad polling now also runs in Arcade matches. Actual
  PS1/DuckStation input timing and performance have not been tested.
- Original-disc and v0.10 upgrade routes produced byte-identical
  v0.11 disc images in offline patch tests.
- v0.10: verified actual native game_start directly enters selection
  flow with host on either side. No mandatory team lobby.
- Executed native SELECT overlay CPU-side join branch and native
  player_join_with_credit: human flag set and cursor state reset.
- Tested joining a partner before and after first pick, preservation
  of chosen fighter, native tag parity, four-pad late join, full teams,
  final select lock, simulation of simultaneous requests, both sides,
  and refusal to join during a locked transition. No new game assets.
- Controller profiles remain associated with physical devices.
- Tested new menu paths and actual native text packets at 240/480 lines.
- Changed real gameplay option bytes and ran original settings_apply.
- Tested saved profile encoding, native EEPROM writer, simulated card
  transport and fresh boot load, all four profiles, card save/load,
  auto-save On/Off, corrupt/old control data, and no-card failure.
- Native card collect/target selection/write and read are called unchanged;
  the emulator-independent tests mock these card and disk transactions.
- Verified no write outside new EEPROM area by placing sentinels just
  before it and at the first record byte.
- Extension code is loaded during Options into unused space within
  the original attract overlay window (larger match overlay already
  reserves it), using original CD and cache-flush routines.
- No increased RAM/VRAM reservation and no new textures. v0.8 patches
  two instructions in the native MATCH overlay; the v0.7 Options extension
  still uses two checked, unused MOVES.BIN sectors.
- The v0.9 upgrade and original + locally supplied guide routes were tested and
  produced byte-identical v0.10 disc images for the supplied build.
- Offline instruction tests were used during development. The project
  owner subsequently reported that v0.16 worked as intended in live
  testing. Physical PS1 hardware support is not verified. Back up your card.

Developer test:
  python test_arcade_list.py "path-to-v0.16.bin"
  python test_reselect.py "path-to-v0.16.bin"
  python test_timer.py "path-to-v0.16.bin"
  python test_winner.py "path-to-v0.16.bin"
  python test_challenge.py "path-to-v0.16.bin"
  python test_join.py "path-to-v0.16.bin"
  python test_settings.py "path-to-v0.16.bin"

Public patch source: the third-party HTML guide, game disc and game
assets are not included. See README.md for the guide credit and setup.
