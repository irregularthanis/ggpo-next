/* Vector War path proxy routing on loopback sockets (fifth audit pass).
 *
 * Two remote players can advertise the same LAN candidate: different home
 * networks often use the same private address and port (192.168.1.20:7000).
 * GGPO data from that address belongs to the player whose candidate there is
 * validated. Before, the proxy stopped at the first player with a matching
 * but unvalidated candidate and dropped the datagram, so the other player's
 * direct path stalled the match. */

#include "vw_path_proxy.h"
#include "vw_udp.h"

#include <stdio.h>
#include <string.h>

namespace vwnet {

/* Reaches the receive path without starting the proxy thread. */
struct PathProxyTestAccess {
   static bool Setup(PathProxy &proxy, const Endpoint &ggpo, const Endpoint &shared)
   {
      proxy._match.player = 1;
      proxy._match.count = 3;
      proxy._ggpo = ggpo;
      for (int k = 1; k < 3; ++k) {
         PathProxy::Peer &peer = proxy._peers[k];
         peer.remote = true;
         if (!peer.loopback.Open(0, true)) return false;
         peer.candidates[0] = MakeEndpoint(127, 0, 0, 1, (uint16_t)(40000 + k));
         peer.candidate_set[0] = true;
         peer.candidates[1] = shared;
         peer.candidate_set[1] = true;
         peer.selector = new PathSelector(PathProxy::kCandidates);
      }
      /* Player 3's direct candidate is validated both ways; player 2's is not. */
      PathSelector *selector = proxy._peers[2].selector;
      const uint32_t now = NowMs();
      const uint32_t sequence = selector->ProbeSent(1, now);
      selector->AckReceived(1, sequence, now + 5);
      selector->PeerProbeReceived(1, now + 5);
      return selector->Validated(1) && !proxy._peers[1].selector->Validated(1);
   }
   static void Receive(PathProxy &proxy, const uint8_t *data, int size, const Endpoint &from)
   {
      proxy.FromNetwork(data, size, from, NowMs());
   }
   static uint16_t Loopback(PathProxy &proxy, int k) { return proxy._peers[k].loopback.LocalPort(); }
};

}  // namespace vwnet

using namespace vwnet;

int main()
{
   int failures = 0;
   if (!NetStartup()) {
      fprintf(stderr, "FAIL network startup\n");
      return 1;
   }
   {
      UdpSocket ggpo;
      if (!ggpo.Open(0, true)) {
         fprintf(stderr, "FAIL open the GGPO stand-in socket\n");
         return 1;
      }
      PathProxy proxy;
      const Endpoint shared = MakeEndpoint(192, 168, 1, 20, 7000);
      if (!PathProxyTestAccess::Setup(proxy, MakeEndpoint(127, 0, 0, 1, ggpo.LocalPort()), shared)) {
         fprintf(stderr, "FAIL set up two players sharing a LAN candidate\n");
         ++failures;
      }
      const uint8_t data[16] = { 0x12, 0x34, 0x56, 0x78 };
      PathProxyTestAccess::Receive(proxy, data, (int)sizeof(data), shared);

      uint8_t buffer[64];
      Endpoint from;
      int size = 0;
      const uint32_t start = NowMs();
      while ((size = ggpo.ReceiveFrom(buffer, sizeof(buffer), &from)) == 0 &&
             (int32_t)(NowMs() - start) < 1000) {
         UdpSocket *sockets[] = { &ggpo };
         UdpSocket::WaitReadable(sockets, 1, 50);
      }
      if (size != (int)sizeof(data)) {
         fprintf(stderr, "FAIL the validated player's data reaches GGPO (got %d bytes)\n", size);
         ++failures;
      } else if (from.port != PathProxyTestAccess::Loopback(proxy, 2)) {
         fprintf(stderr, "FAIL the data comes from player 3's loopback endpoint\n");
         ++failures;
      }
   }
   NetShutdown();
   if (failures) {
      fprintf(stderr, "vectorwar-path-proxy: %d failure(s)\n", failures);
      return 1;
   }
   printf("vectorwar-path-proxy: shared LAN candidates route to the validated player\n");
   return 0;
}
