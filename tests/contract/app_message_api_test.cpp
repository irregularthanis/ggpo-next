// Public application-message API errors (embedder plan W6), on the fake
// platform: every session type and argument case returns its documented code.

#include "ggponet.h"
#include "platform_fake.h"

#include <stdio.h>
#include <stdlib.h>
#include <string.h>

static int failures = 0;

static void Check(bool condition, const char *contract)
{
   if (!condition) {
      fprintf(stderr, "app message api contract failed: %s\n", contract);
      ++failures;
   }
}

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

int main()
{
   ggpo_test::ResetFakePlatform();
   GGPOSessionCallbacks cb;
   memset(&cb, 0, sizeof(cb));
   cb.begin_game = BeginGame;
   cb.save_game_state = SaveState;
   cb.load_game_state = LoadState;
   cb.log_game_state = LogState;
   cb.free_buffer = FreeBuffer;
   cb.advance_frame = AdvanceFrame;
   cb.on_event = OnEvent;
   char name[] = "app-messages";
   unsigned char data[GGPO_MAX_APP_MESSAGE_BYTES + 1];
   memset(data, 0, sizeof(data));

   Check(ggpo_enable_app_messages(NULL, 1, 1) == GGPO_ERRORCODE_INVALID_SESSION,
         "enable without a session");
   Check(ggpo_send_app_message(NULL, 1, 0, 0, data, 1) == GGPO_ERRORCODE_INVALID_SESSION,
         "send without a session");
   Check(ggpo_poll_app_message(NULL, NULL, NULL, NULL, data, NULL) == 0,
         "poll without a session");

   GGPOSession *synctest = NULL;
   ggpo_start_synctest(&synctest, &cb, name, 2, 1, 1);
   Check(ggpo_enable_app_messages(synctest, 1, 1) == GGPO_ERRORCODE_UNSUPPORTED,
         "SyncTest: enable unsupported");
   Check(ggpo_send_app_message(synctest, GGPO_INVALID_HANDLE, 0, 0, data, 1) ==
            GGPO_ERRORCODE_UNSUPPORTED,
         "SyncTest: send unsupported");
   Check(ggpo_poll_app_message(synctest, NULL, NULL, NULL, data, NULL) == 0,
         "SyncTest: nothing to poll");
   ggpo_close_session(synctest);

   char host[] = "192.0.2.1";
   GGPOSession *spectator = NULL;
   if (GGPO_SUCCEEDED(ggpo_start_spectating(&spectator, &cb, name, 2, 1, 7200,
                                            host, 7201))) {
      Check(ggpo_enable_app_messages(spectator, 1, 1) == GGPO_ERRORCODE_UNSUPPORTED,
            "spectator: enable unsupported");
      Check(ggpo_send_app_message(spectator, GGPO_INVALID_HANDLE, 0, 0, data, 1) ==
               GGPO_ERRORCODE_UNSUPPORTED,
            "spectator: send unsupported");
      ggpo_close_session(spectator);
   } else {
      Check(false, "spectator session starts on the fake platform");
   }

   GGPOSession *session = NULL;
   Check(GGPO_SUCCEEDED(ggpo_start_session(&session, &cb, name, 2, 1, 7100)),
         "P2P session starts");
   GGPOPlayer player;
   GGPOPlayerHandle local = GGPO_INVALID_HANDLE, remote = GGPO_INVALID_HANDLE;
   memset(&player, 0, sizeof(player));
   player.size = sizeof(player);
   player.type = GGPO_PLAYERTYPE_LOCAL;
   player.player_num = 1;
   ggpo_add_player(session, &player, &local);
   player.type = GGPO_PLAYERTYPE_REMOTE;
   player.player_num = 2;
   strcpy(player.u.remote.ip_address, "192.0.2.2");
   player.u.remote.port = 7101;
   ggpo_add_player(session, &player, &remote);

   Check(ggpo_enable_app_messages(session, local, 1) == GGPO_ERRORCODE_INVALID_PLAYER_HANDLE,
         "the local player cannot be enabled");
   Check(ggpo_enable_app_messages(session, 9, 1) == GGPO_ERRORCODE_INVALID_PLAYER_HANDLE,
         "an out-of-range handle is rejected");
   Check(ggpo_send_app_message(session, remote, 0, 0, data, 1) == GGPO_ERRORCODE_INVALID_REQUEST,
         "a player that is not enabled is refused");
   Check(ggpo_enable_app_messages(session, remote, 1) == GGPO_OK, "a remote player is enabled");
   Check(ggpo_send_app_message(session, remote, 0, 0, data, 1) == GGPO_ERRORCODE_NOT_SYNCHRONIZED,
         "a player still synchronizing is refused");
   Check(ggpo_send_app_message(session, GGPO_INVALID_HANDLE, 0, 0, data, 1) == GGPO_OK,
         "a broadcast succeeds even when no one can receive yet");
   Check(ggpo_send_app_message(session, remote, 256, 0, data, 1) == GGPO_ERRORCODE_INVALID_REQUEST,
         "channel above 255");
   Check(ggpo_send_app_message(session, remote, 0, 65536, data, 1) == GGPO_ERRORCODE_INVALID_REQUEST,
         "tag above 65535");
   Check(ggpo_send_app_message(session, remote, 0, 0, data, GGPO_MAX_APP_MESSAGE_BYTES + 1) ==
            GGPO_ERRORCODE_INVALID_REQUEST,
         "payload above the limit");
   Check(ggpo_send_app_message(session, remote, 0, 0, NULL, 1) == GGPO_ERRORCODE_INVALID_REQUEST,
         "missing payload");
   Check(ggpo_send_app_message(session, local, 0, 0, data, 1) == GGPO_ERRORCODE_INVALID_PLAYER_HANDLE,
         "sending to the local player");
   Check(ggpo_poll_app_message(session, NULL, NULL, NULL, NULL, NULL) == 0,
         "polling without a buffer");
   Check(ggpo_poll_app_message(session, NULL, NULL, NULL, data, NULL) == 0,
         "nothing waiting");

   // Since 1.1.0 a remote player who left stays NOT_SYNCHRONIZED, also after
   // the 5-second shutdown timer; 1.0.0 then reported an invalid handle.
   Check(ggpo_disconnect_player(session, remote) == GGPO_OK, "the remote player leaves");
   Check(ggpo_send_app_message(session, remote, 0, 0, data, 1) == GGPO_ERRORCODE_NOT_SYNCHRONIZED,
         "a player who left is not synchronized");
   ggpo_test::SetFakeTimeMs(ggpo_platform::MonotonicTimeMs() + 6000);
   ggpo_idle(session, 0);
   Check(ggpo_send_app_message(session, remote, 0, 0, data, 1) == GGPO_ERRORCODE_NOT_SYNCHRONIZED,
         "a player who left is still not synchronized after the shutdown timer");
   Check(ggpo_enable_app_messages(session, remote, 0) == GGPO_OK,
         "a player who left can still be disabled");
   Check(ggpo_send_app_message(session, remote, 0, 0, data, 1) == GGPO_ERRORCODE_INVALID_REQUEST,
         "a player who left and is disabled is refused as not enabled");
   ggpo_close_session(session);

   if (failures == 0) {
      printf("app message api contract: pass\n");
   }
   return failures == 0 ? 0 : 1;
}
