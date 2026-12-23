#include "ggponet.h"

#include <stdarg.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

static int failures = 0;
static int running_events = 0;

// Record an API contract failure without adding a framework dependency.
static void Check(bool condition, const char *contract)
{
   if (!condition) {
      fprintf(stderr, "public API contract failed: %s\n", contract);
      ++failures;
   }
}

static bool GGPO_CALL BeginGame(const char *) { return true; }

// Allocate a minimal valid snapshot for backend construction and cleanup.
static bool GGPO_CALL SaveState(unsigned char **buffer, int *len,
                                int *checksum, int frame)
{
   *len = (int)sizeof(frame);
   *buffer = (unsigned char *)malloc(*len);
   if (!*buffer) {
      return false;
   }
   memcpy(*buffer, &frame, *len);
   *checksum = frame;
   return true;
}

static bool GGPO_CALL LoadState(unsigned char *, int) { return true; }
static bool GGPO_CALL LogState(char *, unsigned char *, int) { return true; }
static void GGPO_CALL FreeBuffer(void *buffer) { free(buffer); }
static bool GGPO_CALL AdvanceFrame(int) { return true; }

// Observe the documented SyncTest transition to running.
static bool GGPO_CALL OnEvent(GGPOEvent *event)
{
   if (event && event->code == GGPO_EVENTCODE_RUNNING) {
      ++running_events;
   }
   return true;
}

// Assemble a complete callback table accepted by every backend constructor.
static GGPOSessionCallbacks Callbacks()
{
   GGPOSessionCallbacks callbacks;
   memset(&callbacks, 0, sizeof(callbacks));
   callbacks.begin_game = BeginGame;
   callbacks.save_game_state = SaveState;
   callbacks.load_game_state = LoadState;
   callbacks.log_game_state = LogState;
   callbacks.free_buffer = FreeBuffer;
   callbacks.advance_frame = AdvanceFrame;
   callbacks.on_event = OnEvent;
   return callbacks;
}

// Exercise ggpo_logv through a type-safe variadic wrapper.
static void LogvWrapper(GGPOSession *session, const char *format, ...)
{
   va_list args;
   va_start(args, format);
   ggpo_logv(session, format, args);
   va_end(args);
}

// Verify every error-returning wrapper rejects a null session consistently.
static void TestInvalidSessionGuards()
{
   GGPOPlayer player;
   GGPOPlayerHandle handle = GGPO_INVALID_HANDLE;
   GGPONetworkStats stats;
   char input = 0;
   int disconnect_flags = 0;

   memset(&player, 0, sizeof(player));
   memset(&stats, 0, sizeof(stats));
   Check(ggpo_add_player(0, &player, &handle) == GGPO_ERRORCODE_INVALID_SESSION,
         "add player rejects null session");
   Check(ggpo_set_frame_delay(0, 0, 1) == GGPO_ERRORCODE_INVALID_SESSION,
         "frame delay rejects null session");
   Check(ggpo_idle(0, 0) == GGPO_ERRORCODE_INVALID_SESSION,
         "idle rejects null session");
   Check(ggpo_add_local_input(0, 0, &input, 1) == GGPO_ERRORCODE_INVALID_SESSION,
         "local input rejects null session");
   Check(ggpo_synchronize_input(0, &input, 1, &disconnect_flags) ==
            GGPO_ERRORCODE_INVALID_SESSION,
         "synchronize input rejects null session");
   Check(ggpo_disconnect_player(0, 0) == GGPO_ERRORCODE_INVALID_SESSION,
         "disconnect rejects null session");
   Check(ggpo_advance_frame(0) == GGPO_ERRORCODE_INVALID_SESSION,
         "advance rejects null session");
   Check(ggpo_get_network_stats(0, 0, &stats) == GGPO_ERRORCODE_INVALID_SESSION,
         "network stats reject null session");
   Check(ggpo_set_disconnect_timeout(0, 1000) == GGPO_ERRORCODE_INVALID_SESSION,
         "disconnect timeout rejects null session");
   Check(ggpo_set_disconnect_notify_start(0, 500) ==
            GGPO_ERRORCODE_INVALID_SESSION,
         "disconnect notification rejects null session");
   Check(ggpo_close_session(0) == GGPO_ERRORCODE_INVALID_SESSION,
         "close rejects null session");
   ggpo_log(0, "null session log is ignored");
   LogvWrapper(0, "null session logv is ignored");
}

