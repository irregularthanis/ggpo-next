/* -----------------------------------------------------------------------
 * GGPO.net (http://ggpo.net)  -  Copyright 2009 GroundStorm Studios, LLC.
 *
 * Use of this software is governed by the MIT license that can be found
 * in the LICENSE file.
 */

#ifndef _GGPO_DIAGNOSTICS_H_
#define _GGPO_DIAGNOSTICS_H_

#include "ggponet.h"

namespace ggpo_diagnostics {

// Network kinds are delivered for the first kRateLimitBurst occurrences of
// each kind, then for every kRateLimitInterval-th one.
static const int kRateLimitBurst = 10;
static const int kRateLimitInterval = 100;

// Reports a diagnostic to the installed handler. Returns true when the
// default UI should be shown: no handler, or the handler returned zero.
// A rate-limited network report reaches nobody and returns false.
bool Report(GGPODiagnosticKind kind, const char *message);

// The ASSERT path: report, then the platform's trace (always) and default UI
// (unless the handler suppressed it). The caller exits with EXIT_FAILURE.
void AssertionFailed(const char *message);

// Clears the per-kind occurrence counters (tests only).
void ResetRateLimits();

}

#endif
