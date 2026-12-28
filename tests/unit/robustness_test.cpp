// Endpoint robustness on the fake platform (audit pass 2, M1; since 1.1.0).
// A corrupt or crafted Input packet is dropped before it touches any state,
// a peer that stops acknowledging is disconnected instead of overflowing the
// pending-output queue, the timers survive the 32-bit clock wrap, and a
// notify start at or past the timeout never announces a negative countdown.
// Audit pass 3 adds: connect status merging that keeps a peer's lowered
// frame for a disconnected player, the first frame and input size bounds,
// input ignored while synchronizing, a packet of more new frames than the
// event queue holds, and a sender whose noisy frames exceed one packet.
// Audit pass 4 adds: a goodbye that arrives while synchronizing ends the
// endpoint once (`goodbye-syncing`), and a second, lower disconnect report
// for one player re-simulates without a second event (`disconnect-once`).
// Audit pass 5 adds: a goodbye while synchronizing that carries the peer's
// real magic number (`goodbye-magic`), a disconnect handled in the same
// poll as an earlier misprediction (`disconnect-rollback`), local input for
// a remote player's handle (`local-input-handle`), and spectator input for
// frames a peer never sent (`spectator-gap`).
// Each case fails on 1.0.0's code: an assertion, an Input event from the bad
// packet, or a disconnect at the wrong time.

#include "types.h"
#include "bitvector.h"
#include "network/udp.h"
#include "network/udp_proto.h"
#include "poll.h"
#include "platform_fake.h"
#include "backends/p2p.h"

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
   bool PeerDisconnected(int i) { return _peer_connect_status[i].disconnected != 0; }
   int EventCapacity() { return _event_queue.capacity(); }
   uint16 SyncRandom() { return (uint16)_state.sync.random; }
};

// Session callbacks for the backend case; on_event counts disconnects.
static int g_disconnect_events = 0;
static bool GGPO_CALL BackendBegin(const char *) { return true; }
static bool GGPO_CALL BackendSave(unsigned char **buffer, int *len, int *checksum, int frame)
{
   static unsigned char state[4];
   *buffer = state;
   *len = (int)sizeof(state);
   *checksum = frame;
   return true;
}
static bool GGPO_CALL BackendLoad(unsigned char *, int) { return true; }
static bool GGPO_CALL BackendLog(char *, unsigned char *, int) { return true; }
static void GGPO_CALL BackendFree(void *) { }
static bool GGPO_CALL BackendAdvance(int) { return true; }
static bool GGPO_CALL BackendEvent(GGPOEvent *event)
{
   if (event->code == GGPO_EVENTCODE_DISCONNECTED_FROM_PEER) {
      ++g_disconnect_events;
   }
   return true;
}

// Reaches the protected disconnect path that PollNPlayers takes when a
// peer reports a lower last frame for a player already disconnected.
class TestBackend : public Peer2PeerBackend {
public:
   TestBackend(GGPOSessionCallbacks *cb, uint16 port)
      : Peer2PeerBackend(cb, "robustness", port, 2, 1) { }
   void Disconnect(int queue, int syncto) { DisconnectPlayerQueue(queue, syncto); }
   int LastFrame(int queue) { return _local_connect_status[queue].last_frame; }
};

// A running two-player session whose game state follows its inputs, for
// the cases that roll back (audit pass 5).
class RunningBackend;
static RunningBackend *g_running = 0;
static int g_running_state = 0;
static bool GGPO_CALL RunningSave(unsigned char **buffer, int *len, int *checksum, int)
{
   static int states[64];
   static int next = 0;
   int *slot = &states[next++ % 64];
   *slot = g_running_state;
   *buffer = (unsigned char *)slot;
   *len = (int)sizeof(*slot);
   *checksum = g_running_state;
   return true;
}
static bool GGPO_CALL RunningLoad(unsigned char *buffer, int)
{
   memcpy(&g_running_state, buffer, sizeof(g_running_state));
   return true;
}
static bool GGPO_CALL RunningAdvance(int);