// Verify valid construction and terminal cleanup for all three backends.
static void TestBackendLifecycle()
{
   GGPOSessionCallbacks callbacks = Callbacks();
   GGPOSession *session = 0;
   GGPOPlayer player;
   GGPOPlayerHandle handle = GGPO_INVALID_HANDLE;
   char game[] = "api-contract";
   char host[] = "127.0.0.1";

   Check(ggpo_start_session(&session, &callbacks, game, 2, 1, 7000) == GGPO_OK,
         "P2P session starts");
   Check(session != 0, "P2P session returns an object");
   ggpo_log(session, "P2P logging remains callable");
   LogvWrapper(session, "P2P logv remains callable");

   memset(&player, 0, sizeof(player));
   player.type = GGPO_PLAYERTYPE_LOCAL;
   player.player_num = 1;
   Check(ggpo_add_player(session, &player, &handle) == GGPO_OK,
         "P2P registers a local player");
   Check(ggpo_set_frame_delay(session, handle, 1) == GGPO_OK,
         "P2P accepts frame delay for a valid player");
   Check(ggpo_set_frame_delay(session, 99, 1) ==
            GGPO_ERRORCODE_INVALID_PLAYER_HANDLE,
         "P2P rejects frame delay for an invalid player");
   Check(ggpo_add_local_input(session, handle, host, 1) ==
            GGPO_ERRORCODE_NOT_SYNCHRONIZED,
         "P2P rejects input before synchronization");
   Check(ggpo_get_network_stats(session, 99, 0) ==
            GGPO_ERRORCODE_INVALID_PLAYER_HANDLE,
         "P2P rejects stats for an invalid player before dereferencing output");
   Check(ggpo_set_disconnect_timeout(session, 1000) == GGPO_OK,
         "P2P accepts disconnect timeout configuration");
   Check(ggpo_set_disconnect_notify_start(session, 500) == GGPO_OK,
         "P2P accepts disconnect notification configuration");
   Check(ggpo_disconnect_player(session, 99) ==
            GGPO_ERRORCODE_INVALID_PLAYER_HANDLE,
         "P2P rejects disconnect for an invalid player");
   Check(ggpo_disconnect_player(session, handle) == GGPO_OK,
         "P2P disconnects a valid local player");
   // Repeated local-player disconnect behavior is not frozen here: unlike a
   // remote endpoint, the current implementation does not mark it disconnected.
   Check(ggpo_close_session(session) == GGPO_OK, "P2P session closes");

   session = 0;
   Check(ggpo_start_synctest(&session, &callbacks, game, 2, 1, 1) == GGPO_OK,
         "SyncTest session starts");
   memset(&player, 0, sizeof(player));
   player.player_num = 0;
   Check(ggpo_add_player(session, &player, &handle) ==
            GGPO_ERRORCODE_PLAYER_OUT_OF_RANGE,
         "SyncTest rejects player zero");
   player.player_num = 1;
   Check(ggpo_add_player(session, &player, &handle) == GGPO_OK && handle == 0,
         "SyncTest registers player one");
   player.player_num = 3;
   Check(ggpo_add_player(session, &player, &handle) ==
            GGPO_ERRORCODE_PLAYER_OUT_OF_RANGE,
         "SyncTest rejects player above capacity");
   Check(ggpo_idle(session, 0) == GGPO_OK && running_events == 1,
         "SyncTest idle publishes one running event");
   Check(ggpo_set_frame_delay(session, 0, 1) == GGPO_ERRORCODE_UNSUPPORTED,
         "SyncTest explicitly reports unsupported frame delay");
   Check(ggpo_close_session(session) == GGPO_OK, "SyncTest session closes");

   session = 0;
   Check(ggpo_start_spectating(&session, &callbacks, game, 2, 1, 7001,
                                host, 7002) == GGPO_OK,
         "spectator session starts");
   Check(session != 0, "spectator session returns an object");
   Check(ggpo_close_session(session) == GGPO_OK, "spectator session closes");
}

