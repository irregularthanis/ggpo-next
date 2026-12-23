#include "smoke_session.h"
#include "types.h"

#include <ctype.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#if defined(_WIN32)
#include <winsock2.h>
#include <windows.h>
#include <mmsystem.h>
#else
#include <errno.h>
#include <time.h>
#endif

// One instance represents one player in the loopback test.  The Python
// orchestrator launches two instances with opposite local/remote ports, then
// compares their result files after real Winsock synchronization and rollback.

// The platform this binary was compiled for, written as "build_platform" so
// the E2E harness can tell a wrong binary on a role (result_schema.py). The
// same list is in src/apps/vectorwar/headless_main.cpp.
#if defined(__ANDROID__)
#  define GGPO_BUILD_PLATFORM "android"
#elif defined(__APPLE__)
#  define GGPO_BUILD_PLATFORM "macos"
#elif defined(__MINGW32__)
#  define GGPO_BUILD_PLATFORM "mingw"
#elif defined(_WIN32)
#  define GGPO_BUILD_PLATFORM "windows"
#elif defined(__linux__)
#  define GGPO_BUILD_PLATFORM "linux"
#else
#  define GGPO_BUILD_PLATFORM "unknown"
#endif

static int
InputForPlayer(int player, int frame)
{
   return ((frame + 1) * (player * 17 + 3)) ^ (frame << player);
}

// Enable one explicit fault used only by negative harness regression tests.
static bool
FaultEnabled(const char *expected)
{
   const char *fault = getenv("GGPO_SMOKE_FAULT");
   return fault && strcmp(fault, expected) == 0;
}

// Parse the optional GGPO_SMOKE_DELAY_AT=FRAME:DELAY setting, which raises
// this peer's frame delay when it reaches FRAME (embedder contract M0-T02).
static bool
DelayChange(int *frame, int *delay)
{
   const char *value = getenv("GGPO_SMOKE_DELAY_AT");
   if (!value || !*value) {
      return false;
   }
   if (sscanf(value, "%d:%d", frame, delay) != 2 || *frame < 0 ||
       *delay < 0) {
      fprintf(stderr, "invalid GGPO_SMOKE_DELAY_AT\n");
      return false;
   }
   return true;
}

// Read the optional close-contract role: "close" ends the session after the
// frames, "observe" keeps idling until the peer is reported disconnected.
static const char *
CloseRole()
{
   const char *role = getenv("GGPO_SMOKE_CLOSE_ROLE");
   if (role && (strcmp(role, "close") == 0 || strcmp(role, "observe") == 0)) {
      return role;
   }
   return NULL;
}

// Read the optional no-input-disconnect role
// (doc/planning/2026-11-26-no_input_disconnect): "leave" exits once the
// session runs, before its first input, without closing (a crash or a lost
// network); "quit" closes the session there instead (the goodbye path);
// "stay" plays its frames alone once the peer is gone; "drop" plays too, but
// disconnects the peer itself with ggpo_disconnect_player as soon as the
// prediction window is full.
static const char *
NoInputRole()
{
   const char *role = getenv("GGPO_SMOKE_NO_INPUT_ROLE");
   if (role && (strcmp(role, "leave") == 0 || strcmp(role, "quit") == 0 ||
                strcmp(role, "stay") == 0 || strcmp(role, "drop") == 0)) {
      return role;
   }
   return NULL;
}

static bool
NoInputRoleIs(const char *expected)
{
   const char *role = NoInputRole();
   return role && strcmp(role, expected) == 0;
}

// Read a monotonic test deadline without depending on a GGPO adapter revision.
static uint32
TestTimeMs()
{
#if defined(_WIN32)
   return (uint32)GetTickCount();
#else
   struct timespec current;
   if (clock_gettime(CLOCK_MONOTONIC, &current) != 0) {
      return 0;
   }
   return (uint32)((unsigned long long)current.tv_sec * 1000ULL +
                   (unsigned long long)current.tv_nsec / 1000000ULL);
#endif
}

