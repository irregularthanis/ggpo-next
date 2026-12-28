// A send to a closed port must not break the next receive (embedder plan
// W8). On Windows the ICMP "port unreachable" it provokes used to fail the
// following recvfrom with WSAECONNRESET unless SIO_UDP_CONNRESET is off;
// POSIX never reports it on unconnected sockets. Real sockets, loopback.

#include "types.h"

#include <stdio.h>
#include <string.h>

static int failures = 0;

static void Check(bool condition, const char *contract)
{
   if (!condition) {
      fprintf(stderr, "native receive contract failed: %s\n", contract);
      ++failures;
   }
}

// Open a loopback socket on any free port near a process-specific base.
static bool Open(ggpo_platform::UdpSocket *socket, uint16 base,
                 ggpo_platform::UdpEndpoint *endpoint)
{
   uint16 bound = 0;
   return socket->OpenAndBind(base, 200, &bound) &&
          ggpo_platform::ParseUdpEndpoint("127.0.0.1", bound, endpoint);
}

int main()
{
   Check(ggpo_platform::NetworkStartup(), "network startup succeeds");
   const uint16 base = (uint16)(30000 + (ggpo_platform::ProcessId() % 5000) * 2);
   {
      ggpo_platform::UdpSocket receiver, sender, gone;
      ggpo_platform::UdpEndpoint receiver_at, sender_at, gone_at;
      Check(Open(&receiver, base, &receiver_at), "receiver binds");
      Check(Open(&sender, (uint16)(base + 300), &sender_at), "sender binds");
      Check(Open(&gone, (uint16)(base + 600), &gone_at), "third socket binds");
      gone.Close();

      // The receiver talks to a peer that has gone away...
      Check(receiver.Send("lost", 4, gone_at) == ggpo_platform::IO_OK,
            "a send to a closed port is accepted locally");
      ggpo_platform::WaitMs(50);
      // ...while another peer is still sending to it.
      Check(sender.Send("hi", 2, receiver_at) == ggpo_platform::IO_OK,
            "the live peer sends");

      char data[8];
      int bytes = 0;
      ggpo_platform::UdpEndpoint from;
      ggpo_platform::IoResult result = ggpo_platform::IO_WOULD_BLOCK;
      for (int attempt = 0; attempt < 500 && result == ggpo_platform::IO_WOULD_BLOCK;
           ++attempt) {
         result = receiver.Receive(data, sizeof(data), &bytes, &from);
         if (result == ggpo_platform::IO_WOULD_BLOCK) {
            ggpo_platform::WaitMs(1);
         }
      }
      if (result == ggpo_platform::IO_ERROR) {
         fprintf(stderr, "receive failed with native error %d\n", receiver.LastError());
      }
      Check(result == ggpo_platform::IO_OK && bytes == 2 &&
               memcmp(data, "hi", 2) == 0,
            "the live peer's datagram is the next receive, not an error");
      Check(ggpo_platform::SameUdpEndpoint(from, sender_at),
            "it comes from the live peer");
   }
   ggpo_platform::NetworkShutdown();
   if (failures == 0) {
      printf("native receive contract: pass\n");
   }
   return failures == 0 ? 0 : 1;
}
