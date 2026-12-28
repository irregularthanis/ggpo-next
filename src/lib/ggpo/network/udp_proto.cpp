/* -----------------------------------------------------------------------
 * GGPO.net (http://ggpo.net)  -  Copyright 2009 GroundStorm Studios, LLC.
 *
 * Use of this software is governed by the MIT license that can be found
 * in the LICENSE file.
 */

#include "types.h"
#include "udp_proto.h"
#include "bitvector.h"

static const int UDP_HEADER_SIZE = 28;     /* Size of IP + UDP headers */
static const int NUM_SYNC_PACKETS = 5;
static const int SYNC_RETRY_INTERVAL = 2000;
static const int SYNC_FIRST_RETRY_INTERVAL = 500;
static const int RUNNING_RETRY_INTERVAL = 200;
static const int KEEP_ALIVE_INTERVAL    = 200;
static const int QUALITY_REPORT_INTERVAL = 1000;
static const int NETWORK_STATS_INTERVAL  = 1000;
static const int UDP_SHUTDOWN_TIMER = 5000;
static const int MAX_SEQ_DISTANCE = (1 << 15);

/*
 * GGPO's own random source for the magic number and the sync handshake.
 * 1.0.0 used rand(), which only the Windows DLL seeded, so every other build
 * started each process with the same values and a stale packet from an
 * earlier session on the same ports could pass the magic-number check. Seeded
 * once per process from the clock, the process ID and an address (ASLR);
 * xorshift32. It leaves the game's rand() alone.
 */
static uint32
ProtocolRandom()
{
   static uint32 state = 0;
   if (state == 0) {
      state = ggpo_platform::MonotonicTimeMs() ^
              (ggpo_platform::ProcessId() * 2654435761u) ^
              (uint32)(size_t)&state;
      if (state == 0) {
         state = 0x9E3779B9u;
      }
   }
   state ^= state << 13;
   state ^= state >> 17;
   state ^= state << 5;
   return state;
}

/*
 * Walks an Input message's bit stream without using it, so a corrupt or
 * crafted packet is dropped before it touches any state (since 1.1.0; 1.0.0
 * wrote past GameInput::bits or failed an assertion). Mirrors the decoding
 * loop in OnInput: per frame, (1, on, 8-bit button) entries end with a 0.
 * expected_size is the input size the backend uses for this endpoint (0 while
 * unknown).  A peer's first input frame is its frame delay, so the first
 * packet must start between 0 and GGPO_MAX_FRAME_DELAY (since 1.1.0; 1.0.0
 * failed an assertion in the input queue, or indexed a spectator's buffer
 * with a negative frame).
 */
static bool
InputBitsAreValid(UdpMsg *msg, int last_received_frame, int expected_size)
{
   const int size = msg->u.input.input_size;
   if (size < 1 || size > GAMEINPUT_MAX_BYTES * GAMEINPUT_MAX_PLAYERS) {
      return false;
   }
   if (expected_size > 0 && size != expected_size) {
      return false;
   }
   if (last_received_frame >= 0) {
      if (msg->u.input.start_frame > (uint32)(last_received_frame + 1)) {
         return false;
      }
   } else if (msg->u.input.start_frame > (uint32)GGPO_MAX_FRAME_DELAY) {
      return false;
   }
   uint8 *bits = (uint8 *)msg->u.input.bits;
   const int num_bits = msg->u.input.num_bits;
   int offset = 0;
   while (offset < num_bits) {
      for (;;) {
         if (offset >= num_bits) {
            return false;
         }
         if (!BitVector_ReadBit(bits, &offset)) {
            break;
         }
         if (offset + 1 + BITVECTOR_NIBBLE_SIZE > num_bits) {
            return false;
         }
         BitVector_ReadBit(bits, &offset);
         if (BitVector_ReadNibblet(bits, &offset) >= size * 8) {
            return false;
         }
      }
   }
   return true;
}