// Keep native tests strict by default while allowing slow device launchers to
// supply a larger, still-bounded handshake and coordinator deadline.
static uint32
TestDeadlineMs()
{
   const char *value = getenv("GGPO_SMOKE_DEADLINE_MS");
   char *end = NULL;
   unsigned long parsed;
   if (!value || !*value) {
      return 15000;
   }
   parsed = strtoul(value, &end, 10);
   if (!end || *end || parsed < 1000 || parsed > 300000) {
      fprintf(stderr, "invalid GGPO_SMOKE_DEADLINE_MS\n");
      return 15000;
   }
   return (uint32)parsed;
}

// Yield briefly while peers exchange packets, retrying interrupted POSIX waits.
static void
TestWaitMs(int timeout_ms)
{
#if defined(_WIN32)
   Sleep((DWORD)timeout_ms);
#else
   struct timespec requested;
   requested.tv_sec = timeout_ms / 1000;
   requested.tv_nsec = (timeout_ms % 1000) * 1000000L;
   while (nanosleep(&requested, &requested) != 0 && errno == EINTR) { }
#endif
}

// Convert a GGPO result into a readable test failure.
static bool
CheckResult(GGPOErrorCode result, const char *operation)
{
   if (!GGPO_SUCCEEDED(result)) {
      fprintf(stderr, "%s failed with GGPO error %d\n", operation, result);
      return false;
   }
   return true;
}

// Accept only identity strings that can be embedded in fixture JSON without
// escaping; orchestration rejects all other values before launching peers.
static bool
SafeIdentity(const char *value)
{
   const unsigned char *cursor = (const unsigned char *)value;
   if (!value || !*value) {
      return false;
   }
   while (*cursor) {
      if (!isalnum(*cursor) && *cursor != '-' && *cursor != '_' &&
          *cursor != '.') {
         return false;
      }
      cursor++;
   }
   return true;
}

// Publish the current deterministic state for the test-only coordinator.
static bool
WriteReadyState(const char *path)
{
   FILE *marker = fopen(path, "w");
   if (!marker) {
      fprintf(stderr, "could not create marker: %s\n", path);
      return false;
   }
   fprintf(marker,
           "{\"frame\":%d,\"canonical_checksum\":%u}\n",
           g_smoke_state.frame,
           SmokeCanonicalChecksum(&g_smoke_state));
   fclose(marker);
   return true;
}

// Check a coordinator marker without changing the production GGPO protocol.
static bool
MarkerExists(const char *path)
{
   FILE *marker = fopen(path, "r");
   if (!marker) {
      return false;
   }
   fclose(marker);
   return true;
}

// Application-message contract state (embedder plan W6). "on" enables the
// remote player and broadcasts a message every 30 frames; "off" never
// enables it. Both count what arrives and check its sender and content.
struct AppMessageContract {
   const char *mode;
   GGPOPlayerHandle remote_handle;
   int remote_player;
   int sent;
   int received;
   int bad;
};
static AppMessageContract g_app = { NULL, GGPO_INVALID_HANDLE, 0, 0, 0, 0 };

#ifdef GGPO_SMOKE_APP_MESSAGES
static void
AppMessageText(int player, int frame, char *text, int capacity)
{
   snprintf(text, capacity, "p%df%d", player, frame);
}
#endif

// Drain waiting messages; each must come from the remote player and carry
// the text that player wrote for the frame in its tag.
static void
PollAppMessages()
{
   if (!g_app.mode) {
      return;
   }
#ifdef GGPO_SMOKE_APP_MESSAGES
   GGPOPlayerHandle from = GGPO_INVALID_HANDLE;
   int channel = -1, tag = -1, len = -1;
   unsigned char data[GGPO_MAX_APP_MESSAGE_BYTES];
   while (ggpo_poll_app_message(g_smoke_session, &from, &channel, &tag,
                                data, &len)) {
      char expected[32];
      AppMessageText(g_app.remote_player, tag, expected, sizeof(expected));
      g_app.received++;
      if (from != g_app.remote_handle || channel != g_app.remote_player ||
          len != (int)strlen(expected) || memcmp(data, expected, len) != 0) {
         g_app.bad++;
      }
   }
#endif
}

// Times recorded by the close contract, from the same monotonic clock in both
// loopback peers so the runner can measure close-to-disconnect latency.
struct CloseContract {
   uint32 closed_at_ms;
   bool disconnect_seen;
   uint32 disconnect_at_ms;
};
static CloseContract g_close_contract = { 0, false, 0 };

