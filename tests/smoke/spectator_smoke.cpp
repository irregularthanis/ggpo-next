// A spectator learns that its host is gone (audit pass 2, M1; since 1.1.0).
// One process runs a one-player host with a spectator over loopback. In the
// "close" case the host closes its session and the spectator must see
// GGPO_EVENTCODE_DISCONNECTED_FROM_PEER within a second, from the goodbye
// that ggpo_close_session now sends to spectators too. In the "silent" case
// the host stops polling without closing, and the spectator must time out
// after its 5-second default. 1.0.0 sent spectators no goodbye and gave them
// no timeout, so neither event ever arrived.
//
// Usage: spectator_smoke close|silent BASE_PORT
//
// The ports are BASE_PORT + 4 * (pid % 1500) and the next one. GGPO sets
// SO_REUSEADDR, so two runs on one fixed port (two build trees, or
// ctest --repeat) both bind it and can take each other's packets; until 1.1.0
// the ports were fixed. The two cases' bases differ by 2, so their ports
// never overlap, and the highest port stays below Linux's ephemeral range.

#include "ggponet.h"

#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#if defined(_WIN32)
#include <windows.h>
#else
#include <time.h>
#include <unistd.h>
#endif

static GGPOSession *g_host = NULL;
static GGPOSession *g_spectator = NULL;
static bool g_host_running = false;
static bool g_spectator_running = false;
static bool g_spectator_disconnected = false;
static int g_host_frames = 0;
static int g_spectator_frames = 0;

// Monotonic milliseconds for the test's own deadlines.
static long long NowMs()
{
#if defined(_WIN32)
   return (long long)GetTickCount();
#else
   struct timespec current;
   if (clock_gettime(CLOCK_MONOTONIC, &current) != 0) {
      return 0;
   }
   return (long long)current.tv_sec * 1000LL + current.tv_nsec / 1000000LL;
#endif
}

static bool GGPO_CALL BeginGame(const char *) { return true; }
static bool GGPO_CALL SaveState(unsigned char **buffer, int *len, int *checksum, int frame)
{
   *buffer = (unsigned char *)malloc(sizeof(int));
   if (!*buffer) {
      return false;
   }
   memcpy(*buffer, &frame, sizeof(int));
   *len = (int)sizeof(int);
   *checksum = frame;
   return true;
}
static bool GGPO_CALL LoadState(unsigned char *, int) { return true; }
static bool GGPO_CALL LogState(char *, unsigned char *, int) { return true; }
static void GGPO_CALL FreeBuffer(void *buffer) { free(buffer); }

static bool GGPO_CALL HostAdvance(int)
{
   unsigned char inputs[1];
   ggpo_synchronize_input(g_host, inputs, sizeof(inputs), NULL);
   ggpo_advance_frame(g_host);
   return true;
}
static bool GGPO_CALL SpectatorAdvance(int)
{
   unsigned char inputs[1];
   ggpo_synchronize_input(g_spectator, inputs, sizeof(inputs), NULL);
   ggpo_advance_frame(g_spectator);
   return true;
}

static bool GGPO_CALL HostEvent(GGPOEvent *event)
{
   if (event->code == GGPO_EVENTCODE_RUNNING) {
      g_host_running = true;
   }
   return true;
}
static bool GGPO_CALL SpectatorEvent(GGPOEvent *event)
{
   if (event->code == GGPO_EVENTCODE_RUNNING) {
      g_spectator_running = true;
   } else if (event->code == GGPO_EVENTCODE_DISCONNECTED_FROM_PEER) {
      g_spectator_disconnected = true;
   }
   return true;
}

static GGPOSessionCallbacks Callbacks(bool host)
{
   GGPOSessionCallbacks cb;
   memset(&cb, 0, sizeof(cb));
   cb.begin_game = BeginGame;
   cb.save_game_state = SaveState;
   cb.load_game_state = LoadState;
   cb.log_game_state = LogState;
   cb.free_buffer = FreeBuffer;
   cb.advance_frame = host ? HostAdvance : SpectatorAdvance;
   cb.on_event = host ? HostEvent : SpectatorEvent;
   return cb;
}

static void HostFrame(GGPOPlayerHandle local)
{
   unsigned char input[1] = { (unsigned char)g_host_frames };
   unsigned char inputs[1];
   if (GGPO_SUCCEEDED(ggpo_add_local_input(g_host, local, input, sizeof(input))) &&
       GGPO_SUCCEEDED(ggpo_synchronize_input(g_host, inputs, sizeof(inputs), NULL))) {
      ggpo_advance_frame(g_host);
      g_host_frames++;
   }
}

