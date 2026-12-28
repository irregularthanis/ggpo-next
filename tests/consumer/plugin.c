#include <ggponet.h>

/* A shared library that links GGPO (since 1.1.0 the static libGGPO.a is
 * position-independent, so this links on Linux too). */
#if defined(_WIN32)
__declspec(dllexport)
#endif
int ggpo_consumer_plugin_idle(GGPOSession *session)
{
   return ggpo_idle(session, 0) == GGPO_ERRORCODE_INVALID_SESSION;
}
