# Tekken Tag Tournament PS1 — Practice Mode, Command Lists & Pair Play

**An unofficial Practice Mode mod for Tekken Tag Tournament 1 (TTT1) on the original PlayStation (PS1 / PSX).** This fan-made patch extends Omarou's experimental **TTT-PS1** port with a training mode, character move lists and a live combo damage meter. The earlier 1.0.0 patch also adds local multiplayer Pair Play and arcade challenges.

## TTT-PS1 1.1.0 — Practice + Command Lists Beta 5

[**Download Beta 5 (patch-only ZIP)**](https://github.com/HALVKVS/ttt-ps1-practice-pairplay/raw/main/downloads/TTT-PS1-1.1.0-Practice-Command-Lists-beta5-patch-only.zip) · [Release notes](https://github.com/HALVKVS/ttt-ps1-practice-pairplay/releases/tag/v1.1.0-beta5) · [Installation guide](v1.1.0-beta5/README.md)

Beta 5 adds the following to the clean generated TTT-PS1 v1.1.0 disc:

- **Practice / training mode:** choose your own fighters and both dummy characters from character selection.
- **Training dummy settings:** Stand, Crouch, Stand Guard, Crouch Guard or CPU, with knockdown recovery, automatic life restoration and unlimited practice time.
- **Combo damage meter:** see hit count, total sequence damage and last-hit damage in real time.
- **In-game command lists:** browse inputs in Practice and the normal pause menu; named moves are available using a compatible locally saved move-list guide.
- **Controller and graphics fixes:** R3/L3 tag binding and memory-card reload fixes, plus a stage-camera coordinate fix.
- **Native multiplayer retained:** the original 1.1.0 port's Pair Play, VS Battle, Options and other modes remain available.

## Choose your port version

| Original generated BIN | Compatible patch |
| --- | --- |
| **TTT-PS1 1.1.0** | **[Practice + Command Lists Beta 5](v1.1.0-beta5/README.md)** — includes the new combo damage meter. [Download patch ZIP](https://github.com/HALVKVS/ttt-ps1-practice-pairplay/raw/main/downloads/TTT-PS1-1.1.0-Practice-Command-Lists-beta5-patch-only.zip). |
| **TTT-PS1 1.0.0** | [Practice + Pair Play v0.16](https://github.com/HALVKVS/ttt-ps1-practice-pairplay/releases/tag/v0.16) — the original independent extension described below. |

**Apply Beta 5 only to a clean 1.1.0 BIN.** The two patch versions are not interchangeable. This is an unofficial add-on, not a standalone Tekken game, a PlayStation 2 patch or an official upstream release. Users need their own generated disc and required game files; the public download contains patch code and instructions only.

### How do I install Practice Mode in Tekken Tag Tournament for PS1?

Follow the [original port's v1.1.0 setup instructions](https://github.com/omarma/ttt-ps1/releases/tag/v1.1.0) to generate your own compatible BIN, then download Beta 5 and follow the [installation guide](v1.1.0-beta5/README.md). The patcher creates a separate BIN/CUE and leaves the original disc untouched. The optional third-party move guide is linked in the guide rather than bundled.

## Legacy 1.0.0 — v0.16

The feature descriptions, screenshots and installation steps below are for the earlier **1.0.0** patch.

**Original port by [omarma](https://github.com/omarma):** [Tekken Tag Tournament for PS1](https://github.com/omarma/ttt-ps1). This patch builds upon the upstream project; all credit for bringing the arcade game to the original PlayStation goes to its creator.

Play the arcade ladder with friends, challenge the winning team, practise with a configurable dummy, and open named command lists without leaving the fight.

## Screenshots

Actual in-game screenshots from v0.16, captured during playtesting.

| Arcade character selection — join-in | Arcade match — left and right players |
| :---: | :---: |
| [![Arcade selection with join-in prompt](screenshots/arcade-character-select.webp)](screenshots/arcade-character-select.webp) | [![Two players fighting in Arcade](screenshots/arcade-gameplay.webp)](screenshots/arcade-gameplay.webp) |

| Mode selection | Options menu |
| :---: | :---: |
| [![Arcade, Practice and Options](screenshots/mode-selection.webp)](screenshots/mode-selection.webp) | [![Match settings, controller setup, records, display and memory card](screenshots/options-menu.webp)](screenshots/options-menu.webp) |

| Practice — configurable dummy | Readable named command lists |
| :---: | :---: |
| [![Practice pause menu and dummy action](screenshots/practice-menu.webp)](screenshots/practice-menu.webp) | [![Yoshimitsu command list with move names and input notation](screenshots/named-command-list.webp)](screenshots/named-command-list.webp) |

## Features

- **Arcade:** One unified mode for solo play, two-player co-op, and local 1v1, 2v1, 1v2 or 2v2 matches. Players can join during character selection or active arcade matches.
- **Pair Play:** Up to four controllers; each teammate controls their assigned fighter when that fighter is active. A solo player controls both teammates. Multitap supports three or four local players.
- **Arcade challenges:** The winning team continues the interrupted arcade ladder, and both teams can reselect fighters when a new opponent challenges.
- **Practice:** Dummy actions, improved recovery, and readable named move lists.
- **Arcade command lists:** Pause during a fight and press Cross to see the active fighter's list; Left/Right changes pages, Circle returns to pause.
- **Options:** Difficulty, rounds to win, round time (including infinite), guard damage, neutral guard, controller configurations for four pads, records and display adjustment.
- **Memory card:** Save/load controls, settings and records, with automatic control saving.
- **Untimed selection:** Character select no longer times out; infinite round time freezes the clock rather than triggering time-up.

## Download and install

This is a version-specific patch, not a standalone game or emulator. It requires your own **generated TTT-PS1 1.0.0 BIN** (raw 2352-byte sectors, 162,880 sectors, approximately 365 MiB), or a compatible older patched BIN. It is not a patch for the original arcade or PlayStation 2 disc.

If you do not yet have the generated BIN, follow the original creator's [TTT-PS1 v1.0.0 release and setup instructions](https://github.com/omarma/ttt-ps1/releases/tag/v1.0.0), using your own required game files.

1. Download **Source code (zip)** from the [v0.16 release](https://github.com/HALVKVS/ttt-ps1-practice-pairplay/releases/tag/v0.16). Extract the archive.
2. Install Python **3.10 or later** if you do not already have it. No external Python packages are required.
3. For a fresh install on the original BIN, save the full [Kittylord arcade move-list guide on GameFAQs](https://gamefaqs.gamespot.com/arcade/562873-tekken-tag-tournament/faqs/497) as `move-list-guide.html` in the extracted patch folder. A locally saved compatible full HTML or plain-text guide can also be passed using `--guide`. The guide is **not included** in the public download. An existing compatible v0.15 BIN can be upgraded without the guide.
4. Back up your original BIN and memory card, close your emulator, and allow several GiB of free disk space for temporary patch files.
5. On Windows, drag the original generated BIN (or compatible earlier patched BIN) onto `Apply Arcade Command List Update.cmd`. On other platforms, use the command below.
6. Open the newly created **TTT-PS1-Practice-v0.16.cue** in your emulator. Cold boot the game instead of loading a save state from an earlier build. Your input BIN remains unchanged.

### Command line

From the extracted patch folder:

```sh
python arcade_list_patch.py "path/to/TTT-PS1.bin" --guide "path/to/move-list-guide.html"
```

For an existing v0.15 BIN:

```sh
python arcade_list_patch.py "path/to/TTT-PS1-Practice-v0.15.bin"
```

Do not overwrite your input BIN. The output BIN and CUE are normally written beside the input. The patch checks the disc format and known program/overlay digests; if it rejects your build, do not force it. Use the supported original generated disc and full compatible move guide.

## Multiplayer

| Input from an unjoined controller | Action |
| --- | --- |
| Start | Join the empty opposing side if possible, otherwise the controller's preferred side |
| Left + Start | Request the left team |
| Right + Start | Request the right team |

- Choose **Arcade** from the title menu. Players can join on the character-selection screen or during an eligible fight/round intro.
- **1–2 players:** use the two ordinary PS1 controller ports.
- **3–4 players:** enable a multitap on controller port 1 (slots A/B/C/D) in the emulator.
- Joined controllers use Start to pause as usual. Each side supports at most two players.
- A teammate who enters mid-fight takes the inactive fighter; the next tag switches control.
- An opposing challenge returns the teams to character selection. The winning team continues the arcade ladder.
- The native Free Play setting must be ON and Event Mode OFF (the defaults).

## Saving controls

Go to **Options → Controller Setup** to assign face and shoulder buttons for up to four pads. L1/R1 switches pad, Triangle resets the profile, and Circle goes back.

Go to **Options → Memory Card → Card Save** to persist controls and settings. Auto Save defaults to ON for controller changes. Use an attached memory card and check the saved/loaded status; a changed disc filename can select a different per-game virtual memory card in some emulators.

## Compatibility and testing

The project owner reported that the final v0.16 patch worked as intended in live playtesting. The included developer tests exercise patch logic and simulated native game behavior against the supported generated disc. Physical PlayStation hardware compatibility and every alternative emulator/configuration have not been independently verified. This is still experimental; keep backups.

Detailed controls, the accumulated feature notes, validation and developer test commands are in [README.txt](README.txt).

## Contributors

- **HALVKVS** — project direction, feature design, feedback and live playtesting.
- **ChatGPT (OpenAI)** — AI-assisted patch development, debugging, tests and documentation.

## Credits and distribution

This project is an independent, unofficial modification of the experimental TTT-PS1 port, not an official release or a recreation of the game. Tekken and its original game content belong to their respective rights holders. Special thanks to **[omarma](https://github.com/omarma)**, creator and maintainer of the [original TTT-PS1 port](https://github.com/omarma/ttt-ps1). This project would not exist without that work. The upstream project's own code is distributed under its [PolyForm Noncommercial License 1.0.0](https://github.com/omarma/ttt-ps1/blob/main/LICENSE); refer to the original repository for its notices and terms. This independent patch is not endorsed by or affiliated with omarma. The local command-list importer supports the arcade move-list guide authored by **Kittylord** on GameFAQs; the original guide is credited and linked above rather than redistributed.

This repository contains patch scripts, tests and documentation, including screenshots captured during playtesting. No original or modified game disc, extracted game assets, music or third-party move-list text is distributed. The screenshots depict game content belonging to its respective rights holders and are not covered by the patch code license.

## License

The original patch scripts, tests and documentation in this repository, including v0.16 and 1.1.0 Beta 5, are offered under the [PolyForm Noncommercial License 1.0.0](LICENSE) to the extent that the project contributors hold rights in them. This permits noncommercial use, modification and redistribution under the license terms. It does not license any upstream port code, third-party guide, or game content, and does not change the upstream project's own license or notices.

SPDX identifier: `PolyForm-Noncommercial-1.0.0`.
