# Wand Bridge 0.6.0-beta.8.2

Unofficial SteamOS beta for Decky. Start with the **Decky ZIP**. Leave it zipped. **Check this before installing.** The FFVI trainer required a particular Microsoft Windows file on the test Deck. Without it the app installed and signed in, but the trainer reported client_integrity_failed. This beta requires a copy you are authorized to use. The ZIP does not contain the file.

## Installation progress

Six stages show actual milestones. The clock shows elapsed time, including time outside the menu. Last update measures time since the last recorded setup event or .NET output. A quiet installer may still be working. The four prerequisite packages are fetched or verified two at a time after the Windows component and GE checks. Active file sizes are partial files and can decrease as packages finish. Installation operations run in order. Cached packages are verified again on retry.

## Native Linux preview

An integrated game or mod can publish single-player toggles directly. Start the game and open Decky. No Wand setup, launch option, compatibility switch, or external service is needed for this path. Only controls published by the current game appear. This release includes a developer adapter and no commercial game integrations. A native executable alone does not make a Windows trainer work. Unsupported games continue normally. The Windows path now retains the Steam-selected Proton and container, including Proton 11. Existing games that depended on the GE substitution need retesting.

### Game integration

Use the Provider class in linux_controls.py from trusted game-side code. Create one Provider(integerSteamAppId) per session, call tick({"High contrast": currentBool}, single_player=isOfflineSinglePlayer) once per second and apply a returned (name, bool) through the game's own supported settings API. Report actual state on the next tick. Call close on exit or when leaving offline single-player. Recreate the provider for a new session. Never treat labels as commands. The integration needs write access to its own user data folder. Same-user programs can impersonate a provider. This is for trusted single-player use only.

For other languages, use ~/.local/share/wand-bridge/native-APPID/ (0700) and atomic UTF-8 JSON files (0600). Publish state.json with version 1, app as integer, session as fresh 32 lowercase hex characters, single_player true and controls as a map of up to 32 printable labels to booleans. The bridge ignores states over six seconds old. Consume request.json once, checking session, name, boolean value and expires (Unix seconds, up to five seconds ahead). Reject unexpected inputs. Delete state when stopping. See test_linux.py in the source package for examples.

## Windows component

For Deck-only import, place **one** authorized x64 Windows installation image in ~/Downloads/WandBridge before starting setup. A single ISO can keep its original filename. For WIM or ESD files use install.wim or install.esd. Setup verifies the component before downloading prerequisites. If a file is missing or unsupported, correct it and select Retry installation. Only use trusted, unmodified media you are entitled to use for this purpose. Setup does not download Windows or grant a license. It uses SteamOS 7-Zip to read the first Windows image and checks the DLL before installing it. For ISO files, allow additional free space equal to the ISO plus 2 GB. Images larger than 10 GiB and split WIMs are unsupported. Other Windows builds can contain a different file and will be rejected. An image import is optional and may take several minutes.

Setup checks ~/Downloads/WandBridge/version.dll and the previous WandDeck-Test profile. It accepts only the verified x64 Windows System32 version.dll build 10.0.26100.1150 with SHA-256 cea99f212af557a9613150c5509631403ed0f05f5d9a06ac42039bd59b40e39a. The optional Export-WandBridge.ps1 in the tester kit checks the signature and hash on Windows and copies the matching file into a WandBridge folder beside the script. Transfer that folder to Downloads on the Deck. You can also supply the matching file manually. Avoid DLL download sites. Other builds are unsupported. Setup backs up the original Wine file inside the new profile and leaves unknown files alone. For an existing profile that needs the file, close games and press **Check Windows files** in Wand Bridge.

## Managing games in Beta 7.6

Open **Manage games**. Use **Recheck saved options** to read the Steam account’s saved launch settings across the library. The total counts saved commands. A row is **Verified · Saved by Steam** only when its live setting and saved command both match. Toggle the title once to apply the change immediately. Separate profiles may show different saves. Wait for verification before playing. Steam can take time to flush changes. For a mismatch use **Repair launch option**. The switch follows Steam’s live setting. While Manage games is open, disk checks continue after the initial wait. Use Recheck this game to refresh both readings without another write. If Steam did not apply the change, try again after rechecking. Unavailable or custom settings are left alone. Wand Bridge never edits Steam’s configuration file directly.

The plugin remembers selections in local Decky storage per account and game. If a saved command disappears, use **Review missing commands** to inspect it. Select **Keep disabled** to forget a missing selection. Games from previous versions with no saved command need to be selected again. Do not enable multiplayer or anti-cheat titles.

When Steam reports a different main game, the panel suspends trainer actions. Only one bridge session can own the profile. After game exit, the launcher checks its own Wand process marker, display and profile before requesting shutdown. At startup it can remove stale session records from a dead launcher while holding the session lock. It never force-switches a running game to another profile. Older untagged clients are not automatically terminated except for the specifically verified legacy service described below.

## Window focus in Beta 7.3

During first sign-in the bridge requests focus once when it finds the Wand window for the current Proton profile. If the game stays in front, select **Bring Wand to front** and close Quick Access. Steam’s window switcher can also select a window if Gaming Mode overrides focus. The button does not start a second client or complete sign-in.

## Session recovery in Beta 7.2

Before launching an enabled game, the plugin checks for the old standalone sign-in service. When that service owns the game lock and matches the plugin sign-in script, the launcher requests that the user service manager stop it and retries the lock. The panel also offers **Close old Wand sign-in** when it detects this condition. Save any sign-in work before launching a game.

A busy lock from another source gets a short grace period. If it remains busy, the game opens normally and the panel explains why Wand was skipped. The plugin leaves the lock file and other games intact. A game already running in Steam’s separate Proton profile cannot switch profiles in place.

