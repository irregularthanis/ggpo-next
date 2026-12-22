// Endpoint robustness on the fake platform (audit pass 2, M1; since 1.1.0).
// A corrupt or crafted Input packet is dropped before it touches any state,
// a peer that stops acknowledging is disconnected instead of overflowing the
// pending-output queue, the timers survive the 32-bit clock wrap, and a
// notify start at or past the timeout never announces a negative countdown.
// Each case fails on 1.0.0's code: an assertion, an Input event from the bad
// packet, or a disconnect at the wrong time.

#include "types.h"
#include "bitvector.h"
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
      fprintf(stderr, "robustness contract failed: %s\n", contract);
      ++failures;
   }
}

struct NullCallbacks : public Udp::Callbacks {
   virtual void OnMsg(ggpo_platform::UdpEndpoint &, UdpMsg *, int) { }
};

// Reaches Running without a handshake; exposes what the cases set up.
class TestProtocol : public UdpProtocol {
public:
   void ForceRunning() { _current_state = Running; }
   void SetLastReceive(uint32 when) { _last_recv_time = when; }
   int PendingOutput() { return _pending_output.size(); }
   int PendingCapacity() { return _pending_output.capacity(); }
   int LastReceivedFrame() { return _last_received_input.frame; }
   int PeerLastFrame(int i) { return _peer_connect_status[i].last_frame; }
};

static int CountEvents(TestProtocol &endpoint, UdpProtocol::Event::Type type)
{
   int count = 0;
   UdpProtocol::Event e;
   while (endpoint.GetEvent(e)) {
      if (e.type == type) {
         ++count;
      }
   }
   return count;
}

static uint16 g_sequence = 0;

// One frame of input: button BUTTON goes on. num_bits covers the stream.
static void BuildInput(UdpMsg &msg, int start_frame, int size, int button)
{
   memset(&msg.u.input, 0, sizeof(msg.u.input));
   msg.hdr.magic = 0;
   msg.hdr.sequence_number = ++g_sequence;
   msg.u.input.start_frame = start_frame;
   msg.u.input.input_size = (uint8)size;
   msg.u.input.ack_frame = -1;
   for (int i = 0; i < UDP_MSG_MAX_PLAYERS; i++) {
      msg.u.input.peer_connect_status[i].last_frame = -1;
   }
   int offset = 0;
   uint8 *bits = msg.u.input.bits;
   BitVector_SetBit(bits, &offset);          // an entry follows
   BitVector_SetBit(bits, &offset);          // on
   BitVector_WriteNibblet(bits, button, &offset);
   BitVector_ClearBit(bits, &offset);        // end of frame
   msg.u.input.num_bits = (uint16)offset;
}

static void Deliver(TestProtocol &endpoint, UdpMsg &msg)
{
   endpoint.OnMsg(&msg, msg.PacketSize());
}

