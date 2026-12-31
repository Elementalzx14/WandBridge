## Beta 8.2 device checks pending

Time a clean setup with the same cache and GE status as the baseline. Reopen the menu during .NET and check both timers. Verify package progress, .NET messages, final setup and recovery after interruption. Do not share raw logs.

## Beta 8.1 device checks pending

Toggle a standard single-player game once. Check that saving starts immediately and both Steam readings match. Toggle off once and verify removal. Custom options should stay locked.

## Beta 8.0 device tests pending

Check a cooperating offline game before Windows setup. Test confirmed changes, app switches, timeouts and multiplayer shutdown. Verify native games without a provider continue normally. Retest Proton 11 without substitution. Older picker tests are obsolete.

## Beta 7.6 hardware checks pending

Confirm the switch reflects live Steam changes during a delayed disk save. Recheck the row and wait for Verified. Check removal and reopen the menu.

## Historical Beta 7.5 checks (obsolete)

On a closed game with Windows and Linux support, review a Proton choice and cancel. Confirm that Steam settings remain unchanged. Verify a running game blocks switching. With backed-up saves and explicit consent, confirm one title, compare its Compatibility setting with an untouched second title, allow downloads to finish, then check the next launch and restore the previous choice.

# Tester checklist

## Beta 7.4 hardware checks

Pending device tests. Select a trusted single-player title and confirm Verified after saving. Reopen the plugin and recheck after a normal Steam restart. Confirm the launch passes through the bridge. Try a second title, a game with existing launch options and a second Steam account. Ensure an external removal is flagged without an automatic rewrite. Check that controls pause when Steam switches main titles. Close the game, confirm its matching Wand process exits, then start the next game. No account IDs or launch strings are needed in reports.

## Beta 7.3 focus checks

Pending hardware validation. Confirm first sign-in comes forward and does not repeatedly take focus. Return to the game and select Bring Wand to front, then close Quick Access. Test hiding and showing after sign-in. Confirm that unrelated windows are never raised.

## Beta 7.2 session checks

Verify that an old standalone sign-in service is detected and released before an enabled game starts. Confirm that another game holding the lock is left untouched and that the skipped-launch message appears. Check consecutive launches and interrupted sign-in. These device tests are pending.

## Beta 7.1 hardware checks

Pending device validation. The automated launch tests simulate processes.

1. Install the Decky ZIP with no games running. Select Sign in on next game launch. Launch an enabled single-player game and confirm the Wand sign-in window remains visible.
2. Sign in directly in Wand. At the library, leave both applications open. Select I’m signed in · Continue playing. Verify the same game and Wand processes continue and the game regains focus. Confirm there is no automatic trainer start.
3. Check that Show Wand window restores the same window. Verify subsequent game launches skip the first-run prompt. Test interruption before confirmation and a separate Proton profile.
4. Enable Private window only before play. Verify the sign-in selection clears and the private client starts without debugging flags. Exercise the optional private-to-controls switch separately.
5. Test at least two unrelated single-player games with spare saves. Never share credentials, account screenshots, session files or raw logs.

## Earlier results

Beta 3 on Steam Deck successfully imported the matching file from locally built miniature WIM and ISO fixtures and rejected a mismatched file. Test retail UDF ISO, actual install.esd, space exhaustion and the full Decky menu before public release. No media or DLL is bundled.

One Steam Deck passed a fresh profile install via the installer backend, manual free-account sign-in, FFVI trainer start with 15 available controls, and stop with zero cheats enabled after importing the tested Windows file. Stock Wine failed the trainer check. GE was already present for the game test. Its download and extraction were checked separately. The full Decky menu flow on a second Deck, save behavior and individual cheat effects remain unverified.

Use a separate, backed-up test account and profile on a second Steam Deck. Mark a row passed only after observing the result. Stop and report data loss, save conflicts, a stuck game, a credential leak or an unintended control change.

| Case | Expected result | Device result |
| --- | --- | --- |
| New install with no profile | Setup instructions and game toggles disabled | Pending |
| Dedicated working profile | Imported copy, source unchanged, repeated import refused | Pending |
| Existing Steam launch options | Preserved, no second trainer started | Pending |
| SD card and internal library | Search works by name and ID, no duplicates | Pending |
| Game never opened before | Listed without a pre-existing Proton folder | Pending |
| Native Linux game | Starts normally, no Wand session | Pending |
| Unmatched game or edition | No unrelated controls, actionable status after discovery | Pending |
| Missing xdotool or aiohttp | Window mode offered | Pending |
| Unsupported language or changed UI | No accidental action, manual option available | Pending |
| Two unseen Wand-supported games from different engines | Confirm matching edition and playable controls | Pending |
| GE-Proton and Steam Proton 11.0 | Record actual runtime, focus, title screen and save availability | Pending |
| Close and relaunch twice | No leftover playtime or stale toggles | Pending |
| Remove plugin with a test option left on | Original game starts through retained launcher | Pending |

Before general release also test repeated starts, offline mode, interrupted setup, full storage, long sessions, Steam updates, controller-only navigation, multiple libraries, hotplugging storage and uninstall recovery. Check release terms and third-party notices. Treat a listed game, an active trainer and an observed in-game effect as three separate results.
