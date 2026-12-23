/* Path proxy end to end without GGPO: matchmake against the real server,
 * start a PathProxy, and stand in for GGPO with one loopback socket that sends
 * tagged datagrams to every remote player's loopback endpoint and checks that
 * each player's datagrams come back from that player's endpoint.
 *
 * usage: net_proxy_tool SERVER_PORT GROUP_SIZE LOBBY direct|relay SECONDS RESULT.json
 *        net_proxy_tool --client-errors SILENT_PORT
 * The second form checks the errors a start screen shows: an unreachable
 * server, and a cancel from the keep_going hook; then, against a scripted
 * server, "server full", "rate limited", "relay busy", a MATCH of the wrong size, a cancel
 * while binding, the LEAVE each sends, and the clock's resolution. */

#include "vw_matchmaking.h"
#include "vw_path_proxy.h"
#include "vw_udp.h"

#include <stdio.h>
#include <stdlib.h>
#include <string.h>

using namespace vwnet;

static bool StopAfter200Ms(void *context)
{
   return (int32_t)(NowMs() - *(uint32_t *)context) < 200;
}

/* A scripted lobby, served from the keep_going hook, so the client and the
 * server share one thread. */
enum FakeMode { kFakeFull, kFakeLimited, kFakeWrongCount, kFakeNoBound, kFakeBusy };

struct FakeServer {
   UdpSocket socket;
   int mode;
   int joins;
   uint32_t last_join;
   int smallest_gap_ms;
   uint64_t nonce;
   int leaves;                 /* LEAVEs carrying the JOIN nonce */
   uint32_t cancel_at;         /* 0: never cancel */
};

static void Serve(FakeServer *fake)
{
   uint8_t buffer[512];
   Endpoint from;
   int size;
   while ((size = fake->socket.ReceiveFrom(buffer, sizeof(buffer), &from)) > 0) {
      Message in;
      if (!Decode(buffer, (size_t)size, &in)) continue;
      if (in.type == kLeave) {
         if (in.nonce == fake->nonce) ++fake->leaves;
         continue;
      }
      if (in.type != kJoin) continue;           /* BIND to the fake relay: no BOUND */
      const uint32_t now = NowMs();
      if (fake->joins++) {
         const int gap = (int)(int32_t)(now - fake->last_join);
         if (gap < fake->smallest_gap_ms) fake->smallest_gap_ms = gap;
      }
      fake->last_join = now;
      fake->nonce = in.nonce;
      Message out;
      if (fake->mode == kFakeFull || fake->mode == kFakeLimited || fake->mode == kFakeBusy) {
         ClearMessage(&out, kError);
         out.nonce = in.nonce;
         out.code = fake->mode == kFakeFull ? kErrorServerFull
                  : fake->mode == kFakeBusy ? kErrorRelayBusy : kErrorRateLimited;
      } else {
         ClearMessage(&out, kMatch);
         out.nonce = in.nonce;
         out.token = 77;
         out.player = 1;
         out.count = fake->mode == kFakeWrongCount ? 3 : 2;
         for (int k = 0; k < out.count; ++k) {
            out.relay_ports[k] = fake->socket.LocalPort();
            out.platforms[k] = kPlatformLinux;
         }
         if (fake->mode == kFakeNoBound && !fake->cancel_at) fake->cancel_at = now + 200;
      }
      uint8_t wire[kMaxMessageSize];
      const size_t length = Encode(out, wire, sizeof(wire));
      if (length) fake->socket.SendTo(from, wire, length);
   }
}

static bool ServeAndMaybeCancel(void *context)
{
   FakeServer *fake = (FakeServer *)context;
   Serve(fake);
   return !fake->cancel_at || (int32_t)(NowMs() - fake->cancel_at) < 0;
}

/* Runs one Matchmake against the fake; returns elapsed ms, error in error. */
static int AgainstFake(FakeServer *fake, int mode, uint32_t join_timeout_ms, uint32_t cancel_after_ms,
                       char *error, size_t error_length)
{
   fake->mode = mode;
   fake->joins = 0;
   fake->smallest_gap_ms = 1 << 30;
   fake->nonce = 0;
   fake->leaves = 0;
   UdpSocket client;
   if (!client.Open(0, true)) return -1;
   MatchmakingOptions options;
   options.join_timeout_ms = join_timeout_ms;
   options.server_timeout_ms = 1000;
   options.bind_timeout_ms = 3000;
   options.advertise_lan = false;
   options.keep_going = ServeAndMaybeCancel;
   options.context = fake;
   const uint32_t start = NowMs();
   fake->cancel_at = cancel_after_ms ? start + cancel_after_ms : 0;
   MatchResult match;
   const bool ok = Matchmake(&client, MakeEndpoint(127, 0, 0, 1, fake->socket.LocalPort()), options,
                             &match, error, error_length);
   const int elapsed = (int)(int32_t)(NowMs() - start);
   /* Collect the LEAVE the client sent on its way out. */
   for (int i = 0; i < 20 && !fake->leaves; ++i) {
      UdpSocket *sockets[1] = { &fake->socket };
      UdpSocket::WaitReadable(sockets, 1, 10);
      Serve(fake);
   }
   return ok ? -1 : elapsed;
}

