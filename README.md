# Wand Bridge

## NEEDS TESTING

**Steam Deck · Decky Loader · Beta 8.2 · Wand (Wemod)**

Use Decky's Quick Access menu to manage single-player games and reach Wand controls while playing on SteamOS. This unofficial pre-release is for testers. It is independent of Wand, Valve and Decky.

[Download the Decky ZIP](https://github.com/Elementalzx14/WandBridge/releases/download/v0.6.0-beta.8.2/WandBridge-0.6.0-beta.8.2-Decky.zip) · [Setup and recovery guide](GUIDE.md) · [Testing checklist](TESTING.md)

## Before you install

- Use trusted offline single-player games only. Avoid multiplayer and anti-cheat titles. Back up saves first. The separate Proton profile can show different saves.
- You'll need SteamOS with Decky Loader, an internet connection and at least 9 GB free internally. Allow extra space for Windows installation media.
- **Bring your own authorized Windows component.** Setup accepts only the tested x64 System32 version.dll build 10.0.26100.1150. See the [component guide](GUIDE.md#windows-component) for supported media, hash and import options. No Microsoft DLL, Windows image, Wand client or credentials are included.
- Native Linux games keep their existing runtime. The native controls preview requires a cooperating game or mod. No native game adapters ship with this release. Windows trainer support depends on the game, edition and Proton version.

## Install on Steam Deck

1. Download **WandBridge-0.6.0-beta.8.2-Decky.zip** under [Releases](https://github.com/Elementalzx14/WandBridge/releases). Leave it zipped. GitHub's automatic source archives are for developers.
2. Close games. Open **Decky → Settings → Developer → Install Plugin from ZIP** and select the file.
3. Review [downloads and requirements](GUIDE.md#downloads-and-limits). Open **Wand Bridge → Check files & install Wand**. Keep Steam running and your Deck awake. You can close the panel while the installer works.
4. Open **Manage games**, toggle one game on and wait for **Verified · Saved by Steam**. This changes its launch options. Steam keeps its selected compatibility tool.
5. Start the game through Steam. Sign in only inside Wand. Press **Steam + X** for the keyboard.

**Privacy choice.** Private window mode keeps the debugging port closed. To control Wand from Decky, choose **Sign in on next game launch** before launching. This allows other local apps to access Wand's debugging connection while active. Read [how sign-in works](GUIDE.md#what-the-sign-in-button-does) before opting in.

## What changed in Beta 8.2

Setup shows six stages, elapsed time and time since the last update. It fetches or verifies two prerequisite packages at a time. The .NET stage may stay quiet for several minutes. Actual installation time varies. Fresh-device timing and more game combinations still need testing.

## Uninstall

Close the game and Wand. Disable each enabled title in **Manage games** and check Steam saved the removal. Uninstall through Decky. Keep the profile until you've accounted for your saves. If a title won't launch, remove only the Wand Bridge command from its Steam launch options.

## Report a problem

Include SteamOS, Decky and Proton versions, game title and edition, installation stage, and steps to reproduce. Leave out account details, debug links, raw logs, profiles, screenshots containing personal information and Windows files. See [privacy and reporting](SECURITY.md).

## Build from source

Use Python 3.10+ and a recent Node.js with npm. From the repository root run

```sh
npm ci --legacy-peer-deps
python3 -m unittest test_bridge test_installer test_saved test_linux
node --test test_controls.cjs test_options.cjs
npx tsc --noEmit
npm run build
python3 package_release.py
```

The packaging script writes archives to the parent directory. The installer ZIP includes GUIDE.md as README.md. See [third-party notices](THIRD_PARTY_NOTICES.md).
