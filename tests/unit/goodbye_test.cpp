// Graceful close on the wire (embedder plan W5): a running endpoint sends
// three Input messages with disconnect_requested set, each with its own
// sequence number, and nothing more afterwards. These are the bytes every
// GGPO peer, old ones included, already treats as "the peer left".

#include "types.h"
#include "network/udp.h"
#include "network/udp_proto.h"
#include "poll.h"
#include "platform_fake.h"

#include <stdio.h>
#include <string.h>

static int failures = 0;

static void Check(bool condition, const char *contract)
{
   if (!condition) {
      fprintf(stderr, "goodbye contract failed: %s\n", contract);
      ++failures;
   }
}

struct NullCallbacks : public Udp::Callbacks {
   virtual void OnMsg(ggpo_platform::UdpEndpoint &, UdpMsg *, int) { }
};

// Reaches the Running state without a handshake.
class RunningProtocol : public UdpProtocol {
public:
   void ForceRunning() { _current_state = Running; }
};

int main()
{
   ggpo_test::ResetFakePlatform();
   Poll poll;
   NullCallbacks callbacks;
   Udp udp;
   udp.Init(7000, &poll, &callbacks);
   UdpMsg::connect_status status[UDP_MSG_MAX_PLAYERS];
   memset(status, 0, sizeof(status));
   char address[] = "192.0.2.1";

   RunningProtocol syncing;
   syncing.Init(&udp, poll, 0, address, 7001, status);
   int before = ggpo_test::SentPacketCount();
   syncing.SayGoodbye();
   Check(ggpo_test::SentPacketCount() == before,
         "an endpoint that is not running sends nothing");

   RunningProtocol running;
   running.Init(&udp, poll, 1, address, 7002, status);
   running.ForceRunning();
   before = ggpo_test::SentPacketCount();
   running.SayGoodbye();
   Check(ggpo_test::SentPacketCount() == before + 3, "three packets are sent");

   int previous_sequence = -1;
   for (int i = before; i < before + 3 && i < ggpo_test::SentPacketCount(); ++i) {
      // A whole UdpMsg as the buffer: a member call through a smaller or
      // misaligned char array is undefined behaviour (UBSan object-size check).
      UdpMsg received(UdpMsg::Invalid);
      char *bytes = (char *)&received;
      const int length = ggpo_test::SentPacket(i, bytes, (int)sizeof(received));
      UdpMsg *msg = (UdpMsg *)bytes;
      Check(length > 0 && msg->IsValidPacketSize(length), "each packet is a valid message");
      Check(msg->hdr.type == UdpMsg::Input, "each packet is an Input message");
      Check(msg->u.input.disconnect_requested != 0, "each packet asks to disconnect");
      Check(previous_sequence < 0 || msg->hdr.sequence_number == previous_sequence + 1,
            "each packet has its own, consecutive sequence number");
      previous_sequence = msg->hdr.sequence_number;
   }

   before = ggpo_test::SentPacketCount();
   running.SayGoodbye();
   Check(ggpo_test::SentPacketCount() == before, "a second goodbye sends nothing");
   Check(!running.IsRunning(), "the endpoint is no longer running");
   Check(ggpo_test::AssertFailureCount() == 0, "no assertion");

   if (failures == 0) {
      printf("goodbye contract: pass\n");
   }
   return failures == 0 ? 0 : 1;
}
