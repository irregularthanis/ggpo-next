// The headless ready file (src/apps/vectorwar/vw_ready_file.h), audit pass 4:
// a failed removal is retried, a failure streak ends when the paths change,
// and only 2 s of failures end the run.

#include "vw_ready_file.h"

#include <stdio.h>

static int failures = 0;

static void Check(bool condition, const char *contract)
{
   if (!condition) {
      fprintf(stderr, "FAIL: %s\n", contract);
      ++failures;
   }
}

struct FakeIo : public VwReadyFileIo {
   bool exists, write_ok, remove_ok;
   int writes, removes;
   FakeIo() : exists(false), write_ok(true), remove_ok(true), writes(0), removes(0) { }
   virtual bool Write(int, unsigned int) { ++writes; if (write_ok) exists = true; return write_ok; }
   virtual bool Remove() { ++removes; if (remove_ok) exists = false; return remove_ok; }
};

int main()
{
   {
      FakeIo io;
      VwReadyFile ready(&io);
      Check(ready.Step(true, 10, 7, 0) && io.exists, "settled writes the file");
      Check(ready.Step(true, 10, 7, 1) && io.writes == 1, "unchanged contents are not rewritten");
      Check(ready.Step(true, 11, 8, 2) && io.writes == 2, "a new frame rewrites it");
   }
   {
      // The audit's case: the file is held when the paths unsettle.
      FakeIo io;
      VwReadyFile ready(&io);
      ready.Step(true, 10, 7, 0);
      io.remove_ok = false;
      Check(ready.Step(false, 10, 7, 100), "a failed removal does not end the run at once");
      Check(io.exists, "the file is still there");
      io.remove_ok = true;
      Check(ready.Step(false, 10, 7, 200) && !io.exists, "the removal is retried");
      Check(io.removes == 2, "two removal attempts");
   }
   {
      FakeIo io;
      VwReadyFile ready(&io);
      ready.Step(true, 10, 7, 0);
      io.remove_ok = false;
      Check(ready.Step(false, 10, 7, 1000), "removal failing: first step");
      Check(ready.Step(false, 10, 7, 3000), "removal failing for 2 s: still within the budget");
      Check(!ready.Step(false, 10, 7, 3001), "removal failing for over 2 s ends the run");
      Check(ready.FailedRemoving(), "and says the removal failed");
   }
   {
      // A write failure streak ends when the paths unsettle and the file is gone.
      FakeIo io;
      VwReadyFile ready(&io);
      io.write_ok = false;
      Check(ready.Step(true, 10, 7, 0), "a failed write does not end the run at once");
      Check(ready.Step(false, 10, 7, 1900), "unsettled with no file: nothing to do");
      Check(ready.Step(true, 11, 7, 2500), "a new failure streak starts");
      Check(ready.Step(true, 11, 7, 4400), "within its own 2 s");
      Check(!ready.Step(true, 11, 7, 4501), "and ends the run after 2 s");
      Check(!ready.FailedRemoving(), "a write failure is reported as such");
   }
   if (!failures) printf("ready file contract: pass\n");
   return failures ? 1 : 0;
}