static void SpectatorFrame()
{
   unsigned char inputs[1];
   if (GGPO_SUCCEEDED(ggpo_synchronize_input(g_spectator, inputs, sizeof(inputs), NULL))) {
      ggpo_advance_frame(g_spectator);
      g_spectator_frames++;
   }
}

static unsigned short
PortFor(int base)
{
#if defined(_WIN32)
   const unsigned long pid = GetCurrentProcessId();
#else
   const unsigned long pid = (unsigned long)getpid();
#endif
   return (unsigned short)(base + 4 * (int)(pid % 1500));
}

int main(int argc, char **argv)
{
   if (argc != 3 || (strcmp(argv[1], "close") && strcmp(argv[1], "silent"))) {
      fprintf(stderr, "usage: spectator_smoke close|silent BASE_PORT\n");
      return 2;
   }
   const bool silent = strcmp(argv[1], "silent") == 0;
   const unsigned short host_port = PortFor(atoi(argv[2]));
   const unsigned short spectator_port = (unsigned short)(host_port + 1);
   printf("spectator smoke %s: ports %u and %u\n", argv[1], host_port, spectator_port);
   char game[] = "spectator-smoke";
   char loopback[] = "127.0.0.1";

   GGPOSessionCallbacks host_cb = Callbacks(true);
   GGPOSessionCallbacks spectator_cb = Callbacks(false);
   if (!GGPO_SUCCEEDED(ggpo_start_session(&g_host, &host_cb, game, 1, 1, host_port))) {
      fprintf(stderr, "spectator smoke: host did not start\n");
      return 1;
   }
   GGPOPlayer player;
   GGPOPlayerHandle local = GGPO_INVALID_HANDLE, spectator = GGPO_INVALID_HANDLE;
   memset(&player, 0, sizeof(player));
   player.size = sizeof(player);
   player.type = GGPO_PLAYERTYPE_LOCAL;
   player.player_num = 1;
   ggpo_add_player(g_host, &player, &local);
   player.type = GGPO_PLAYERTYPE_SPECTATOR;
   strcpy(player.u.remote.ip_address, loopback);
   player.u.remote.port = spectator_port;
   if (!GGPO_SUCCEEDED(ggpo_add_player(g_host, &player, &spectator))) {
      fprintf(stderr, "spectator smoke: host did not add the spectator\n");
      return 1;
   }
   if (!GGPO_SUCCEEDED(ggpo_start_spectating(&g_spectator, &spectator_cb, game, 1, 1,
                                             spectator_port, loopback, host_port))) {
      fprintf(stderr, "spectator smoke: spectator did not start\n");
      return 1;
   }

   // Play until the spectator has followed 60 frames.
   long long deadline = NowMs() + 20000;
   while (g_spectator_frames < 60 && NowMs() < deadline) {
      ggpo_idle(g_host, 1);
      ggpo_idle(g_spectator, 1);
      if (g_host_running) HostFrame(local);
      if (g_spectator_running) SpectatorFrame();
   }
   if (g_spectator_frames < 60) {
      fprintf(stderr, "spectator smoke: the spectator followed %d frames, not 60\n",
              g_spectator_frames);
      return 1;
   }

   // The host leaves: by closing, or by going silent.
   long long left = NowMs();
   if (!silent) {
      ggpo_close_session(g_host);
      g_host = NULL;
   }
   const long long budget = silent ? 8000 : 1000;
   while (!g_spectator_disconnected && NowMs() - left < budget) {
      ggpo_idle(g_spectator, 1);
      SpectatorFrame();
   }
   const long long waited = NowMs() - left;
   if (g_host) {
      ggpo_close_session(g_host);
   }
   ggpo_close_session(g_spectator);

   if (!g_spectator_disconnected) {
      fprintf(stderr, "spectator smoke: no disconnect within %lld ms of the host %s\n",
              budget, silent ? "going silent" : "closing");
      return 1;
   }
   if (silent && waited < 4000) {
      fprintf(stderr, "spectator smoke: timed out after %lld ms, before the 5 s default\n",
              waited);
      return 1;
   }
   printf("spectator smoke %s: pass (disconnected after %lld ms)\n", argv[1], waited);
   return 0;
}
