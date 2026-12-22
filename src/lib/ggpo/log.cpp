/* -----------------------------------------------------------------------
 * GGPO.net (http://ggpo.net)  -  Copyright 2009 GroundStorm Studios, LLC.
 *
 * Use of this software is governed by the MIT license that can be found
 * in the LICENSE file.
 */

#include "types.h"

static FILE *logfile = NULL;

void LogFlush()
{
   if (logfile) {
      fflush(logfile);
   }
}

static char logbuf[4 * 1024 * 1024];

void Log(const char *fmt, ...)
{
   va_list args;
   va_start(args, fmt);
   Logv(fmt, args);
   va_end(args);
}

void Logv(const char *fmt, va_list args)
{
   if (!ggpo_platform::GetConfigBool("ggpo.log", false) || ggpo_platform::GetConfigBool("ggpo.log.ignore", false)) {
      return;
   }
   if (!logfile) {
      snprintf(logbuf, ARRAY_SIZE(logbuf), "log-%u.log", ggpo_platform::ProcessId());
      logfile = fopen(logbuf, "w");
      if (!logfile) {
         // An unwritable directory drops the log instead of crashing
         // (since 1.1.0); the next line tries again.
         return;
      }
   }
   Logv(logfile, fmt, args);
}

void Logv(FILE *fp, const char *fmt, va_list args)
{
   if (ggpo_platform::GetConfigBool("ggpo.log.timestamps", false)) {
      static int start = 0;
      int t = 0;
      if (!start) {
         start = ggpo_platform::MonotonicTimeMs();
      } else {
         t = ggpo_platform::MonotonicTimeMs() - start;
      }
      fprintf(fp, "%d.%03d : ", t / 1000, t % 1000);
   }

   vfprintf(fp, fmt, args);
   fflush(fp);
}

