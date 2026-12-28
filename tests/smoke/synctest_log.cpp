#include "smoke_session.h"

#include <stdio.h>
#include <stdlib.h>
#include <string.h>

// SyncTest logging (since 1.1.0): with ggpo_set_synctest_logging on, the
// ggpo_log lines a game writes during a frame land in that frame's
// synclogs/log-NNNN-original.log, so the original and replayed logs can be
// diffed. Before 1.1.0 SyncTest's Logv did not override the base class and
// the lines never reached synclogs/.
//
// From kMismatchFrame on every saved checksum is salted, so each replayed
// frame mismatches. The mismatch message must name the frame that differed
// (first_mismatch_frame), and stdout must never call such a frame matching;
// CTest's FAIL_REGULAR_EXPRESSION checks the latter.
static const int kFrames = 30;
static const int kMismatchFrame = 20;
static const int kLoggedFrame = 5;

static GGPOSessionCallbacks g_base_callbacks;
static char g_first_message[1024];

static int GGPO_CALL
KeepFirstMismatch(const GGPODiagnostic *diagnostic, void *)
{
   if (diagnostic->kind == GGPO_DIAGNOSTIC_SYNCTEST_MISMATCH &&
       !g_first_message[0]) {
      snprintf(g_first_message, sizeof(g_first_message), "%s",
               diagnostic->message);
   }
   return 1;
}

static bool GGPO_CALL
SaltedSaveState(unsigned char **buffer, int *len, int *checksum, int frame)
{
   if (!g_base_callbacks.save_game_state(buffer, len, checksum, frame)) {
      return false;
   }
   if (g_smoke_state.frame >= kMismatchFrame) {
      *checksum ^= g_smoke_metrics.saves;
   }
   return true;
}

static bool
FileContains(const char *path, const char *needle)
{
   FILE *file = fopen(path, "r");
   if (!file) {
      return false;
   }
   char line[512];
   bool found = false;
   while (!found && fgets(line, sizeof(line), file)) {
      found = strstr(line, needle) != NULL;
   }
   fclose(file);
   return found;
}

static bool
Check(bool condition, const char *what)
{
   if (!condition) {
      fprintf(stderr, "synctest-log: %s\n", what);
   }
   return condition;
}

int
main(void)
{
   GGPOSessionCallbacks callbacks;
   GGPOPlayerHandle handles[2];
   char game_name[] = "ggpo-synctest-log";

   SmokeReset();
   ggpo_set_diagnostic_handler(KeepFirstMismatch, NULL);
   g_base_callbacks = SmokeCallbacks();
   callbacks = g_base_callbacks;
   callbacks.save_game_state = SaltedSaveState;
   if (!Check(ggpo_start_synctest(&g_smoke_session, &callbacks, game_name, 2,
                                  (int)sizeof(int), 1) == GGPO_OK,
              "ggpo_start_synctest failed") ||
       !Check(ggpo_set_synctest_logging(g_smoke_session, 1) == GGPO_OK,
              "ggpo_set_synctest_logging failed")) {
      return 1;
   }
   for (int index = 0; index < 2; index++) {
      GGPOPlayer player;
      memset(&player, 0, sizeof(player));
      player.size = sizeof(player);
      player.type = GGPO_PLAYERTYPE_LOCAL;
      player.player_num = index + 1;
      if (!Check(ggpo_add_player(g_smoke_session, &player, &handles[index]) ==
                    GGPO_OK, "ggpo_add_player failed")) {
         return 1;
      }
   }
   ggpo_idle(g_smoke_session, 0);

   for (int frame = 0; frame < kFrames; frame++) {
      int inputs[2] = { frame + 1, 2 * frame + 1 };
      int synchronized_inputs[2] = { 0, 0 };
      int disconnect_flags = 0;
      if (ggpo_add_local_input(g_smoke_session, handles[0], &inputs[0],
                               (int)sizeof(int)) != GGPO_OK ||
          ggpo_add_local_input(g_smoke_session, handles[1], &inputs[1],
                               (int)sizeof(int)) != GGPO_OK ||
          ggpo_synchronize_input(g_smoke_session, synchronized_inputs,
                                 (int)sizeof(synchronized_inputs),
                                 &disconnect_flags) != GGPO_OK) {
         fprintf(stderr, "synctest-log: frame %d input failed\n", frame);
         return 1;
      }
      // The frame's log file is open between synchronize and advance.
      ggpo_log(g_smoke_session, "embedder-log frame=%d\n", frame);
      SmokeApplyInputs(&g_smoke_state, synchronized_inputs, disconnect_flags);
      if (ggpo_advance_frame(g_smoke_session) != GGPO_OK) {
         fprintf(stderr, "synctest-log: frame %d advance failed\n", frame);
         return 1;
      }
   }
   GGPOSyncTestResult result;
   ggpo_get_synctest_result(g_smoke_session, &result);
   ggpo_close_session(g_smoke_session);
   g_smoke_session = NULL;

   char path[64], needle[64], expected[64];
   snprintf(path, sizeof(path), "synclogs/log-%04d-original.log", kLoggedFrame);
   snprintf(needle, sizeof(needle), "embedder-log frame=%d", kLoggedFrame);
   snprintf(expected, sizeof(expected), "for frame %d does not match",
            result.first_mismatch_frame);
   bool ok = true;
   ok &= Check(FileContains(path, needle),
               "ggpo_log line missing from the frame's synclogs/ file");
   ok &= Check(result.mismatches > 0, "no mismatch was counted");
   ok &= Check(strstr(g_first_message, expected) != NULL,
               "the first mismatch message names another frame");
   printf("synctest-log: mismatches=%d first=%d message=\"%s\"\n",
          result.mismatches, result.first_mismatch_frame, g_first_message);
   if (ok) {
      printf("synctest-log: ok\n");
   }
   return ok ? 0 : 1;
}
