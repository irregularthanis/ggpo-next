#ifndef VW_READY_FILE_H
#define VW_READY_FILE_H

/* The headless completion barrier's ready file, without the file system
 * (since the fourth audit pass, so a test can drive it).
 *
 * While the player's paths are settled the file holds the current frame and
 * checksum, rewritten when they change; while they are not, it must not
 * exist. A failed write or removal is retried every step (on Windows a
 * reader or a scanner can hold the file for a moment), and only 2 s of
 * failures end the run. Before, a failed removal was never retried, so a
 * stale file could tell the coordinator an unsettled player was ready, and
 * a failure streak was not reset when the paths unsettled. */

struct VwReadyFileIo {
   virtual ~VwReadyFileIo() { }
   virtual bool Write(int frame, unsigned int checksum) = 0;
   /* True when the file is gone, including when it never existed. */
   virtual bool Remove() = 0;
};

class VwReadyFile {
public:
   static const unsigned int kFailureBudgetMs = 2000;

   explicit VwReadyFile(VwReadyFileIo *io)
      : io_(io), present_(false), frame_(-1), checksum_(0), failing_(false),
        failing_since_(0), removing_(false) { }

   /* One barrier step; false once writing or removing has failed for 2 s. */
   bool Step(bool settled, int frame, unsigned int checksum, unsigned int now_ms)
   {
      if (settled) {
         if (present_ && frame == frame_ && checksum == checksum_) return true;
         if (io_->Write(frame, checksum)) {
            present_ = true;
            frame_ = frame;
            checksum_ = checksum;
            failing_ = false;
            return true;
         }
         return Failed(false, now_ms);
      }
      if (!present_) {
         failing_ = false;
         return true;
      }
      if (io_->Remove()) {
         present_ = false;
         failing_ = false;
         return true;
      }
      return Failed(true, now_ms);
   }

   /* After Step returned false: whether the removal was what failed. */
   bool FailedRemoving() const { return removing_; }

private:
   bool Failed(bool removing, unsigned int now_ms)
   {
      if (!failing_ || removing != removing_) {
         failing_ = true;
         failing_since_ = now_ms;
         removing_ = removing;
         return true;
      }
      return now_ms - failing_since_ <= kFailureBudgetMs;
   }

   VwReadyFileIo *io_;
   bool present_;
   int frame_;
   unsigned int checksum_;
   bool failing_;
   unsigned int failing_since_;
   bool removing_;
};

#endif
