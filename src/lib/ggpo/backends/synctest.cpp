/* -----------------------------------------------------------------------
 * GGPO.net (http://ggpo.net)  -  Copyright 2009 GroundStorm Studios, LLC.
 *
 * Use of this software is governed by the MIT license that can be found
 * in the LICENSE file.
 */

#include "synctest.h"
#include "diagnostics.h"

SyncTestBackend::SyncTestBackend(GGPOSessionCallbacks *cb,
                                 char *gamename,
                                 int frames,
                                 int num_players) :
   _sync(NULL)
{
   _callbacks = *cb;
   _num_players = num_players;
   _check_distance = frames;
   _last_verified = 0;
   _rollingback = false;
   _running = false;
   _logfp = NULL;
   _logging = false;
   _mismatches = 0;
   _first_mismatch_frame = GameInput::NullFrame;
   _last_mismatch_frame = GameInput::NullFrame;
   _current_input.erase();
   snprintf(_game, ARRAY_SIZE(_game), "%s", gamename);

   /*
    * Initialize the synchronziation layer
    */
   Sync::Config config = { 0 };
   config.callbacks = _callbacks;
   config.num_prediction_frames = MAX_PREDICTION_FRAMES;
   _sync.Init(config);

   /*
    * Preload the ROM
    */
   _callbacks.begin_game(gamename);
}

SyncTestBackend::~SyncTestBackend()
{
   // Frames saved since the last check are still queued (since 1.1.0 they
   // are freed here instead of leaking).
   while (!_saved_frames.empty()) {
      free(_saved_frames.front().buf);
      _saved_frames.pop();
   }
}

GGPOErrorCode
SyncTestBackend::DoPoll(int timeout)
{
   if (!_running) {
      GGPOEvent info;

      info.code = GGPO_EVENTCODE_RUNNING;
      _callbacks.on_event(&info);
      _running = true;
   }
   return GGPO_OK;
}

GGPOErrorCode
SyncTestBackend::AddPlayer(GGPOPlayer *player, GGPOPlayerHandle *handle)
{
   if (player->player_num < 1 || player->player_num > _num_players) {
      return GGPO_ERRORCODE_PLAYER_OUT_OF_RANGE;
   }
   *handle = (GGPOPlayerHandle)(player->player_num - 1);
   return GGPO_OK;
}

GGPOErrorCode
SyncTestBackend::AddLocalInput(GGPOPlayerHandle player, void *values, int size)
{
   if (!_running) {
      return GGPO_ERRORCODE_NOT_SYNCHRONIZED;
   }

   int index = (int)player;
   // Since 1.1.0 NULL values are rejected (1.0.0 dereferenced them).
   if (!values || index < 0 || index >= _num_players || size < 0 ||
       (index + 1) * size > (int)sizeof(_current_input.bits)) {
      return GGPO_ERRORCODE_INVALID_REQUEST;
   }
   for (int i = 0; i < size; i++) {
      _current_input.bits[(index * size) + i] |= ((char *)values)[i];
   }
   return GGPO_OK;
}

GGPOErrorCode
SyncTestBackend::SyncInput(void *values,
                           int size,
                           int *disconnect_flags)
{
   if (!values || size < 0) {
      return GGPO_ERRORCODE_INVALID_REQUEST;
   }
   BeginLog(false);
   if (_rollingback) {
      _last_input = _saved_frames.front().input;
   } else {
      if (_sync.GetFrameCount() == 0) {
         _sync.SaveCurrentFrame();
      }
      _last_input = _current_input;
   }
   int copied = size < (int)sizeof(_last_input.bits) ? size : (int)sizeof(_last_input.bits);
   memcpy(values, _last_input.bits, copied);
   if (size > copied) {
      memset((char *)values + copied, 0, size - copied);
   }
   if (disconnect_flags) {
      *disconnect_flags = 0;
   }
   return GGPO_OK;
}

