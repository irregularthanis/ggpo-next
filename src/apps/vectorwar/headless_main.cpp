#include "headless_host.h"
#include "vectorwar.h"
#include "matchmade.h"

#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <ctype.h>

#if defined(_WIN32)
#include <winsock2.h>
#include <windows.h>
#include <mmsystem.h>
#endif

// The platform this binary was compiled for, written as "build_platform" so
// the E2E harness can tell a wrong binary on a role (result_schema.py). The
// same list is in tests/smoke/peer_smoke.cpp.
#if defined(__ANDROID__)
#  define GGPO_BUILD_PLATFORM "android"
#elif defined(__APPLE__)
#  define GGPO_BUILD_PLATFORM "macos"
#elif defined(__MINGW32__)
#  define GGPO_BUILD_PLATFORM "mingw"
#elif defined(_WIN32)
#  define GGPO_BUILD_PLATFORM "windows"
#elif defined(__linux__)
#  define GGPO_BUILD_PLATFORM "linux"
#else
#  define GGPO_BUILD_PLATFORM "unknown"
#endif

static bool
SafeIdentity(const char *value)
{
   if (!value || !*value) return false;
   for (const unsigned char *cursor = (const unsigned char *)value;
        *cursor; ++cursor) {
      if (!isalnum(*cursor) && *cursor != '-' && *cursor != '_' &&
          *cursor != '.') return false;
   }
   return true;
}

static bool
WriteState(const char *path, int frame, unsigned int checksum)
{
   FILE *output = NULL;
#if defined(_MSC_VER)
   fopen_s(&output, path, "w");
#else
   output = fopen(path, "w");
#endif
   if (!output) return false;
   fprintf(output, "{\"frame\":%d,\"canonical_checksum\":%u}\n",
           frame, checksum);
   fclose(output);
   return true;
}

static bool
MarkerExists(const char *path)
{
   FILE *marker = NULL;
#if defined(_MSC_VER)
   fopen_s(&marker, path, "r");
#else
   marker = fopen(path, "r");
#endif
   if (!marker) return false;
   fclose(marker);
   return true;
}

static bool
WriteResult(const char *path, int player, int frame, unsigned int checksum,
            int saves, int loads, int replay_frames, int running_events,
            int unexpected_disconnects, bool session_closed)
{
   FILE *output = NULL;
#if defined(_MSC_VER)
   fopen_s(&output, path, "w");
#else
   output = fopen(path, "w");
#endif
   if (!output) {
      fprintf(stderr, "could not open result file: %s\n", path);
      return false;
   }
   const char *scenario = getenv("GGPO_SMOKE_SCENARIO");
   const char *run_id = getenv("GGPO_SMOKE_RUN_ID");
   const char *session_id = getenv("GGPO_SMOKE_SESSION_ID");
   const char *platform = getenv("GGPO_SMOKE_PLATFORM");
   if (scenario || run_id || session_id || platform) {
      if (!SafeIdentity(scenario) || !SafeIdentity(run_id) ||
          !SafeIdentity(session_id) || !SafeIdentity(platform)) {
         fclose(output);
         return false;
      }
      fprintf(output,
              "{\"schema\":2,\"scenario\":\"%s\",\"run_id\":\"%s\","
              "\"session_id\":\"%s\",\"player\":%d,\"platform\":\"%s\","
              "\"frames\":%d,\"canonical_checksum\":%u,\"native_checksum\":%u,"
              "\"saves\":%d,\"loads\":%d,\"replay_frames\":%d,"
              "\"running_events\":%d,\"unexpected_disconnects\":%d,"
              "\"session_closed\":%s,\"exit_code\":0,"
              "\"build_platform\":\"" GGPO_BUILD_PLATFORM "\"}\n",
              scenario, run_id, session_id, player, platform, frame, checksum,
              checksum, saves, loads, replay_frames, running_events,
              unexpected_disconnects, session_closed ? "true" : "false");
   } else {
      fprintf(output,
              "{\"player\":%d,\"frame\":%d,\"checksum\":%u,"
              "\"saves\":%d,\"loads\":%d,\"replay_frames\":%d,"
              "\"running_events\":%d}\n",
              player, frame, checksum, saves, loads, replay_frames,
              running_events);
   }
   fclose(output);
   return true;
}