class RunningBackend : public Peer2PeerBackend {
public:
   RunningBackend(GGPOSessionCallbacks *cb, uint16 port)
      : Peer2PeerBackend(cb, "robustness-running", port, 2, 1) { }
   void Run() { _synchronizing = false; }
   void Deliver(UdpProtocol::Event &e) { OnUdpProtocolPeerEvent(e, 1); }
   int Frame() { return _sync.GetFrameCount(); }
   void Step()
   {
      char inputs[2];
      int flags;
      SyncInput(inputs, (int)sizeof(inputs), &flags);
      g_running_state = g_running_state * 31 + inputs[0] * 3 + inputs[1] * 7;
      IncrementFrame();
   }
};
static bool GGPO_CALL RunningAdvance(int)
{
   g_running->Step();
   return true;
}

static void StartRunning(RunningBackend &backend, GGPOPlayerHandle *local, GGPOPlayerHandle *remote)
{
   GGPOPlayer player;
   memset(&player, 0, sizeof(player));
   player.size = sizeof(player);
   player.type = GGPO_PLAYERTYPE_LOCAL;
   player.player_num = 1;
   Check(backend.AddPlayer(&player, local) == GGPO_OK, "the running backend adds the local player");
   player.type = GGPO_PLAYERTYPE_REMOTE;
   player.player_num = 2;
   strcpy(player.u.remote.ip_address, "127.0.0.1");
   player.u.remote.port = (uint16)7101;
   Check(backend.AddPlayer(&player, remote) == GGPO_OK, "the running backend adds the remote player");
   backend.Run();
}

static GGPOSessionCallbacks RunningCallbacks()
{
   GGPOSessionCallbacks cb;
   memset(&cb, 0, sizeof(cb));
   cb.begin_game = BackendBegin;
   cb.save_game_state = RunningSave;
   cb.load_game_state = RunningLoad;
   cb.log_game_state = BackendLog;
   cb.free_buffer = BackendFree;
   cb.advance_frame = RunningAdvance;
   cb.on_event = BackendEvent;
   return cb;
}

// Reads the input a queue would predict for a frame: what the host's game
// ran with (audit pass 6).
class TestSync : public Sync {
public:
   TestSync(UdpMsg::connect_status *status) : Sync(status) { }
   char Predicted(int queue, int frame)
   {
      GameInput input;
      _input_queues[queue].GetInput(frame, &input);
      return (char)input.bits[0];
   }
};

// Fills the stack below the caller with a pattern, so a buffer the code
// under test leaves unset shows that pattern instead of chance zeros.
static void SmearStack()
{
   volatile unsigned char smear[4096];
   for (size_t i = 0; i < sizeof(smear); i++) {
      smear[i] = 0xA5;
   }
}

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

// FRAMES frames from START_FRAME; button 0 is on in odd frames, so every
// frame carries one entry.
static void BuildFrames(UdpMsg &msg, int start_frame, int frames)
{
   memset(&msg.u.input, 0, sizeof(msg.u.input));
   msg.hdr.magic = 0;
   msg.hdr.sequence_number = ++g_sequence;
   msg.u.input.start_frame = start_frame;
   msg.u.input.input_size = 1;
   msg.u.input.ack_frame = -1;
   for (int i = 0; i < UDP_MSG_MAX_PLAYERS; i++) {
      msg.u.input.peer_connect_status[i].last_frame = -1;
   }
   int offset = 0;
   uint8 *bits = msg.u.input.bits;
   for (int f = start_frame; f < start_frame + frames; f++) {
      BitVector_SetBit(bits, &offset);
      ((f & 1) ? BitVector_SetBit : BitVector_ClearBit)(bits, &offset);
      BitVector_WriteNibblet(bits, 0, &offset);
      BitVector_ClearBit(bits, &offset);
   }
   msg.u.input.num_bits = (uint16)offset;
}

static void Deliver(TestProtocol &endpoint, UdpMsg &msg)
{
   endpoint.OnMsg(&msg, msg.PacketSize());
}

static const char *const kSections[] = {
   "input", "queue", "wrap", "notify", "status", "first-frame", "size",
   "syncing", "flood", "sender", "goodbye-syncing", "disconnect-once",
   "goodbye-magic", "disconnect-rollback", "local-input-handle", "spectator-gap"
};