// Since 1.1.0 inputs that do not fit GGPO's 18-byte input buffer are
// rejected up front instead of overrunning it: one player's input in a
// session, all players' inputs for SyncTest, spectating and spectators.
static void TestInputSizeLimits()
{
   GGPOSessionCallbacks callbacks = Callbacks();
   GGPOSession *session = 0;
   GGPOPlayer player;
   GGPOPlayerHandle handle = GGPO_INVALID_HANDLE;
   char game[] = "api-contract-input-size";
   char host[] = "127.0.0.1";
   unsigned char input[19];
   memset(input, 1, sizeof(input));

   session = (GGPOSession *)&callbacks;
   Check(ggpo_start_session(&session, &callbacks, game, 2, 19, 7010) ==
            GGPO_ERRORCODE_INVALID_REQUEST && session == 0,
         "P2P rejects a per-player input above 18 bytes and returns no session");
   Check(ggpo_start_session(&session, &callbacks, game, 2, 0, 7010) ==
            GGPO_ERRORCODE_INVALID_REQUEST && session == 0,
         "P2P rejects an empty input");
   Check(ggpo_start_session(&session, &callbacks, game, 2, 18, 7010) == GGPO_OK &&
            session != 0,
         "P2P accepts an 18-byte per-player input");
   Check(ggpo_close_session(session) == GGPO_OK, "18-byte P2P session closes");

   session = 0;
   Check(ggpo_start_session(&session, &callbacks, game, 4, 5, 7011) == GGPO_OK,
         "P2P accepts 4 players x 5 bytes without spectators");
   memset(&player, 0, sizeof(player));
   player.size = sizeof(player);
   player.type = GGPO_PLAYERTYPE_SPECTATOR;
   strcpy(player.u.remote.ip_address, host);
   player.u.remote.port = 7012;
   Check(ggpo_add_player(session, &player, &handle) ==
            GGPO_ERRORCODE_INVALID_REQUEST,
         "P2P rejects a spectator when players x input exceeds 18 bytes");
   Check(ggpo_close_session(session) == GGPO_OK, "4x5 P2P session closes");

   session = 0;
   Check(ggpo_start_session(&session, &callbacks, game, 2, 9, 7013) == GGPO_OK,
         "P2P accepts 2 players x 9 bytes");
   Check(ggpo_add_player(session, &player, &handle) == GGPO_OK,
         "P2P accepts a spectator when players x input is 18 bytes");
   Check(ggpo_close_session(session) == GGPO_OK, "2x9 P2P session closes");

   session = 0;
   Check(ggpo_start_synctest(&session, &callbacks, game, 4, 5, 1) ==
            GGPO_ERRORCODE_INVALID_REQUEST && session == 0,
         "SyncTest rejects players x input above 18 bytes");
   Check(ggpo_start_synctest(&session, &callbacks, game, 2, 9, 1) == GGPO_OK,
         "SyncTest accepts 2 players x 9 bytes");
   memset(&player, 0, sizeof(player));
   player.size = sizeof(player);
   player.type = GGPO_PLAYERTYPE_LOCAL;
   player.player_num = 2;
   Check(ggpo_add_player(session, &player, &handle) == GGPO_OK,
         "SyncTest registers player two");
   ggpo_idle(session, 0);
   Check(ggpo_add_local_input(session, handle, input, 10) ==
            GGPO_ERRORCODE_INVALID_REQUEST,
         "SyncTest rejects a local input that would end past the buffer");
   Check(ggpo_add_local_input(session, handle, input, 9) == GGPO_OK,
         "SyncTest accepts player two's 9-byte input");
   Check(ggpo_close_session(session) == GGPO_OK, "SyncTest session closes");

   session = 0;
   Check(ggpo_start_spectating(&session, &callbacks, game, 4, 5, 7014,
                                host, 7015) == GGPO_ERRORCODE_INVALID_REQUEST &&
            session == 0,
         "spectating rejects players x input above 18 bytes");
}