/* GGPO's prediction window (MAX_PREDICTION_FRAMES in sync.h) + FRAME_DELAY
 * + 2 frames of slack. */
#define CONFIRMATION_MARGIN (8 + FRAME_DELAY + 2)

/* Play one session to target_frames and write the result; shared by the direct
 * and the matchmaking forms. A matchmade session's routes are reported. */
static int
RunSession(HeadlessVectorWarHost *host, int local_player, unsigned short local_port,
           GGPOPlayer *players, int num_players, int target_frames,
           const char *result_path, MatchmadeSession *matchmade)
{
   VectorWar_Init(host, local_port, num_players, players, 0);
   const unsigned int start = host->NowMs();
   while (VectorWar_RunningEventCount() == 0 && host->NowMs() - start < 15000) {
      VectorWar_Idle(1);
      host->SleepMs(1);
   }
   /* Let player 1 predict several frames before player 2 starts submitting
    * authoritative input. This makes rollback part of the fixture contract. */
   if (local_player == 2) {
      host->SleepMs(50);
   }
   /* VW_HEADLESS_FRAME_MS paces the loop (e.g. 16 for real time) so timed
    * network events land mid-match; unset keeps the unpaced default. */
   const char *pace = getenv("VW_HEADLESS_FRAME_MS");
   const int frame_ms = (pace && atoi(pace) > 0 && atoi(pace) <= 100) ? atoi(pace) : 1;
   /* Over the internet the fastest peer can reach the target frame on
    * predicted input, and a fixed settle time does not guarantee the late
    * input arrives. A matchmade session therefore plays on past GGPO's
    * prediction window (8 frames) plus the frame delay, which GGPO only allows
    * once every input up to the target is confirmed, and reports the target
    * frame's state as last simulated. */
   const int run_to = matchmade ? target_frames + CONFIRMATION_MARGIN : target_frames;
   VectorWar_RecordChecksumAt(target_frames);
   while (VectorWar_FrameNumber() < run_to && host->NowMs() - start < 45000) {
      VectorWar_RunFrame();
      VectorWar_Idle(1);
      host->SleepMs(frame_ms);
   }
   if (VectorWar_FrameNumber() != run_to ||
       VectorWar_RunningEventCount() != 1) {
      fprintf(stderr, "incomplete Vector War session: frame=%d running=%d\n",
              VectorWar_FrameNumber(), VectorWar_RunningEventCount());
      VectorWar_Exit();
      return 1;
   }
   /* Only a disconnect during play is unexpected. Once a peer has played its
    * frames it may close, and closing tells the others at once (graceful
    * close), so the barrier and settle phases below may see it. */
   const int unexpected_disconnects = VectorWar_UnexpectedDisconnectCount();

   const char *ready_path = getenv("GGPO_SMOKE_READY_FILE");
   const char *finalize_path = getenv("GGPO_SMOKE_FINALIZE_FILE");
   if (ready_path || finalize_path) {
      if (!ready_path || !finalize_path) {
         fprintf(stderr, "incomplete completion-barrier configuration\n");
         return 1;
      }
      const unsigned int barrier_start = host->NowMs();
      /* A matchmade player's ready file exists only while its own paths are
       * settled (always after 10 s), and every player keeps pumping until
       * the coordinator finalizes. A player whose direct paths fell back, or
       * whose peers' did, therefore keeps everyone answering probes until it
       * has recovered. A direct session is always settled.
       *
       * The file is written when its contents change, not every
       * millisecond, and a failed write is retried: on Windows a reader or a
       * scanner can hold the file for a moment. Only writes failing for 2 s
       * end the run, and with a message (before 1.1.0 the first failure
       * exited 1 silently). */
      int written_frame = -1;
      unsigned int written_checksum = 0;
      bool written = false;
      bool failing = false;
      unsigned int failing_since = 0;
      while (!MarkerExists(finalize_path)) {
         VectorWar_Idle(1);
         if (MatchmadePathsSettled(matchmade) ||
             host->NowMs() - barrier_start > 10000) {
            const int frame_now = VectorWar_FrameNumber();
            const unsigned int checksum_now = VectorWar_StateChecksum();
            if (!written || frame_now != written_frame || checksum_now != written_checksum) {
               if (WriteState(ready_path, frame_now, checksum_now)) {
                  written = true;
                  written_frame = frame_now;
                  written_checksum = checksum_now;
                  failing = false;
               } else if (!failing) {
                  failing = true;
                  failing_since = host->NowMs();
               } else if (host->NowMs() - failing_since > 2000) {
                  fprintf(stderr, "cannot write the ready file %s\n", ready_path);
                  VectorWar_Exit();
                  return 1;
               }
            }
         } else if (written) {
            remove(ready_path);
            written = false;
         }
         host->SleepMs(1);
         if (host->NowMs() - barrier_start > 15000) {
            fprintf(stderr, "timed out waiting for completion barrier\n");
            return 1;
         }
      }
   } else {
      /* Local loopback has no coordinator, so give late authoritative input
       * time to complete rollback before collecting either result. */
      for (int settle = 0; settle < 1000; ++settle) {
         VectorWar_Idle(1);
         host->SleepMs(1);
      }
      /* A direct path that fell back under load retries with backoff;
       * keep the session alive (up to 5 s more) so the reported routes are
       * the settled ones, not a snapshot of the recovery. */
      const unsigned int paths_start = host->NowMs();
      while (!MatchmadePathsSettled(matchmade) &&
             host->NowMs() - paths_start < 5000) {
         VectorWar_Idle(1);
         host->SleepMs(1);
      }
   }

   const int frame = matchmade ? target_frames : VectorWar_FrameNumber();
   const unsigned int checksum =
      matchmade ? VectorWar_RecordedChecksum() : VectorWar_StateChecksum();
   const int saves = VectorWar_SaveCount();
   const int loads = VectorWar_LoadCount();
   int replay_frames = VectorWar_ReplayFrameCount();
   const int running_events = VectorWar_RunningEventCount();
   VectorWar_Exit();
   MatchmadeReportPaths(matchmade);
   if (!WriteResult(result_path, local_player, frame, checksum, saves, loads,
                    replay_frames, running_events, unexpected_disconnects,
                    true)) {
      fprintf(stderr, "cannot write the result file %s\n", result_path);
      return 1;
   }
   printf("vectorwar-headless: player=%d frame=%d checksum=%08x loads=%d replay=%d\n",
          local_player, frame, checksum, loads, replay_frames);
   return 0;
}

