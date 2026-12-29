# SC4NEON — Nex-gen Energy Operating System DLL for SimCity 4

[![Build](https://github.com/UlisseWolf/SC4-Nex-gen-Energy-Operating-System/actions/workflows/build.yml/badge.svg?branch=master)](https://github.com/UlisseWolf/SC4-Nex-gen-Energy-Operating-System/actions/workflows/build.yml)
[![License: LGPL v2.1](https://img.shields.io/badge/License-LGPL_v2.1-blue.svg)](LICENSE)
![Version](https://img.shields.io/badge/version-0.3.6-informational)
![Game](https://img.shields.io/badge/SimCity_4-1.1.641-success)
![Platform](https://img.shields.io/badge/platform-Windows_x86-lightgrey)

**SC4NEON.dll** is the native companion of **NEON** (Nex-gen Energy Operating System), the power-grid module of the
[Colossus Addon Mod](https://github.com/UlisseWolf/Colossus_Addon_Mod) for SimCity 4 Deluxe / Rush Hour.
It moves NEON's grid simulation out of Lua and into C++, checks power-plant exemplars as the game loads them, and
can make the game actually deliver only the power that the NEON grid is able to carry.

> **Status:** source release, version 0.3.6. The model is verified against the original Lua outside the game (see
> [Testing](#testing)); building with MSVC and in-game testing are the next steps.

---

## Contents

- [Features](#features)
- [Requirements](#requirements)
- [Installation](#installation)
- [Configuration](#configuration)
- [Lua API](#lua-api)
- [Building](#building)
- [Mod data](#mod-data)
- [Testing](#testing)
- [Releases](#releases)
- [Repository layout](#repository-layout)
- [Credits](#credits)
- [License](#license)

## Features

### Grid model in C++
- Replaces `run_grid_balance_variables()` from `NEON_LUA`, including the 1,183 `get_source_building_count` calls
  that every evaluation used to make.
- Tracks NEON buildings as they enter or leave the city (occupant inserted/removed messages 0x99EF1142 / 0x99EF1143)
  and recomputes only when something changed. Every 10 game seconds it resyncs with the city, in case a message was
  missed.
- Fills every field of `grid_logic_var` and `power_company_buildings`, so the existing rewards and LTEXT
  expressions keep working unchanged.
- Counts plants without NEON occupant groups separately, by their Maxis power-plant type
  (`UNS_COAL_COUNT`, `UNS_WIND_COUNT`, …), for the power-company office screens.

### Exemplar checks
- With [SC4ResourceLoadingHooks](https://github.com/0xC0000054/sc4-resource-loading-hooks) installed, every NEON
  power-plant exemplar is checked as it is loaded (after patches are applied):
  - missing **MWh** (power produced, 0x27812852) and **kVA** (2.5 × MWh) values are filled in;
  - inconsistent values are reported;
  - a missing or duplicated **load class** (Base 0x18E64EA5, Intermediate 0x0BADB9AC, Peak 0x7283DCD7) is reported.
- Reads building values from the type exemplar instead of `cISC4Occupant::GetOccupantGroups`. That call fills a
  `std::set` from the game's Visual C++ 2003 STL, which is not compatible with current compilers.

### Grid enforcement (optional)
- When enabled, the power NEON says cannot be delivered really does not reach the buildings: blocks remain
  unpowered as outages.
- **How:** `cSC4PowerSimulator::UpdatePowerGrid` (0x006EE110) distributes production × 1.1, using a single float
  constant. The DLL rewrites that constant so the game distributes `demand − blackout`. No game instruction is
  patched.
- **What limits delivery:** two limits, each of which can be turned on or off:
  - **load balance:** the Base, Intermediate and Peak shares the grid can serve;
  - **infrastructure capacity:** plants → transmission → distribution → transformers.
- **Phase-in:** the limit ramps in with residential population, so new cities can still grow.
- **Safe fallback:** the DLL refuses to touch anything on an executable other than 1.1.641, and restores the
  constant when the city closes.

### Query windows
*Not yet tested in game.*
- NEON has one query window per type of building instead of one per plant or transformer: high, medium and low voltage
  transformers, Base, Intermediate and Peak plants, waste to energy, fusion, batteries, and the power-company office.
- The DLL gives the texts of a building query window the values of the building that was clicked:

  | Token | Value |
  | --- | --- |
  | `#neon_plant_output#` | MWh the plant can deliver now |
  | `#neon_plant_used#` | how many of them the city uses |
  | `#neon_plant_note#`, `#neon_plant_note_value#` | the last line of the window, by type of plant |

- The names of the manufacturer, the construction and the service company are properties of the building, written by the
  exemplar patches and shown by SC4SIM 1.14.0 or later.
- A plant of another mod needs no window of its own: its query window (0x2A499F85) can be `0xBB3530C0` (Base),
  `0xBB353160` (Intermediate) or `0xBB353090` (Peak).

### Tooling
- `lua/NEON_LUA_DLL_ONLY.txt`, generated from the full script by `tools/make_dll_only.py`. It is 2,324 lines instead
  of 3,509, and it is the script that ships in NEON V 0.1.2.
- `tools/neon_audit.py` applies the DLL's exemplar rules to `.dat` files, before you launch the game.
- `tools/mod/` holds the scripts used to maintain the mod's DBPF files, texts and Lua.

## Requirements

| Component | Required | Notes |
| --- | --- | --- |
| SimCity 4 Deluxe / Rush Hour **1.1.641** | yes | Windows. Grid enforcement stays off on other versions. |
| NEON (Colossus Addon Mod) **V 0.1.2** | yes | Its `NEON_LUA_DLL_ONLY` needs this DLL. |
| [sc4-lua-extensions](https://github.com/0xC0000054/sc4-lua-extensions) | yes | Some rating tables still read exemplars from Lua. |
| [SC4ResourceLoadingHooks](https://github.com/0xC0000054/sc4-resource-loading-hooks) | recommended | Needed for the load-time exemplar checks. |
| [sc4-query-ui-hooks](https://github.com/0xC0000054/sc4-query-ui-hooks) | for the query windows | Without it they show the token names instead of the plant's values and the company names. |
| [SC4 System Integration Module](https://github.com/UlisseWolf/SC4-System-Integration-Module) **1.14.0** | for the query windows | Shows the company names. Also provides `create_reward_utilities`; NEON defines a fallback if it is missing. |

## Installation

1. Build `SC4NEON.dll` (see [Building](#building)), or download it from the
   [Releases](../../releases) page when one is available.
2. Copy `SC4NEON.dll` to your SimCity 4 **Plugins** folder, next to the other DLL mods.
3. Install NEON V 0.1.2 and the dependencies listed above.
4. Start the game and open a city. `SC4NEON.log`, created next to the DLL, reports what was loaded and counted.

## Configuration

`SC4NEON.ini` is created next to the DLL on first start:

```ini
[Enforcement]
; 1 = undeliverable power really causes outages
Enabled=1
; limit by the Base / Intermediate / Peak shares the grid can serve
LoadBalance=1
; limit by transmission -> distribution -> transformer capacity (MWh = kVA / 2.5)
Infrastructure=1
; enforcement ramps from 0 at StartPopulation to full at FullPopulation residents
StartPopulation=3000
FullPopulation=15000
```

The resulting values are exposed in `grid_logic_var`: `NEON_DELIVERABLE_POWER`, `NEON_LOADBALANCE_POWER`,
`NEON_INFRASTRUCTURE_POWER`, `NEON_BLACKOUT_POWER`, `NEON_ENFORCE_STRENGTH` and `NEON_ENFORCE_FACTOR`.

## Lua API

The DLL registers a `neon` table in the advisor scripting context. `lua/neon_dll_bridge.lua` shows how NEON uses it.

| Function | Purpose |
| --- | --- |
| `neon.update(...)` | Passes the game values the Lua used to read and returns whether the grid changed. |
| `neon.export(grid_logic_var, power_company_buildings)` | Writes every computed field into the two Lua tables. |
| `neon.grid(name)` | Reads a single computed value. |
| `neon.count(group)` | Number of buildings of a NEON occupant group in the city. |
| `neon.installed(group)` | Whether a lot of that group is installed in Plugins. |
| `neon.version()` | DLL version string. |

## Building

**Visual Studio 2022 or later** with the *Desktop development with C++* workload. The project uses whichever v14x
toolset is installed, so no retargeting is needed.

The [gzcom-dll](https://github.com/SC4SDK/gzcom-dll) SDK is a git submodule in `vendor/gzcom-dll`, so clone with
submodules:

```sh
git clone --recursive -b staging https://github.com/UlisseWolf/SC4-Nex-gen-Energy-Operating-System.git
```

In a copy cloned without `--recursive`, or to move the SDK to its latest commit, run:

```sh
git submodule update --init --remote
```

A ZIP downloaded from GitHub does not contain the submodule: clone the repository instead.

1. Open `SC4NEON.sln`.
2. Build the only configuration, **Release | x86** (SimCity 4 is a 32-bit game).
3. The output is `bin\Release\SC4NEON.dll`.

**CMake** works as well:

```bat
cmake -S . -B build -A Win32
cmake --build build --config Release
```

Dependencies:
- `vendor/gzcom-dll`: the [SC4SDK gzcom-dll](https://github.com/SC4SDK/gzcom-dll) as a git submodule (the project
  compiles its headers and seven of its source files);
- `vendor/sc4-resource-loading-hooks/include`: the public headers, included in the repository.

The C runtime is linked statically, so players do not need the Visual C++ Redistributable.

## Mod data

`NEON/` holds the sources of the mod's `.dat` files, in the format of
[Colossus_Addon_Mod_RCI_Controllers](https://github.com/CAMTeam/Colossus_Addon_Mod_RCI_Controllers), so every change can
be reviewed with Git. The folders are those of the mod, and each `.dat` is a folder with the same name:

```text
NEON/<mod folder>/<dat file name>/
├── Cohort/    exemplar patches, as text (CQZT1###)
├── Exemplar/  exemplars, as text (EQZT1###)
├── LTEXT/     texts, UTF-8
├── UI/        UI files (.ui)
├── PNG/       images
└── LUA/       NEON_LUA (….source): the path of the Lua in lua/
```

Every entry is a file `<name> (0xGROUP-0xINSTANCE)` with a `.TGI` file next to it: Type, Group and Instance, one per
line. Property names come from [New_Properties.xml-patches](https://github.com/UlisseWolf/New_Properties.xml-patches).
A text file ends with one line feed that is not part of the text; all other line breaks are game data.

```sh
python tools/build_dat.py                                         # every .dat, into build/mod/NEON
python tools/build_dat.py "NEON/0 Core/UI/NEON_UI_Coal_Files"     # one .dat
python tools/extract_dat.py <mod folder or .dat> <output folder> <new_properties.xml>   # the reverse
python tools/tests/test_build_dat.py                              # tests
```

The built files have the same entries as the released ones, byte for byte, but are not compressed. Building needs only
Python 3.8 or later.

Not in this repository, because they contain lots of other creators: the five `KK_…dat` files of
`2 Substation/KK_Transformer Lots Small`, which come with the mod. The lot
`PLOP_2x2_Maxis_Power_Substation_88630077.SC4Lot` is not converted either; `tools/mod/extra/` has a copy of it.

## Testing

The tests run outside the game. They need Python 3 with [`lupa`](https://pypi.org/project/lupa/) and a C++20
compiler to build `tests/model_driver.cpp`:

```sh
g++ -std=c++20 tests/model_driver.cpp src/NeonGridModel.cpp -o model_driver
```

| Test | Result |
| --- | --- |
| `tests/compare_with_lua.py`: C++ model vs. original Lua, 300 random cities | 0 differences, apart from the intended geothermal fix |
| `tests/bridge_test.py`: Lua bridge, 40 cities, with and without the DLL | 0 differences |
| `tests/dll_only_test.py`: DLL-only script, 100 cities, the 69 reward conditions and all triggers | 0 differences, no errors without the DLL |
| `tests/rules_test.cpp`: exemplar rules | pass |
| `tests/grid_model_test.cpp`: special plants, battery stacks, values and tokens of the queried plant | pass |
| `tests/enforcement_test.cpp`: grid enforcement calculation | pass |

**Intended differences from the Lua:**
- **Geothermal plants** now report their MWh and kVA; in the Lua they were always 0.
- **Tidal and microwave plants** are counted through their NEON groups.
- **Special plants** (monuments, imaginary technology) are counted through the NEON Special group (0xC5EBA686), under
  their load class and size (large from 8,000 MWh). In the Lua these counts were always 0. *Not yet tested in game.*
  - They now load the transmission and distribution stations like every other plant, so a city that already has them
    can see less spare capacity and other enforcement limits.
  - One without a load class is not counted (before 0.3.5 it was an unsupported plant).
  - A legacy or fuel group, Generators or Power Storage on the same building comes first.
- **Battery stacks** of a lot without a legacy group come from its MWh Rating, 1 stack for 1.88 MWh, which gives the
  stacks of the four SM2 Tesla lots. Before 0.3.5 they were always 8; without an MWh Rating they are 0. The lots with a
  legacy group keep the stacks of the Lua table. *Not yet tested in game.*
- **Ratings** come from the patched exemplars rather than the hard-coded tables.

## Releases

Work goes into `staging`, the default branch; `master` only receives `staging` for releases, and Dependabot's
updates of the actions. The workflows in `.github/workflows`:

- `build.yml` builds `SC4NEON.dll` with CMake (Release | x86) on every push to `staging` or `master` and every pull
  request into them, and keeps it as a workflow artifact.
- `tests.yml` runs the tests that need neither the game nor MSVC (the comparisons with the original Lua, the unit
  tests of `tests/` and the tests of the PR checks script) on the same pushes and pull requests.
- `pr-checks.yml` checks every pull request into `staging`: the AI disclosure and the adversarial review of
  `.github/pull_request_template.md` are filled in, no AI attribution footer (except "Generated by Claude Code" in the
  description) or AI co-author trailer is in the description or the commits, and no SC4 package file (`.dat`,
  `.SC4Lot`, `.SC4Desc`, `.SC4Model`) is added or changed. Contributors and coding agents follow
  [`AGENTS.md`](AGENTS.md).
- `release.yml` runs for a `vMAJOR.MINOR.PATCH` tag (or `v0.3.6-rc.1` for a prerelease). It refuses tags on commits
  that are not in `master` and tags that do not match `NEON_DLL_VERSION_STR` in `src/version.h`. Then the reusable
  workflow of [sc4-dll-actions](https://github.com/memo33/sc4-dll-actions) builds `SC4NEON-<tag>-win32.zip`
  (`SC4NEON.dll`, this README, the licenses and `SHA256SUMS.txt`), attests the zip and the DLL, and leaves them in a
  draft release.

To release, bump `src/version.h`, merge `staging` into `master`, then tag the merge commit and push the tag:

```sh
git checkout master && git merge staging && git push origin master
git tag v0.3.6 && git push origin v0.3.6
```

Anyone can check a download:

```sh
gh attestation verify SC4NEON-v0.3.6-win32.zip --repo UlisseWolf/SC4-Nex-gen-Energy-Operating-System \
  --deny-self-hosted-runners --signer-repo memo33/sc4-dll-actions \
  --signer-digest c7aa3d2d748a9bd52a573a79f1f6ba78dde6f25f
```

Publishing the draft starts `sc4pac.yml`, which updates the package in an
[sc4pac](https://memo33.github.io/sc4pac/) channel with
[sc4pac-release-action](https://github.com/caspervg/sc4pac-release-action). It skips prereleases and is off until:

1. a fork of the channel exists (default `sebamarynissen/simtropolis-channel`),
2. the environment `sc4pac` (tags `v*` only) has the secret `SC4PAC_FORK_TOKEN`, a fine-grained token with
   *Contents: Read and write* on that fork,
3. the repository variable `SC4PAC_ASSET_ID` names the release zip's asset in the channel (`SC4PAC_CHANNEL` for
   another channel).

Dependabot proposes updates of the actions to `master` once a month.

## Repository layout

```
src/        DLL sources (director, grid model, rules, enforcement, query windows, Lua bindings, log)
lua/        NEON_LUA (reference), NEON_LUA_DLL_ONLY (shipped) and the DLL bridge
NEON/       sources of the mod's .dat files (see Mod data)
tests/      Lua/C++ comparison tests and unit tests
tools/      .dat build and extraction, exemplar audit, script generators and mod-maintenance scripts
vendor/     gzcom-dll (git submodule), sc4-resource-loading-hooks and sc4-query-ui-hooks headers
docs/       detailed notes (README.it.md: full Italian documentation and changelog)
```

The complete changelog and the open design questions are in [`docs/README.it.md`](docs/README.it.md), in Italian.

## Credits

- **Ulisse Wolf**: NEON and the Colossus Addon Mod.
- **RobertaME**: AMPS, the power system NEON is derived from.
- **SC4SDK contributors**: [gzcom-dll](https://github.com/SC4SDK/gzcom-dll), the GZCOM headers for SimCity 4 DLL
  plugins, from the original SDK by [nsgomez](https://github.com/nsgomez/gzcom-dll).
- **null 45 (0xC0000054)**: [sc4-resource-loading-hooks](https://github.com/0xC0000054/sc4-resource-loading-hooks),
  [sc4-query-ui-hooks](https://github.com/0xC0000054/sc4-query-ui-hooks) and
  [sc4-lua-extensions](https://github.com/0xC0000054/sc4-lua-extensions).
- **caspervg**: the GitHub workflows of [sc4-seamless-region](https://github.com/caspervg/sc4-seamless-region);
  **memo33**: the attested release build of [sc4-dll-actions](https://github.com/memo33/sc4-dll-actions).

## License

This project is licensed under the **GNU Lesser General Public License, version 2.1**. See [`LICENSE`](LICENSE).

Third-party code keeps its own license:
- `vendor/gzcom-dll` (git submodule): LGPL 2.1;
- `vendor/sc4-resource-loading-hooks` and `vendor/sc4-query-ui-hooks`: MIT.

SimCity 4 is a trademark of Electronic Arts Inc. This project is not affiliated with or endorsed by Electronic Arts.