// Since 1.1.0: player counts and SyncTest distances outside what the
// backends hold are rejected instead of failing an assertion or reading past
// a buffer.
static void TestArgumentLimits()
{
   GGPOSessionCallbacks callbacks = Callbacks();
   GGPOSession *session = 0;
   char game[] = "api-contract-limits";
   char host[] = "127.0.0.1";
   unsigned char input[18];
   memset(input, 0, sizeof(input));

   session = (GGPOSession *)&callbacks;
   Check(ggpo_start_session(&session, &callbacks, game, 0, 1, 7020) ==
            GGPO_ERRORCODE_INVALID_REQUEST && session == 0,
         "P2P rejects zero players and returns no session");
   session = (GGPOSession *)&callbacks;
   Check(ggpo_start_session(&session, &callbacks, game, GGPO_MAX_PLAYERS + 1, 1,
                            7020) == GGPO_ERRORCODE_INVALID_REQUEST && session == 0,
         "P2P rejects more than GGPO_MAX_PLAYERS players");
   session = (GGPOSession *)&callbacks;
   Check(ggpo_start_synctest(&session, &callbacks, game, GGPO_MAX_PLAYERS + 1, 1,
                             1) == GGPO_ERRORCODE_INVALID_REQUEST && session == 0,
         "SyncTest rejects more than GGPO_MAX_PLAYERS players");
   session = (GGPOSession *)&callbacks;
   Check(ggpo_start_synctest(&session, &callbacks, game, 2, 1, 0) ==
            GGPO_ERRORCODE_INVALID_REQUEST && session == 0,
         "SyncTest rejects a check distance of 0");
   session = (GGPOSession *)&callbacks;
   Check(ggpo_start_synctest(&session, &callbacks, game, 2, 1, 10) ==
            GGPO_ERRORCODE_INVALID_REQUEST && session == 0,
         "SyncTest rejects a check distance past the 9 saved frames");
   session = 0;
   Check(ggpo_start_synctest(&session, &callbacks, game, 2, 1, 9) == GGPO_OK,
         "SyncTest accepts a check distance of 9");
   Check(ggpo_synchronize_input(session, input, -1, 0) ==
            GGPO_ERRORCODE_INVALID_REQUEST,
         "SyncTest rejects a negative synchronize size");
   Check(ggpo_synchronize_input(session, 0, 2, 0) ==
            GGPO_ERRORCODE_INVALID_REQUEST,
         "SyncTest rejects a NULL synchronize buffer");
   Check(ggpo_close_session(session) == GGPO_OK, "distance-9 SyncTest closes");
   session = (GGPOSession *)&callbacks;
   Check(ggpo_start_spectating(&session, &callbacks, game, GGPO_MAX_PLAYERS + 1, 1,
                               7021, host, 7022) == GGPO_ERRORCODE_INVALID_REQUEST &&
            session == 0,
         "spectating rejects more than GGPO_MAX_PLAYERS players");
}

// Since 1.1.0: input buffers that do not match the session, and negative
// frame delays, are rejected.
static void TestInputArguments()
{
   GGPOSessionCallbacks callbacks = Callbacks();
   GGPOSession *session = 0;
   GGPOPlayer player;
   GGPOPlayerHandle handle = GGPO_INVALID_HANDLE;
   char game[] = "api-contract-input-arguments";
   char host[] = "127.0.0.1";
   unsigned char input[18];
   memset(input, 0, sizeof(input));

   session = 0;
   Check(ggpo_start_session(&session, &callbacks, game, 2, 2, 7023) == GGPO_OK,
         "P2P starts with 2-byte inputs");
   memset(&player, 0, sizeof(player));
   player.size = sizeof(player);
   player.type = GGPO_PLAYERTYPE_LOCAL;
   player.player_num = 1;
   Check(ggpo_add_player(session, &player, &handle) == GGPO_OK,
         "P2P registers the local player");
   Check(ggpo_add_local_input(session, handle, input, 1) ==
            GGPO_ERRORCODE_INVALID_REQUEST,
         "P2P rejects a local input shorter than the session's input size");
   Check(ggpo_add_local_input(session, handle, input, 3) ==
            GGPO_ERRORCODE_INVALID_REQUEST,
         "P2P rejects a local input longer than the session's input size");
   Check(ggpo_add_local_input(session, handle, 0, 2) ==
            GGPO_ERRORCODE_INVALID_REQUEST,
         "P2P rejects a NULL local input");
   Check(ggpo_synchronize_input(session, input, 3, 0) ==
            GGPO_ERRORCODE_INVALID_REQUEST,
         "P2P rejects a synchronize buffer smaller than players x input size");
   Check(ggpo_synchronize_input(session, 0, 4, 0) ==
            GGPO_ERRORCODE_INVALID_REQUEST,
         "P2P rejects a NULL synchronize buffer");
   Check(ggpo_synchronize_input(session, input, 4, 0) ==
            GGPO_ERRORCODE_NOT_SYNCHRONIZED,
         "P2P keeps NOT_SYNCHRONIZED for a valid buffer before synchronizing");
   Check(ggpo_set_frame_delay(session, handle, -1) ==
            GGPO_ERRORCODE_INVALID_REQUEST,
         "P2P rejects a negative frame delay");
   Check(ggpo_set_frame_delay(session, handle, 0) == GGPO_OK,
         "P2P accepts a frame delay of 0");
   Check(ggpo_close_session(session) == GGPO_OK, "2-byte P2P session closes");

   session = 0;
   Check(ggpo_start_spectating(&session, &callbacks, game, 2, 2, 7024,
                               host, 7025) == GGPO_OK,
         "spectating starts with 2 players x 2 bytes");
   Check(ggpo_synchronize_input(session, input, 3, 0) ==
            GGPO_ERRORCODE_INVALID_REQUEST,
         "spectating rejects a synchronize buffer smaller than players x input size");
   Check(ggpo_synchronize_input(session, 0, 4, 0) ==
            GGPO_ERRORCODE_INVALID_REQUEST,
         "spectating rejects a NULL synchronize buffer");
   Check(ggpo_close_session(session) == GGPO_OK, "spectator session closes");
}

