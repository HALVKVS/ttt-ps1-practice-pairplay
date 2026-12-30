# TTT-PS1 1.1.0 — Practice + Command Lists Beta 5

A patch for the **clean generated TTT-PS1 v1.1.0 BIN**, not the older 1.0.0 port, and not the arcade or PS2 game. 

[Download the patch-only ZIP](https://github.com/HALVKVS/ttt-ps1-practice-pairplay/raw/main/downloads/TTT-PS1-1.1.0-Practice-Command-Lists-beta5-patch-only.zip)

Original experimental PS1 port by **[omarma (Omarou)](https://github.com/omarma)**: [upstream v1.1.0](https://github.com/omarma/ttt-ps1/releases/tag/v1.1.0). Upstream's own Pair Play, VS Battle, Options and other 1.1.0 modes remain available. This is a separate, unofficial extension, not an official upstream release.

## Features

- **Practice** in the native main menu; select both your team and the dummy team with P1.
- Infinite round time and character selection time in Practice, automatic life restoration and dummy knockdown recovery.
- Dummy actions: Stand, Crouch, Stand Guard, Crouch Guard and CPU.
- Live combo display: hits, total sequence damage and damage of the last hit. The meter uses native scaled damage; it retains the last result until a new sequence starts. Guarded attacks and damage received by P1 do not count. It uses native reaction/throw/air state, not a frame-perfect test of all possible escapes.
- Command lists from Practice and the normal fight pause menu. With the compatible local move guide, lists include actual move names (525 pages). All pages are held in RAM during fights; no pause-time CD reads.
- R3/L3-only bindings accepted, including Tag and memory-card reload.
- Stage-rendering fix for signed 16-bit truncation of the 32-bit camera coordinates, relevant during long sessions.

## Installation (Windows)

1. Download and extract the patch-only ZIP above. Alternatively, download the GitHub source archive and open this `v1.1.0-beta5` subfolder.
2. Install Python 3.10+ if needed. No third-party Python packages are required.
3. Generate the clean **v1.1.0** BIN following the [original port's instructions](https://github.com/omarma/ttt-ps1/releases/tag/v1.1.0), using your own required game files.
4. For named moves, save the full [Kittylord arcade guide on GameFAQs](https://gamefaqs.gamespot.com/arcade/562873-tekken-tag-tournament/faqs/497) as `move-list-guide.html` beside the patch script. The guide is intentionally **not bundled**. Without it, the Windows launcher offers a disc-derived command-hint mode without the guide's move names.
5. Drag your clean BIN onto `Apply Practice Mode 1.1.0.cmd`. The script validates the original file hashes and creates a NEW BIN/CUE; your original is untouched.
6. Cold-boot the new CUE in your emulator, rather than loading an earlier save state.

## Command line (Windows/macOS/Linux)

With a locally saved full guide:

```sh
python practice11.py "TTT-PS1.bin" "TTT-PS1-Practice-1.1.0-beta5.bin" --guide "move-list-guide.html"
```

Without the guide (unnamed command hints):

```sh
python practice11.py "TTT-PS1.bin" "TTT-PS1-Practice-1.1.0-beta5.bin" --disc-commands
```

## Controls

Choose Practice from the mode menu. Select your two fighters and then the two dummy fighters with controller 1. Start pauses; Cross enters the command list; Left/Right changes page or dummy action; Circle returns from the list; Start resumes. Select while paused returns to mode selection.

## Testing

HALVKVS reported that Beta 5 works in live playtesting. The patch also passed instruction-level tests for camera arithmetic, damage tracking, controls, dummy selection, pause navigation and command-list decompression. The patcher verified all modified sectors and applied successfully to the supported original BIN with and without a local guide. Hardware compatibility, all possible combo boundaries and extended rendering stability have not been independently verified. Keep a backup.

Run the regression suite with the clean BIN and the compatible local guide saved beside the test script:

```sh
python test_practice11.py "TTT-PS1.bin"
```

See [README.txt](README.txt) for detailed implementation notes and limitations.

## Credits and license

- **HALVKVS** — project direction, features, live playtesting and feedback.
- **ChatGPT (OpenAI)** — AI-assisted implementation, debugging, tests and documentation.
- **[omarma](https://github.com/omarma)** — creator and maintainer of the original TTT-PS1 port. Upstream is separate from this patch.
- **Kittylord** — author of the optional local arcade move guide linked above.

Patch code, tests and documentation follow the repository's [PolyForm Noncommercial License 1.0.0](LICENSE). The patch does not redistribute the game, generated disc, extracted game assets, music, or third-party guide. The license does not grant rights to upstream or game content.
