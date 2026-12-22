#ifndef _GGPO_TEST_PLATFORM_FAKE_H_
#define _GGPO_TEST_PLATFORM_FAKE_H_

#include "types.h"

namespace ggpo_test {

void ResetFakePlatform();
void FailNextSocketOpen();
// The next UdpSocket::Send returns this result (IO_WOULD_BLOCK or IO_ERROR).
void FailNextSocketSend(ggpo_platform::IoResult result);
// The next COUNT UdpSocket::Receive calls return IO_ERROR before any data.
void FailNextSocketReceives(int count);
// Number of UdpSocket::Receive calls since the last reset.
int SocketReceiveCount();
// Every datagram sent since the last reset, oldest first (up to 32).
int SentPacketCount();
// Copies sent datagram INDEX into buffer; returns its size, or -1.
int SentPacket(int index, void *buffer, int capacity);
// Number of GGPO ASSERT failures reported to the fake adapter.
int AssertFailureCount();
// Number of assertion reports, including those whose UI was suppressed.
int AssertReportCount();
int NetworkStartupCount();
int NetworkShutdownCount();
// Sets the virtual clock, e.g. just before the 32-bit wrap.
void SetFakeTimeMs(uint32 now);

}

#endif