static int ScriptedReplies()
{
   FakeServer fake;
   if (!fake.socket.Open(0, true)) return 1;
   char error[128];
   int failures = 0;

   int elapsed = AgainstFake(&fake, kFakeFull, 30000, 0, error, sizeof(error));
   if (elapsed < 0 || elapsed > 1000 || strcmp(error, "the matchmaking server is full, try again later") != 0 ||
       !fake.leaves) {
      fprintf(stderr, "server full not reported at once (%d ms, leaves=%d): %s\n", elapsed, fake.leaves, error);
      ++failures;
   }

   elapsed = AgainstFake(&fake, kFakeLimited, 2500, 0, error, sizeof(error));
   if (elapsed < 0 || strcmp(error, "timed out waiting for other players (the server was rate limiting)") != 0 ||
       fake.smallest_gap_ms < 900 || !fake.leaves) {
      fprintf(stderr, "rate limiting: gap %d ms, leaves=%d: %s\n", fake.smallest_gap_ms, fake.leaves, error);
      ++failures;
   }

   /* Audit pass 4: "relay busy" keeps waiting, paced like rate limiting. */
   elapsed = AgainstFake(&fake, kFakeBusy, 2500, 0, error, sizeof(error));
   if (elapsed < 0 || strcmp(error, "timed out waiting for other players (no relay ports were free)") != 0 ||
       fake.smallest_gap_ms < 900 || !fake.leaves) {
      fprintf(stderr, "relay busy: gap %d ms, leaves=%d: %s\n", fake.smallest_gap_ms, fake.leaves, error);
      ++failures;
   }

   elapsed = AgainstFake(&fake, kFakeLimited, 30000, 300, error, sizeof(error));
   if (elapsed < 0 || strcmp(error, "cancelled") != 0 || !fake.leaves) {
      fprintf(stderr, "cancel while waiting sent no LEAVE (leaves=%d): %s\n", fake.leaves, error);
      ++failures;
   }

   elapsed = AgainstFake(&fake, kFakeWrongCount, 30000, 0, error, sizeof(error));
   if (elapsed < 0 || elapsed > 1000 || strcmp(error, "the server matched a group of another size") != 0) {
      fprintf(stderr, "a MATCH of the wrong size was accepted (%d ms): %s\n", elapsed, error);
      ++failures;
   }

   elapsed = AgainstFake(&fake, kFakeNoBound, 30000, 0, error, sizeof(error));
   if (elapsed < 0 || elapsed > 1500 || strcmp(error, "cancelled") != 0 || !fake.leaves) {
      fprintf(stderr, "cancel while binding not honoured (%d ms, leaves=%d): %s\n", elapsed, fake.leaves, error);
      ++failures;
   }

   /* The path selector's margins are 5 and 20 ms: the clock must be finer. */
   uint32_t previous = NowMs(), smallest = 1000;
   const uint32_t clock_start = previous;
   while ((int32_t)(NowMs() - clock_start) < 200) {
      const uint32_t now = NowMs();
      if (now != previous) {
         if (now - previous < smallest) smallest = now - previous;
         previous = now;
      }
   }
   if (smallest > 2) {
      fprintf(stderr, "NowMs moves in %u ms steps\n", (unsigned)smallest);
      ++failures;
   }
   if (!failures) {
      printf("net-proxy-tool: server full, rate limiting, relay busy, group size, cancel while binding, LEAVE"
             " and a %u ms clock checked\n", (unsigned)smallest);
   }
   return failures ? 1 : 0;
}

static int ClientErrors(uint16_t silent_port)
{
   UdpSocket socket;
   if (!socket.Open(0, true)) return 1;
   const Endpoint nobody = MakeEndpoint(127, 0, 0, 1, silent_port);
   MatchResult match;
   char error[128];

   MatchmakingOptions options;
   options.server_timeout_ms = 1000;
   uint32_t start = NowMs();
   if (Matchmake(&socket, nobody, options, &match, error, sizeof(error)) ||
       strcmp(error, "matchmaking server unreachable") != 0 ||
       (int32_t)(NowMs() - start) > 3000) {
      fprintf(stderr, "unreachable server not reported promptly: %s\n", error);
      return 1;
   }

   MatchmakingOptions cancel;
   start = NowMs();
   cancel.keep_going = StopAfter200Ms;
   cancel.context = &start;
   if (Matchmake(&socket, nobody, cancel, &match, error, sizeof(error)) ||
       strcmp(error, "cancelled") != 0 || (int32_t)(NowMs() - start) > 1000) {
      fprintf(stderr, "cancel not honoured promptly: %s\n", error);
      return 1;
   }
   printf("net-proxy-tool: unreachable server and cancel reported\n");
   return ScriptedReplies();
}