UdpProtocol::UdpProtocol() :
   _udp(NULL),
   _magic_number(0),
   _queue(-1),
   _expected_input_size(0),
   _remote_magic_number(0),
   _syncing_remote_magic(0),
   _connected(false),
   _send_latency(0),
   _oop_percent(0),
   _round_trip_time(0),
   _packets_sent(0),
   _bytes_sent(0),
   _kbps_sent(0),
   _stats_start_time(0),
   _local_connect_status(NULL),
   _current_state(Syncing),
   _local_frame_advantage(0),
   _remote_frame_advantage(0),
   _last_send_time(0),
   _last_recv_time(0),
   _shutdown_timeout(0),
   _disconnect_event_sent(0),
   _disconnect_timeout(0),
   _disconnect_notify_start(0),
   _disconnect_notify_sent(false),
   _next_send_seq(0),
   _next_recv_seq(0),
   _app_messages_enabled(false)
{
   _last_sent_input.init(-1, NULL, 1);
   _last_received_input.init(-1, NULL, 1);
   _last_acked_input.init(-1, NULL, 1);

   memset(&_state, 0, sizeof _state);
   memset(_peer_connect_status, 0, sizeof(_peer_connect_status));
   for (int i = 0; i < ARRAY_SIZE(_peer_connect_status); i++) {
      _peer_connect_status[i].last_frame = -1;
   }
   memset(&_peer_addr, 0, sizeof _peer_addr);
   _oo_packet.msg = NULL;

   _send_latency = ggpo_platform::GetConfigInt("ggpo.network.delay", 0);
   _oop_percent = ggpo_platform::GetConfigInt("ggpo.oop.percent", 0);
}

UdpProtocol::~UdpProtocol()
{
   ClearSendQueue();
   // A packet held back by the out-of-order test knob (since 1.1.0 freed
   // here instead of leaking).
   delete _oo_packet.msg;
   _oo_packet.msg = NULL;
}

void
UdpProtocol::Init(Udp *udp,
                  Poll &poll,
                  int queue,
                  char *ip,
                  uint16 port,
                  UdpMsg::connect_status *status)
{  
   _udp = udp;
   _queue = queue;
   _local_connect_status = status;

   ASSERT(ggpo_platform::ParseUdpEndpoint(ip, port, &_peer_addr));

   do {
      _magic_number = (uint16)ProtocolRandom();
   } while (_magic_number == 0);
   poll.RegisterLoop(this);
}

void
UdpProtocol::SendInput(GameInput &input)
{
   if (_udp) {
      if (_current_state == Running) {
         /*
          * Check to see if this is a good time to adjust for the rift...
          */
         _timesync.advance_frame(input, _local_frame_advantage, _remote_frame_advantage);

         /*
          * Save this input packet until the peer acknowledges it. The queue
          * holds a raise to GGPO_MAX_FRAME_DELAY plus prediction and lag, so
          * players do not fill it; a spectator that stops acknowledging can:
          * since 1.1.0 an endpoint whose queue is full is disconnected
          * instead of failing an assertion.
          */
         if (_pending_output.size() >= _pending_output.capacity() - 1) {
            if (!_disconnect_event_sent) {
               Log("Endpoint has not acknowledged %d frames.  Disconnecting.\n",
                   _pending_output.size());
               QueueEvent(Event(Event::Disconnected));
               _disconnect_event_sent = true;
            }
            return;
         }
         _pending_output.push(input);
      }
      SendPendingOutput();
   }  
}

void
UdpProtocol::SendPendingOutput()
{
   UdpMsg *msg = new UdpMsg(UdpMsg::Input);
   int i, j, offset = 0;
   uint8 *bits;
   GameInput last;

   if (_pending_output.size()) {
      last = _last_acked_input;
      bits = msg->u.input.bits;

      msg->u.input.start_frame = _pending_output.front().frame;
      msg->u.input.input_size = (uint8)_pending_output.front().size;

      ASSERT(last.frame == -1 || last.frame + 1 == msg->u.input.start_frame);
      for (j = 0; j < _pending_output.size(); j++) {
         GameInput &current = _pending_output.item(j);
         /*
          * A frame costs at most (2 + nibble) bits per input bit, plus its
          * end marker.  Since 1.1.0 frames that might not fit wait for a
          * later packet (the peer acks what it got); 1.0.0 failed the
          * assertion below once enough noisy frames were pending.
          */
         if (j > 0 && offset + current.size * 8 * (2 + BITVECTOR_NIBBLE_SIZE) + 1 >= MAX_COMPRESSED_BITS) {
            break;
         }
         if (memcmp(current.bits, last.bits, current.size) != 0) {
            ASSERT((GAMEINPUT_MAX_BYTES * GAMEINPUT_MAX_PLAYERS * 8) < (1 << BITVECTOR_NIBBLE_SIZE));
            for (i = 0; i < current.size * 8; i++) {
               ASSERT(i < (1 << BITVECTOR_NIBBLE_SIZE));
               if (current.value(i) != last.value(i)) {
                  BitVector_SetBit(msg->u.input.bits, &offset);
                  (current.value(i) ? BitVector_SetBit : BitVector_ClearBit)(bits, &offset);
                  BitVector_WriteNibblet(bits, i, &offset);
               }
            }
         }
         BitVector_ClearBit(msg->u.input.bits, &offset);
         last = _last_sent_input = current;
      }
   } else {
      msg->u.input.start_frame = 0;
      msg->u.input.input_size = 0;
   }
   msg->u.input.ack_frame = _last_received_input.frame;
   msg->u.input.num_bits = (uint16)offset;

   msg->u.input.disconnect_requested = _current_state == Disconnected;
   if (_local_connect_status) {
      memcpy(msg->u.input.peer_connect_status, _local_connect_status, sizeof(UdpMsg::connect_status) * UDP_MSG_MAX_PLAYERS);
   } else {
      memset(msg->u.input.peer_connect_status, 0, sizeof(UdpMsg::connect_status) * UDP_MSG_MAX_PLAYERS);
   }

   ASSERT(offset < MAX_COMPRESSED_BITS);

   SendMsg(msg);
}