// An optional argument runs one section, so each fix can be checked on its
// own against the older code, which exits on its first assertion.  An
// unknown name fails instead of running nothing.
int main(int argc, char **argv)
{
   const char *only = argc > 1 ? argv[1] : NULL;
   if (only) {
      bool known = false;
      for (size_t i = 0; i < sizeof(kSections) / sizeof(kSections[0]); i++) {
         known = known || !strcmp(only, kSections[i]);
      }
      if (!known) {
         fprintf(stderr, "robustness contract: unknown section %s\n", only);
         return 2;
      }
   }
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
      Check(CountEvents(receiver, UdpProtocol::Event::Input) == 1,
            "a connected status that goes backwards still delivers the packet's frame");
      Check(receiver.PeerLastFrame(0) == 10, "the backwards status changed nothing");
      Check(receiver.LastReceivedFrame() == 2, "the backwards packet's frame was used");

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


   // --- Connect status from a peer that disconnected a player --------------
   // A peer that disconnects player 3 may lower its last frame to where it
   // stopped (DisconnectPlayerQueue).  #81 dropped every such packet, so a
   // 3-4 player game lost that peer's input.
   if (!only || !strcmp(only, "status")) {
      TestProtocol receiver;
      receiver.Init(&udp, poll, 0, address, 7005, status);
      receiver.ForceRunning();
      UdpMsg msg(UdpMsg::Input);

      BuildInput(msg, 0, 1, 3);
      msg.u.input.peer_connect_status[2].last_frame = 20;
      Deliver(receiver, msg);
      Check(CountEvents(receiver, UdpProtocol::Event::Input) == 1,
            "frame 0 arrives with player 3 connected at frame 20");
      BuildInput(msg, 1, 1, 3);
      msg.u.input.peer_connect_status[2].disconnected = 1;
      msg.u.input.peer_connect_status[2].last_frame = 15;
      Deliver(receiver, msg);
      Check(CountEvents(receiver, UdpProtocol::Event::Input) == 1,
            "a peer that disconnected player 3 at a lower frame still delivers input");
      Check(receiver.PeerDisconnected(2), "player 3 is marked disconnected");
      Check(receiver.PeerLastFrame(2) == 15,
            "player 3's last frame is the peer's lowered frame");
      BuildInput(msg, 2, 1, 3);
      msg.u.input.peer_connect_status[2].last_frame = 25;   // a late, older packet
      Deliver(receiver, msg);
      Check(receiver.PeerDisconnected(2) && receiver.PeerLastFrame(2) == 15,
            "a later connected report does not undo the disconnect");
      BuildInput(msg, 3, 1, 3);
      msg.u.input.peer_connect_status[2].disconnected = 1;
      msg.u.input.peer_connect_status[2].last_frame = 18;
      Deliver(receiver, msg);
      Check(receiver.PeerLastFrame(2) == 15,
            "a disconnected player keeps the lowest frame reported");
      Check(receiver.LastReceivedFrame() == 3, "every status packet's frame was used");
   }

   // --- The first frame a peer sends ----------------------------------------
   // A peer's first input frame is its frame delay; 1.0.0 took any start
   // frame, which failed an assertion in the input queue or, for 0xFFFFFFFF,
   // indexed a spectator's buffer at -1.
   if (!only || !strcmp(only, "first-frame")) {
      TestProtocol receiver;
      receiver.Init(&udp, poll, 0, address, 7006, status);
      receiver.ForceRunning();
      UdpMsg msg(UdpMsg::Input);

      BuildInput(msg, 200, 1, 3);
      Deliver(receiver, msg);
      Check(CountEvents(receiver, UdpProtocol::Event::Input) == 0,
            "a first frame of 200 is dropped");
      BuildInput(msg, 0, 1, 3);
      msg.u.input.start_frame = 0xFFFFFFFFu;
      Deliver(receiver, msg);
      Check(CountEvents(receiver, UdpProtocol::Event::Input) == 0,
            "a first frame of 0xFFFFFFFF is dropped");
      BuildInput(msg, GGPO_MAX_FRAME_DELAY + 1, 1, 3);
      Deliver(receiver, msg);
      Check(CountEvents(receiver, UdpProtocol::Event::Input) == 0,
            "a first frame past GGPO_MAX_FRAME_DELAY is dropped");
      Check(receiver.LastReceivedFrame() == -1, "no dropped first frame moved the frame");
      BuildInput(msg, GGPO_MAX_FRAME_DELAY, 1, 3);
      Deliver(receiver, msg);
      Check(CountEvents(receiver, UdpProtocol::Event::Input) == 1,
            "a first frame of GGPO_MAX_FRAME_DELAY is delivered");
      Check(receiver.LastReceivedFrame() == GGPO_MAX_FRAME_DELAY,
            "the frame moved to GGPO_MAX_FRAME_DELAY");
   }

   // --- The backend's input size ---------------------------------------------
   // 1.0.0 delivered input of any size; the backend's own size check came
   // after the endpoint had moved past the frame, so the next one failed
   // the backend's frame sequence assertion.
   if (!only || !strcmp(only, "size")) {
      TestProtocol receiver;
      receiver.Init(&udp, poll, 0, address, 7007, status);
      receiver.SetInputSize(2);
      receiver.ForceRunning();
      UdpMsg msg(UdpMsg::Input);

      BuildInput(msg, 0, 1, 3);
      Deliver(receiver, msg);
      Check(CountEvents(receiver, UdpProtocol::Event::Input) == 0,
            "input of another size than the backend's is dropped");
      Check(receiver.LastReceivedFrame() == -1, "the wrong-size packet did not move the frame");
      BuildInput(msg, 0, 2, 12);
      Deliver(receiver, msg);
      Check(CountEvents(receiver, UdpProtocol::Event::Input) == 1,
            "input of the backend's size is delivered");
   }

   // --- Input before the endpoint synchronizes -------------------------------
   // Nothing is acked yet, so the peer resends it; 1.0.0 handed it to a
   // backend that had not started.
   if (!only || !strcmp(only, "syncing")) {
      TestProtocol receiver;
      receiver.Init(&udp, poll, 0, address, 7008, status);
      UdpMsg msg(UdpMsg::Input);

      BuildInput(msg, 0, 1, 3);
      Deliver(receiver, msg);
      Check(CountEvents(receiver, UdpProtocol::Event::Input) == 0,
            "input received while synchronizing is dropped");
      Check(receiver.LastReceivedFrame() == -1, "input while synchronizing did not move the frame");
      receiver.ForceRunning();
      Deliver(receiver, msg);
      Check(CountEvents(receiver, UdpProtocol::Event::Input) == 1,
            "the resent input is delivered once running");
   }

   // --- More new frames than the event queue holds ---------------------------
   // 1.0.0 queued one event per frame and failed the ring buffer's assertion
   // at the 64th.  Now decoding stops short and the resend brings the rest.
   if (!only || !strcmp(only, "flood")) {
      TestProtocol receiver;
      receiver.Init(&udp, poll, 0, address, 7009, status);
      receiver.ForceRunning();
      UdpMsg msg(UdpMsg::Input);
      const int frames = 70;

      BuildFrames(msg, 0, frames);
      Deliver(receiver, msg);
      int first = CountEvents(receiver, UdpProtocol::Event::Input);
      Check(first > 0 && first < receiver.EventCapacity(),
            "one packet queues fewer events than the queue holds");
      Check(receiver.LastReceivedFrame() == first - 1,
            "the frame stops at the last queued event, so the ack asks for the rest");
      Deliver(receiver, msg);   // the peer resends from the unacked frame
      int second = CountEvents(receiver, UdpProtocol::Event::Input);
      Check(first + second == frames, "the resend delivers the remaining frames");
      Check(receiver.LastReceivedFrame() == frames - 1, "every frame arrived once");
   }

   // --- A sender whose noisy frames do not fit one packet --------------------
   // Each 18-byte frame that flips every bit costs 1441 bits; 1.0.0 put every
   // pending frame in one packet and failed ASSERT(offset < MAX_COMPRESSED_BITS)
   // at the third.  Now a packet carries what fits and the rest waits.
   if (!only || !strcmp(only, "sender")) {
      // The fake platform logs only the first 32 datagrams: start a new log.
      Check(ggpo_test::AssertFailureCount() == 0, "no assertion before the sender case");
      ggpo_test::ResetFakePlatform();
      TestProtocol sender;
      sender.Init(&udp, poll, 1, address, 7010, status);
      sender.ForceRunning();
      const int size = GAMEINPUT_MAX_BYTES * GAMEINPUT_MAX_PLAYERS;
      char noisy[GAMEINPUT_MAX_BYTES * GAMEINPUT_MAX_PLAYERS];
      GameInput input;
      int before = ggpo_test::SentPacketCount();
      for (int f = 0; f < 6; f++) {
         memset(noisy, (f & 1) ? 0xFF : 0x00, sizeof(noisy));
         if (f == 0) {
            memset(noisy, 0xFF, sizeof(noisy));
         }
         input.init(f, noisy, size);
         sender.SendInput(input);
      }
      Check(sender.PendingOutput() == 6, "all six frames wait for an ack");
      Check(ggpo_test::SentPacketCount() > before, "the sender sent packets");

      // The last packet sent decodes on a receiver as consecutive frames from 0.
      static UdpMsg copy(UdpMsg::Invalid);
      int len = ggpo_test::SentPacket(ggpo_test::SentPacketCount() - 1, &copy, sizeof(copy));
      UdpMsg *sent = &copy;
      Check(len > 0 && sent->hdr.type == UdpMsg::Input, "the last packet is an Input");
      Check(sent->u.input.start_frame == 0, "it starts at the first unacked frame");
      Check(sent->u.input.num_bits < MAX_COMPRESSED_BITS, "its bits fit MAX_COMPRESSED_BITS");
      TestProtocol receiver;
      receiver.Init(&udp, poll, 0, address, 7011, status);
      receiver.ForceRunning();
      sent->hdr.magic = 0;
      Deliver(receiver, *sent);
      int got = CountEvents(receiver, UdpProtocol::Event::Input);
      Check(got >= 2 && got < 6, "it carries some of the frames, not all six");
      Check(receiver.LastReceivedFrame() == got - 1, "the carried frames are consecutive");
   }

   // --- A goodbye while synchronizing ---------------------------------------
   // A peer that closes as the handshake ends says goodbye in an Input
   // message. 1.0.0 dropped it with the input, and a synchronizing endpoint
   // has no timeout, so nothing ever ended it.
   if (!only || !strcmp(only, "goodbye-syncing")) {
      TestProtocol receiver;
      receiver.Init(&udp, poll, 0, address, 7012, status);
      UdpMsg msg(UdpMsg::Input);

      BuildInput(msg, 0, 1, 3);
      msg.u.input.disconnect_requested = 1;
      Deliver(receiver, msg);
      int inputs = 0, disconnects = 0;
      UdpProtocol::Event e;
      while (receiver.GetEvent(e)) {
         inputs += e.type == UdpProtocol::Event::Input;
         disconnects += e.type == UdpProtocol::Event::Disconnected;
      }
      Check(disconnects == 1, "a goodbye while synchronizing disconnects the endpoint");
      Check(inputs == 0, "the goodbye's input is still dropped");
      Check(receiver.LastReceivedFrame() == -1, "the goodbye did not move the frame");
      msg.hdr.sequence_number = ++g_sequence;
      Deliver(receiver, msg);
      Check(CountEvents(receiver, UdpProtocol::Event::Disconnected) == 0,
            "a resent goodbye is not reported again");
   }

   // --- One disconnect event per player --------------------------------------
   // A peer may later report a lower last frame for a player already
   // disconnected; the backend re-simulates from there. 1.0.0 also sent
   // DISCONNECTED_FROM_PEER again for the same player.
   if (!only || !strcmp(only, "disconnect-once")) {
      GGPOSessionCallbacks cb;
      memset(&cb, 0, sizeof(cb));
      cb.begin_game = BackendBegin;
      cb.save_game_state = BackendSave;
      cb.load_game_state = BackendLoad;
      cb.log_game_state = BackendLog;
      cb.free_buffer = BackendFree;
      cb.advance_frame = BackendAdvance;
      cb.on_event = BackendEvent;
      TestBackend backend(&cb, 7013);
      GGPOPlayer player;
      GGPOPlayerHandle handle;
      memset(&player, 0, sizeof(player));
      player.size = sizeof(player);
      player.type = GGPO_PLAYERTYPE_LOCAL;
      player.player_num = 1;
      Check(backend.AddPlayer(&player, &handle) == GGPO_OK, "the backend adds the local player");
      player.type = GGPO_PLAYERTYPE_REMOTE;
      player.player_num = 2;
      strcpy(player.u.remote.ip_address, "127.0.0.1");
      player.u.remote.port = 7014;
      Check(backend.AddPlayer(&player, &handle) == GGPO_OK, "the backend adds the remote player");

      g_disconnect_events = 0;
      backend.Disconnect(1, 10);
      Check(g_disconnect_events == 1, "the first disconnect report sends the event");
      backend.Disconnect(1, 5);
      Check(g_disconnect_events == 1, "a second, lower report does not send it again");
      Check(backend.LastFrame(1) == 5, "the second report still lowers the last frame");
   }

   // --- A goodbye while synchronizing, with a real magic number ------------
   // Audit pass 5: the pass-4 case above sends magic 0, which is also what a
   // synchronizing endpoint expects, but a real peer's magic is never 0. The
   // endpoint learns the peer's magic from a SyncReply that answers its own
   // request, and accepts that peer's goodbye with it.
   if (!only || !strcmp(only, "goodbye-magic")) {
      TestProtocol receiver;
      receiver.Init(&udp, poll, 0, address, 7015, status);
      receiver.Synchronize();
      UdpMsg reply(UdpMsg::SyncReply);
      reply.hdr.magic = 0x5150;
      reply.hdr.sequence_number = ++g_sequence;
      reply.u.sync_reply.random_reply = receiver.SyncRandom();
      Deliver(receiver, reply);
      Check(CountEvents(receiver, UdpProtocol::Event::Disconnected) == 0,
            "a SyncReply alone does not disconnect");

      UdpMsg msg(UdpMsg::Input);
      BuildInput(msg, 0, 1, 3);
      msg.hdr.magic = 0x7777;
      msg.u.input.disconnect_requested = 1;
      Deliver(receiver, msg);
      Check(CountEvents(receiver, UdpProtocol::Event::Disconnected) == 0,
            "a goodbye with another endpoint's magic is still rejected");

      BuildInput(msg, 0, 1, 3);
      msg.hdr.magic = 0x5150;
      msg.u.input.disconnect_requested = 1;
      Deliver(receiver, msg);
      int inputs = 0, disconnects = 0;
      UdpProtocol::Event e;
      while (receiver.GetEvent(e)) {
         inputs += e.type == UdpProtocol::Event::Input;
         disconnects += e.type == UdpProtocol::Event::Disconnected;
      }
      Check(disconnects == 1, "the peer's goodbye while synchronizing disconnects the endpoint");
      Check(inputs == 0, "the peer's goodbye input is still dropped");
   }

   // --- A disconnect after an earlier misprediction --------------------------
   // Audit pass 5: a peer's last inputs and its goodbye are handled in one
   // poll. The inputs mark frame 2 wrong; the disconnect re-simulated from
   // the peer's last frame (5) and failed an assertion in InputQueue.
   if (!only || !strcmp(only, "disconnect-rollback")) {
      GGPOSessionCallbacks cb = RunningCallbacks();
      // On the heap: a backend is about 600 KB, and MSVC Debug gives each
      // block's locals in main their own stack space (1 MB by default).
      RunningBackend *backend = new RunningBackend(&cb, 7016);
      g_running = backend;
      g_running_state = 0;
      GGPOPlayerHandle local, remote;
      StartRunning(*backend, &local, &remote);
      char zero = 0;
      for (int f = 0; f < 7; f++) {
         Check(backend->AddLocalInput(local, &zero, 1) == GGPO_OK, "local input is added");
         backend->Step();
      }
      // Frames 0 and 1 match the prediction (0); frames 2 to 5 press.
      for (int f = 0; f <= 5; f++) {
         UdpProtocol::Event e(UdpProtocol::Event::Input);
         char value = f >= 2 ? 1 : 0;
         e.u.input.input.init(f, &value, 1);
         backend->Deliver(e);
      }
      int before = ggpo_test::AssertFailureCount();
      UdpProtocol::Event goodbye(UdpProtocol::Event::Disconnected);
      backend->Deliver(goodbye);
      Check(ggpo_test::AssertFailureCount() == before,
            "the disconnect re-simulates without an assertion");
      Check(backend->Frame() == 7, "the session is back at its frame after the rollback");

      // The same frames replayed from scratch give the state the rollback
      // must reach: the peer pressed in frames 2 to 5 and is gone at 6.
      int expected = 0;
      for (int f = 0; f < 7; f++) {
         int pressed = f >= 2 && f <= 5 ? 1 : 0;
         expected = expected * 31 + 0 * 3 + pressed * 7;
      }
      Check(g_running_state == expected, "the rollback replays the peer's real inputs");
      g_running = 0;
      delete backend;
   }

   // --- Local input for a remote player's handle -----------------------------
   // Audit pass 5: 1.0.0 (and 1.1.0 before this pass) took the input,
   // returned GGPO_OK, and failed an assertion when that peer's own input
   // for the frame arrived.
   if (!only || !strcmp(only, "local-input-handle")) {
      GGPOSessionCallbacks cb = RunningCallbacks();
      // On the heap: a backend is about 600 KB, and MSVC Debug gives each
      // block's locals in main their own stack space (1 MB by default).
      RunningBackend *backend = new RunningBackend(&cb, 7017);
      g_running = backend;
      g_running_state = 0;
      GGPOPlayerHandle local, remote;
      StartRunning(*backend, &local, &remote);
      char zero = 0;
      Check(backend->AddLocalInput(remote, &zero, 1) == GGPO_ERRORCODE_INVALID_PLAYER_HANDLE,
            "local input for the remote player's handle is refused");
      Check(backend->AddLocalInput(local, &zero, 1) == GGPO_OK, "local input still works");
      backend->Step();
      int before = ggpo_test::AssertFailureCount();
      UdpProtocol::Event e(UdpProtocol::Event::Input);
      e.u.input.input.init(0, &zero, 1);
      backend->Deliver(e);
      Check(ggpo_test::AssertFailureCount() == before,
            "the peer's own input for that frame is taken without an assertion");
      g_running = 0;
      delete backend;
   }

   // --- Spectator input for frames a peer never sent -------------------------
   // Audit pass 5: when the local player leaves, every peer's last frame
   // becomes the current frame, past the input that peer sent. The frames
   // in between went to spectators as uninitialized bytes. Audit pass 6:
   // pass 5 sent zeros, but the host's game ran those frames on its
   // prediction, the peer's last input; spectators now get that input
   // (zeros only for a peer that sent nothing), so they stay with the host.
   if (!only || !strcmp(only, "spectator-gap")) {
      UdpMsg::connect_status sync_status[UDP_MSG_MAX_PLAYERS];
      memset(sync_status, 0, sizeof(sync_status));
      for (int i = 0; i < UDP_MSG_MAX_PLAYERS; i++) {
         sync_status[i].last_frame = -1;
      }
      TestSync sync(sync_status);
      Sync::Config config;
      memset(&config, 0, sizeof(config));
      config.callbacks = RunningCallbacks();
      config.num_prediction_frames = 8;
      config.num_players = 3;
      config.input_size = 1;
      sync.Init(config);
      char pressed = 1;
      for (int f = 0; f <= 3; f++) {
         GameInput input;
         input.init(f, &pressed, 1);
         sync.AddRemoteInput(0, input);
      }
      GameInput first;
      first.init(0, &pressed, 1);
      sync.AddRemoteInput(1, first);
      // The local player left at frame 3; player 2 sent frame 0 only and
      // player 3 sent nothing.
      for (int i = 1; i <= 2; i++) {
         sync_status[i].disconnected = 1;
         sync_status[i].last_frame = 3;
      }
      char out[3] = { 0x5A, 0x5A, 0x5A };
      SmearStack();
      int flags = sync.GetConfirmedInputs(out, (int)sizeof(out), 2);
      Check(flags == 0, "frame 2 is not past player 2's last frame");
      Check(out[0] == 1, "player 1's frame 2 input is sent");
      Check(out[1] == 1, "player 2's missing frame 2 input is its last input");
      Check(out[2] == 0, "player 3, who sent nothing, gets zeros");
      Check(out[1] == sync.Predicted(1, 2) && out[2] == sync.Predicted(2, 2),
            "spectators get the input the host's game ran with");
   }

   Check(ggpo_test::AssertFailureCount() == 0, "no assertion");
   if (failures == 0) {
      printf("robustness contract: pass\n");
   }
   return failures == 0 ? 0 : 1;
}