int main(int argc, char **argv)
{
   if (argc == 3 && strcmp(argv[1], "--client-errors") == 0) {
      if (!NetStartup()) return 1;
      return ClientErrors((uint16_t)atoi(argv[2]));
   }
   if (argc != 7) {
      fprintf(stderr, "usage: %s SERVER_PORT GROUP_SIZE LOBBY direct|relay SECONDS RESULT.json\n", argv[0]);
      return 2;
   }
   const uint16_t server_port = (uint16_t)atoi(argv[1]);
   const bool allow_direct = strcmp(argv[4], "direct") == 0;
   const uint32_t run_ms = (uint32_t)atoi(argv[5]) * 1000u;
   if (!NetStartup()) return 1;

   PathProxy proxy;
   if (!proxy.OpenPublic(0)) { fprintf(stderr, "cannot open public socket\n"); return 1; }
   MatchmakingOptions options;
   options.group_size = atoi(argv[2]);
   options.lobby = strcmp(argv[3], "-") == 0 ? "" : argv[3];
   options.platform = kPlatformLinux;
   options.join_timeout_ms = 30000;
   options.advertise_lan = false;           /* loopback test: public = 127.0.0.1 */
   MatchResult match;
   char error[128];
   if (!Matchmake(proxy.PublicSocket(), MakeEndpoint(127, 0, 0, 1, server_port), options,
                  &match, error, sizeof(error))) {
      fprintf(stderr, "matchmaking failed: %s\n", error);
      return 1;
   }

   UdpSocket ggpo;                          /* stands in for GGPO's socket */
   if (!ggpo.Open(0, true) || !proxy.Start(match, ggpo.LocalPort(), allow_direct)) {
      fprintf(stderr, "cannot start the proxy\n");
      return 1;
   }

   int received[kMaxPlayers] = { 0, 0, 0, 0 };
   int wrong_source = 0;
   int sent = 0;
   const uint32_t start = NowMs();
   uint32_t last_send = start;
   while ((int32_t)(NowMs() - start) < (int32_t)run_ms) {
      const uint32_t now = NowMs();
      if ((int32_t)(now - last_send) >= 10) {
         last_send = now;
         for (int k = 1; k <= match.count; ++k) {
            if (k == match.player) continue;
            char payload[64];
            const int length = snprintf(payload, sizeof(payload), "vw %d %d %d", match.player, k, sent);
            ggpo.SendTo(MakeEndpoint(127, 0, 0, 1, proxy.LoopbackPort(k)), payload, (size_t)length);
         }
         ++sent;
      }
      UdpSocket *sockets[1] = { &ggpo };
      UdpSocket::WaitReadable(sockets, 1, 2);
      char buffer[128];
      Endpoint from;
      int size;
      while ((size = ggpo.ReceiveFrom(buffer, sizeof(buffer) - 1, &from)) > 0) {
         buffer[size] = 0;
         int sender = 0, target = 0, sequence = 0;
         if (sscanf(buffer, "vw %d %d %d", &sender, &target, &sequence) != 3 ||
             target != match.player || sender < 1 || sender > match.count ||
             from.port != proxy.LoopbackPort(sender)) {
            ++wrong_source;
            continue;
         }
         ++received[sender - 1];
      }
   }

   FILE *output = fopen(argv[6], "w");
   if (!output) return 1;
   fprintf(output, "{\"player\":%d,\"count\":%d,\"have_candidates\":%s,\"sent\":%d,"
                   "\"wrong_source\":%d,\"peers\":[",
           match.player, match.count, match.have_candidates ? "true" : "false", sent, wrong_source);
   bool first = true;
   for (int k = 1; k <= match.count; ++k) {
      if (k == match.player) continue;
      const PathStatus status = proxy.Status(k);
      fprintf(output, "%s{\"player\":%d,\"received\":%d,\"direct\":%s,\"relay_rtt_ms\":%d,"
                      "\"direct_rtt_ms\":%d}",
              first ? "" : ",", k, received[k - 1], status.direct ? "true" : "false",
              status.relay_rtt_ms, status.direct_rtt_ms);
      first = false;
   }
   fprintf(output, "]}\n");
   fclose(output);
   proxy.Stop();
   NetShutdown();
   return 0;
}