void
UdpProtocol::SendInputAck()
{
   UdpMsg *msg = new UdpMsg(UdpMsg::InputAck);
   msg->u.input_ack.ack_frame = _last_received_input.frame;
   SendMsg(msg);
}

bool
UdpProtocol::GetEvent(UdpProtocol::Event &e)
{
   if (_event_queue.size() == 0) {
      return false;
   }
   e = _event_queue.front();
   _event_queue.pop();
   return true;
}


bool
UdpProtocol::OnLoopPoll(void *cookie)
{
   if (!_udp) {
      return true;
   }

   // Elapsed times, not deadlines: "now - then > interval" stays right when
   // the 32-bit millisecond clock wraps (every 49.7 days of uptime on
   // Windows); "then + interval < now" does not (since 1.1.0).
   unsigned int now = ggpo_platform::MonotonicTimeMs();
   unsigned int next_interval;

   PumpSendQueue();
   switch (_current_state) {
   case Syncing:
      next_interval = (_state.sync.roundtrips_remaining == NUM_SYNC_PACKETS) ? SYNC_FIRST_RETRY_INTERVAL : SYNC_RETRY_INTERVAL;
      if (_last_send_time && now - _last_send_time > next_interval) {
         Log("No luck syncing after %d ms... Re-queueing sync packet.\n", next_interval);
         SendSyncRequest();
      }
      break;

   case Running:
      // xxx: rig all this up with a timer wrapper
      if (!_state.running.last_input_packet_recv_time || now - _state.running.last_input_packet_recv_time > RUNNING_RETRY_INTERVAL) {
         Log("Haven't exchanged packets in a while (last received:%d  last sent:%d).  Resending.\n", _last_received_input.frame, _last_sent_input.frame);
         SendPendingOutput();
         _state.running.last_input_packet_recv_time = now;
      }

      if (!_state.running.last_quality_report_time || now - _state.running.last_quality_report_time > QUALITY_REPORT_INTERVAL) {
         UdpMsg *msg = new UdpMsg(UdpMsg::QualityReport);
         msg->u.quality_report.ping = ggpo_platform::MonotonicTimeMs();
         msg->u.quality_report.frame_advantage = (uint8)_local_frame_advantage;
         SendMsg(msg);
         _state.running.last_quality_report_time = now;
      }

      if (!_state.running.last_network_stats_interval || now - _state.running.last_network_stats_interval > NETWORK_STATS_INTERVAL) {
         UpdateNetworkStats();
         _state.running.last_network_stats_interval =  now;
      }

      if (_last_send_time && now - _last_send_time > KEEP_ALIVE_INTERVAL) {
         Log("Sending keep alive packet\n");
         SendMsg(new UdpMsg(UdpMsg::KeepAlive));
      }

      // A notify start at or past the timeout would announce a negative
      // countdown; the disconnect comes alone instead (since 1.1.0).
      if (_disconnect_timeout && _disconnect_notify_start &&
         _disconnect_notify_start < _disconnect_timeout &&
         !_disconnect_notify_sent && (now - _last_recv_time > (unsigned int)_disconnect_notify_start)) {
         Log("Endpoint has stopped receiving packets for %d ms.  Sending notification.\n", _disconnect_notify_start);
         Event e(Event::NetworkInterrupted);
         e.u.network_interrupted.disconnect_timeout = _disconnect_timeout - _disconnect_notify_start;
         QueueEvent(e);
         _disconnect_notify_sent = true;
      }

      if (_disconnect_timeout && (now - _last_recv_time > (unsigned int)_disconnect_timeout)) {
         if (!_disconnect_event_sent) {
            Log("Endpoint has stopped receiving packets for %d ms.  Disconnecting.\n", _disconnect_timeout);
            QueueEvent(Event(Event::Disconnected));
            _disconnect_event_sent = true;
         }
      }
      break;

   case Disconnected:
      if ((int)(now - _shutdown_timeout) > 0) {
         Log("Shutting down udp connection.\n");
         _udp = NULL;
         _shutdown_timeout = 0;
      }

   }


   return true;
}