// A save_game_state that fails and leaves no buffer: SyncTest keeps going
// instead of copying from NULL (since 1.1.0). Only odd frames fail; with a
// check distance of 2 SyncTest loads even frames alone, since loading a
// frame whose save failed still ends the process, as in 1.0.0.
static bool GGPO_CALL OddFramesFailSave(unsigned char **buffer, int *len,
                                        int *checksum, int frame)
{
   if (frame % 2 == 1) {
      *buffer = 0;
      *len = 16;
      *checksum = 0;
      return false;
   }
   return SaveState(buffer, len, checksum, frame);
}

// Replays a frame the way a game does, so only the saves can differ.
static GGPOSession *g_replay_session = 0;
static bool GGPO_CALL ReplayAdvance(int)
{
   unsigned char input[2];
   ggpo_synchronize_input(g_replay_session, input, 1, 0);
   ggpo_advance_frame(g_replay_session);
   return true;
}

static void TestSyncTestFailedSave()
{
   GGPOSessionCallbacks callbacks = Callbacks();
   callbacks.save_game_state = OddFramesFailSave;
   callbacks.advance_frame = ReplayAdvance;
   GGPOSession *session = 0;
   GGPOPlayer player;
   GGPOPlayerHandle handle = GGPO_INVALID_HANDLE;
   char game[] = "api-contract-failed-save";
   unsigned char input[2] = { 0, 0 };

   Check(ggpo_start_synctest(&session, &callbacks, game, 1, 1, 2) == GGPO_OK,
         "SyncTest starts with saves that fail on odd frames");
   g_replay_session = session;
   memset(&player, 0, sizeof(player));
   player.size = sizeof(player);
   player.type = GGPO_PLAYERTYPE_LOCAL;
   player.player_num = 1;
   ggpo_add_player(session, &player, &handle);
   ggpo_idle(session, 0);
   int frames = 0;
   for (; frames < 6; frames++) {
      if (ggpo_add_local_input(session, handle, input, 1) != GGPO_OK ||
          ggpo_synchronize_input(session, input, 1, 0) != GGPO_OK ||
          ggpo_advance_frame(session) != GGPO_OK) {
         break;
      }
   }
   Check(frames == 6, "SyncTest runs 6 frames, 3 of whose saves fail");
   GGPOSyncTestResult result;
   memset(&result, 0, sizeof(result));
   Check(ggpo_get_synctest_result(session, &result) == GGPO_OK &&
            result.mismatches == 0,
         "frames whose saves failed replay without a mismatch");
   Check(ggpo_close_session(session) == GGPO_OK, "failed-save SyncTest closes");
}

// A replay that skips ggpo_advance_frame differs in both frame number and
// checksum; GGPOSyncTestResult counts that frame once (since 1.1.0).
static GGPOSession *g_skip_session = 0;
static int g_mismatch_reports = 0;
static bool GGPO_CALL SkipAdvance(int) { return true; }
static int GGPO_CALL CountReports(const GGPODiagnostic *diagnostic, void *)
{
   if (diagnostic->kind == GGPO_DIAGNOSTIC_SYNCTEST_MISMATCH) {
      ++g_mismatch_reports;
   }
   return 1;
}