## First launch

1. Install the Decky ZIP from Decky's developer menu. Close running games, plug in the Deck, connect to Wi-Fi, and leave 9 GB free on internal storage.
2. Press **… → Decky → Wand Bridge → Check files & install Wand**. This explicitly starts downloads and unattended installation under your SteamOS account. You can leave the menu. Keep Steam running and the Deck awake until setup completes. The .NET stage takes several minutes.
3. In Wand Bridge, select **Sign in on next game launch** before starting a game. This opts into Decky controls and the local debugging port during sign-in and play. Other software on the Deck can access that port. Only use this with trusted software. If you want the port off, keep **Private window only** enabled and use Wand directly.
4. Under **Manage games**, enable a trusted single-player title and start it through Steam. When Wand appears, sign in in its own window. Use **Steam + X** for the keyboard. If necessary, use Steam’s window switcher.
5. Leave Wand and the game open. Once you see your library, open **… → Decky → Wand Bridge → I’m signed in · Continue playing**. This hides Wand, resumes the control connection and remembers your choice for subsequent games. It does not start a trainer. Choose the matching edition and press **Start Trainer** when ready.
6. Use **Show Wand window** during play to check a dialog. If a request times out, check the window before retrying. Stop the trainer when finished.

## What the sign-in button does

The plugin waits for your confirmation before connecting to Wand's control interface. The port is live during this wait. The button confirms your choice to proceed, not the state of your account. You can use the same steps again if another Proton profile requires sign-in. If the game closes before confirmation, the next enabled launch shows Wand again.

For a private session already in progress, leave Wand open to keep using it directly. If you choose to exit Wand and select **Use Decky controls now**, that separate path reopens Wand while leaving your game running. Choose **Sign in on next game launch** before play to avoid reopening either app.

## Downloads and limits

Before installing, review the applicable publisher terms for [Wand](https://wand.com/terms), [GE-Proton](https://github.com/GloriousEggroll/proton-ge-custom/releases/tag/GE-Proton10-25), [Microsoft .NET Framework](https://dotnet.microsoft.com/en-us/download/dotnet-framework/net48) and [DWriteCore](https://www.nuget.org/packages/Microsoft.WindowsAppSDK.DWrite/2.1.0). Proceed only if you agree. The plugin downloads pinned Wand 12.82.0, .NET 4 and 4.8, DWriteCore 2.1.0 and, when missing, GE-Proton 10-25. It checks SHA-256 hashes before use and uses GE's bundled Winetricks. The GE installation goes in Steam's user compatibility tools folder. No root password is required.

SteamOS must already have native Steam, Decky, standard Python 3, curl, bsdtar and unzip. Decky control mode uses SteamOS xdotool and Python aiohttp. If either is missing, follow the setup message for window mode. This is an unofficial Windows-client compatibility experiment. Successful installation does not guarantee trainer compatibility. Check the [Wand catalog](https://wand.com/games) for your exact game and edition.

- Keep multiplayer and anti-cheat games disabled. Back up saves. Games and Wand share a separate Wine profile which can have different local saves. Don't overwrite progress if a save seems missing.
- Decky control mode opens a loopback debugging port accessible to software running locally. Use trusted games only. Private window mode keeps the port off.
- If installation is interrupted, choose Retry. Verified downloads are reused. Existing profiles are preserved. Logs and the profile are private under `~/.local/share/wand-bridge`. Never share this folder. Do not send credentials or raw logs with bug reports.
- Existing testers can still use the optional profile import tool in the testers archive before creating a new profile. Close all games and Wand and select a dedicated working folder containing pfx. Import refuses to overwrite a profile.
- Upgrading from the original prototype requires disabling its old launch options and re-enabling each game through this plugin. Unrelated Steam launch options are preserved.

## Compatibility and recovery

- Windows games launched through recognized Proton commands can use the bridge. Native Linux games pass through. Other launchers, old trainers, unrecognized editions and custom layouts can fail. No game is guaranteed.
- The launcher keeps both windows on the same X display and attempts to hide Wand. A brief flash is possible. During a Decky-controlled session **Show Wand window** requests a live reveal or hide. Close Quick Access to view Wand. If needed, use Steam’s window switcher. This toggle does not close the local control port. Private window mode is a separate launch choice. To switch from private mode while playing, follow the sign-in steps above.
- If setup fails, check the local data folder and free space. A missing profile prevents enabling new games. If a game stops opening, clear only the Wand Bridge command from its Steam launch options. Disable all toggles before uninstalling. If you previously added the desktop entry, choose **Remove old desktop menu entry** before uninstalling. If you tried Beta 6, remove its obsolete Steam shortcut manually. Beta 7 leaves existing Steam shortcuts untouched. The stable launcher passes through after the plugin is removed. Keep the data directory until saves are accounted for.
- **Privacy**. Never upload a profile, logs containing credentials, DevTools URLs, Steam configuration files or account screenshots. Report only game AppID and build, SteamOS, Decky, Wand and Proton versions, storage location type, bridge status text, and steps to reproduce.

## Testing and source

This is an experimental build for testing. No endorsement from Wand, Valve or Decky. Test on a spare single-player save. Keep your existing setup available until sign-in, a full trainer start, and stop all work.

Run `python3 -m unittest test_bridge test_installer test_saved`, `npm ci --legacy-peer-deps`, `node --test test_controls.cjs test_options.cjs`, `npx tsc --noEmit`, `npm run build`, and `python3 package_release.py`. The archives contain only allowlisted code and documentation. No private profile, Windows system DLL, account data or downloaded installers are included.