/* --matchmaking HOST:PORT PLAYERS LOBBY|- FRAMES RESULT.json [--relay-only]:
 * join a lobby, then play through the path proxy (hole punching with relay
 * fallback). GGPO sees every remote player at a loopback endpoint. */
static int
MatchmakingMain(int argc, char **argv)
{
   if (argc != 7 && !(argc == 8 && strcmp(argv[7], "--relay-only") == 0)) {
      fprintf(stderr, "usage: %s --matchmaking HOST:PORT PLAYERS LOBBY|- FRAMES RESULT.json [--relay-only]\n",
              argv[0]);
      return 2;
   }
   /* Reuse the frontends' parser: HOST[:PORT] PLAYERS LOBBY LOCAL_PORT. */
   char any_port[] = "0";
   char *fields[5] = { argv[2], argv[3], argv[4], any_port, NULL };
   int count = 4;
   char relay_only[] = "--relay-only";
   if (argc == 8) fields[count++] = relay_only;
   MatchmadeArgs args;
   const int target_frames = atoi(argv[5]);
   if (!ParseMatchmakingArgs(count, fields, 0, &args) || target_frames <= 0) {
      fprintf(stderr, "invalid Vector War matchmaking arguments\n");
      return 2;
   }
   GGPOPlayer players[GGPO_MAX_PLAYERS];
   int num_players = 0, local_player = 0;
   unsigned short ggpo_port = 0;
   char error[160];
   MatchmadeSession *session = MatchmadeStart(args, players, &num_players, &ggpo_port,
                                              &local_player, error, sizeof(error));
   if (!session) {
      fprintf(stderr, "matchmaking failed: %s\n", error);
      return 1;
   }
   HeadlessVectorWarHost host(local_player);
   const int code = RunSession(&host, local_player, ggpo_port, players, num_players,
                               target_frames, argv[6], session);
   MatchmadeStop(session);
   return code;
}

