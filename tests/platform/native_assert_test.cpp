// A failed ASSERT on the real platform adapter (embedder plan W3, D1).
//
//   ggpo_native_assert_contract suppress | default
//
// "suppress" installs a diagnostic handler that takes over (returns 1);
// "default" installs none. Either way the process must exit with
// EXIT_FAILURE. On POSIX the stderr trace is written in both modes, and with
// ggpo.debugger.wait set the process stops for a debugger first. On Windows
// "default" would open a modal message box, so CTest runs only "suppress"
// there. assertion_process.py checks the exit status and the output.

#include "types.h"
#include "diagnostics.h"

#include <stdio.h>
#include <string.h>

static int g_handler_calls = 0;

static int GGPO_CALL TakeOver(const GGPODiagnostic *diagnostic, void *)
{
   if (diagnostic->kind == GGPO_DIAGNOSTIC_ASSERTION) {
      ++g_handler_calls;
   }
   return 1;
}

static void PrintAfterExit()
{
   printf("native assertion: handler_calls=%d\n", g_handler_calls);
   fflush(stdout);
}

int main(int argc, char **argv)
{
   const char *mode = argc > 1 ? argv[1] : "";
   if (strcmp(mode, "suppress") != 0 && strcmp(mode, "default") != 0) {
      fprintf(stderr, "usage: %s suppress|default\n", argv[0]);
      return 2;
   }
   if (strcmp(mode, "suppress") == 0) {
      ggpo_set_diagnostic_handler(TakeOver, NULL);
   }
   atexit(PrintAfterExit);
   ASSERT(1 == 2);
   printf("unreachable: ASSERT returned\n");
   return 0;
}
