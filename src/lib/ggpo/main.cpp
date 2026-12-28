/* -----------------------------------------------------------------------
 * GGPO.net (http://ggpo.net)  -  Copyright 2009 GroundStorm Studios, LLC.
 *
 * Use of this software is governed by the MIT license that can be found
 * in the LICENSE file.
 */

#include "types.h"
#include "backends/p2p.h"
#include "backends/synctest.h"
#include "backends/spectator.h"
#include "ggponet.h"
#include "game_input.h"

// Every input crosses the library in a GameInput, whose buffer holds
// GAMEINPUT_MAX_BYTES * GAMEINPUT_MAX_PLAYERS bytes: one player's input in a
// session, all players' inputs in a SyncTest frame or a spectator's frame.
static const int kMaxInputBytes = GAMEINPUT_MAX_BYTES * GAMEINPUT_MAX_PLAYERS;
// SyncTest rolls back `frames` frames into Sync's saved-state ring
// (MAX_PREDICTION_FRAMES + 2 slots), which must still hold the oldest one.
static const int kMaxSyncTestFrames = MAX_PREDICTION_FRAMES + 1;

void
ggpo_log(GGPOSession *ggpo, const char *fmt, ...)
{
   va_list args;
   va_start(args, fmt);
   ggpo_logv(ggpo, fmt, args);
   va_end(args);
}

void
ggpo_logv(GGPOSession *ggpo, const char *fmt, va_list args)
{
   if (ggpo) {
      ggpo->Logv(fmt, args);
   }
}

GGPOErrorCode
ggpo_start_session(GGPOSession **session,
                   GGPOSessionCallbacks *cb,
                   const char *game,
                   int num_players,
                   int input_size,
                   unsigned short localport)
{
   if (input_size < 1 || input_size > kMaxInputBytes ||
       num_players < 1 || num_players > GGPO_MAX_PLAYERS) {
      *session = NULL;
      return GGPO_ERRORCODE_INVALID_REQUEST;
   }
   *session= (GGPOSession *)new Peer2PeerBackend(cb,
                                                 game,
                                                 localport,
                                                 num_players,
                                                 input_size);
   return GGPO_OK;
}

GGPOErrorCode
ggpo_add_player(GGPOSession *ggpo,
                GGPOPlayer *player,
                GGPOPlayerHandle *handle)
{
   if (!ggpo) {
      return GGPO_ERRORCODE_INVALID_SESSION;
   }
   return ggpo->AddPlayer(player, handle);
}



GGPOErrorCode
ggpo_start_synctest(GGPOSession **ggpo,
                    GGPOSessionCallbacks *cb,
                    char *game,
                    int num_players,
                    int input_size,
                    int frames)
{
   if (input_size < 1 || num_players < 1 || num_players > GGPO_MAX_PLAYERS ||
       input_size * num_players > kMaxInputBytes ||
       frames < 1 || frames > kMaxSyncTestFrames) {
      *ggpo = NULL;
      return GGPO_ERRORCODE_INVALID_REQUEST;
   }
   *ggpo = (GGPOSession *)new SyncTestBackend(cb, game, frames, num_players);
   return GGPO_OK;
}

GGPOErrorCode
ggpo_set_frame_delay(GGPOSession *ggpo,
                     GGPOPlayerHandle player,
                     int frame_delay)
{
   if (!ggpo) {
      return GGPO_ERRORCODE_INVALID_SESSION;
   }
   return ggpo->SetFrameDelay(player, frame_delay);
}

GGPOErrorCode
ggpo_set_confirmed_input_callback(GGPOSession *ggpo, GGPOConfirmedInputCallback callback, void *context)
{
   if (!ggpo) {
      return GGPO_ERRORCODE_INVALID_SESSION;
   }
   return ggpo->SetConfirmedInputCallback(callback, context);
}

GGPOErrorCode
ggpo_set_max_frame_delay(GGPOSession *ggpo, int max_frame_delay)
{
   if (!ggpo) {
      return GGPO_ERRORCODE_INVALID_SESSION;
   }
   return ggpo->SetMaxFrameDelay(max_frame_delay);
}

GGPOErrorCode
ggpo_idle(GGPOSession *ggpo, int timeout)
{
   if (!ggpo) {
      return GGPO_ERRORCODE_INVALID_SESSION;
   }
   return ggpo->DoPoll(timeout);
}

GGPOErrorCode
ggpo_add_local_input(GGPOSession *ggpo,
                     GGPOPlayerHandle player,
                     void *values,
                     int size)
{
   if (!ggpo) {
      return GGPO_ERRORCODE_INVALID_SESSION;
   }
   return ggpo->AddLocalInput(player, values, size);
}