int
main(int argc, char **argv)
{
#if defined(_WIN32)
   /* Windows sleeps in ~15.6 ms ticks by default, so the 1 ms waits below
    * would run about 15x slower than on other platforms. The process exit
    * restores the system default. */
   timeBeginPeriod(1);
#endif
   if (argc >= 2 && strcmp(argv[1], "--matchmaking") == 0) {
      return MatchmakingMain(argc, argv);
   }
   if (argc != 6 && argc != 7) {
      fprintf(stderr,
              "usage: %s PLAYER LOCAL_PORT REMOTE_PORT FRAMES RESULT.json [REMOTE_IP]\n"
              "       %s --matchmaking HOST:PORT PLAYERS LOBBY|- FRAMES RESULT.json [--relay-only]\n",
              argv[0], argv[0]);
      return 2;
   }
   const int local_player = atoi(argv[1]);
   const int local_port = atoi(argv[2]);
   const int remote_port = atoi(argv[3]);
   const int target_frames = atoi(argv[4]);
   const char *remote_ip = argc == 7 ? argv[6] : "127.0.0.1";
   if (local_player < 1 || local_player > 2 || local_port <= 0 || local_port > 65535 ||
       remote_port <= 0 || remote_port > 65535 || target_frames <= 0) {
      fprintf(stderr, "invalid Vector War headless arguments\n");
      return 2;
   }

   const char *fault = getenv("GGPO_SMOKE_FAULT");
   if (fault && strcmp(fault, "startup") == 0) {
      fprintf(stderr, "fault: startup\n");
      return 91;
   }
   if (fault && strcmp(fault, "mismatch") == 0) {
      return WriteResult(argv[5], local_player, target_frames,
                         (unsigned int)local_player, 1, 0, 1, 1, 0, false) ? 0 : 1;
   }
   if (fault && strcmp(fault, "no_rollback") == 0) {
      return WriteResult(argv[5], local_player, target_frames,
                         0xB3381958U, 1, 0, 0, 1, 0, false) ? 0 : 1;
   }
   if (fault && strcmp(fault, "shutdown") == 0) {
      fprintf(stderr, "fault: shutdown\n");
      return 92;
   }

#if defined(_WIN32)
   WSADATA winsock_data;
   if (WSAStartup(MAKEWORD(2, 2), &winsock_data) != 0) {
      fprintf(stderr, "WSAStartup failed\n");
      return 1;
   }
#endif

   HeadlessVectorWarHost host(local_player);
   if (fault && strcmp(fault, "timeout") == 0) {
      host.SleepMs(60000);
      return 93;
   }
   GGPOPlayer players[2];
   memset(players, 0, sizeof(players));
   for (int index = 0; index < 2; ++index) {
      players[index].size = sizeof(players[index]);
      players[index].player_num = index + 1;
      if (index + 1 == local_player) {
         players[index].type = GGPO_PLAYERTYPE_LOCAL;
      } else {
         players[index].type = GGPO_PLAYERTYPE_REMOTE;
#if defined(_MSC_VER)
         strcpy_s(players[index].u.remote.ip_address,
                  sizeof(players[index].u.remote.ip_address), remote_ip);
#else
         snprintf(players[index].u.remote.ip_address,
                  sizeof(players[index].u.remote.ip_address), "%s", remote_ip);
#endif
         players[index].u.remote.port = (unsigned short)remote_port;
      }
   }

   const int code = RunSession(&host, local_player, (unsigned short)local_port, players, 2,
                               target_frames, argv[5], NULL);
#if defined(_WIN32)
   WSACleanup();
#endif
   return code;
}
