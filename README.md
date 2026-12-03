<p align="center">
  <b>English</b> · <a href="README.ko.md">한국어</a>
</p>

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/logo/ModBench-horizontal.png">
    <img src="docs/logo/ModBench-horizontal-light.png" alt="ModBench" width="560">
  </picture>
</p>

<p align="center">
  <b>Fit weapon parts before you buy them — and see if you can buy them now.</b><br>
  An unofficial weapon modding planner for Escape from Tarkov (Windows) — PvE, PvP and Seasonal
</p>

<p align="center">
  <img src="docs/quinni/quinni-avatar.png" alt="Quinni" width="40" align="absmiddle">
  <i>"Hi, I'm Quinni! Try every part on first — your roubles will thank you. ✨"</i>
</p>

<p align="center">
  <a href="https://github.com/QuinniLab/ModBench/releases/latest"><b>⬇ Download the latest version (Windows)</b></a>
  &nbsp;·&nbsp; <a href="#install">How to install</a>
  &nbsp;·&nbsp; <a href="https://discord.gg/8MYr8QABYU">💬 Discord</a>
</p>

<p align="center">
  <a href="https://github.com/QuinniLab/ModBench/releases/latest"><img src="https://img.shields.io/github/v/release/QuinniLab/ModBench?label=version&color=72E4D3" alt="Latest version"></a>
  <a href="https://github.com/QuinniLab/ModBench/releases"><img src="https://img.shields.io/github/downloads/QuinniLab/ModBench/total?color=72E4D3" alt="Downloads"></a>
  <a href="https://discord.gg/8MYr8QABYU"><img src="https://img.shields.io/badge/Discord-join-72E4D3?logo=discord&logoColor=white" alt="Discord"></a>
</p>

> ModBench is an **unofficial** fan-made tool. It is not affiliated with or endorsed by Battlestate Games (BSG).

<p align="center">
  <img src="docs/screenshots/en/build.png" alt="Builder: weapon photo and stats on the left, the slot tree in the middle and the parts for the selected slot on the right" width="860">
</p>

| Home | Recommended build |
|:---:|:---:|
| <img src="docs/screenshots/en/home.png" width="420"> | <img src="docs/screenshots/en/recommend.png" width="420"> |

## 🔧 What it does

<img src="docs/quinni/quinni-rifle.png" alt="Quinni holding a rifle" width="110" align="right">

- **Fit parts slot by slot** and see **ergonomics, recoil and weight** change right away.
- **Can you buy it now?** Every part shows the trader and level, the Flea Market, a barter or a quest unlock, plus the cheapest price and your build's total.
- **Recommended build**: set a minimum ergonomics and maximum recoil, and get the cheapest, lowest-recoil and highest-ergonomics builds you can buy.
- **Save builds and share them** with friends as a short code
- **English and Korean**, item names as they appear in the game, and one-click updates.

<details>
<summary><b>See all features</b></summary>

**Builder**
- Weapon photo, slot tree with lines, and stat bars with the change from the default build
- Parts that can't go together are greyed out with the reason; required slots are marked
- Hover a part to see a large photo; favourite parts stay on top
- Lock a slot so the recommendation keeps your part

**Buying**
- Your player level and trader levels decide what you can buy now; finished quests are read from the game log (read only)
- Cheapest price right now (trader price or the Flea Market's 24-hour average). Prices refresh every hour while the app is open
- Other ways to get it: barters, crafts, quest rewards and in-raid sources

**Recommended build**
- Sliders for minimum ergonomics and maximum vertical recoil, an optional budget, and only parts you can buy now
- Your magazine is kept as it is

**More**
- Game modes: PvE, PvP and Seasonal, with separate levels and Flea Market prices per mode
- 🔔 Alerts menu: problems are shown with a code, and the report buttons fill it in for you

**Good to know**
- Made for a **Full HD** screen (1920×1080). Narrower windows get fewer columns, and half a screen (960 wide, Win + ←) works too.
- Prices and availability come from tarkov.dev and can lag behind the game a little.
</details>

## Is it safe?

ModBench only uses:

- **Public data** from [tarkov.dev](https://tarkov.dev) (weapons, parts, traders, prices), plus a few facts checked on the official wiki. Update checks only ask this repository for its latest version number
- The game's **log files** (read only), to know which quests you finished

**It never reads game memory, modifies or extracts game files, uses mods, or draws over the game (overlay).** It runs in its own window, before you go into a raid.

## Install

1. Open the **[latest release](https://github.com/QuinniLab/ModBench/releases/latest)** and download **`ModBench-vX.Y.Z-windows.zip`**.
2. **Extract it** anywhere you like. Don't run it from inside the zip, or your builds won't be saved.
3. Run **`ModBench.exe`** in the folder.

> **If "Windows protected your PC" appears**, click **More info → Run anyway**. It's a free program made by an individual without a paid code-signing certificate.

- **Requirements**: Windows 10/11 and an internet connection. The game isn't needed, but without it finished quests can't be read
- **Records** (settings, builds) are saved in the `user_data` folder inside. **To uninstall**, just delete the whole folder.
- **Run from source**: Python 3.12+, then `install.bat` → `run.bat`

## Bugs and questions

- 💬 **[Discord](https://discord.gg/8MYr8QABYU)**: questions, small problems &nbsp;·&nbsp; 🐞 **[GitHub Issues](../../issues)**: bug reports, feature requests
- If something went wrong, please attach **`report.txt`**: 🔔 at the top right → **[Open log file location]**. It only holds times, versions and error codes, so it is safe to upload as is.
- ⚠ **Don't upload game log files or `error_detail.log`.** They may contain personal information.

## License and credits

- Source code: **MIT** ([LICENSE](LICENSE)).
- The bundled correction data (based on the official wiki) is **non-commercial** (CC BY-NC-SA), so ModBench may only be distributed **free and non-commercially**.
- Full credits and licenses are in [NOTICE.md](NOTICE.md).

"Escape from Tarkov", in-game names and item images are the property of Battlestate Games Limited.

---

<p align="center">
  <img src="docs/quinni/quinni-wave.png" alt="Quinni waving" width="120"><br>
  <i>"Happy building — show me your best build on Discord! 👋"</i><br>
  <sub>Quinni is QuinniLab's original character, drawn with AI tools. The character art is not covered by the MIT license.</sub>
</p>