GGPOErrorCode
ggpo_synchronize_input(GGPOSession *ggpo,
                       void *values,
                       int size,
                       int *disconnect_flags)
{
   if (!ggpo) {
      return GGPO_ERRORCODE_INVALID_SESSION;
   }
   return ggpo->SyncInput(values, size, disconnect_flags);
}

GGPOErrorCode ggpo_disconnect_player(GGPOSession *ggpo,
                                     GGPOPlayerHandle player)
{
   if (!ggpo) {
      return GGPO_ERRORCODE_INVALID_SESSION;
   }
   return ggpo->DisconnectPlayer(player);
}

GGPOErrorCode
ggpo_advance_frame(GGPOSession *ggpo)
{
   if (!ggpo) {
      return GGPO_ERRORCODE_INVALID_SESSION;
   }
   return ggpo->IncrementFrame();
}

GGPOErrorCode
ggpo_get_network_stats(GGPOSession *ggpo,
                       GGPOPlayerHandle player,
                       GGPONetworkStats *stats)
{
   if (!ggpo) {
      return GGPO_ERRORCODE_INVALID_SESSION;
   }
   return ggpo->GetNetworkStats(stats, player);
}


GGPOErrorCode
ggpo_close_session(GGPOSession *ggpo)
{
   if (!ggpo) {
      return GGPO_ERRORCODE_INVALID_SESSION;
   }
   ggpo->OnClose();
   delete ggpo;
   return GGPO_OK;
}

GGPOErrorCode
ggpo_set_disconnect_timeout(GGPOSession *ggpo, int timeout)
{
   if (!ggpo) {
      return GGPO_ERRORCODE_INVALID_SESSION;
   }
   return ggpo->SetDisconnectTimeout(timeout);
}

GGPOErrorCode
ggpo_set_disconnect_notify_start(GGPOSession *ggpo, int timeout)
{
   if (!ggpo) {
      return GGPO_ERRORCODE_INVALID_SESSION;
   }
   return ggpo->SetDisconnectNotifyStart(timeout);
}

GGPOErrorCode ggpo_start_spectating(GGPOSession **session,
                                    GGPOSessionCallbacks *cb,
                                    const char *game,
                                    int num_players,
                                    int input_size,
                                    unsigned short local_port,
                                    char *host_ip,
                                    unsigned short host_port)
{
   if (input_size < 1 || num_players < 1 || num_players > GGPO_MAX_PLAYERS ||
       input_size * num_players > kMaxInputBytes) {
      *session = NULL;
      return GGPO_ERRORCODE_INVALID_REQUEST;
   }
   *session= (GGPOSession *)new SpectatorBackend(cb,
                                                 game,
                                                 local_port,
                                                 num_players,
                                                 input_size,
                                                 host_ip,
                                                 host_port);
   return GGPO_OK;
}


GGPOErrorCode
ggpo_get_synctest_result(GGPOSession *ggpo, GGPOSyncTestResult *result)
{
   if (!ggpo) {
      return GGPO_ERRORCODE_INVALID_SESSION;
   }
   if (!result) {
      return GGPO_ERRORCODE_INVALID_REQUEST;
   }
   return ggpo->GetSyncTestResult(result);
}

GGPOErrorCode
ggpo_set_synctest_logging(GGPOSession *ggpo, int enabled)
{
   if (!ggpo) {
      return GGPO_ERRORCODE_INVALID_SESSION;
   }
   return ggpo->SetSyncTestLogging(enabled != 0);
}

GGPOErrorCode
ggpo_enable_app_messages(GGPOSession *ggpo, GGPOPlayerHandle player, int enabled)
{
   if (!ggpo) {
      return GGPO_ERRORCODE_INVALID_SESSION;
   }
   return ggpo->EnableAppMessages(player, enabled != 0);
}

GGPOErrorCode
ggpo_send_app_message(GGPOSession *ggpo, GGPOPlayerHandle player, int channel,
                      int tag, const void *data, int len)
{
   if (!ggpo) {
      return GGPO_ERRORCODE_INVALID_SESSION;
   }
   return ggpo->SendAppMessage(player, channel, tag, data, len);
}

int
ggpo_poll_app_message(GGPOSession *ggpo, GGPOPlayerHandle *player, int *channel,
                      int *tag, void *data, int *len)
{
   if (!ggpo || !data) {
      return 0;
   }
   return ggpo->PollAppMessage(player, channel, tag, data, len) ? 1 : 0;
}
