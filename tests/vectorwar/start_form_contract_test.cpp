// The start screen's fields become exactly the command-line arguments, so a
// session started from any start screen starts like the command line does.
#include <stdio.h>
#include <string.h>

#include "vw_start_form.h"

static int failures = 0;

static void ExpectArgs(const VwStartForm &form, VwStartMode mode, const char *expected)
{
   VwStartArgs args;
   char error[96] = "";
   char joined[256] = "";
   if (VwStartFormArgs(form, mode, &args, error, sizeof(error))) {
      for (int i = 0; i < args.argc; ++i) {
         if (i) strcat(joined, " ");
         strcat(joined, args.argv[i]);
      }
   } else {
      snprintf(joined, sizeof(joined), "error: %s", error);
   }
   if (strcmp(joined, expected) != 0) {
      fprintf(stderr, "FAIL: got \"%s\", expected \"%s\"\n", joined, expected);
      ++failures;
   }
}

/* Since 1.1.0 the Win32 and SDL command lines share these bounds. */
static void CheckSessionCounts()
{
   const struct { int players, spectators; bool valid; } cases[] = {
      { 1, 0, true }, { 4, 0, true }, { 2, 32, true },
      { 0, 0, false }, { 5, 0, false }, { -1, 0, false }, { 2, 33, false }, { 2, -1, false },
   };
   for (size_t i = 0; i < sizeof(cases) / sizeof(cases[0]); ++i) {
      if (VwValidSessionCounts(cases[i].players, cases[i].spectators) != cases[i].valid) {
         fprintf(stderr, "FAIL: %d players, %d spectators should be %s\n", cases[i].players,
                 cases[i].spectators, cases[i].valid ? "valid" : "rejected");
         ++failures;
      }
   }
}

// Audit pass 4: ports that wrapped, Win32's case-sensitive "spectate", and
// Win32's refusal to spectate 3 or 4 players.
static void CheckCommandLine()
{
   unsigned short port = 0;
   const struct { const char *text; bool valid; unsigned short port; } ports[] = {
      { "7000", true, 7000 }, { "1", true, 1 }, { "65535", true, 65535 },
      { "0", false, 0 }, { "65536", false, 0 }, { "70000", false, 0 }, { "", false, 0 },
      { "-1", false, 0 }, { "7000x", false, 0 }, { " 7000", false, 0 },
   };
   for (size_t i = 0; i < sizeof(ports) / sizeof(ports[0]); ++i) {
      port = 0;
      if (VwParsePort(ports[i].text, &port) != ports[i].valid ||
          (ports[i].valid && port != ports[i].port)) {
         fprintf(stderr, "FAIL: port \"%s\"\n", ports[i].text);
         ++failures;
      }
   }
   char host[32];
   if (!VwParseRemote("192.168.1.20:7001", host, sizeof(host), &port) ||
       strcmp(host, "192.168.1.20") || port != 7001) {
      fprintf(stderr, "FAIL: remote 192.168.1.20:7001\n");
      ++failures;
   }
   const char *bad[] = { "192.168.1.20:70000", "192.168.1.20", ":7001", "192.168.1.20:",
                         "a-very-long-host-name-that-does-not-fit:7001" };
   for (size_t i = 0; i < sizeof(bad) / sizeof(bad[0]); ++i) {
      if (VwParseRemote(bad[i], host, sizeof(host), &port)) {
         fprintf(stderr, "FAIL: remote \"%s\" accepted\n", bad[i]);
         ++failures;
      }
   }
   if (!VwIsSpectate("spectate") || !VwIsSpectate("Spectate") || !VwIsSpectate("SPECTATE") ||
       VwIsSpectate("spectator") || VwIsSpectate("spec") || VwIsSpectate("")) {
      fprintf(stderr, "FAIL: spectate word\n");
      ++failures;
   }
   const struct { int players, remaining; bool spectate, valid; } lines[] = {
      { 2, 2, true, true }, { 3, 2, true, true }, { 4, 2, true, true },
      { 4, 3, true, false }, { 5, 2, true, false }, { 4, 1, true, false },
      { 2, 2, false, true }, { 2, 34, false, true }, { 2, 35, false, false }, { 3, 2, false, false },
   };
   for (size_t i = 0; i < sizeof(lines) / sizeof(lines[0]); ++i) {
      if (VwValidCommandLine(lines[i].players, lines[i].remaining, lines[i].spectate) != lines[i].valid) {
         fprintf(stderr, "FAIL: %d players, %d arguments%s should be %s\n", lines[i].players,
                 lines[i].remaining, lines[i].spectate ? " (spectate)" : "",
                 lines[i].valid ? "valid" : "rejected");
         ++failures;
      }
   }
}

