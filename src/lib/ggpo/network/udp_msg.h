/* -----------------------------------------------------------------------
 * GGPO.net (http://ggpo.net)  -  Copyright 2009 GroundStorm Studios, LLC.
 *
 * Use of this software is governed by the MIT license that can be found
 * in the LICENSE file.
 */

#ifndef _UDP_MSG_H
#define _UDP_MSG_H

#include <stddef.h>
#include <string.h>

#define MAX_COMPRESSED_BITS       4096
#define UDP_MSG_MAX_PLAYERS          4

#pragma pack(push, 1)

struct UdpMsg
{
   enum MsgType {
      Invalid       = 0,
      SyncRequest   = 1,
      SyncReply     = 2,
      Input         = 3,
      QualityReport = 4,
      QualityReply  = 5,
      KeepAlive     = 6,
      InputAck      = 7,
      AppMessage    = 8    /* off unless the game enables it per player */
   };

   enum { MAX_APP_MESSAGE_BYTES = 640 };

   struct connect_status {
      unsigned int   disconnected:1;
      int            last_frame:31;
   };

   struct {
      uint16         magic;
      uint16         sequence_number;
      uint8          type;            /* packet type */
   } hdr;
   union {
      struct {
         uint32      random_request;  /* please reply back with this random data */
         uint16      remote_magic;
         uint8       remote_endpoint;
      } sync_request;
      
      struct {
         uint32      random_reply;    /* OK, here's your random data back */
      } sync_reply;
      
      struct {
         int8        frame_advantage; /* what's the other guy's frame advantage? */
         uint32      ping;
      } quality_report;
      
      struct {
         uint32      pong;
      } quality_reply;

      struct {
         connect_status    peer_connect_status[UDP_MSG_MAX_PLAYERS];

         uint32            start_frame;

         int               disconnect_requested:1;
         int               ack_frame:31;

         uint16            num_bits;
         uint8             input_size; // XXX: shouldn't be in every single packet!
         uint8             bits[MAX_COMPRESSED_BITS]; /* must be last */
      } input;

      struct {
         int               ack_frame:31;
      } input_ack;

      /* Same layout as Frame Perfect's patch 7 chat (kind, id, len). */
      struct {
         uint8             channel;
         uint16            tag;
         uint16            len;
         uint8             data[MAX_APP_MESSAGE_BYTES];
      } app_message;

   } u;

public:
   bool IsValidPacketSize(int len) {
      const int header_size = (int)sizeof(hdr);
      if (len < header_size || hdr.type < SyncRequest || hdr.type > AppMessage) {
         return false;
      }
      if (hdr.type == AppMessage) {
         const int prefix = (int)((char *)&u.app_message.data - (char *)&u.app_message);
         if (len < header_size + prefix ||
             u.app_message.len > MAX_APP_MESSAGE_BYTES) {
            return false;
         }
      }
      if (hdr.type == Input) {
         const int prefix = (int)((char *)&u.input.bits - (char *)&u.input);
         if (len < header_size + prefix ||
             u.input.num_bits > (int)sizeof(u.input.bits) * 8) {
            return false;
         }
      }
      return len == PacketSize();
   }

   int PacketSize() {
      return sizeof(hdr) + PayloadSize();
   }

   int PayloadSize() {
      int size;

      switch (hdr.type) {
      case SyncRequest:   return sizeof(u.sync_request);
      case SyncReply:     return sizeof(u.sync_reply);
      case QualityReport: return sizeof(u.quality_report);
      case QualityReply:  return sizeof(u.quality_reply);
      case InputAck:      return sizeof(u.input_ack);
      case KeepAlive:     return 0;
      case AppMessage:
         return (int)((char *)&u.app_message.data - (char *)&u.app_message) +
                u.app_message.len;
      case Input:
         size = (int)((char *)&u.input.bits - (char *)&u.input);
         size += (u.input.num_bits + 7) / 8;
         return size;
      }
      ASSERT(false);
      return 0;
   }

   // Zeroed so fields a message type leaves unused (SyncRequest's
   // remote_magic and remote_endpoint, for one) never carry heap bytes.
   UdpMsg(MsgType t) { memset(this, 0, sizeof(*this)); hdr.type = (uint8)t; }
};

#pragma pack(pop)

#endif   
