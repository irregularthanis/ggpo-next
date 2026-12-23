## What changes in 1.1.0

1.1.0 is the first GGPO NEXT release that departs from the original GGPO. Code written for 1.0.0 compiles unchanged: `ggponet.h` only gains declarations. 1.0.0 and 1.1.0 peers play together; the one new message type is opt-in. Every change, with what to do, is in [Upgrading from 1.0.0](https://github.com/irregularthanis/ggpo-next/blob/v1.1.0/doc/DeveloperGuide.md#upgrading-from-100) ([日本語](https://github.com/irregularthanis/ggpo-next/blob/v1.1.0/doc/DeveloperGuide.ja.md#upgrading-from-100)).

Check these before upgrading:

- A failed assertion exits with status 1, not 0. On Linux, macOS and Android its `stderr` line is written even when a diagnostic handler is set, and `env ggpo.debugger.wait=1` stops the process for a debugger.
- SyncTest no longer writes `synclogs/` files unless `ggpo_set_synctest_logging` turns them on.
- More bad arguments return `GGPO_ERRORCODE_INVALID_REQUEST`: an `input_size` above 18 bytes, a `num_players` outside 1 to 4, a frame delay above the session's maximum (30 by default). A frame delay for a player not added as local returns `GGPO_ERRORCODE_INVALID_PLAYER_HANDLE`.
- The Linux, macOS and Android shared libraries export only the `ggpo_*` functions.
- The Linux packages need glibc 2.35 or newer, the RPM installs into `/usr/lib64`, and the MinGW archives are flat like the MSVC ones.

New: a diagnostic handler, application messages between peers, SyncTest results, and a per-session maximum frame delay. Fixed: raising the frame delay mid-session, a player disconnected before any input stopping the others, peers learning of a closed session only at the timeout, crafted packets reaching the session, and a 14th spectator failing an assertion.

## Installing Vector War on macOS

`ggpo-<version>-vectorwar-macos.dmg` runs on macOS 11 and later, on Apple Silicon and Intel Macs. Open the disk image and drag **Vector War** to **Applications**.

The app is not signed by an Apple Developer account, so macOS blocks it the first time. To open it once; later launches work normally:

- **macOS 15 Sequoia and later:** double-click Vector War and dismiss the warning. Then open **System Settings → Privacy & Security**, scroll to Security, click **Open Anyway** next to Vector War, and confirm.
- **macOS 11 to 14:** in Applications, **right-click** (or Control-click) Vector War, choose **Open**, then **Open** again in the dialog.

When macOS asks whether Vector War may accept incoming network connections, choose **Allow** for direct or hole-punched play. Relay play works either way.

The macOS SDK (`ggpo-<version>-macos-universal.tar.gz`) needs none of this; the application that embeds GGPO signs it.

Verify downloads against `SHA256SUMS`.
