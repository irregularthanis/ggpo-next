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
// Number of GGPO ASSERT failures reported to the fake adapter.
int AssertFailureCount();
// Number of assertion reports, including those whose UI was suppressed.
int AssertReportCount();
int NetworkStartupCount();
int NetworkShutdownCount();

}

#endif
