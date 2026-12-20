// Diagnostic handler and SyncTest result contracts (embedder plan W3, W4),
// on the deterministic fake platform.
//
//   diagnostics_contract network   rate limits, removal, SyncTest result API
//   diagnostics_contract assert-suppress | assert-default
//       ASSERT reaches the handler, then the default UI unless suppressed,
//       then the process exits; an atexit hook prints what happened.

#include "types.h"
#include "network/udp.h"
#include "poll.h"
#include "diagnostics.h"
#include "platform_fake.h"

#include <stdio.h>
#include <string.h>

static int failures = 0;

static void Check(bool condition, const char *contract)
{
   if (!condition) {
      fprintf(stderr, "diagnostics contract failed: %s\n", contract);
      ++failures;
   }
}

struct Seen {
   int calls[4];
   int last_kind;
   char last_message[256];
   int result;
};
static Seen g_seen;

static int GGPO_CALL
Record(const GGPODiagnostic *diagnostic, void *user)
{
   Seen *seen = (Seen *)user;
   seen->calls[diagnostic->kind]++;
   seen->last_kind = diagnostic->kind;
   snprintf(seen->last_message, sizeof(seen->last_message), "%s",
            diagnostic->message);
   return seen->result;
}

struct NullCallbacks : public Udp::Callbacks {
   virtual void OnMsg(ggpo_platform::UdpEndpoint &, UdpMsg *, int) { }
};

static bool GGPO_CALL BeginGame(const char *) { return true; }
static bool GGPO_CALL SaveState(unsigned char **buffer, int *len, int *checksum, int)
{
   *buffer = (unsigned char *)malloc(1);
   *len = 1;
   *checksum = 0;
   return *buffer != NULL;
}
static bool GGPO_CALL LoadState(unsigned char *, int) { return true; }
static bool GGPO_CALL LogState(char *, unsigned char *, int) { return true; }
static void GGPO_CALL FreeBuffer(void *buffer) { free(buffer); }
static bool GGPO_CALL AdvanceFrame(int) { return true; }
static bool GGPO_CALL OnEvent(GGPOEvent *) { return true; }

