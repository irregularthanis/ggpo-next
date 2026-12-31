// PR #67 on 1.1.0: retain every byte at the new per-player input limit.
#include "backends/p2p.h"
#include "platform_fake.h"
#include <cstdio>
#include <cstdlib>
#include <cstring>

static void Check(bool ok, const char* message) {
   if (!ok) { std::fprintf(stderr, "confirmed input limits failed: %s\n", message); std::exit(1); }
}
struct Capture {
   int players, width, delay, count;
   unsigned char expected[GGPO_MAX_PLAYERS * GAMEINPUT_MAX_BYTES * GAMEINPUT_MAX_PLAYERS];
};
static void GGPO_CALL Receive(void* context, int frame, const void* data, int size, int flags) {
   Capture& c = *static_cast<Capture*>(context);
   Check(frame == c.count++, "ordered, unique frame");
   Check(flags == 0 && size == c.players * c.width, "composite size and disconnect flags");
   const unsigned char* bytes = static_cast<const unsigned char*>(data);
   for (int i = 0; i < size; ++i)
      Check(bytes[i] == (frame < c.delay ? 0 : c.expected[i]), "all input bytes preserved");
}
class Backend : public Peer2PeerBackend {
public:
   Backend(GGPOSessionCallbacks* cb, int players, int width)
      : Peer2PeerBackend(cb, "confirmed-limits", 7190, players, width) {}
   void Run() { _synchronizing = false; }
};
static bool GGPO_CALL Begin(const char*) { return true; }
static bool GGPO_CALL Save(unsigned char** data, int* size, int* checksum, int) {
   *data = static_cast<unsigned char*>(std::calloc(1, 4)); *size = 4; *checksum = 0; return *data != nullptr;
}
static bool GGPO_CALL Load(unsigned char*, int) { return true; }
static bool GGPO_CALL Log(char*, unsigned char*, int) { return true; }
static void GGPO_CALL Free(void* data) { std::free(data); }
static bool GGPO_CALL Advance(int) { return true; }
static bool GGPO_CALL Event(GGPOEvent*) { return true; }

int main() {
   GGPOSessionCallbacks cb = {Begin, Save, Load, Log, Free, Advance, Event};
   const int widths[] = {1, 9, 10, 18};
   const int counts[] = {1, 2, 4};
   const int delays[] = {0, 3};
   for (int players : counts) for (int width : widths) for (int delay : delays) {
      ggpo_test::ResetFakePlatform();
      Capture capture = {players, width, delay, 0, {0}};
      for (int i = 0; i < players * width; ++i) capture.expected[i] = static_cast<unsigned char>(i + 1);
      Backend backend(&cb, players, width);
      Check(backend.SetConfirmedInputCallback(Receive, &capture) == GGPO_OK, "accept 1.1.0 input widths");
      GGPOPlayerHandle handles[GGPO_MAX_PLAYERS];
      for (int p = 0; p < players; ++p) {
         GGPOPlayer player = {};
         player.size = sizeof(player); player.type = GGPO_PLAYERTYPE_LOCAL; player.player_num = p + 1;
         Check(backend.AddPlayer(&player, &handles[p]) == GGPO_OK, "add local player");
         Check(backend.SetFrameDelay(handles[p], delay) == GGPO_OK, "set setup delay");
      }
      backend.Run();
      for (int p = 0; p < players; ++p)
         Check(backend.AddLocalInput(handles[p], capture.expected + p * width, width) == GGPO_OK, "submit input");
      Check(backend.DoPoll(0) == GGPO_OK, "deliver confirmed frames");
      Check(capture.count == delay + 1, "delayed future confirmation retained");
      Check(backend.DoPoll(0) == GGPO_OK && capture.count == delay + 1, "no duplicate delivery");
      Check(ggpo_test::AssertFailureCount() == 0, "no internal assertion");
   }
   std::puts("confirmed input limits: pass");
}