static void TestSyncTestCountsFrames()
{
   GGPOSessionCallbacks callbacks = Callbacks();
   callbacks.advance_frame = SkipAdvance;
   GGPOPlayer player;
   GGPOPlayerHandle handle = GGPO_INVALID_HANDLE;
   char game[] = "api-contract-count-frames";
   unsigned char input[2] = { 0, 0 };

   ggpo_set_diagnostic_handler(CountReports, 0);
   Check(ggpo_start_synctest(&g_skip_session, &callbacks, game, 1, 1, 1) == GGPO_OK,
         "SyncTest starts with a replay that skips frames");
   memset(&player, 0, sizeof(player));
   player.size = sizeof(player);
   player.type = GGPO_PLAYERTYPE_LOCAL;
   player.player_num = 1;
   ggpo_add_player(g_skip_session, &player, &handle);
   ggpo_idle(g_skip_session, 0);
   for (int frame = 0; frame < 2; frame++) {
      ggpo_add_local_input(g_skip_session, handle, input, 1);
      ggpo_synchronize_input(g_skip_session, input, 1, 0);
      ggpo_advance_frame(g_skip_session);
   }
   GGPOSyncTestResult result;
   memset(&result, 0, sizeof(result));
   Check(ggpo_get_synctest_result(g_skip_session, &result) == GGPO_OK,
         "the SyncTest result is readable");
   Check(g_mismatch_reports == 2, "the skipped frame is reported twice");
   Check(result.mismatches == 1, "the skipped frame counts once");
   Check(ggpo_close_session(g_skip_session) == GGPO_OK, "skip-frame SyncTest closes");
   ggpo_set_diagnostic_handler(0, 0);
}

// An optional argument runs one of the 1.1.0 sections (limits, inputs,
// failed-save or count-frames), so each can be checked on its own against
// the 1.0.0 code, which exits on its first assertion.
// Since 1.1.0: a frame delay applies to local players only and stays within
// the session's maximum, which ggpo_set_max_frame_delay moves between 0 and
// GGPO_MAX_FRAME_DELAY.  1.0.0 took any delay for any handle, and a large one
// or a remote handle later failed an assertion.
static void TestFrameDelayLimits()
{
   GGPOSessionCallbacks callbacks = Callbacks();
   GGPOSession *session = 0;
   GGPOPlayer player;
   GGPOPlayerHandle local = GGPO_INVALID_HANDLE;
   GGPOPlayerHandle remote = GGPO_INVALID_HANDLE;
   char game[] = "api-contract-frame-delay";
   char host[] = "127.0.0.1";

   Check(ggpo_start_session(&session, &callbacks, game, 2, 1, 7026) == GGPO_OK,
         "P2P starts for the frame delay checks");
   memset(&player, 0, sizeof(player));
   player.size = sizeof(player);
   player.type = GGPO_PLAYERTYPE_LOCAL;
   player.player_num = 1;
   Check(ggpo_add_player(session, &player, &local) == GGPO_OK,
         "P2P registers the local player for the frame delay checks");
   player.type = GGPO_PLAYERTYPE_REMOTE;
   player.player_num = 2;
   strcpy(player.u.remote.ip_address, host);
   player.u.remote.port = 7027;
   Check(ggpo_add_player(session, &player, &remote) == GGPO_OK,
         "P2P registers the remote player for the frame delay checks");

   Check(ggpo_set_frame_delay(session, remote, 2) ==
            GGPO_ERRORCODE_INVALID_PLAYER_HANDLE,
         "P2P rejects a frame delay for a remote player");
   Check(ggpo_set_frame_delay(session, local, GGPO_DEFAULT_MAX_FRAME_DELAY) == GGPO_OK,
         "P2P accepts the default maximum frame delay");
   Check(ggpo_set_frame_delay(session, local, GGPO_DEFAULT_MAX_FRAME_DELAY + 1) ==
            GGPO_ERRORCODE_INVALID_REQUEST,
         "P2P rejects a frame delay above the default maximum");
   Check(ggpo_set_frame_delay(session, local, 1000000) ==
            GGPO_ERRORCODE_INVALID_REQUEST,
         "P2P rejects a very large frame delay");

   Check(ggpo_set_max_frame_delay(session, -1) == GGPO_ERRORCODE_INVALID_REQUEST,
         "P2P rejects a negative maximum frame delay");
   Check(ggpo_set_max_frame_delay(session, GGPO_MAX_FRAME_DELAY + 1) ==
            GGPO_ERRORCODE_INVALID_REQUEST,
         "P2P rejects a maximum frame delay above GGPO_MAX_FRAME_DELAY");
   Check(ggpo_set_max_frame_delay(session, 10) == GGPO_ERRORCODE_INVALID_REQUEST,
         "P2P rejects a maximum below a local player's current delay");
   Check(ggpo_set_frame_delay(session, local, 2) == GGPO_OK,
         "P2P lowers the local delay to 2");
   Check(ggpo_set_max_frame_delay(session, 10) == GGPO_OK,
         "P2P accepts a maximum of 10 once the local delay is 2");
   Check(ggpo_set_frame_delay(session, local, 11) == GGPO_ERRORCODE_INVALID_REQUEST,
         "P2P rejects a delay above a maximum of 10");
   Check(ggpo_set_frame_delay(session, local, 10) == GGPO_OK,
         "P2P accepts a delay equal to a maximum of 10");
   Check(ggpo_set_max_frame_delay(session, GGPO_MAX_FRAME_DELAY) == GGPO_OK,
         "P2P accepts GGPO_MAX_FRAME_DELAY as the maximum");
   Check(ggpo_set_frame_delay(session, local, GGPO_MAX_FRAME_DELAY) == GGPO_OK,
         "P2P accepts a delay of GGPO_MAX_FRAME_DELAY");
   Check(ggpo_set_frame_delay(session, local, GGPO_MAX_FRAME_DELAY + 1) ==
            GGPO_ERRORCODE_INVALID_REQUEST,
         "P2P rejects a delay above GGPO_MAX_FRAME_DELAY");
   Check(ggpo_set_frame_delay(session, local, 0) == GGPO_OK,
         "P2P accepts a delay of 0 again");
   Check(ggpo_set_max_frame_delay(session, 0) == GGPO_OK,
         "P2P accepts a maximum of 0");
   Check(ggpo_close_session(session) == GGPO_OK, "frame delay P2P session closes");

   Check(ggpo_set_max_frame_delay(0, 4) == GGPO_ERRORCODE_INVALID_SESSION,
         "maximum frame delay rejects null session");
   session = 0;
   Check(ggpo_start_synctest(&session, &callbacks, game, 1, 1, 1) == GGPO_OK,
         "SyncTest starts for the frame delay checks");
   Check(ggpo_set_max_frame_delay(session, 4) == GGPO_ERRORCODE_UNSUPPORTED,
         "SyncTest does not support a maximum frame delay");
   Check(ggpo_close_session(session) == GGPO_OK, "frame delay SyncTest closes");
   session = 0;
   Check(ggpo_start_spectating(&session, &callbacks, game, 2, 1, 7028,
                               host, 7029) == GGPO_OK,
         "spectating starts for the frame delay checks");
   Check(ggpo_set_max_frame_delay(session, 4) == GGPO_ERRORCODE_UNSUPPORTED,
         "spectating does not support a maximum frame delay");
   Check(ggpo_close_session(session) == GGPO_OK, "frame delay spectator session closes");
}