// The state a peer reaches when the other player is disconnected from frame
// 0: its own inputs, zero for the other, and the other's disconnect bit set.
static unsigned int
NoInputReferenceChecksum(int local_player, int frames)
{
   SmokeState reference;
   memset(&reference, 0, sizeof(reference));
   const int remote_bit = 1 << (local_player == 1 ? 1 : 0);
   for (int frame = 0; frame < frames; frame++) {
      int inputs[2] = { 0, 0 };
      inputs[local_player - 1] = InputForPlayer(local_player, frame);
      SmokeApplyInputs(&reference, inputs, remote_bit);
   }
   return SmokeChecksum(&reference);
}

#ifdef GGPO_SMOKE_APP_MESSAGES
// Print every diagnostic and skip the Windows dialog, so a failed ASSERT in a
// no-input-disconnect run ends the process with its message instead of
// waiting on a message box. Only this build may use the 1.1.0 API.
static int GGPO_CALL
NoInputDiagnostic(const GGPODiagnostic *diagnostic, void *)
{
   fprintf(stderr, "peer-smoke diagnostic %d: %s\n", (int)diagnostic->kind,
           diagnostic->message ? diagnostic->message : "");
   fflush(stderr);
   return 1;
}
#endif

// Persist the final peer state for independent cross-host comparison.
static bool
WriteResult(const char *path, int player, bool session_closed)
{
   const char *scenario = getenv("GGPO_SMOKE_SCENARIO");
   const char *run_id = getenv("GGPO_SMOKE_RUN_ID");
   const char *session_id = getenv("GGPO_SMOKE_SESSION_ID");
   const char *platform = getenv("GGPO_SMOKE_PLATFORM");
   bool schema2 = scenario || run_id || session_id || platform;
   FILE *output = fopen(path, "w");
   if (!output) {
      fprintf(stderr, "could not open result file: %s\n", path);
      return false;
   }
   if (schema2) {
      if (!SafeIdentity(scenario) || !SafeIdentity(run_id) ||
          !SafeIdentity(session_id) || !SafeIdentity(platform)) {
         fprintf(stderr, "invalid schema 2 identity\n");
         fclose(output);
         return false;
      }
      fprintf(output,
              "{\"schema\":2,\"scenario\":\"%s\","
              "\"run_id\":\"%s\",\"session_id\":\"%s\","
              "\"player\":%d,\"platform\":\"%s\","
              "\"frames\":%d,\"canonical_checksum\":%u,"
              "\"native_checksum\":%u,\"saves\":%d,\"loads\":%d,"
              "\"replay_frames\":%d,\"running_events\":%d,"
              "\"unexpected_disconnects\":%d,"
              "\"session_closed\":%s,\"exit_code\":0,"
              "\"build_platform\":\"" GGPO_BUILD_PLATFORM "\"}\n",
              scenario, run_id, session_id, player, platform,
              g_smoke_state.frame,
              SmokeCanonicalChecksum(&g_smoke_state),
              SmokeChecksum(&g_smoke_state),
              g_smoke_metrics.saves,
              g_smoke_metrics.loads,
              g_smoke_metrics.replay_frames,
              g_smoke_metrics.running_events,
              g_smoke_metrics.unexpected_disconnects,
              session_closed ? "true" : "false");
   } else if (g_app.mode) {
      fprintf(output,
              "{\"player\":%d,\"frame\":%d,\"checksum\":%u,"
              "\"saves\":%d,\"loads\":%d,\"replay_frames\":%d,"
              "\"running_events\":%d,\"app_mode\":\"%s\","
              "\"app_sent\":%d,\"app_received\":%d,\"app_bad\":%d}\n",
              player,
              g_smoke_state.frame,
              SmokeChecksum(&g_smoke_state),
              g_smoke_metrics.saves,
              g_smoke_metrics.loads,
              g_smoke_metrics.replay_frames,
              g_smoke_metrics.running_events,
              g_app.mode, g_app.sent, g_app.received, g_app.bad);
   } else if (NoInputRole()) {
      fprintf(output,
              "{\"player\":%d,\"frame\":%d,\"checksum\":%u,"
              "\"reference_checksum\":%u,"
              "\"saves\":%d,\"loads\":%d,\"replay_frames\":%d,"
              "\"running_events\":%d,\"no_input_role\":\"%s\","
              "\"unexpected_disconnects\":%d}\n",
              player,
              g_smoke_state.frame,
              SmokeChecksum(&g_smoke_state),
              NoInputReferenceChecksum(player, g_smoke_state.frame),
              g_smoke_metrics.saves,
              g_smoke_metrics.loads,
              g_smoke_metrics.replay_frames,
              g_smoke_metrics.running_events,
              NoInputRole(),
              g_smoke_metrics.unexpected_disconnects);
   } else if (CloseRole()) {
      fprintf(output,
              "{\"player\":%d,\"frame\":%d,\"checksum\":%u,"
              "\"saves\":%d,\"loads\":%d,\"replay_frames\":%d,"
              "\"running_events\":%d,\"close_role\":\"%s\","
              "\"closed_at_ms\":%u,\"disconnect_seen\":%s,"
              "\"disconnect_at_ms\":%u,\"unexpected_disconnects\":%d}\n",
              player,
              g_smoke_state.frame,
              SmokeChecksum(&g_smoke_state),
              g_smoke_metrics.saves,
              g_smoke_metrics.loads,
              g_smoke_metrics.replay_frames,
              g_smoke_metrics.running_events,
              CloseRole(),
              g_close_contract.closed_at_ms,
              g_close_contract.disconnect_seen ? "true" : "false",
              g_close_contract.disconnect_at_ms,
              g_smoke_metrics.unexpected_disconnects);
   } else {
      fprintf(output,
              "{\"player\":%d,\"frame\":%d,\"checksum\":%u,"
              "\"saves\":%d,\"loads\":%d,\"replay_frames\":%d,"
              "\"running_events\":%d}\n",
              player,
              g_smoke_state.frame,
              SmokeChecksum(&g_smoke_state),
              g_smoke_metrics.saves,
              g_smoke_metrics.loads,
              g_smoke_metrics.replay_frames,
              g_smoke_metrics.running_events);
   }
   fclose(output);
   return true;
}