GGPOErrorCode
SyncTestBackend::IncrementFrame(void)
{  
   _sync.IncrementFrame();
   _current_input.erase();
   
   Log("End of frame(%d)...\n", _sync.GetFrameCount());
   EndLog();

   if (_rollingback) {
      return GGPO_OK;
   }

   int frame = _sync.GetFrameCount();
   // Hold onto the current frame in our queue of saved states.  We'll need
   // the checksum later to verify that our replay of the same frame got the
   // same results.
   SavedInfo info;
   info.frame = frame;
   info.input = _last_input;
   // A save_game_state that failed may leave no buffer; keep an empty copy
   // instead of copying from NULL (since 1.1.0).
   info.cbuf = 0;
   info.buf = NULL;
   if (_sync.GetLastSavedFrame().buf && _sync.GetLastSavedFrame().cbuf > 0) {
      info.cbuf = _sync.GetLastSavedFrame().cbuf;
      info.buf = (char *)malloc(info.cbuf);
      memcpy(info.buf, _sync.GetLastSavedFrame().buf, info.cbuf);
   }
   info.checksum = _sync.GetLastSavedFrame().checksum;
   _saved_frames.push(info);

   if (frame - _last_verified == _check_distance) {
      // We've gone far enough ahead and should now start replaying frames.
      // Load the last verified frame and set the rollback flag to true.
      _sync.LoadFrame(_last_verified);

      _rollingback = true;
      while(!_saved_frames.empty()) {
         _callbacks.advance_frame(0);

         // Verify that the checksumn of this frame is the same as the one in our
         // list.
         info = _saved_frames.front();
         _saved_frames.pop();

         if (info.frame != _sync.GetFrameCount()) {
            RaiseSyncError(info.frame, "Frame number %d does not match saved frame number %d", _sync.GetFrameCount(), info.frame);
         }
         int checksum = _sync.GetLastSavedFrame().checksum;
         if (info.checksum != checksum) {
            LogSaveStates(info);
            RaiseSyncError(info.frame, "Checksum for frame %d does not match saved (%d != %d)", info.frame, checksum, info.checksum);
         } else {
            printf("Checksum %08d for frame %d matches.\n", checksum, info.frame);
         }
         free(info.buf);
      }
      _last_verified = frame;
      _rollingback = false;
   }

   return GGPO_OK;
}

void
SyncTestBackend::RaiseSyncError(int frame, const char *fmt, ...)
{
   char buf[1024];
   va_list args;
   va_start(args, fmt);
   vsnprintf(buf, ARRAY_SIZE(buf), fmt, args);
   va_end(args);

   // Count frames, not reports: a frame whose number and checksum both
   // differ is one mismatch (since 1.1.0).
   if (frame != _last_mismatch_frame) {
      if (_mismatches++ == 0) {
         _first_mismatch_frame = frame;
      }
      _last_mismatch_frame = frame;
   }
   puts(buf);
   EndLog();
   // The session continues either way (D2); the handler may skip the UI,
   // but not the platform's trace.
   ggpo_platform::AssertFailed(
      buf, ggpo_diagnostics::Report(GGPO_DIAGNOSTIC_SYNCTEST_MISMATCH, buf));
}

GGPOErrorCode
SyncTestBackend::GetSyncTestResult(GGPOSyncTestResult *result)
{
   result->mismatches = _mismatches;
   result->first_mismatch_frame = _first_mismatch_frame;
   return GGPO_OK;
}

GGPOErrorCode
SyncTestBackend::SetSyncTestLogging(bool enabled)
{
   if (!enabled) {
      EndLog();
   }
   _logging = enabled;
   return GGPO_OK;
}

GGPOErrorCode
SyncTestBackend::Logv(const char *fmt, va_list list)
{
   // ggpo_log lines go into the frame's synclogs/ file while one is open
   // (ggpo_set_synctest_logging on); otherwise to the ggpo.log file, as the
   // other backends do. Before 1.1.0 this did not override GGPOSession::Logv
   // (char * against const char *), so nothing reached synclogs/.
   if (_logfp) {
      vfprintf(_logfp, fmt, list);
   } else {
      ::Logv(fmt, list);
   }
   return GGPO_OK;
}

void
SyncTestBackend::BeginLog(int saving)
{
   EndLog();
   // Two files per frame add up quickly, so they are opt-in (D3).
   if (!_logging) {
      return;
   }

   char filename[1024];
   ggpo_platform::EnsureDirectory("synclogs");
   snprintf(filename, ARRAY_SIZE(filename), "synclogs/%s-%04d-%s.log",
           saving ? "state" : "log",
           _sync.GetFrameCount(),
           _rollingback ? "replay" : "original");

   _logfp = fopen(filename, "w");
}

void
SyncTestBackend::EndLog()
{
   if (_logfp) {
      fprintf(_logfp, "Closing log file.\n");
      fclose(_logfp);
      _logfp = NULL;
   }
}
void
SyncTestBackend::LogSaveStates(SavedInfo &info)
{
   // Always: the game owns log_game_state and decides what to keep (Frame
   // Perfect diffs the two states in memory). Only GGPO's own per-frame files
   // are opt-in (BeginLog, D3). 1.1.0 skipped these calls with the logs off.
   char filename[1024];
   snprintf(filename, ARRAY_SIZE(filename), "synclogs/state-%04d-original.log", _sync.GetFrameCount());
   _callbacks.log_game_state(filename, (unsigned char *)info.buf, info.cbuf);

   snprintf(filename, ARRAY_SIZE(filename), "synclogs/state-%04d-replay.log", _sync.GetFrameCount());
   _callbacks.log_game_state(filename, _sync.GetLastSavedFrame().buf, _sync.GetLastSavedFrame().cbuf);
}