// An optional argument runs one section (input, queue, wrap or notify), so
// each fix can be checked on its own against the 1.0.0 code, which exits on
// its first assertion.
int main(int argc, char **argv)
{
   const char *only = argc > 1 ? argv[1] : NULL;
   ggpo_test::ResetFakePlatform();
   Poll poll;
   NullCallbacks callbacks;
   Udp udp;
   udp.Init(7000, &poll, &callbacks);
   UdpMsg::connect_status status[UDP_MSG_MAX_PLAYERS];
   memset(status, 0, sizeof(status));
   char address[] = "192.0.2.1";

   // --- Input validation -------------------------------------------------
   if (!only || !strcmp(only, "input")) {
      TestProtocol receiver;
      receiver.Init(&udp, poll, 0, address, 7001, status);
      receiver.ForceRunning();
      UdpMsg msg(UdpMsg::Input);

      BuildInput(msg, 0, 0, 0);
      Deliver(receiver, msg);
      Check(CountEvents(receiver, UdpProtocol::Event::Input) == 0,
            "an input size of 0 is dropped");
      BuildInput(msg, 0, GAMEINPUT_MAX_BYTES * GAMEINPUT_MAX_PLAYERS + 1, 0);
      Deliver(receiver, msg);
      Check(CountEvents(receiver, UdpProtocol::Event::Input) == 0,
            "an input size past GameInput's buffer is dropped");
      BuildInput(msg, 0, 1, 8);
      Deliver(receiver, msg);
      Check(CountEvents(receiver, UdpProtocol::Event::Input) == 0,
            "a button past the input size is dropped");
      BuildInput(msg, 0, 1, 3);
      msg.u.input.num_bits = 5;   // cut inside the button nibble
      Deliver(receiver, msg);
      Check(CountEvents(receiver, UdpProtocol::Event::Input) == 0,
            "a bit stream cut inside an entry is dropped");
      Check(receiver.LastReceivedFrame() == -1, "no dropped packet moved the frame");

      BuildInput(msg, 0, 1, 3);
      Deliver(receiver, msg);
      Check(CountEvents(receiver, UdpProtocol::Event::Input) == 1,
            "a valid packet still delivers its frame");
      Check(receiver.LastReceivedFrame() == 0, "the valid packet moved the frame to 0");

      BuildInput(msg, 5, 1, 3);
      Deliver(receiver, msg);
      Check(CountEvents(receiver, UdpProtocol::Event::Input) == 0,
            "a packet that starts past the next frame is dropped");

      BuildInput(msg, 1, 1, 3);
      msg.u.input.peer_connect_status[0].last_frame = 10;
      Deliver(receiver, msg);
      Check(CountEvents(receiver, UdpProtocol::Event::Input) == 1,
            "frame 1 arrives with a connect status at frame 10");
      BuildInput(msg, 2, 1, 3);
      msg.u.input.peer_connect_status[0].last_frame = 4;
      Deliver(receiver, msg);
      Check(CountEvents(receiver, UdpProtocol::Event::Input) == 0,
            "a connect status that goes backwards drops the packet");
      Check(receiver.PeerLastFrame(0) == 10, "the backwards status changed nothing");
      Check(receiver.LastReceivedFrame() == 1, "the backwards packet's frame was not used");

   }

   // --- A peer that stops acknowledging -----------------------------------
   if (!only || !strcmp(only, "queue")) {
      TestProtocol silent;
      silent.Init(&udp, poll, 1, address, 7002, status);
      silent.ForceRunning();
      GameInput input;
      input.init(0, NULL, 1);
      int sent = 0;
      for (; sent < silent.PendingCapacity() + 8; sent++) {
         input.frame = sent;
         silent.SendInput(input);
   }
   Check(silent.PendingOutput() < silent.PendingCapacity(),
         "the pending-output queue never fills");
   Check(CountEvents(silent, UdpProtocol::Event::Disconnected) == 1,
         "a full queue disconnects the endpoint once");

   }

   // --- The 32-bit clock wrap ---------------------------------------------
   if (!only || !strcmp(only, "wrap")) {
      TestProtocol wrapping;
      wrapping.Init(&udp, poll, 1, address, 7003, status);
      wrapping.ForceRunning();
      wrapping.SetDisconnectTimeout(1000);
      ggpo_test::SetFakeTimeMs(0xFFFFFF00u);
      wrapping.SetLastReceive(0xFFFFFF00u);
      CountEvents(wrapping, UdpProtocol::Event::Unknown);
      ggpo_test::SetFakeTimeMs(0xFFFFFF00u + 10);
      wrapping.OnLoopPoll(NULL);
      Check(CountEvents(wrapping, UdpProtocol::Event::Disconnected) == 0,
            "10 ms before the wrap is not a timeout");
      ggpo_test::SetFakeTimeMs(0xFFFFFF00u + 500);   // past the wrap
      wrapping.OnLoopPoll(NULL);
      Check(CountEvents(wrapping, UdpProtocol::Event::Disconnected) == 0,
            "500 ms across the wrap is not a timeout");
      ggpo_test::SetFakeTimeMs(0xFFFFFF00u + 1001);
      wrapping.OnLoopPoll(NULL);
      Check(CountEvents(wrapping, UdpProtocol::Event::Disconnected) == 1,
            "1001 ms across the wrap is a timeout");

   }

   // --- Notify start at the timeout ----------------------------------------
   if (!only || !strcmp(only, "notify")) {
      ggpo_test::SetFakeTimeMs(1000);
      TestProtocol late;
      late.Init(&udp, poll, 1, address, 7004, status);
      late.ForceRunning();
      late.SetDisconnectTimeout(1000);
      late.SetDisconnectNotifyStart(1000);
      late.SetLastReceive(1000);
      CountEvents(late, UdpProtocol::Event::Unknown);
      ggpo_test::SetFakeTimeMs(2001);
      late.OnLoopPoll(NULL);
      UdpProtocol::Event e;
      int interrupted = 0, disconnected = 0;
      while (late.GetEvent(e)) {
         if (e.type == UdpProtocol::Event::NetworkInterrupted) ++interrupted;
         if (e.type == UdpProtocol::Event::Disconnected) ++disconnected;
   }
   Check(interrupted == 0, "no interrupted event with a zero or negative countdown");
   Check(disconnected == 1, "the disconnect still comes");
   }

   Check(ggpo_test::AssertFailureCount() == 0, "no assertion");
   if (failures == 0) {
      printf("robustness contract: pass\n");
   }
   return failures == 0 ? 0 : 1;
}