// Run one native peer through handshake, synchronized frames, and shutdown.
int
main(int argc, char **argv)
{
   GGPOSessionCallbacks callbacks;
   GGPOPlayerHandle local_handle = GGPO_INVALID_HANDLE;
#if defined(_WIN32)
   /* Windows sleeps in ~15.6 ms ticks by default, so the 1 ms waits below
    * would run about 15x slower than on other platforms. The process exit
    * restores the system default. GGPO_SMOKE_DEFAULT_TIMER=1 keeps the
    * default tick, so one test still covers games that never raise it. */
   const char *default_timer = getenv("GGPO_SMOKE_DEFAULT_TIMER");
   if (!default_timer || strcmp(default_timer, "1") != 0) {
      timeBeginPeriod(1);
   }
#endif
#if defined(_WIN32)
   WSADATA winsock_data;
#endif
   int local_player;
   int local_port;
   int remote_port;
   int target_frames;
   uint32 start_time;

   if (argc != 6 && argc != 7) {
      fprintf(stderr,
              "usage: %s PLAYER LOCAL_PORT REMOTE_PORT FRAMES RESULT.json "
              "[REMOTE_IP]\n",
              argv[0]);
      return 2;
   }
   local_player = atoi(argv[1]);
   local_port = atoi(argv[2]);
   remote_port = atoi(argv[3]);
   target_frames = atoi(argv[4]);
   if (local_player < 1 || local_player > 2 || local_port <= 0 ||
       remote_port <= 0 || target_frames <= 0) {
      fprintf(stderr, "invalid peer-smoke arguments\n");
      return 2;
   }

   if (FaultEnabled("startup")) {
      fprintf(stderr, "fault: startup\n");
      return 91;
   }
   if (FaultEnabled("timeout")) {
      fprintf(stderr, "fault: timeout\n");
      TestWaitMs(60000);
      return 93;
   }
   if (FaultEnabled("mismatch")) {
      SmokeReset();
      g_smoke_state.frame = target_frames;
      g_smoke_state.accumulator = (unsigned int)local_player;
      g_smoke_metrics.running_events = 1;
      return WriteResult(argv[5], local_player, false) ? 0 : 1;
   }
   if (FaultEnabled("shutdown")) {
      fprintf(stderr, "fault: shutdown\n");
      return 92;
   }

#if defined(_WIN32)
   // Preserve the caller-side Winsock contract required by frozen GGPO DLLs.
   if (WSAStartup(MAKEWORD(2, 2), &winsock_data) != 0) {
      fprintf(stderr, "WSAStartup failed\n");
      return 1;
   }
#endif

   SmokeReset();
   callbacks = SmokeCallbacks();
   if (!CheckResult(ggpo_start_session(&g_smoke_session,
                                       &callbacks,
                                       "ggpo-peer-smoke",
                                       2,
                                       (int)sizeof(int),
                                       (unsigned short)local_port),
                    "ggpo_start_session")) {
      return 1;
   }

   for (int player_number = 1; player_number <= 2; player_number++) {
      GGPOPlayer player;
      GGPOPlayerHandle handle;
      memset(&player, 0, sizeof(player));
      player.size = sizeof(player);
      player.player_num = player_number;
      if (player_number == local_player) {
         player.type = GGPO_PLAYERTYPE_LOCAL;
      } else {
         player.type = GGPO_PLAYERTYPE_REMOTE;
         const char *remote_ip = argc == 7 ? argv[6] : "127.0.0.1";
         snprintf(player.u.remote.ip_address,
                  sizeof(player.u.remote.ip_address), "%s", remote_ip);
         player.u.remote.port = (unsigned short)remote_port;
      }
      if (!CheckResult(ggpo_add_player(g_smoke_session, &player, &handle),
                       "ggpo_add_player")) {
         return 1;
      }
      if (player_number == local_player) {
         local_handle = handle;
      } else {
         g_app.remote_handle = handle;
         g_app.remote_player = player_number;
      }
   }

   // The close contract pins the disconnect timeout it measures against.
   const char *timeout_value = getenv("GGPO_SMOKE_DISCONNECT_TIMEOUT_MS");
   if (timeout_value && *timeout_value &&
       !CheckResult(ggpo_set_disconnect_timeout(g_smoke_session,
                                                atoi(timeout_value)),
                    "ggpo_set_disconnect_timeout")) {
      return 1;
   }
   // Only the *_app_peer_smoke build calls the app-message API, so the plain
   // peer smoke keeps to the frozen ABI and still loads against the baseline
   // DLL in the Windows compatibility gate.
   const char *app_mode = getenv("GGPO_SMOKE_APP_MESSAGES");
#ifdef GGPO_SMOKE_APP_MESSAGES
   if (app_mode && (strcmp(app_mode, "on") == 0 || strcmp(app_mode, "off") == 0)) {
      g_app.mode = app_mode;
      if (strcmp(app_mode, "on") == 0 &&
          !CheckResult(ggpo_enable_app_messages(g_smoke_session,
                                                g_app.remote_handle, 1),
                       "ggpo_enable_app_messages")) {
         return 1;
      }
   }
#else
   if (app_mode && *app_mode) {
      fprintf(stderr, "GGPO_SMOKE_APP_MESSAGES needs the app peer smoke build\n");
      return 1;
   }
#endif
   if (NoInputRoleIs("stay") || NoInputRoleIs("drop")) {
#ifdef GGPO_SMOKE_APP_MESSAGES
      ggpo_set_diagnostic_handler(NoInputDiagnostic, NULL);
#else
      fprintf(stderr, "GGPO_SMOKE_NO_INPUT_ROLE=%s needs the app peer smoke build\n",
              NoInputRole());
      return 1;
#endif
   }
   // GGPO_SMOKE_MAX_DELAY raises the delay ceiling (1.1.0 API, so only in the
   // app peer smoke build) for the max-delay-raise contract.
   const char *max_delay = getenv("GGPO_SMOKE_MAX_DELAY");
#ifdef GGPO_SMOKE_APP_MESSAGES
   if (max_delay && *max_delay &&
       !CheckResult(ggpo_set_max_frame_delay(g_smoke_session, atoi(max_delay)),
                    "ggpo_set_max_frame_delay")) {
      return 1;
   }
#else
   if (max_delay && *max_delay) {
      fprintf(stderr, "GGPO_SMOKE_MAX_DELAY needs the app peer smoke build\n");
      return 1;
   }
#endif
   int delay_frame = -1;
   int delay_value = 0;
   bool delay_change = DelayChange(&delay_frame, &delay_value);

   // Do not submit inputs until both GGPO peers complete their handshake.
   start_time = TestTimeMs();
   while (g_smoke_metrics.running_events == 0) {
      ggpo_idle(g_smoke_session, 1);
      TestWaitMs(1);
      if (TestTimeMs() - start_time > TestDeadlineMs()) {
         fprintf(stderr, "timed out waiting for GGPO running event\n");
         return 1;
      }
   }

   // Leave before the first input, but only once the other peer is running:
   // it may still be waiting on a lost sync packet (retried after up to 2 s).
   // Its frames reaching us show it is; this peer sends nothing meanwhile.
   if (NoInputRoleIs("leave") || NoInputRoleIs("quit")) {
      start_time = TestTimeMs();
      for (;;) {
         GGPONetworkStats stats;
         memset(&stats, 0, sizeof(stats));
         ggpo_idle(g_smoke_session, 1);
         if (GGPO_SUCCEEDED(ggpo_get_network_stats(g_smoke_session,
                                                   g_app.remote_handle,
                                                   &stats)) &&
             stats.timesync.local_frames_behind > 0) {
            break;
         }
         if (TestTimeMs() - start_time > TestDeadlineMs()) {
            fprintf(stderr, "timed out waiting for the peer to play\n");
            return 1;
         }
         TestWaitMs(1);
      }
      const bool quit = NoInputRoleIs("quit");
      if (quit) {
         if (!CheckResult(ggpo_close_session(g_smoke_session),
                          "ggpo_close_session")) {
            return 1;
         }
         g_smoke_session = NULL;
      }
      if (!WriteResult(argv[5], local_player, quit)) {
         return 1;
      }
      printf("peer-smoke: player=%d left before its first input (%s)\n",
             local_player, quit ? "session closed" : "session left open");
      fflush(stdout);
      return 0;
   }
   bool drop_pending = NoInputRoleIs("drop");
   const uint32 running_at = TestTimeMs();

   // Prediction-threshold and not-synchronized responses are normal while the
   // remote process catches up; pump GGPO and retry the same logical frame.
   start_time = TestTimeMs();
   while (g_smoke_state.frame < target_frames) {
      if (delay_change && g_smoke_state.frame == delay_frame) {
         if (!CheckResult(ggpo_set_frame_delay(g_smoke_session,
                                               local_handle,
                                               delay_value),
                          "ggpo_set_frame_delay")) {
            return 1;
         }
         delay_change = false;
      }
      int local_input = InputForPlayer(local_player, g_smoke_state.frame);
      int synchronized_inputs[2] = { 0, 0 };
      int disconnect_flags = 0;
      GGPOErrorCode result = ggpo_add_local_input(g_smoke_session,
                                                   local_handle,
                                                   &local_input,
                                                   (int)sizeof(local_input));
      if (drop_pending && result == GGPO_ERRORCODE_PREDICTION_THRESHOLD &&
          TestTimeMs() - running_at >= 1000) {
         // The prediction window is full and nothing came from the peer,
         // which has had time to finish its handshake and leave.
         drop_pending = false;
         if (!CheckResult(ggpo_disconnect_player(g_smoke_session,
                                                 g_app.remote_handle),
                          "ggpo_disconnect_player")) {
            return 1;
         }
         continue;
      }
      if (result == GGPO_ERRORCODE_PREDICTION_THRESHOLD ||
          result == GGPO_ERRORCODE_NOT_SYNCHRONIZED) {
         ggpo_idle(g_smoke_session, 1);
         TestWaitMs(1);
         continue;
      }
      if (!CheckResult(result, "ggpo_add_local_input") ||
          !CheckResult(ggpo_synchronize_input(g_smoke_session,
                                               synchronized_inputs,
                                               (int)sizeof(synchronized_inputs),
                                               &disconnect_flags),
                       "ggpo_synchronize_input")) {
         return 1;
      }
      SmokeApplyInputs(&g_smoke_state,
                       synchronized_inputs,
                       disconnect_flags);
      if (!CheckResult(ggpo_advance_frame(g_smoke_session),
                       "ggpo_advance_frame")) {
         return 1;
      }
#ifdef GGPO_SMOKE_APP_MESSAGES
      if (g_app.mode && g_smoke_state.frame % 30 == 0) {
         char text[32];
         AppMessageText(local_player, g_smoke_state.frame, text, sizeof(text));
         GGPOErrorCode sent = ggpo_send_app_message(
            g_smoke_session, g_app.remote_handle, local_player,
            g_smoke_state.frame, text, (int)strlen(text));
         if (sent == GGPO_OK) {
            g_app.sent++;
         } else if (strcmp(g_app.mode, "on") == 0 ||
                    sent != GGPO_ERRORCODE_INVALID_REQUEST) {
            // "off" must be refused as not enabled; "on" must go out.
            fprintf(stderr, "ggpo_send_app_message returned %d\n", sent);
            return 1;
         }
      }
#endif
      ggpo_idle(g_smoke_session, 0);
      PollAppMessages();
      if (TestTimeMs() - start_time > TestDeadlineMs() * 2) {
         fprintf(stderr, "timed out advancing peer session\n");
         return 1;
      }
   }

   // Only a disconnect during play is unexpected: a peer that has played its
   // frames may close, and closing tells the others at once (graceful close),
   // so the barrier and settle phases below may see it.
   const int play_disconnects = g_smoke_metrics.unexpected_disconnects;

   // E2E runs use a coordinator barrier so neither peer records success while
   // its counterpart is still advancing. Legacy loopback retains its bounded
   // drain to preserve existing invocations.
   const char *ready_path = getenv("GGPO_SMOKE_READY_FILE");
   const char *finalize_path = getenv("GGPO_SMOKE_FINALIZE_FILE");
   const char *close_role = CloseRole();
   if (close_role && strcmp(close_role, "observe") == 0) {
      // Idle until GGPO reports the closed peer, bounded well past the
      // pinned disconnect timeout so a missing notice is also recorded.
      int baseline_disconnects = g_smoke_metrics.unexpected_disconnects;
      uint32 wait_ms = TestDeadlineMs();
      if (timeout_value && atoi(timeout_value) > 0) {
         wait_ms += (uint32)atoi(timeout_value);
      }
      start_time = TestTimeMs();
      while (TestTimeMs() - start_time <= wait_ms) {
         ggpo_idle(g_smoke_session, 1);
         if (g_smoke_metrics.unexpected_disconnects > baseline_disconnects) {
            g_close_contract.disconnect_seen = true;
            g_close_contract.disconnect_at_ms = TestTimeMs();
            break;
         }
         TestWaitMs(1);
      }
   } else if (ready_path || finalize_path) {
      if (!ready_path || !finalize_path || !WriteReadyState(ready_path)) {
         fprintf(stderr, "incomplete completion-barrier configuration\n");
         return 1;
      }
      start_time = TestTimeMs();
      while (!MarkerExists(finalize_path)) {
         ggpo_idle(g_smoke_session, 1);
         if (!WriteReadyState(ready_path)) {
            return 1;
         }
         TestWaitMs(1);
         if (TestTimeMs() - start_time > TestDeadlineMs()) {
            fprintf(stderr, "timed out waiting for completion barrier\n");
            return 1;
         }
      }
   } else {
      for (int settle = 0; settle < 1000; settle++) {
         ggpo_idle(g_smoke_session, 1);
         PollAppMessages();
         TestWaitMs(1);
      }
   }

   g_close_contract.closed_at_ms = TestTimeMs();
   if (!CheckResult(ggpo_close_session(g_smoke_session),
                    "ggpo_close_session")) {
      return 1;
   }
   g_smoke_session = NULL;
#if defined(_WIN32)
   // Balance the fixture's startup reference after GGPO closes its session.
   WSACleanup();
#endif
   g_smoke_metrics.unexpected_disconnects = play_disconnects;
   if (!WriteResult(argv[5], local_player, true)) {
      return 1;
   }
   printf("peer-smoke: player=%d frame=%d checksum=%08x loads=%d replay=%d\n",
          local_player,
          g_smoke_state.frame,
          SmokeCanonicalChecksum(&g_smoke_state),
          g_smoke_metrics.loads,
          g_smoke_metrics.replay_frames);
   return 0;
}