// Audit pass 4: a frame delay is for a player added as local. 1.0.0 (and
// 1.1.0 before this pass) accepted the handle of a slot not added yet, and
// that delay then blocked a lower maximum.
static void TestFrameDelayHandle()
{
   GGPOSessionCallbacks callbacks = Callbacks();
   GGPOSession *session = 0;
   GGPOPlayer player;
   GGPOPlayerHandle local = GGPO_INVALID_HANDLE;
   GGPOPlayerHandle remote = GGPO_INVALID_HANDLE;
   char game[] = "api-contract-delay-handle";
   char host[] = "127.0.0.1";

   Check(ggpo_start_session(&session, &callbacks, game, 2, 1, 7200) == GGPO_OK,
         "P2P starts for the delay handle checks");
   memset(&player, 0, sizeof(player));
   player.size = sizeof(player);
   player.type = GGPO_PLAYERTYPE_LOCAL;
   player.player_num = 1;
   Check(ggpo_add_player(session, &player, &local) == GGPO_OK,
         "P2P registers the local player for the delay handle checks");
   Check(ggpo_set_frame_delay(session, 2, 20) == GGPO_ERRORCODE_INVALID_PLAYER_HANDLE,
         "P2P rejects a frame delay for a slot not added yet");
   Check(ggpo_set_max_frame_delay(session, 10) == GGPO_OK,
         "a slot not added does not hold the maximum up");
   player.type = GGPO_PLAYERTYPE_REMOTE;
   player.player_num = 2;
   strcpy(player.u.remote.ip_address, host);
   player.u.remote.port = 7201;
   Check(ggpo_add_player(session, &player, &remote) == GGPO_OK,
         "P2P registers the remote player for the delay handle checks");
   Check(ggpo_set_frame_delay(session, remote, 2) == GGPO_ERRORCODE_INVALID_PLAYER_HANDLE,
         "P2P still rejects a frame delay for the remote player");
   Check(ggpo_set_frame_delay(session, local, 10) == GGPO_OK,
         "P2P accepts a delay for the local player");
   Check(ggpo_close_session(session) == GGPO_OK, "delay handle P2P session closes");
}