void
UdpProtocol::Disconnect()
{
   _current_state = Disconnected;
   _shutdown_timeout = ggpo_platform::MonotonicTimeMs() + UDP_SHUTDOWN_TIMER;
}

// Tell a running peer that this side is leaving, so it reports the
// disconnect at once instead of after the disconnect timeout. Every GGPO peer
// already honors the disconnect_requested bit of an Input message. Three
// copies, each with its own sequence number, so one lost datagram does not
// bring the wait back. Same bytes as Frame Perfect's patch 5.
void
UdpProtocol::SayGoodbye()
{
   if (!_udp || _current_state != Running) {
      return;
   }
   _current_state = Disconnected;
   for (int i = 0; i < 3; i++) {
      SendPendingOutput();
   }
}

void
UdpProtocol::EnableAppMessages(bool enabled)
{
   _app_messages_enabled = enabled;
   if (!enabled) {
      while (!_app_messages.empty()) {
         _app_messages.pop();
      }
   }
}

// Sequenced like every other message, but neither acknowledged nor
// retransmitted: the game owns delivery, as on any UDP side channel.
bool
UdpProtocol::SendAppMessage(int channel, int tag, const void *data, int len)
{
   if (!_udp || !_app_messages_enabled || _current_state != Running ||
       len < 0 || len > UdpMsg::MAX_APP_MESSAGE_BYTES) {
      return false;
   }
   UdpMsg *msg = new UdpMsg(UdpMsg::AppMessage);
   msg->u.app_message.channel = (uint8)channel;
   msg->u.app_message.tag = (uint16)tag;
   msg->u.app_message.len = (uint16)len;
   if (len > 0) {
      memcpy(msg->u.app_message.data, data, len);
   }
   SendMsg(msg);
   return true;
}

bool
UdpProtocol::PollAppMessage(AppMessage *message)
{
   if (_app_messages.empty()) {
      return false;
   }
   *message = _app_messages.front();
   _app_messages.pop();
   return true;
}

// A valid packet from the peer either way (it keeps the connection alive),
// but only queued when the game enabled messages for this player.
bool
UdpProtocol::OnAppMessage(UdpMsg *msg, int len)
{
   if (!_app_messages_enabled) {
      Log("dropping app message: not enabled for this peer.\n");
      return true;
   }
   if (_app_messages.size() >= APP_MESSAGE_QUEUE) {
      Log("app message queue full; dropping the oldest.\n");
      _app_messages.pop();
   }
   AppMessage message;
   message.channel = msg->u.app_message.channel;
   message.tag = msg->u.app_message.tag;
   message.len = msg->u.app_message.len;
   memcpy(message.data, msg->u.app_message.data, message.len);
   _app_messages.push(message);
   return true;
}

void
UdpProtocol::SendSyncRequest()
{
   _state.sync.random = ProtocolRandom() & 0xFFFF;
   UdpMsg *msg = new UdpMsg(UdpMsg::SyncRequest);
   msg->u.sync_request.random_request = _state.sync.random;
   SendMsg(msg);
}

void
UdpProtocol::SendMsg(UdpMsg *msg)
{
   LogMsg("send", msg);

   _packets_sent++;
   _last_send_time = ggpo_platform::MonotonicTimeMs();
   _bytes_sent += msg->PacketSize();

   msg->hdr.magic = _magic_number;
   msg->hdr.sequence_number = _next_send_seq++;

   _send_queue.push(QueueEntry(ggpo_platform::MonotonicTimeMs(), _peer_addr, msg));
   PumpSendQueue();
}

bool
UdpProtocol::HandlesMsg(ggpo_platform::UdpEndpoint &from,
                        UdpMsg *msg)
{
   if (!_udp) {
      return false;
   }
   return ggpo_platform::SameUdpEndpoint(_peer_addr, from);
}

