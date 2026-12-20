/* -----------------------------------------------------------------------
 * GGPO.net (http://ggpo.net)  -  Copyright 2009 GroundStorm Studios, LLC.
 *
 * Use of this software is governed by the MIT license that can be found
 * in the LICENSE file.
 */

#include "types.h"
#include "diagnostics.h"

// One process-wide handler: assertions can fire outside any session.
static GGPODiagnosticHandler g_handler = NULL;
static void *g_user = NULL;
static int g_occurrences[GGPO_DIAGNOSTIC_SYNCTEST_MISMATCH + 1];

// Network failures can repeat every frame while a peer is unreachable, so
// they are thinned out; assertions and SyncTest mismatches always go through.
static bool
Deliver(GGPODiagnosticKind kind)
{
   if (kind != GGPO_DIAGNOSTIC_SEND_FAILED &&
       kind != GGPO_DIAGNOSTIC_RECEIVE_FAILED) {
      return true;
   }
   const int count = ++g_occurrences[kind];
   return count <= ggpo_diagnostics::kRateLimitBurst ||
          count % ggpo_diagnostics::kRateLimitInterval == 0;
}

bool
ggpo_diagnostics::Report(GGPODiagnosticKind kind, const char *message)
{
   if (!Deliver(kind)) {
      return false;
   }
   if (!g_handler) {
      return true;
   }
   GGPODiagnostic diagnostic;
   diagnostic.kind = kind;
   diagnostic.message = message ? message : "";
   return g_handler(&diagnostic, g_user) == 0;
}

void
ggpo_diagnostics::AssertionFailed(const char *message)
{
   // The platform always writes its trace; the handler only decides the UI.
   ggpo_platform::AssertFailed(message, Report(GGPO_DIAGNOSTIC_ASSERTION, message));
}

void
ggpo_diagnostics::ResetRateLimits()
{
   memset(g_occurrences, 0, sizeof(g_occurrences));
}

void
ggpo_set_diagnostic_handler(GGPODiagnosticHandler handler, void *user)
{
   g_handler = handler;
   g_user = user;
}