// Since 1.1.0 a session holds GGPO_MAX_SPECTATORS spectators; 1.0.0's poll
// loop held 16 endpoints and failed an assertion at the 14th spectator of a
// two-player session.
static void TestSpectatorCapacity()
{
   GGPOSessionCallbacks callbacks = Callbacks();
   GGPOSession *session = 0;
   GGPOPlayer player;
   GGPOPlayerHandle handle = GGPO_INVALID_HANDLE;
   char game[] = "api-contract-spectators";

   Check(ggpo_start_session(&session, &callbacks, game, 2, 1, 7030) == GGPO_OK,
         "P2P starts for the spectator capacity check");
   memset(&player, 0, sizeof(player));
   player.size = sizeof(player);
   player.type = GGPO_PLAYERTYPE_LOCAL;
   player.player_num = 1;
   ggpo_add_player(session, &player, &handle);
   player.type = GGPO_PLAYERTYPE_REMOTE;
   player.player_num = 2;
   strcpy(player.u.remote.ip_address, "127.0.0.1");
   player.u.remote.port = 7031;
   ggpo_add_player(session, &player, &handle);
   player.type = GGPO_PLAYERTYPE_SPECTATOR;
   player.player_num = 0;
   int added = 0;
   for (int i = 0; i < GGPO_MAX_SPECTATORS; i++) {
      player.u.remote.port = (unsigned short)(7100 + i);
      if (ggpo_add_player(session, &player, &handle) == GGPO_OK) {
         ++added;
      }
   }
   Check(added == GGPO_MAX_SPECTATORS, "P2P adds GGPO_MAX_SPECTATORS spectators");
   player.u.remote.port = 7100 + GGPO_MAX_SPECTATORS;
   Check(ggpo_add_player(session, &player, &handle) ==
            GGPO_ERRORCODE_TOO_MANY_SPECTATORS,
         "P2P rejects one spectator past GGPO_MAX_SPECTATORS");
   Check(ggpo_close_session(session) == GGPO_OK, "spectator capacity session closes");
}

// Since 1.1.0 SyncTest rejects a NULL local input instead of reading it.
static void TestSyncTestNullInput()
{
   GGPOSessionCallbacks callbacks = Callbacks();
   GGPOSession *session = 0;
   GGPOPlayer player;
   GGPOPlayerHandle handle = GGPO_INVALID_HANDLE;
   char game[] = "api-contract-synctest-null";

   Check(ggpo_start_synctest(&session, &callbacks, game, 1, 1, 1) == GGPO_OK,
         "SyncTest starts for the NULL input check");
   memset(&player, 0, sizeof(player));
   player.size = sizeof(player);
   player.type = GGPO_PLAYERTYPE_LOCAL;
   player.player_num = 1;
   ggpo_add_player(session, &player, &handle);
   ggpo_idle(session, 0);
   Check(ggpo_add_local_input(session, handle, 0, 1) == GGPO_ERRORCODE_INVALID_REQUEST,
         "SyncTest rejects a NULL local input");
   Check(ggpo_close_session(session) == GGPO_OK, "NULL input SyncTest closes");
}

int main(int argc, char **argv)
{
   const char *only = argc > 1 ? argv[1] : 0;
   static const char *const sections[] = {
      "limits", "inputs", "failed-save", "count-frames", "frame-delay",
      "spectators", "synctest-null", "delay-handle"
   };
   if (only) {
      bool known = false;
      for (size_t i = 0; i < sizeof(sections) / sizeof(sections[0]); i++) {
         known = known || !strcmp(only, sections[i]);
      }
      if (!known) {
         fprintf(stderr, "public API contract: unknown section %s\n", only);
         return 2;
      }
   }
   if (!only) {
      TestInvalidSessionGuards();
      TestBackendLifecycle();
      TestInputSizeLimits();
   }
   if (!only || !strcmp(only, "limits")) TestArgumentLimits();
   if (!only || !strcmp(only, "inputs")) TestInputArguments();
   if (!only || !strcmp(only, "failed-save")) TestSyncTestFailedSave();
   if (!only || !strcmp(only, "count-frames")) TestSyncTestCountsFrames();
   if (!only || !strcmp(only, "frame-delay")) TestFrameDelayLimits();
   if (!only || !strcmp(only, "delay-handle")) TestFrameDelayHandle();
   if (!only || !strcmp(only, "spectators")) TestSpectatorCapacity();
   if (!only || !strcmp(only, "synctest-null")) TestSyncTestNullInput();
   return failures == 0 ? 0 : 1;
}
