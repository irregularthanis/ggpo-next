#include "vw_start_form.h"

#include <ctype.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

namespace {

/* Trimmed copy: fields come from text boxes. */
void Trim(const char *in, char *out, size_t length)
{
   while (*in && isspace((unsigned char)*in)) ++in;
   size_t n = strlen(in);
   while (n && isspace((unsigned char)in[n - 1])) --n;
   if (n >= length) n = length - 1;
   memcpy(out, in, n);
   out[n] = '\0';
}

bool IsNumber(const char *text, long low, long high)
{
   if (!*text) return false;
   for (const char *p = text; *p; ++p) {
      if (!isdigit((unsigned char)*p)) return false;
   }
   if (strlen(text) > 5) return false;
   const long value = strtol(text, NULL, 10);
   return value >= low && value <= high;
}

/* IP:PORT with a dotted IPv4 address, as GGPO's endpoints need. */
bool IsRemote(const char *text)
{
   unsigned int a, b, c, d;
   char port[8];
   char extra;
   if (sscanf(text, "%u.%u.%u.%u:%7[0-9]%c", &a, &b, &c, &d, port, &extra) != 5) return false;
   return a < 256 && b < 256 && c < 256 && d < 256 && IsNumber(port, 1, 65535);
}

bool IsLobby(const char *text)
{
   if (strlen(text) > 8) return false;
   for (const char *p = text; *p; ++p) {
      if (!isalnum((unsigned char)*p)) return false;
   }
   return true;
}

void Add(VwStartArgs *args, const char *value)
{
   char *slot = args->storage[args->argc];
   snprintf(slot, VW_START_ARG_SIZE, "%s", value);
   args->argv[args->argc++] = slot;
}

bool Fail(char *error, size_t length, const char *message)
{
   if (error && length) snprintf(error, length, "%s", message);
   return false;
}

}  // namespace

void VwStartFormDefaults(VwStartForm *form)
{
   memset(form, 0, sizeof(*form));
   snprintf(form->local_port, sizeof(form->local_port), "7000");
   snprintf(form->player_number, sizeof(form->player_number), "1");
   snprintf(form->server, sizeof(form->server), "%s", VW_DEFAULT_MATCHMAKING_HOST);
   snprintf(form->players, sizeof(form->players), "2");
}

bool VwStartFormArgs(const VwStartForm &form, VwStartMode mode, VwStartArgs *args,
                     char *error, size_t error_length)
{
   memset(args, 0, sizeof(*args));
   char local_port[sizeof(form.local_port)];
   Trim(form.local_port, local_port, sizeof(local_port));

   if (mode == kVwStartDirect) {
      char number[sizeof(form.player_number)], remote[sizeof(form.remote)];
      Trim(form.player_number, number, sizeof(number));
      Trim(form.remote, remote, sizeof(remote));
      if (!IsNumber(local_port, 1, 65535)) return Fail(error, error_length, "Local port must be 1 to 65535");
      if (strcmp(number, "1") != 0 && strcmp(number, "2") != 0) {
         return Fail(error, error_length, "You must be player 1 or 2");
      }
      if (!IsRemote(remote)) return Fail(error, error_length, "Other player must be IP:PORT, like 192.168.1.20:7001");
      Add(args, local_port);
      Add(args, "2");
      Add(args, number[0] == '1' ? "local" : remote);
      Add(args, number[0] == '1' ? remote : "local");
      return true;
   }

   char server[sizeof(form.server)], players[sizeof(form.players)], lobby[sizeof(form.lobby)];
   Trim(form.server, server, sizeof(server));
   Trim(form.players, players, sizeof(players));
   Trim(form.lobby, lobby, sizeof(lobby));
   if (!server[0] || strchr(server, ' ')) return Fail(error, error_length, "Enter a matchmaking server");
   if (!IsNumber(players, 2, 4)) return Fail(error, error_length, "Players must be 2, 3 or 4");
   if (!IsLobby(lobby)) return Fail(error, error_length, "Lobby code is up to 8 letters or digits");
   if (!IsNumber(local_port, 0, 65535)) return Fail(error, error_length, "Local port must be 0 to 65535");
   for (char *p = lobby; *p; ++p) *p = (char)toupper((unsigned char)*p);
   Add(args, "--matchmaking");
   Add(args, server);
   Add(args, players);
   if (lobby[0]) Add(args, lobby);
   Add(args, local_port);
   return true;
}

bool VwValidSessionCounts(int num_players, int num_spectators)
{
   return num_players >= 1 && num_players <= VW_MAX_PLAYERS &&
          num_spectators >= 0 && num_spectators <= VW_MAX_SPECTATORS;
}

bool VwParsePort(const char *text, unsigned short *port)
{
   if (!text || !*text) return false;
   unsigned long value = 0;
   for (const char *c = text; *c; ++c) {
      if (*c < '0' || *c > '9') return false;
      value = value * 10 + (unsigned long)(*c - '0');
      if (value > 65535) return false;
   }
   if (value == 0) return false;
   *port = (unsigned short)value;
   return true;
}

bool VwParseRemote(const char *text, char *host, size_t host_size, unsigned short *port)
{
   if (!text) return false;
   const char *colon = strrchr(text, ':');
   if (!colon || colon == text) return false;
   const size_t length = (size_t)(colon - text);
   if (length >= host_size) return false;
   unsigned short value = 0;
   if (!VwParsePort(colon + 1, &value)) return false;
   memcpy(host, text, length);
   host[length] = '\0';
   *port = value;
   return true;
}

bool VwIsSpectate(const char *word)
{
   static const char kWord[] = "spectate";
   if (!word) return false;
   size_t i = 0;
   for (; word[i] && kWord[i]; ++i) {
      if (tolower((unsigned char)word[i]) != kWord[i]) return false;
   }
   return !word[i] && !kWord[i];
}

bool VwValidCommandLine(int num_players, int remaining, bool spectate)
{
   if (spectate) return remaining == 2 && VwValidSessionCounts(num_players, 0);
   return remaining >= num_players && VwValidSessionCounts(num_players, remaining - num_players);
}

bool VwSyncDeadlinePassed(int running_events, unsigned int started_ms, unsigned int now_ms)
{
   return running_events == 0 && now_ms - started_ms >= VW_SYNC_DEADLINE_MS;
}

void VwStartWaitingText(int joined, int group_size, char *out, size_t length)
{
   if (joined > 0 && group_size > 0) {
      snprintf(out, length, "Waiting for players... %d of %d", joined, group_size);
   } else {
      snprintf(out, length, "Contacting the matchmaking server...");
   }
}