void
UdpProtocol::OnMsg(UdpMsg *msg, int len)
{
   if (!msg || !msg->IsValidPacketSize(len)) {
      return;
   }
   bool handled = false;
   typedef bool (UdpProtocol::*DispatchFn)(UdpMsg *msg, int len);
   static const DispatchFn table[] = {
      &UdpProtocol::OnInvalid,             /* Invalid */
      &UdpProtocol::OnSyncRequest,         /* SyncRequest */
      &UdpProtocol::OnSyncReply,           /* SyncReply */
      &UdpProtocol::OnInput,               /* Input */
      &UdpProtocol::OnQualityReport,       /* QualityReport */
      &UdpProtocol::OnQualityReply,        /* QualityReply */
      &UdpProtocol::OnKeepAlive,           /* KeepAlive */
      &UdpProtocol::OnInputAck,            /* InputAck */
      &UdpProtocol::OnAppMessage,          /* AppMessage */
   };

   // filter out messages that don't match what we expect
   uint16 seq = msg->hdr.sequence_number;
   if (msg->hdr.type != UdpMsg::SyncRequest &&
       msg->hdr.type != UdpMsg::SyncReply) {
      // Since 1.1.0, while synchronizing, an Input message (a goodbye) may
      // also carry the magic of a SyncReply that answered this endpoint's
      // own request: the peer has finished and this side has not.
      const bool syncing_input = _current_state == Syncing &&
         msg->hdr.type == UdpMsg::Input && _syncing_remote_magic != 0 &&
         msg->hdr.magic == _syncing_remote_magic;
      if (msg->hdr.magic != _remote_magic_number && !syncing_input) {
         LogMsg("recv rejecting", msg);
         return;
      }

      // filter out out-of-order packets
      uint16 skipped = (uint16)((int)seq - (int)_next_recv_seq);
      // Log("checking sequence number -> next - seq : %d - %d = %d\n", seq, _next_recv_seq, skipped);
      if (skipped > MAX_SEQ_DISTANCE) {
         Log("dropping out of order packet (seq: %d, last seq:%d)\n", seq, _next_recv_seq);
         return;
      }
   }

   _next_recv_seq = seq;
   LogMsg("recv", msg);
   if (msg->hdr.type >= ARRAY_SIZE(table)) {
      OnInvalid(msg, len);
   } else {
      handled = (this->*(table[msg->hdr.type]))(msg, len);
   }
   if (handled) {
      _last_recv_time = ggpo_platform::MonotonicTimeMs();
      if (_disconnect_notify_sent && _current_state == Running) {
         QueueEvent(Event(Event::NetworkResumed));   
         _disconnect_notify_sent = false;
      }
   }
}

void
UdpProtocol::UpdateNetworkStats(void)
{
   int now = ggpo_platform::MonotonicTimeMs();

   if (_stats_start_time == 0) {
      _stats_start_time = now;
   }

   int elapsed_ms = now - _stats_start_time;
   int total_bytes_sent = _bytes_sent + (UDP_HEADER_SIZE * _packets_sent);
   float seconds = elapsed_ms > 0 ? (float)(elapsed_ms / 1000.0) : 0.0f;
   float Bps = seconds > 0.0f ? total_bytes_sent / seconds : 0.0f;
   float udp_overhead = _bytes_sent > 0
      ? (float)(100.0 * (UDP_HEADER_SIZE * _packets_sent) / _bytes_sent)
      : 0.0f;
   float packets_per_second = elapsed_ms > 0
      ? (float)_packets_sent * 1000 / elapsed_ms
      : 0.0f;

   _kbps_sent = int(Bps / 1024);

   Log("Network Stats -- Bandwidth: %.2f KBps   Packets Sent: %5d (%.2f pps)   "
       "KB Sent: %.2f    UDP Overhead: %.2f %%.\n",
       Bps / 1024,
       _packets_sent,
       packets_per_second,
       total_bytes_sent / 1024.0,
       udp_overhead);
}


void
UdpProtocol::QueueEvent(const UdpProtocol::Event &evt)
{
   LogEvent("Queuing event", evt);
   _event_queue.push(evt);
}

void
UdpProtocol::Synchronize()
{
   if (_udp) {
      _current_state = Syncing;
      _state.sync.roundtrips_remaining = NUM_SYNC_PACKETS;
      SendSyncRequest();
   }
}

bool
UdpProtocol::GetPeerConnectStatus(int id, int *frame)
{
   *frame = _peer_connect_status[id].last_frame;
   return !_peer_connect_status[id].disconnected;
}

void
UdpProtocol::Log(const char *fmt, ...)
{
   char buf[1024];
   size_t offset;
   va_list args;

   snprintf(buf, ARRAY_SIZE(buf), "udpproto%d | ", _queue);
   offset = strlen(buf);
   va_start(args, fmt);
   vsnprintf(buf + offset, ARRAY_SIZE(buf) - offset - 1, fmt, args);
   buf[ARRAY_SIZE(buf)-1] = '\0';
   ::Log("%s", buf);  // buf is already formatted; it may contain '%'.
   va_end(args);
}

