## What changes in 1.1.1

1.1.1 fixes one 1.1.0 regression. A SyncTest session calls the game's `log_game_state` on every checksum mismatch again, the original state then the replayed one, whether or not `ggpo_set_synctest_logging` is on. In 1.1.0 the calls came only with the logs on, so a game that diffs the two states in its callback got nothing. GGPO's own per-frame files under `synclogs/` stay off by default.

Nothing else changes: the API, the ABI and the wire format are those of 1.1.0, and 1.1.0 and 1.1.1 peers play together. Coming from 1.0.0, every change is in [Upgrading from 1.0.0](https://github.com/irregularthanis/ggpo-next/blob/v1.1.1/doc/DeveloperGuide.md#upgrading-from-100) ([日本語](https://github.com/irregularthanis/ggpo-next/blob/v1.1.1/doc/DeveloperGuide.ja.md#upgrading-from-100)).

## Installing Vector War on macOS

`ggpo-<version>-vectorwar-macos.dmg` runs on macOS 11 and later, on Apple Silicon and Intel Macs. Open the disk image and drag **Vector War** to **Applications**.

The app is not signed by an Apple Developer account, so macOS blocks it the first time. To open it once; later launches work normally:

- **macOS 15 Sequoia and later:** double-click Vector War and dismiss the warning. Then open **System Settings → Privacy & Security**, scroll to Security, click **Open Anyway** next to Vector War, and confirm.
- **macOS 11 to 14:** in Applications, **right-click** (or Control-click) Vector War, choose **Open**, then **Open** again in the dialog.

When macOS asks whether Vector War may accept incoming network connections, choose **Allow** for direct or hole-punched play. Relay play works either way.

The macOS SDK (`ggpo-<version>-macos-universal.tar.gz`) needs none of this; the application that embeds GGPO signs it.

Verify downloads against `SHA256SUMS`.