// Fifth audit pass: a matchmade session gives up when it has not reached
// RUNNING VW_SYNC_DEADLINE_MS after it started (a matched peer that left
// never synchronizes, and GGPO has no timeout while synchronizing).
static void CheckSyncDeadline()
{
   const struct { int running; unsigned int started, now; bool passed; } cases[] = {
      { 0, 1000, 1000, false },
      { 0, 1000, 1000 + VW_SYNC_DEADLINE_MS - 1, false },
      { 0, 1000, 1000 + VW_SYNC_DEADLINE_MS, true },
      { 1, 1000, 1000 + VW_SYNC_DEADLINE_MS * 4, false },
      // Across the 32-bit millisecond wrap.
      { 0, 0xFFFFF000u, 0xFFFFF000u + VW_SYNC_DEADLINE_MS, true },
      { 0, 0xFFFFF000u, 0x00000010u, false },
   };
   for (size_t i = 0; i < sizeof(cases) / sizeof(cases[0]); ++i) {
      if (VwSyncDeadlinePassed(cases[i].running, cases[i].started, cases[i].now) != cases[i].passed) {
         fprintf(stderr, "FAIL: sync deadline case %u\n", (unsigned)i);
         ++failures;
      }
   }
   if (VW_SYNC_DEADLINE_MS != 15000u) {
      fprintf(stderr, "FAIL: the sync deadline is the headless runner's 15 s\n");
      ++failures;
   }
   if (!strstr(VW_SYNC_TIMEOUT_TEXT, "did not connect")) {
      fprintf(stderr, "FAIL: sync timeout text\n");
      ++failures;
   }
}

int main()
{
   CheckSessionCounts();
   CheckCommandLine();
   CheckSyncDeadline();
   VwStartForm form;
   VwStartFormDefaults(&form);
   if (strcmp(form.local_port, "7000") || strcmp(form.player_number, "1") ||
       strcmp(form.players, "2") || strcmp(form.server, VW_DEFAULT_MATCHMAKING_HOST) || form.lobby[0]) {
      fprintf(stderr, "FAIL: defaults\n");
      ++failures;
   }

   // Direct: the remote player goes in the other player's slot.
   snprintf(form.remote, sizeof(form.remote), " 192.168.1.20:7001 ");
   ExpectArgs(form, kVwStartDirect, "7000 2 local 192.168.1.20:7001");
   snprintf(form.player_number, sizeof(form.player_number), "2");
   ExpectArgs(form, kVwStartDirect, "7000 2 192.168.1.20:7001 local");
   snprintf(form.player_number, sizeof(form.player_number), "3");
   ExpectArgs(form, kVwStartDirect, "error: You must be player 1 or 2");
   snprintf(form.player_number, sizeof(form.player_number), "1");
   snprintf(form.remote, sizeof(form.remote), "friend.example:7001");
   ExpectArgs(form, kVwStartDirect, "error: Other player must be IP:PORT, like 192.168.1.20:7001");
   snprintf(form.remote, sizeof(form.remote), "10.0.0.300:7001");
   ExpectArgs(form, kVwStartDirect, "error: Other player must be IP:PORT, like 192.168.1.20:7001");
   snprintf(form.remote, sizeof(form.remote), "10.0.0.3:7001");
   snprintf(form.local_port, sizeof(form.local_port), "0");
   ExpectArgs(form, kVwStartDirect, "error: Local port must be 1 to 65535");

   // Matchmaking: lobby optional and upper-cased; port 0 picks any.
   snprintf(form.server, sizeof(form.server), "vw.example.org:7100");
   snprintf(form.players, sizeof(form.players), "4");
   ExpectArgs(form, kVwStartMatchmaking, "--matchmaking vw.example.org:7100 4 0");
   snprintf(form.lobby, sizeof(form.lobby), "fri3nds");
   snprintf(form.local_port, sizeof(form.local_port), "7000");
   ExpectArgs(form, kVwStartMatchmaking, "--matchmaking vw.example.org:7100 4 FRI3NDS 7000");
   snprintf(form.lobby, sizeof(form.lobby), "two words");
   ExpectArgs(form, kVwStartMatchmaking, "error: Lobby code is up to 8 letters or digits");
   form.lobby[0] = '\0';
   snprintf(form.players, sizeof(form.players), "5");
   ExpectArgs(form, kVwStartMatchmaking, "error: Players must be 2, 3 or 4");
   snprintf(form.players, sizeof(form.players), "2");
   snprintf(form.server, sizeof(form.server), "  ");
   ExpectArgs(form, kVwStartMatchmaking, "error: Enter a matchmaking server");

   char text[64];
   VwStartWaitingText(2, 4, text, sizeof(text));
   if (strcmp(text, "Waiting for players... 2 of 4") != 0) {
      fprintf(stderr, "FAIL: waiting text \"%s\"\n", text);
      ++failures;
   }

   if (failures) {
      fprintf(stderr, "vectorwar-start-form: %d failure(s)\n", failures);
      return 1;
   }
   printf("vectorwar-start-form: direct and matchmaking arguments pass\n");
   return 0;
}