void
UdpProtocol::LogMsg(const char *prefix, UdpMsg *msg)
{
   switch (msg->hdr.type) {
   case UdpMsg::SyncRequest:
      Log("%s sync-request (%d).\n", prefix,
          msg->u.sync_request.random_request);
      break;
   case UdpMsg::SyncReply:
      Log("%s sync-reply (%d).\n", prefix,
          msg->u.sync_reply.random_reply);
      break;
   case UdpMsg::QualityReport:
      Log("%s quality report.\n", prefix);
      break;
   case UdpMsg::QualityReply:
      Log("%s quality reply.\n", prefix);
      break;
   case UdpMsg::KeepAlive:
      Log("%s keep alive.\n", prefix);
      break;
   case UdpMsg::AppMessage:
      Log("%s app message (channel:%d tag:%d len:%d).\n", prefix,
          msg->u.app_message.channel, msg->u.app_message.tag,
          msg->u.app_message.len);
      break;
   case UdpMsg::Input:
      Log("%s game-compressed-input %d (+ %d bits).\n", prefix, msg->u.input.start_frame, msg->u.input.num_bits);
      break;
   case UdpMsg::InputAck:
      Log("%s input ack.\n", prefix);
      break;
   default:
      ASSERT(false && "Unknown UdpMsg type.");
   }
}

void
UdpProtocol::LogEvent(const char *prefix, const UdpProtocol::Event &evt)
{
   switch (evt.type) {
   case UdpProtocol::Event::Synchronzied:
      Log("%s (event: Synchronzied).\n", prefix);
      break;
   }
}

bool
UdpProtocol::OnInvalid(UdpMsg *msg, int len)
{
   ASSERT(false && "Invalid msg in UdpProtocol");
   return false;
}

bool
UdpProtocol::OnSyncRequest(UdpMsg *msg, int len)
{
   if (_remote_magic_number != 0 && msg->hdr.magic != _remote_magic_number) {
      Log("Ignoring sync request from unknown endpoint (%d != %d).\n", 
           msg->hdr.magic, _remote_magic_number);
      return false;
   }
   UdpMsg *reply = new UdpMsg(UdpMsg::SyncReply);
   reply->u.sync_reply.random_reply = msg->u.sync_request.random_request;
   SendMsg(reply);
   return true;
}

bool
UdpProtocol::OnSyncReply(UdpMsg *msg, int len)
{
   if (_current_state != Syncing) {
      Log("Ignoring SyncReply while not synching.\n");
      return msg->hdr.magic == _remote_magic_number;
   }

   if (msg->u.sync_reply.random_reply != _state.sync.random) {
      Log("sync reply %d != %d.  Keep looking...\n",
          msg->u.sync_reply.random_reply, _state.sync.random);
      return false;
   }

   _syncing_remote_magic = msg->hdr.magic;
   if (!_connected) {
      QueueEvent(Event(Event::Connected));
      _connected = true;
   }

   Log("Checking sync state (%d round trips remaining).\n", _state.sync.roundtrips_remaining);
   if (--_state.sync.roundtrips_remaining == 0) {
      Log("Synchronized!\n");
      QueueEvent(UdpProtocol::Event(UdpProtocol::Event::Synchronzied));
      _current_state = Running;
      _last_received_input.frame = -1;
      _remote_magic_number = msg->hdr.magic;
   } else {
      UdpProtocol::Event evt(UdpProtocol::Event::Synchronizing);
      evt.u.synchronizing.total = NUM_SYNC_PACKETS;
      evt.u.synchronizing.count = NUM_SYNC_PACKETS - _state.sync.roundtrips_remaining;
      QueueEvent(evt);
      SendSyncRequest();
   }
   return true;
}

