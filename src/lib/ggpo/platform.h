/* -----------------------------------------------------------------------
 * GGPO.net (http://ggpo.net)  -  Copyright 2009 GroundStorm Studios, LLC.
 *
 * Use of this software is governed by the MIT license that can be found
 * in the LICENSE file.
 */

#ifndef _GGPO_PLATFORM_H_
#define _GGPO_PLATFORM_H_

// Semantic services required by the portable core. Native handles, error
// values, path separators, and socket structures stay inside an adapter.
namespace ggpo_platform {

uint32 MonotonicTimeMs();
void WaitMs(int timeout_ms);
uint32 ProcessId();
int GetConfigInt(const char *name, int fallback);
bool GetConfigBool(const char *name, bool fallback);
// Reports an assertion or SyncTest mismatch. On POSIX the stderr trace always
// goes out; Windows has only the message box, which is skipped when show_ui
// is false (the embedder's diagnostic handler took over), leaving the
// ggpo.log file as the only trace. With ggpo.debugger.wait set, POSIX stops the process for a
// debugger after the trace, whatever the handler returned.
void AssertFailed(const char *message, bool show_ui);
bool EnsureDirectory(const char *path);

struct UdpEndpoint {
   uint8 address[4];
   uint16 port; // Host byte order.
};

enum IoResult {
   IO_OK,
   IO_WOULD_BLOCK,
   IO_ERROR
};

bool ParseUdpEndpoint(const char *address, uint16 port, UdpEndpoint *endpoint);
bool SameUdpEndpoint(const UdpEndpoint &left, const UdpEndpoint &right);
void FormatUdpEndpoint(const UdpEndpoint &endpoint, char *buffer, int length);

bool NetworkStartup();
void NetworkShutdown();

class UdpSocket {
public:
   UdpSocket();
   ~UdpSocket();

   bool OpenAndBind(uint16 requested_port, int retries, uint16 *bound_port);
   IoResult Send(const void *data, int bytes, const UdpEndpoint &to);
   IoResult Receive(void *data, int capacity, int *bytes, UdpEndpoint *from);
   // Native error code (errno or WSAGetLastError) from the most recent Send or
   // Receive that returned IO_ERROR or IO_WOULD_BLOCK, for diagnostics only.
   int LastError() const;
   void Close();

private:
   UdpSocket(const UdpSocket &);
   UdpSocket &operator=(const UdpSocket &);
   struct Impl;
   Impl *_impl;
};

}

#endif
