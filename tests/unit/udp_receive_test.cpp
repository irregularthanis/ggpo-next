// A failed receive skips one datagram; it does not stop the receive loop
// (embedder plan W8). On Windows, an ICMP "port unreachable" for an earlier
// send surfaces as WSAECONNRESET on the next recvfrom, and stopping there
// delays every packet still queued from the other peers.

#include "types.h"
#include "network/udp.h"
#include "poll.h"
#include "platform_fake.h"

#include <stdio.h>

static int failures = 0;

static void Check(bool condition, const char *contract)
{
   if (!condition) {
      fprintf(stderr, "udp receive contract failed: %s\n", contract);
      ++failures;
   }
}

struct CountingCallbacks : public Udp::Callbacks {
   int messages;
   CountingCallbacks() : messages(0) { }
   virtual void OnMsg(ggpo_platform::UdpEndpoint &, UdpMsg *, int) { ++messages; }
};

int main()
{
   ggpo_test::ResetFakePlatform();

   Poll poll;
   CountingCallbacks callbacks;
   Udp udp;
   udp.Init(7000, &poll, &callbacks);

   ggpo_platform::UdpEndpoint peer;
   Check(ggpo_platform::ParseUdpEndpoint("192.0.2.1", 7001, &peer), "peer endpoint parses");
   char packet[8] = { 'g', 'g', 'p', 'o', 0, 0, 0, 0 };

   // The fake socket delivers what it last sent; one error comes first.
   udp.SendTo(packet, sizeof(packet), peer);
   ggpo_test::FailNextSocketReceives(1);
   udp.OnLoopPoll(NULL);
   Check(callbacks.messages == 1, "a datagram behind a failed receive arrives in the same poll");

   // A socket that keeps failing does not spin forever, and recovers later.
   udp.SendTo(packet, sizeof(packet), peer);
   ggpo_test::FailNextSocketReceives(1000);
   const int calls_before = ggpo_test::SocketReceiveCount();
   udp.OnLoopPoll(NULL);
   Check(ggpo_test::SocketReceiveCount() - calls_before == MAX_RECEIVE_ERRORS_PER_POLL,
         "a poll gives up after a bounded number of failed receives");
   Check(callbacks.messages == 1, "nothing is delivered while every receive fails");
   ggpo_test::FailNextSocketReceives(0);
   udp.OnLoopPoll(NULL);
   Check(callbacks.messages == 2, "the next poll delivers once receives work again");
   Check(ggpo_test::AssertFailureCount() == 0, "receive errors never assert");

   if (failures == 0) {
      printf("udp receive contract: pass\n");
   }
   return failures == 0 ? 0 : 1;
}
