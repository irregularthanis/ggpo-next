// Application messages on the wire (embedder plan W6), on the fake platform:
// exact bytes of message type 8, validation, the per-player switch and the
// bounded receive queue. The layout is Frame Perfect's patch 7 chat, so
// clients built on its vendored GGPO interoperate.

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
      fprintf(stderr, "app message contract failed: %s\n", contract);
      ++failures;
   }
}

struct NullCallbacks : public Udp::Callbacks {
   virtual void OnMsg(ggpo_platform::UdpEndpoint &, UdpMsg *, int) { }
};

// Reaches Running without a handshake and accepts one peer's magic number.
class TestProtocol : public UdpProtocol {
public:
   void ForceRunning() { _current_state = Running; }
   uint16 Magic() const { return _magic_number; }
   void AcceptFrom(uint16 magic) { _remote_magic_number = magic; }
};

// Copies the last datagram the fake socket sent; returns its size.
static int LastSent(char *bytes, int capacity)
{
   return ggpo_test::SentPacket(ggpo_test::SentPacketCount() - 1, bytes, capacity);
}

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

   TestProtocol sender, receiver;
   sender.Init(&udp, poll, 0, address, 7001, status);
   receiver.Init(&udp, poll, 1, address, 7002, status);
   sender.ForceRunning();
   receiver.ForceRunning();
   receiver.AcceptFrom(sender.Magic());

   // Layout: the same offsets as patch 7's { kind, id, len, data }.
   UdpMsg layout(UdpMsg::AppMessage);
   const char *base = (const char *)&layout;
   Check((const char *)&layout.u.app_message.channel - base == 5, "channel follows the 5-byte header");
   Check((const char *)&layout.u.app_message.tag - base == 6, "tag at byte 6");
   Check((const char *)&layout.u.app_message.len - base == 8, "len at byte 8");
   Check((const char *)&layout.u.app_message.data - base == 10, "data at byte 10");
   Check(UdpMsg::MAX_APP_MESSAGE_BYTES == GGPO_MAX_APP_MESSAGE_BYTES, "public and wire limits agree");

   // Off by default: nothing on the wire.
   int before = ggpo_test::SentPacketCount();
   Check(!sender.SendAppMessage(1, 0x1234, "abc", 3), "a disabled player is refused");
   Check(ggpo_test::SentPacketCount() == before, "nothing is sent while disabled");

   // Exact bytes.
   sender.EnableAppMessages(true);
   Check(sender.SendAppMessage(1, 0x1234, "abc", 3), "an enabled, running player is accepted");
   // A whole UdpMsg as the buffer: a member call through a smaller or
   // misaligned char array is undefined behaviour (UBSan object-size check).
   UdpMsg received(UdpMsg::Invalid);
   char *bytes = (char *)&received;
   const int length = LastSent(bytes, (int)sizeof(received));
   const unsigned char expected[] = { 8, 1, 0x34, 0x12, 3, 0, 'a', 'b', 'c' };
   Check(length == 13, "packet is header + 5 + len bytes");
   Check(length == 13 && memcmp(bytes + 4, expected, sizeof(expected)) == 0,
         "type, channel, tag, len and data bytes match the vector");
   Check(((UdpMsg *)bytes)->IsValidPacketSize(length), "the sent packet validates");

   // A receiver that has not enabled the sender drops it.
   UdpProtocol::AppMessage message;
   receiver.OnMsg((UdpMsg *)bytes, length);
   Check(!receiver.PollAppMessage(&message), "a disabled receiver keeps nothing");

   receiver.EnableAppMessages(true);
   Check(sender.SendAppMessage(1, 0x1234, "abc", 3), "second send");
   const int second = LastSent(bytes, (int)sizeof(received));
   receiver.OnMsg((UdpMsg *)bytes, second);
   Check(receiver.PollAppMessage(&message) && message.channel == 1 &&
            message.tag == 0x1234 && message.len == 3 &&
            memcmp(message.data, "abc", 3) == 0,
         "an enabled receiver gets channel, tag and data");
   Check(!receiver.PollAppMessage(&message), "one message is delivered once");

   // Empty payloads are valid; oversized sends are refused.
   Check(sender.SendAppMessage(255, 65535, NULL, 0), "empty message with maximum channel and tag");
   receiver.OnMsg((UdpMsg *)bytes, LastSent(bytes, (int)sizeof(received)));
   Check(receiver.PollAppMessage(&message) && message.len == 0 &&
            message.channel == 255 && message.tag == 65535,
         "an empty message arrives");
   char big[GGPO_MAX_APP_MESSAGE_BYTES + 1];
   memset(big, 'x', sizeof(big));
   Check(sender.SendAppMessage(0, 0, big, GGPO_MAX_APP_MESSAGE_BYTES), "the maximum size is accepted");
   Check(!sender.SendAppMessage(0, 0, big, GGPO_MAX_APP_MESSAGE_BYTES + 1), "one byte more is refused");
   receiver.OnMsg((UdpMsg *)bytes, LastSent(bytes, (int)sizeof(received)));
   Check(receiver.PollAppMessage(&message) && message.len == GGPO_MAX_APP_MESSAGE_BYTES,
         "a maximum-size message arrives whole");

   // Malformed packets are rejected before dispatch.
   sender.SendAppMessage(2, 7, "hello", 5);
   int good = LastSent(bytes, (int)sizeof(received));
   UdpMsg *msg = (UdpMsg *)bytes;
   Check(!msg->IsValidPacketSize(good - 1), "a truncated message is rejected");
   Check(!msg->IsValidPacketSize(good + 1), "trailing bytes are rejected");
   Check(!msg->IsValidPacketSize(9), "a packet shorter than the message prefix is rejected");
   msg->u.app_message.len = GGPO_MAX_APP_MESSAGE_BYTES + 1;
   Check(!msg->IsValidPacketSize(5 + 5 + GGPO_MAX_APP_MESSAGE_BYTES + 1),
         "a length over the limit is rejected");
   receiver.OnMsg(msg, 5 + 5 + GGPO_MAX_APP_MESSAGE_BYTES + 1);
   Check(!receiver.PollAppMessage(&message), "a malformed message is dropped");

   // The queue keeps the newest 16.
   for (int tag = 0; tag < 20; ++tag) {
      sender.SendAppMessage(0, tag, NULL, 0);
      receiver.OnMsg((UdpMsg *)bytes, LastSent(bytes, (int)sizeof(received)));
   }
   int delivered = 0;
   int first_tag = -1;
   while (receiver.PollAppMessage(&message)) {
      if (delivered++ == 0) {
         first_tag = message.tag;
      }
   }
   Check(delivered == UdpProtocol::APP_MESSAGE_QUEUE, "the queue holds 16 messages");
   Check(first_tag == 4, "the oldest are dropped first");

   // Disabling discards waiting messages.
   sender.SendAppMessage(0, 1, NULL, 0);
   receiver.OnMsg((UdpMsg *)bytes, LastSent(bytes, (int)sizeof(received)));
   receiver.EnableAppMessages(false);
   receiver.EnableAppMessages(true);
   Check(!receiver.PollAppMessage(&message), "disabling discards waiting messages");

   Check(ggpo_test::AssertFailureCount() == 0, "no assertion");
   if (failures == 0) {
      printf("app message contract: pass\n");
   }
   return failures == 0 ? 0 : 1;
}