bool
UdpProtocol::OnInput(UdpMsg *msg, int len)
{
   /*
    * Since 1.1.0 input is ignored until this endpoint has synchronized: the
    * peer resends it, since nothing is acked yet.  1.0.0 handed it to the
    * backend, which could fail an assertion before the session started.
    */
   if (_current_state == Syncing) {
      /* A peer that closes as our handshake ends says goodbye in an Input
       * message; honour it, or nothing would ever end this endpoint (it has
       * no timeout while synchronizing). */
      if (msg->u.input.disconnect_requested && !_disconnect_event_sent) {
         Log("Disconnecting endpoint on remote request while synchronizing.\n");
         QueueEvent(Event(Event::Disconnected));
         _disconnect_event_sent = true;
      }
      Log("Dropping input received while synchronizing.\n");
      return false;
   }
   if (msg->u.input.num_bits && !InputBitsAreValid(msg, _last_received_input.frame, _expected_input_size)) {
      Log("Dropping input that does not decode.\n");
      return false;
   }

   /*
    * If a disconnect is requested, go ahead and disconnect now.
    */
   bool disconnect_requested = msg->u.input.disconnect_requested;
   if (disconnect_requested) {
      if (_current_state != Disconnected && !_disconnect_event_sent) {
         Log("Disconnecting endpoint on remote request.\n");
         QueueEvent(Event(Event::Disconnected));
         _disconnect_event_sent = true;
      }
   } else {
      /*
       * Update the peer connection status if this peer is still considered to be part
       * of the network.  A connected entry only moves forward (an older packet
       * may arrive late).  A peer that disconnects a player may lower that
       * player's last frame to where it stopped, so a disconnected entry
       * takes the lowest frame reported (since 1.1.0; 1.0.0 kept the higher,
       * stale frame).
       */
      UdpMsg::connect_status* remote_status = msg->u.input.peer_connect_status;
      for (int i = 0; i < ARRAY_SIZE(_peer_connect_status); i++) {
         if (remote_status[i].disconnected) {
            if (!_peer_connect_status[i].disconnected ||
                remote_status[i].last_frame < _peer_connect_status[i].last_frame) {
               _peer_connect_status[i].last_frame = remote_status[i].last_frame;
            }
            _peer_connect_status[i].disconnected = 1;
         } else if (!_peer_connect_status[i].disconnected) {
            _peer_connect_status[i].last_frame = MAX(_peer_connect_status[i].last_frame, remote_status[i].last_frame);
         }
      }
   }

   /*
    * Decompress the input.
    */
   int last_received_frame_number = _last_received_input.frame;
   if (msg->u.input.num_bits) {
      int offset = 0;
      uint8 *bits = (uint8 *)msg->u.input.bits;
      int numBits = msg->u.input.num_bits;
      int currentFrame = msg->u.input.start_frame;

      _last_received_input.size = msg->u.input.input_size;
      if (_last_received_input.frame < 0) {
         _last_received_input.frame = msg->u.input.start_frame - 1;
      }
      while (offset < numBits) {
         /*
          * Keep walking through the frames (parsing bits) until we reach
          * the inputs for the frame right after the one we're on.
          */
         ASSERT(currentFrame <= (_last_received_input.frame + 1));
         bool useInputs = currentFrame == _last_received_input.frame + 1;

         /*
          * Since 1.1.0 decoding stops while the event queue is nearly full;
          * the peer resends the rest, as the ack covers only what was
          * queued.  1.0.0 failed an assertion on a packet of 64 new frames.
          */
         if (useInputs && _event_queue.size() >= _event_queue.capacity() - EVENT_QUEUE_RESERVE) {
            Log("Event queue full, deferring frame %d.\n", currentFrame);
            break;
         }

         while (BitVector_ReadBit(bits, &offset)) {
            int on = BitVector_ReadBit(bits, &offset);
            int button = BitVector_ReadNibblet(bits, &offset);
            if (useInputs) {
               if (on) {
                  _last_received_input.set(button);
               } else {
                  _last_received_input.clear(button);
               }
            }
         }
         ASSERT(offset <= numBits);

         /*
          * Now if we want to use these inputs, go ahead and send them to
          * the emulator.
          */
         if (useInputs) {
            /*
             * Move forward 1 frame in the stream.
             */
            char desc[1024];
            ASSERT(currentFrame == _last_received_input.frame + 1);
            _last_received_input.frame = currentFrame;

            /*
             * Send the event to the emualtor
             */
            UdpProtocol::Event evt(UdpProtocol::Event::Input);
            evt.u.input.input = _last_received_input;

            _last_received_input.desc(desc, ARRAY_SIZE(desc));

            _state.running.last_input_packet_recv_time = ggpo_platform::MonotonicTimeMs();

            Log("Sending frame %d to emu queue %d (%s).\n", _last_received_input.frame, _queue, desc);
            QueueEvent(evt);

         } else {
            Log("Skipping past frame:(%d) current is %d.\n", currentFrame, _last_received_input.frame);
         }

         /*
          * Move forward 1 frame in the input stream.
          */
         currentFrame++;
      }
   }
   ASSERT(_last_received_input.frame >= last_received_frame_number);

   /*
    * Get rid of our buffered input
    */
   while (_pending_output.size() && _pending_output.front().frame < msg->u.input.ack_frame) {
      Log("Throwing away pending output frame %d\n", _pending_output.front().frame);
      _last_acked_input = _pending_output.front();
      _pending_output.pop();
   }
   return true;
}


