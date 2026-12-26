#include "smoke_session.h"

#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#if defined(_WIN32)
#include <windows.h>
#else
#include <dirent.h>
#endif

// SyncTest with a forced checksum mismatch (embedder contract M0-T03).
// From MISMATCH_FRAME on, every saved checksum is salted with the save count,
// so the replayed copy of a frame never matches the original.  The program
// then reports how far the session ran and how many files SyncTest left in
// synclogs/, and embedder_contracts.py compares that with the contract.
// A diagnostic handler counts the mismatches and skips the default UI, which
// is a modal dialog on Windows.
static const int kFrames = 60;
static const int kMismatchFrame = 30;

static GGPOSessionCallbacks g_base_callbacks;
static int g_mismatch_reports = 0;

// The game's log_game_state calls: how many, and the first two names. A game
// diffs the two states itself (Frame Perfect does), so the calls must come
// with or without GGPO's own per-frame files (1.1.1).
static int g_log_state_calls = 0;
static char g_log_state_names[2][128];

static bool GGPO_CALL
CountLogState(char *filename, unsigned char *buffer, int len)
{
   if (g_log_state_calls < 2) {
      snprintf(g_log_state_names[g_log_state_calls],
               sizeof(g_log_state_names[0]), "%s", filename ? filename : "");
   }
   g_log_state_calls++;
   return g_base_callbacks.log_game_state(filename, buffer, len);
}

static int GGPO_CALL
CountMismatch(const GGPODiagnostic *diagnostic, void *)
{
   if (diagnostic->kind == GGPO_DIAGNOSTIC_SYNCTEST_MISMATCH) {
      g_mismatch_reports++;
   }
   return 1;
}

// Save as the smoke fixture does, then make the checksum depend on the save
// count once the mismatch frame is reached.
static bool GGPO_CALL
MismatchSaveState(unsigned char **buffer, int *len, int *checksum, int frame)
{
   if (!g_base_callbacks.save_game_state(buffer, len, checksum, frame)) {
      return false;
   }
   if (g_smoke_state.frame >= kMismatchFrame) {
      *checksum ^= g_smoke_metrics.saves;
   }
   return true;
}

// Count the regular files SyncTest wrote under synclogs/ in the working
// directory; a missing directory counts as zero.
static int
CountSyncLogFiles()
{
   int count = 0;
#if defined(_WIN32)
   WIN32_FIND_DATAA entry;
   HANDLE find = FindFirstFileA("synclogs\\*", &entry);
   if (find == INVALID_HANDLE_VALUE) {
      return 0;
   }
   do {
      if (!(entry.dwFileAttributes & FILE_ATTRIBUTE_DIRECTORY)) {
         count++;
      }
   } while (FindNextFileA(find, &entry));
   FindClose(find);
#else
   DIR *directory = opendir("synclogs");
   if (!directory) {
      return 0;
   }
   struct dirent *entry;
   while ((entry = readdir(directory)) != NULL) {
      if (strcmp(entry->d_name, ".") != 0 && strcmp(entry->d_name, "..") != 0) {
         count++;
      }
   }
   closedir(directory);
#endif
   return count;
}

static int
InputForPlayer(int player, int frame)
{
   return ((frame + 1) * (player * 17 + 3)) ^ (frame << player);
}

static bool
CheckResult(GGPOErrorCode result, const char *operation)
{
   if (!GGPO_SUCCEEDED(result)) {
      fprintf(stderr, "%s failed with GGPO error %d\n", operation, result);
      return false;
   }
   return true;
}

int
main(void)
{
   GGPOSessionCallbacks callbacks;
   GGPOPlayerHandle handles[2];
   char game_name[] = "ggpo-synctest-mismatch";

   SmokeReset();
   ggpo_set_diagnostic_handler(CountMismatch, NULL);
   g_base_callbacks = SmokeCallbacks();
   callbacks = g_base_callbacks;
   callbacks.save_game_state = MismatchSaveState;
   callbacks.log_game_state = CountLogState;
   if (!CheckResult(ggpo_start_synctest(&g_smoke_session, &callbacks,
                                        game_name, 2, (int)sizeof(int), 1),
                    "ggpo_start_synctest")) {
      return 1;
   }
   // GGPO_SMOKE_SYNCTEST_LOGS=1 turns the opt-in per-frame logs on (D3).
   const char *logs = getenv("GGPO_SMOKE_SYNCTEST_LOGS");
   if (logs && strcmp(logs, "1") == 0 &&
       !CheckResult(ggpo_set_synctest_logging(g_smoke_session, 1),
                    "ggpo_set_synctest_logging")) {
      return 1;
   }
   for (int index = 0; index < 2; index++) {
      GGPOPlayer player;
      memset(&player, 0, sizeof(player));
      player.size = sizeof(player);
      player.type = GGPO_PLAYERTYPE_LOCAL;
      player.player_num = index + 1;
      if (!CheckResult(ggpo_add_player(g_smoke_session, &player,
                                       &handles[index]),
                       "ggpo_add_player")) {
         return 1;
      }
   }
   if (!CheckResult(ggpo_idle(g_smoke_session, 0), "ggpo_idle")) {
      return 1;
   }

   for (int frame = 0; frame < kFrames; frame++) {
      int inputs[2] = { InputForPlayer(1, frame), InputForPlayer(2, frame) };
      int synchronized_inputs[2] = { 0, 0 };
      int disconnect_flags = 0;
      if (!CheckResult(ggpo_add_local_input(g_smoke_session, handles[0],
                                             &inputs[0], (int)sizeof(int)),
                       "ggpo_add_local_input(player 1)") ||
          !CheckResult(ggpo_add_local_input(g_smoke_session, handles[1],
                                             &inputs[1], (int)sizeof(int)),
                       "ggpo_add_local_input(player 2)") ||
          !CheckResult(ggpo_synchronize_input(g_smoke_session,
                                               synchronized_inputs,
                                               (int)sizeof(synchronized_inputs),
                                               &disconnect_flags),
                       "ggpo_synchronize_input")) {
         return 1;
      }
      SmokeApplyInputs(&g_smoke_state, synchronized_inputs, disconnect_flags);
      if (!CheckResult(ggpo_advance_frame(g_smoke_session),
                       "ggpo_advance_frame")) {
         return 1;
      }
   }
   GGPOSyncTestResult result;
   if (!CheckResult(ggpo_get_synctest_result(g_smoke_session, &result),
                    "ggpo_get_synctest_result")) {
      return 1;
   }
   printf("synctest-result: mismatches=%d first=%d handler=%d\n",
          result.mismatches, result.first_mismatch_frame, g_mismatch_reports);
   if (!CheckResult(ggpo_close_session(g_smoke_session),
                    "ggpo_close_session")) {
      return 1;
   }
   g_smoke_session = NULL;
   printf("synctest-log-state: calls=%d first=%s second=%s\n",
          g_log_state_calls,
          g_log_state_calls > 0 ? g_log_state_names[0] : "-",
          g_log_state_calls > 1 ? g_log_state_names[1] : "-");
   printf("synctest-mismatch: frames=%d synclog_files=%d\n",
          g_smoke_state.frame, CountSyncLogFiles());
   return 0;
}