static void NetworkAndResults()
{
   ggpo_test::ResetFakePlatform();
   ggpo_diagnostics::ResetRateLimits();
   memset(&g_seen, 0, sizeof(g_seen));
   ggpo_set_diagnostic_handler(Record, &g_seen);

   Poll poll;
   NullCallbacks callbacks;
   Udp udp;
   udp.Init(7000, &poll, &callbacks);
   ggpo_platform::UdpEndpoint peer;
   ggpo_platform::ParseUdpEndpoint("192.0.2.1", 7001, &peer);
   char packet[8] = { 'g', 'g', 'p', 'o', 0, 0, 0, 0 };

   for (int i = 0; i < 250; ++i) {
      ggpo_test::FailNextSocketSend(ggpo_platform::IO_ERROR);
      udp.SendTo(packet, sizeof(packet), peer);
   }
   // Occurrences 1-10, 100 and 200 are delivered.
   Check(g_seen.calls[GGPO_DIAGNOSTIC_SEND_FAILED] == 12,
         "send failures: the first 10, then every 100th");
   Check(strstr(g_seen.last_message, "dropping packet") != NULL,
         "the send message says what happened");

   ggpo_test::FailNextSocketReceives(250);
   for (int poll_round = 0; poll_round < 20; ++poll_round) {
      udp.OnLoopPoll(NULL);
   }
   Check(g_seen.calls[GGPO_DIAGNOSTIC_RECEIVE_FAILED] == 12,
         "receive failures: the first 10, then every 100th");
   Check(g_seen.calls[GGPO_DIAGNOSTIC_ASSERTION] == 0, "no assertion on network errors");

   ggpo_set_diagnostic_handler(NULL, NULL);
   ggpo_diagnostics::ResetRateLimits();
   ggpo_test::FailNextSocketSend(ggpo_platform::IO_ERROR);
   udp.SendTo(packet, sizeof(packet), peer);
   Check(g_seen.calls[GGPO_DIAGNOSTIC_SEND_FAILED] == 12, "a removed handler is not called");

   GGPOSyncTestResult result;
   Check(ggpo_get_synctest_result(NULL, &result) == GGPO_ERRORCODE_INVALID_SESSION,
         "no session: INVALID_SESSION");
   Check(ggpo_set_synctest_logging(NULL, 1) == GGPO_ERRORCODE_INVALID_SESSION,
         "no session: INVALID_SESSION for logging");

   GGPOSessionCallbacks cb;
   memset(&cb, 0, sizeof(cb));
   cb.begin_game = BeginGame;
   cb.save_game_state = SaveState;
   cb.load_game_state = LoadState;
   cb.log_game_state = LogState;
   cb.free_buffer = FreeBuffer;
   cb.advance_frame = AdvanceFrame;
   cb.on_event = OnEvent;
   GGPOSession *synctest = NULL;
   char name[] = "diagnostics";
   Check(GGPO_SUCCEEDED(ggpo_start_synctest(&synctest, &cb, name, 2, 1, 1)),
         "SyncTest starts");
   Check(ggpo_get_synctest_result(synctest, NULL) == GGPO_ERRORCODE_INVALID_REQUEST,
         "a null result is rejected");
   result.mismatches = 99;
   result.first_mismatch_frame = 99;
   Check(GGPO_SUCCEEDED(ggpo_get_synctest_result(synctest, &result)) &&
            result.mismatches == 0 && result.first_mismatch_frame == -1,
         "a fresh SyncTest session reports no mismatch");
   Check(GGPO_SUCCEEDED(ggpo_set_synctest_logging(synctest, 1)) &&
            GGPO_SUCCEEDED(ggpo_set_synctest_logging(synctest, 0)),
         "SyncTest accepts the logging switch");
   ggpo_close_session(synctest);

   GGPOSession *peer_session = NULL;
   Check(GGPO_SUCCEEDED(ggpo_start_session(&peer_session, &cb, name, 2, 1, 7100)),
         "a P2P session starts");
   Check(ggpo_get_synctest_result(peer_session, &result) == GGPO_ERRORCODE_UNSUPPORTED,
         "P2P sessions have no SyncTest result");
   Check(ggpo_set_synctest_logging(peer_session, 1) == GGPO_ERRORCODE_UNSUPPORTED,
         "P2P sessions have no SyncTest logging");
   ggpo_close_session(peer_session);

   if (failures == 0) {
      printf("diagnostics contract network: pass\n");
   }
}

static void PrintAfterExit()
{
   // reports counts the platform's trace, written even when the UI is not.
   printf("assertion: handler_calls=%d kind=%d default_ui=%d message_ok=%d reports=%d\n",
          g_seen.calls[GGPO_DIAGNOSTIC_ASSERTION], g_seen.last_kind,
          ggpo_test::AssertFailureCount(),
          strstr(g_seen.last_message, "Assertion: 1 == 2") != NULL ? 1 : 0,
          ggpo_test::AssertReportCount());
   fflush(stdout);
}

static void Assertion(bool suppress)
{
   ggpo_test::ResetFakePlatform();
   memset(&g_seen, 0, sizeof(g_seen));
   g_seen.result = suppress ? 1 : 0;
   ggpo_set_diagnostic_handler(Record, &g_seen);
   atexit(PrintAfterExit);
   ASSERT(1 == 2);
   printf("unreachable: ASSERT returned\n");
}

int main(int argc, char **argv)
{
   const char *mode = argc > 1 ? argv[1] : "";
   if (strcmp(mode, "network") == 0) {
      NetworkAndResults();
      return failures == 0 ? 0 : 1;
   }
   if (strcmp(mode, "assert-suppress") == 0 || strcmp(mode, "assert-default") == 0) {
      Assertion(strcmp(mode, "assert-suppress") == 0);
      return 1;
   }
   fprintf(stderr, "usage: %s network|assert-suppress|assert-default\n", argv[0]);
   return 2;
}