bool
UdpProtocol::OnInputAck(UdpMsg *msg, int len)
{
   /*
    * Get rid of our buffered input
    */
   while (_pending_output.size() && _pending_output.front().frame < msg->u.input_ack.ack_frame) {
      Log("Throwing away pending output frame %d\n", _pending_output.front().frame);
      _last_acked_input = _pending_output.front();
      _pending_output.pop();
   }
   return true;
}

bool
UdpProtocol::OnQualityReport(UdpMsg *msg, int len)
{
   // send a reply so the other side can compute the round trip transmit time.
   UdpMsg *reply = new UdpMsg(UdpMsg::QualityReply);
   reply->u.quality_reply.pong = msg->u.quality_report.ping;
   SendMsg(reply);

   _remote_frame_advantage = msg->u.quality_report.frame_advantage;
   return true;
}

bool
UdpProtocol::OnQualityReply(UdpMsg *msg, int len)
{
   _round_trip_time = ggpo_platform::MonotonicTimeMs() - msg->u.quality_reply.pong;
   return true;
}

bool
UdpProtocol::OnKeepAlive(UdpMsg *msg, int len)
{
   return true;
}

void
UdpProtocol::GetNetworkStats(struct GGPONetworkStats *s)
{
   s->network.ping = _round_trip_time;
   s->network.send_queue_len = _pending_output.size();
   s->network.kbps_sent = _kbps_sent;
   s->timesync.remote_frames_behind = _remote_frame_advantage;
   s->timesync.local_frames_behind = _local_frame_advantage;
}

void
UdpProtocol::SetLocalFrameNumber(int localFrame)
{
   /*
    * Estimate which frame the other guy is one by looking at the
    * last frame they gave us plus some delta for the one-way packet
    * trip time.
    */
   int remoteFrame = _last_received_input.frame + (_round_trip_time * 60 / 1000);

   /*
    * Our frame advantage is how many frames *behind* the other guy
    * we are.  Counter-intuative, I know.  It's an advantage because
    * it means they'll have to predict more often and our moves will
    * pop more frequenetly.
    */
   _local_frame_advantage = remoteFrame - localFrame;
}

int
UdpProtocol::RecommendFrameDelay()
{
   // XXX: require idle input should be a configuration parameter
   return _timesync.recommend_frame_wait_duration(false);
}


void
UdpProtocol::SetDisconnectTimeout(int timeout)
{
   _disconnect_timeout = timeout;
}

void
UdpProtocol::SetDisconnectNotifyStart(int timeout)
{
   _disconnect_notify_start = timeout;
}

void
UdpProtocol::PumpSendQueue()
{
   while (!_send_queue.empty()) {
      QueueEntry &entry = _send_queue.front();

      if (_send_latency) {
         // should really come up with a gaussian distributation based on the configured
         // value, but this will do for now.
         int jitter = (_send_latency * 2 / 3) + ((rand() % _send_latency) / 3);
         if (ggpo_platform::MonotonicTimeMs() < _send_queue.front().queue_time + jitter) {
            break;
         }
      }
      if (_oop_percent && !_oo_packet.msg && ((rand() % 100) < _oop_percent)) {
         int delay = rand() % (_send_latency * 10 + 1000);
         Log("creating rogue oop (seq: %d  delay: %d)\n", entry.msg->hdr.sequence_number, delay);
         _oo_packet.send_time = ggpo_platform::MonotonicTimeMs() + delay;
         _oo_packet.msg = entry.msg;
         _oo_packet.dest_addr = entry.dest_addr;
      } else {
         _udp->SendTo((char *)entry.msg, entry.msg->PacketSize(),
                      entry.dest_addr);

         delete entry.msg;
      }
      _send_queue.pop();
   }
   if (_oo_packet.msg && _oo_packet.send_time < ggpo_platform::MonotonicTimeMs()) {
      Log("sending rogue oop!");
      _udp->SendTo((char *)_oo_packet.msg, _oo_packet.msg->PacketSize(),
                   _oo_packet.dest_addr);

      delete _oo_packet.msg;
      _oo_packet.msg = NULL;
   }
}

void
UdpProtocol::ClearSendQueue()
{
   while (!_send_queue.empty()) {
      delete _send_queue.front().msg;
      _send_queue.pop();
   }
}
