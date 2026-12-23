#ifndef _VW_START_FORM_H_
#define _VW_START_FORM_H_

/* The start screen shown when Vector War runs without arguments. Every
 * frontend (Win32 dialog, SDL form, Android launcher) collects these fields
 * and turns them into the same arguments as the command line, so a start
 * screen session and a command-line session start identically:
 *
 *   direct:      LOCAL_PORT 2 local IP:PORT      (you are player 1)
 *                LOCAL_PORT 2 IP:PORT local      (you are player 2)
 *   matchmaking: --matchmaking SERVER PLAYERS [LOBBY] LOCAL_PORT
 */

#include <stddef.h>

/* Default matchmaking server, set at build time with the CMake cache variable
 * GGPO_VECTORWAR_MATCHMAKING_HOST; empty means the player types one in. */
#ifndef VW_DEFAULT_MATCHMAKING_HOST
#define VW_DEFAULT_MATCHMAKING_HOST ""
#endif

enum VwStartMode { kVwStartDirect = 0, kVwStartMatchmaking = 1 };

#define VW_START_MAX_ARGS 6
#define VW_START_ARG_SIZE 136

struct VwStartForm {
   char local_port[8];      /* both modes */
   char player_number[4];   /* direct: "1" or "2" */
   char remote[80];         /* direct: the other player's IP:PORT */
   char server[128];        /* matchmaking: HOST[:PORT] */
   char players[4];         /* matchmaking: "2" to "4" */
   char lobby[16];          /* matchmaking: optional code to share */
};

struct VwStartArgs {
   int argc;                                   /* without a program name */
   char *argv[VW_START_MAX_ARGS];
   char storage[VW_START_MAX_ARGS][VW_START_ARG_SIZE];
};

/* Local port 7000, player 1, 2 players, the default server, public queue. */
void VwStartFormDefaults(VwStartForm *form);

/* Validates the fields for mode and fills args. On failure returns false and
 * writes a message for the screen into error. */
bool VwStartFormArgs(const VwStartForm &form, VwStartMode mode, VwStartArgs *args,
                     char *error, size_t error_length);

/* Command-line bounds the Win32 and SDL frontends share: 1 to 4 players
 * (GGPO_MAX_PLAYERS, and Vector War's ship count) and up to 32 spectators
 * (GGPO_MAX_SPECTATORS). */
#define VW_MAX_PLAYERS 4
#define VW_MAX_SPECTATORS 32
bool VwValidSessionCounts(int num_players, int num_spectators);

/* Since the fourth audit pass, shared by the Win32 and SDL command lines. */
/* A port: decimal digits only, 1 to 65535 (before, 70000 wrapped to 4464). */
bool VwParsePort(const char *text, unsigned short *port);
/* HOST:PORT, split at the last colon; HOST non-empty and shorter than
 * host_size. */
bool VwParseRemote(const char *text, char *host, size_t host_size, unsigned short *port);
/* "spectate" in any case (Win32 compared it case-sensitively). */
bool VwIsSpectate(const char *word);
/* The arguments after NUM_PLAYERS: spectate mode takes exactly the word and
 * the host (Win32 asked for NUM_PLAYERS of them, so it could not spectate 3
 * or 4 players); play takes one per player plus up to 32 spectators. */
bool VwValidCommandLine(int num_players, int remaining, bool spectate);

/* Since the fifth audit pass: a matchmade session that has not reached
 * GGPO_EVENTCODE_RUNNING VW_SYNC_DEADLINE_MS after it started gives up with
 * VW_SYNC_TIMEOUT_TEXT. A matched player who leaves before the handshake
 * ends never synchronizes, and GGPO has no timeout while synchronizing, so
 * the others waited on "Connecting to peers" until they quit. The headless
 * runner already gives up after the same 15 s. Direct sessions keep waiting:
 * the second player may start much later. Wrap-safe in unsigned ms. */
#define VW_SYNC_DEADLINE_MS 15000u
#define VW_SYNC_TIMEOUT_TEXT \
   "The other players did not connect within 15 seconds; they may have left the match."
bool VwSyncDeadlinePassed(int running_events, unsigned int started_ms, unsigned int now_ms);

/* "Waiting for players... 2 of 4" for the matchmaking screens. */
void VwStartWaitingText(int joined, int group_size, char *out, size_t length);

#endif
