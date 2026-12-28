/* -----------------------------------------------------------------------
 * GGPO.net (http://ggpo.net)  -  Copyright 2009 GroundStorm Studios, LLC.
 *
 * Use of this software is governed by the MIT license that can be found
 * in the LICENSE file.
 */

#ifndef _GGPONET_H_
#define _GGPONET_H_

#include <stdarg.h>
#ifndef __cplusplus
#  include <stdbool.h>
#endif

#ifdef __cplusplus
extern "C" {
#endif

// On windows, export at build time and import at runtime.
// Elsewhere the library is built with hidden visibility since 1.1.0, so
// GGPO_API marks the functions it exports.
#ifdef _WIN32
#  if defined(GGPO_SHARED_LIB)
#  ifdef GGPO_SDK_EXPORT
#       define GGPO_API __declspec(dllexport)
#     else
#       define GGPO_API __declspec(dllimport)
#     endif
#  else
#     define GGPO_API
#  endif
#elif defined(__GNUC__) || defined(__clang__)
#  define GGPO_API __attribute__((visibility("default")))
#else
#  define GGPO_API
#endif

// Preserve the existing Windows ABI while allowing the public header to be
// consumed by toolchains where __cdecl is not a language keyword.
#ifdef _WIN32
#  define GGPO_CALL __cdecl
#else
#  define GGPO_CALL
#endif

#define GGPO_MAX_PLAYERS                  4
#define GGPO_MAX_PREDICTION_FRAMES        8
#define GGPO_MAX_SPECTATORS              32
/* Since 1.1.0: the largest frame delay ggpo_set_max_frame_delay accepts, and
 * the bound a peer's first input frame is checked against. */
#define GGPO_MAX_FRAME_DELAY             60
/* Since 1.1.0: a session's maximum frame delay until ggpo_set_max_frame_delay. */
#define GGPO_DEFAULT_MAX_FRAME_DELAY     30

#define GGPO_SPECTATOR_INPUT_INTERVAL     4
/* Since 1.1.0: the largest application message (ggpo_send_app_message). */
#define GGPO_MAX_APP_MESSAGE_BYTES      640

typedef struct GGPOSession GGPOSession;

typedef int GGPOPlayerHandle;

typedef enum {
   GGPO_PLAYERTYPE_LOCAL,
   GGPO_PLAYERTYPE_REMOTE,
   GGPO_PLAYERTYPE_SPECTATOR
} GGPOPlayerType;

/*
 * The GGPOPlayer structure used to describe players in ggpo_add_player
 *
 * size: Should be set to the sizeof(GGPOPlayer)
 *
 * type: One of the GGPOPlayerType values describing how inputs should be handled
 *       Local players must have their inputs updated every frame via
 *       ggpo_add_local_input.  Remote player values will come over the
 *       network.
 *
 * player_num: The player number.  Should be between 1 and the number of players
 *       In the game (e.g. in a 2 player game, either 1 or 2).
 *
 * If type == GGPO_PLAYERTYPE_REMOTE:
 * 
 * u.remote.ip_address:  The ip address of the ggpo session which will host this
 *       player.
 *
 * u.remote.port: The port where udp packets should be sent to reach this player.
 *       All the local inputs for this session will be sent to this player at
 *       ip_address:port.
 *
 */

typedef struct GGPOPlayer {
   int               size;
   GGPOPlayerType    type;
   int               player_num;
   union {
      struct {
#ifndef __cplusplus
         // Standard C does not permit an empty structure.  The C++ form stays
         // empty, preserving the existing Windows public layout.
         unsigned char reserved;
#endif
      } local;
      struct {
         char           ip_address[32];
         unsigned short port;
      } remote;
   } u;
} GGPOPlayer;

typedef struct GGPOLocalEndpoint {
   int      player_num;
} GGPOLocalEndpoint;


#define GGPO_ERRORLIST                                               \
   GGPO_ERRORLIST_ENTRY(GGPO_OK,                               0)    \
   GGPO_ERRORLIST_ENTRY(GGPO_ERRORCODE_SUCCESS,                0)    \
   GGPO_ERRORLIST_ENTRY(GGPO_ERRORCODE_GENERAL_FAILURE,        -1)   \
   GGPO_ERRORLIST_ENTRY(GGPO_ERRORCODE_INVALID_SESSION,        1)    \
   GGPO_ERRORLIST_ENTRY(GGPO_ERRORCODE_INVALID_PLAYER_HANDLE,  2)    \
   GGPO_ERRORLIST_ENTRY(GGPO_ERRORCODE_PLAYER_OUT_OF_RANGE,    3)    \
   GGPO_ERRORLIST_ENTRY(GGPO_ERRORCODE_PREDICTION_THRESHOLD,   4)    \
   GGPO_ERRORLIST_ENTRY(GGPO_ERRORCODE_UNSUPPORTED,            5)    \
   GGPO_ERRORLIST_ENTRY(GGPO_ERRORCODE_NOT_SYNCHRONIZED,       6)    \
   GGPO_ERRORLIST_ENTRY(GGPO_ERRORCODE_IN_ROLLBACK,            7)    \
   GGPO_ERRORLIST_ENTRY(GGPO_ERRORCODE_INPUT_DROPPED,          8)    \
   GGPO_ERRORLIST_ENTRY(GGPO_ERRORCODE_PLAYER_DISCONNECTED,    9)    \
   GGPO_ERRORLIST_ENTRY(GGPO_ERRORCODE_TOO_MANY_SPECTATORS,   10)    \
   GGPO_ERRORLIST_LAST(GGPO_ERRORCODE_INVALID_REQUEST,         11)

#define GGPO_ERRORLIST_ENTRY(name, value)       name = value,
#define GGPO_ERRORLIST_LAST(name, value)        name = value
typedef enum {
   GGPO_ERRORLIST
} GGPOErrorCode;
#undef GGPO_ERRORLIST_ENTRY
#undef GGPO_ERRORLIST_LAST

#define GGPO_SUCCEEDED(result)      ((result) == GGPO_ERRORCODE_SUCCESS)


#define GGPO_INVALID_HANDLE      (-1)


/*
 * The GGPOEventCode enumeration describes what type of event just happened.
 *
 * GGPO_EVENTCODE_CONNECTED_TO_PEER - Handshake with the game running on the
 * other side of the network has been completed.
 * 
 * GGPO_EVENTCODE_SYNCHRONIZING_WITH_PEER - Beginning the synchronization
 * process with the client on the other end of the networking.  The count
 * and total fields in the u.synchronizing struct of the GGPOEvent
 * object indicate progress.
 *
 * GGPO_EVENTCODE_SYNCHRONIZED_WITH_PEER - The synchronziation with this
 * peer has finished.
 *
 * GGPO_EVENTCODE_RUNNING - All the clients have synchronized.  You may begin
 * sending inputs with ggpo_add_local_input.
 *
 * GGPO_EVENTCODE_DISCONNECTED_FROM_PEER - The network connection on 
 * the other end of the network has closed.  Sent once per player (since
 * 1.1.0).
 *
 * GGPO_EVENTCODE_TIMESYNC - The time synchronziation code has determined
 * that this client is too far ahead of the other one and should slow
 * down to ensure fairness.  The u.timesync.frames_ahead parameter in
 * the GGPOEvent object indicates how many frames the client is ahead.
 *
 * GGPO_EVENTCODE_CONNECTION_INTERRUPTED - Nothing has arrived from a running
 * peer for the disconnect notify start time; u.connection_interrupted
 * .disconnect_timeout is the time left, in milliseconds, before it is
 * disconnected.
 *
 * GGPO_EVENTCODE_CONNECTION_RESUMED - A peer that was interrupted is sending
 * again.
 *
 */
typedef enum {
   GGPO_EVENTCODE_CONNECTED_TO_PEER            = 1000,
   GGPO_EVENTCODE_SYNCHRONIZING_WITH_PEER      = 1001,
   GGPO_EVENTCODE_SYNCHRONIZED_WITH_PEER       = 1002,
   GGPO_EVENTCODE_RUNNING                      = 1003,
   GGPO_EVENTCODE_DISCONNECTED_FROM_PEER       = 1004,
   GGPO_EVENTCODE_TIMESYNC                     = 1005,
   GGPO_EVENTCODE_CONNECTION_INTERRUPTED       = 1006,
   GGPO_EVENTCODE_CONNECTION_RESUMED           = 1007
} GGPOEventCode;

/*
 * The GGPOEvent structure contains an asynchronous event notification sent
 * by the on_event callback.  See GGPOEventCode, above, for a detailed
 * explanation of each event.
 */
typedef struct {
   GGPOEventCode code;
   union {
      struct {
         GGPOPlayerHandle  player;
      } connected;
      struct {
         GGPOPlayerHandle  player;
         int               count;
         int               total;
      } synchronizing;
      struct {
         GGPOPlayerHandle  player;
      } synchronized;
      struct {
         GGPOPlayerHandle  player;
      } disconnected;
      struct {
         int               frames_ahead;
      } timesync;
      struct {
         GGPOPlayerHandle  player;
         int               disconnect_timeout;
      } connection_interrupted;
      struct {
         GGPOPlayerHandle  player;
      } connection_resumed;
   } u;
} GGPOEvent;

/*
 * The GGPOSessionCallbacks structure contains the callback functions that
 * your application must implement.  GGPO.net will periodically call these
 * functions during the game.  All callback functions must be implemented.
 */
typedef struct {
   /*
    * begin_game callback - This callback has been deprecated.  You must
    * implement it, but should ignore the 'game' parameter.
    */
   bool (GGPO_CALL *begin_game)(const char *game);

   /*
    * save_game_state - The client should allocate a buffer, copy the
    * entire contents of the current game state into it, and copy the
    * length into the *len parameter.  Optionally, the client can compute
    * a checksum of the data and store it in the *checksum argument.
    */
   bool (GGPO_CALL *save_game_state)(unsigned char **buffer, int *len, int *checksum, int frame);

   /*
    * load_game_state - GGPO.net will call this function at the beginning
    * of a rollback.  The buffer and len parameters contain a previously
    * saved state returned from the save_game_state function.  The client
    * should make the current game state match the state contained in the
    * buffer.
    */
   bool (GGPO_CALL *load_game_state)(unsigned char *buffer, int len);

   /*
    * log_game_state - Used in diagnostic testing.  The client should write
    * the contents of the specified save state, in a human readible form, to
    * the file named by filename.  SyncTest calls it on a mismatch, once
    * ggpo_set_synctest_logging is on.  (ggpo_log calls made while a frame
    * runs go to that frame's synclogs/log-*.log file, since 1.1.0.)
    */
   bool (GGPO_CALL *log_game_state)(char *filename, unsigned char *buffer, int len);

   /*
    * free_buffer - Frees a game state allocated in save_game_state.  You
    * should deallocate the memory contained in the buffer.
    */
   void (GGPO_CALL *free_buffer)(void *buffer);

   /*
    * advance_frame - Called during a rollback.  You should advance your game
    * state by exactly one frame.  Before each frame, call ggpo_synchronize_input
    * to retrieve the inputs you should use for that frame.  After each frame,
    * you should call ggpo_advance_frame to notify GGPO.net that you're
    * finished.
    *
    * The flags parameter is reserved.  It can safely be ignored at this time.
    */
   bool (GGPO_CALL *advance_frame)(int flags);

   /* 
    * on_event - Notification that something has happened.  See the GGPOEventCode
    * structure above for more information.
    */
   bool (GGPO_CALL *on_event)(GGPOEvent *info);
} GGPOSessionCallbacks;

/*
 * The GGPONetworkStats function contains some statistics about the current
 * session.
 *
 * network.send_queue_len - The number of local input frames which have not
 * yet been acknowledged by the end client.  The length of
 * the send queue is a rough indication of the quality of the connection.
 * The longer the send queue, the higher the round-trip time between the
 * clients.  The send queue will also be longer than usual during high
 * packet loss situations.
 *
 * network.recv_queue_len - Reserved; always 0.  (The original description,
 * the number of remote inputs buffered but not yet validated, was never
 * implemented.)
 *
 * network.ping - The roundtrip packet transmission time as calcuated
 * by GGPO.net.  This will be roughly equal to the actual round trip
 * packet transmission time + 2 the interval at which you call ggpo_idle
 * or ggpo_advance_frame.
 *
 * network.kbps_sent - The estimated bandwidth used between the two
 * clients, in kibibytes (1024 bytes) per second, including UDP headers.
 *
 * timesync.local_frames_behind - The number of frames GGPO.net calculates
 * that the local client is behind the remote client at this instant in
 * time.  For example, if at this instant the current game client is running
 * frame 1002 and the remote game client is running frame 1009, this value
 * will mostly likely roughly equal 7.
 *
 * timesync.remote_frames_behind - The same as local_frames_behind, but
 * calculated from the perspective of the remote player.
 *
 */
typedef struct GGPONetworkStats {
   struct {
      int   send_queue_len;
      int   recv_queue_len;
      int   ping;
      int   kbps_sent;
   } network;
   struct {
      int   local_frames_behind;
      int   remote_frames_behind;
   } timesync;
} GGPONetworkStats;

/*
 * ggpo_start_session --
 *
 * Starts a new GGPO.net session.  The ggpo object returned by ggpo_start_session
 * uniquely identifies the state for this session and should be passed to all other
 * functions.
 *
 * session - An out parameter to the new ggpo session object.
 *
 * cb - A GGPOSessionCallbacks structure which contains the callbacks you implement
 * to help GGPO.net synchronize the two games.  You must implement all functions in
 * cb, even if they do nothing but 'return true';
 *
 * game - The name of the game.  GGPO only passes it to the begin_game callback.
 *
 * num_players - The number of players which will be in this game.  The number of players
 * per session is fixed.  If you need to change the number of players or any player
 * disconnects, you must start a new session.  Since 1.1.0 it must be 1 to
 * GGPO_MAX_PLAYERS, or GGPO_ERRORCODE_INVALID_REQUEST is returned and *session
 * is NULL.
 *
 * input_size - The size of the game inputs which will be passsed to ggpo_add_local_input.
 * Since 1.1.0 it must be 1 to 18 bytes, or GGPO_ERRORCODE_INVALID_REQUEST is
 * returned and *session is NULL.  A session with spectators also needs
 * input_size * num_players <= 18; ggpo_add_player rejects a spectator otherwise.
 *
 * local_port - The port GGPO should bind to for UDP traffic.
 */
GGPO_API GGPOErrorCode GGPO_CALL ggpo_start_session(GGPOSession **session,
                                                  GGPOSessionCallbacks *cb,
                                                  const char *game,
                                                  int num_players,
                                                  int input_size,
                                                  unsigned short localport);


/*
 * ggpo_add_player --
 *
 * Must be called for each player in the session (e.g. in a 3 player session, must
 * be called 3 times).
 *
 * player - A GGPOPlayer struct used to describe the player.
 *
 * handle - An out parameter to a handle used to identify this player in the future.
 * It is not written for GGPO_PLAYERTYPE_SPECTATOR; spectator events carry
 * the handle 1000 + the spectator's index, counting from 0.
 * (e.g. in the on_event callbacks).
 */
GGPO_API GGPOErrorCode GGPO_CALL ggpo_add_player(GGPOSession *session,
                                               GGPOPlayer *player,
                                               GGPOPlayerHandle *handle);


/*
 * ggpo_start_synctest --
 *
 * Starts a new GGPO.net sync test session.  During a sync test, every
 * frame of execution is run twice: once in prediction mode and once again to
 * verify the result of the prediction.  If the checksums of your save states
 * do not match, the mismatch is reported (see GGPO_DIAGNOSTIC_SYNCTEST_MISMATCH
 * and ggpo_get_synctest_result) and the test continues.
 *
 * cb - A GGPOSessionCallbacks structure which contains the callbacks you implement
 * to help GGPO.net synchronize the two games.  You must implement all functions in
 * cb, even if they do nothing but 'return true';
 *
 * game - The name of the game.  GGPO only passes it to the begin_game callback.
 *
 * num_players - The number of players which will be in this game.  The number of players
 * per session is fixed.  If you need to change the number of players or any player
 * disconnects, you must start a new session.  Since 1.1.0 it must be 1 to
 * GGPO_MAX_PLAYERS, or GGPO_ERRORCODE_INVALID_REQUEST is returned and *session
 * is NULL.
 *
 * input_size - The size of the game inputs which will be passsed to ggpo_add_local_input.
 * Since 1.1.0 input_size * num_players must be at most 18 bytes, or
 * GGPO_ERRORCODE_INVALID_REQUEST is returned and *session is NULL.
 *
 * frames - The number of frames to run before verifying the prediction.  The
 * recommended value is 1; it must be between 1 and 9, because only 10 saved
 * states are kept (enforced since 1.1.0: GGPO_ERRORCODE_INVALID_REQUEST).
 *
 */
GGPO_API GGPOErrorCode GGPO_CALL ggpo_start_synctest(GGPOSession **session,
                                                   GGPOSessionCallbacks *cb,
                                                   char *game,
                                                   int num_players,
                                                   int input_size,
                                                   int frames);


/*
 * ggpo_start_spectating --
 *
 * Start a spectator session.
 *
 * cb - A GGPOSessionCallbacks structure which contains the callbacks you implement
 * to help GGPO.net synchronize the two games.  You must implement all functions in
 * cb, even if they do nothing but 'return true';
 *
 * game - The name of the game.  GGPO only passes it to the begin_game callback.
 *
 * num_players - The number of players which will be in this game.  The number of players
 * per session is fixed.  If you need to change the number of players or any player
 * disconnects, you must start a new session.  Since 1.1.0 it must be 1 to
 * GGPO_MAX_PLAYERS, or GGPO_ERRORCODE_INVALID_REQUEST is returned and *session
 * is NULL.
 *
 * input_size - The size of the game inputs which will be passsed to ggpo_add_local_input.
 * Since 1.1.0 input_size * num_players must be at most 18 bytes, or
 * GGPO_ERRORCODE_INVALID_REQUEST is returned and *session is NULL.
 *
 * local_port - The port GGPO should bind to for UDP traffic.
 *
 * host_ip - The IP address of the host who will serve you the inputs for the game.  Any
 * player partcipating in the session can serve as a host.
 *
 * host_port - The port of the session on the host
 *
 * Since 1.1.0 a spectator reports GGPO_EVENTCODE_DISCONNECTED_FROM_PEER when
 * the host closes its session, or after 5000 ms without packets from it
 * (GGPO_EVENTCODE_CONNECTION_INTERRUPTED at 750 ms).
 */
GGPO_API GGPOErrorCode GGPO_CALL ggpo_start_spectating(GGPOSession **session,
                                                     GGPOSessionCallbacks *cb,
                                                     const char *game,
                                                     int num_players,
                                                     int input_size,
                                                     unsigned short local_port,
                                                     char *host_ip,
                                                     unsigned short host_port);

/*
 * ggpo_close_session --
 * Used to close a session.  You must call ggpo_close_session to
 * free the resources allocated in ggpo_start_session.  Since 1.1.0 a P2P
 * session first tells its running remote players and spectators that it is
 * leaving.
 */
GGPO_API GGPOErrorCode GGPO_CALL ggpo_close_session(GGPOSession *);


/*
 * ggpo_set_frame_delay --
 *
 * Change the amount of frames ggpo will delay local input.  Usually called
 * once, before the first call to ggpo_synchronize_input.  Since 1.1.0 the
 * delay may also be raised mid-session; lowering it mid-session drops that
 * player's next local inputs until the queue catches up.  Since 1.1.0 a
 * negative delay, or one above the session's maximum (see
 * ggpo_set_max_frame_delay), returns GGPO_ERRORCODE_INVALID_REQUEST, and a
 * handle that is not a local player returns GGPO_ERRORCODE_INVALID_PLAYER_HANDLE.
 */
GGPO_API GGPOErrorCode GGPO_CALL ggpo_set_frame_delay(GGPOSession *,
                                                    GGPOPlayerHandle player,
                                                    int frame_delay);

/*
 * A read-only tap of confirmed inputs. Register it before a peer
 * session starts. Frames are delivered once in order on the session's polling
 * thread. The input pointer is valid only for the duration of this call.
 * With frame delay, an input can become confirmed before its frame runs.
 * Copy bounded data and return immediately. Do not re-enter GGPO from the tap.
 */
#define GGPO_HAS_CONFIRMED_INPUT_CALLBACK 1
typedef void (GGPO_CALL *GGPOConfirmedInputCallback)(void *context, int frame, const void *inputs, int size, int disconnect_flags);
GGPO_API GGPOErrorCode GGPO_CALL ggpo_set_confirmed_input_callback(GGPOSession *, GGPOConfirmedInputCallback, void *context);

/*
 * ggpo_set_max_frame_delay --
 *
 * Since 1.1.0. Sets the largest delay ggpo_set_frame_delay accepts in this
 * session, 0 to GGPO_MAX_FRAME_DELAY (default GGPO_DEFAULT_MAX_FRAME_DELAY).
 * Peers do not need to agree on it.  Returns GGPO_ERRORCODE_INVALID_REQUEST
 * for a value out of range or below a local player's current delay, and
 * GGPO_ERRORCODE_UNSUPPORTED for spectator and SyncTest sessions.
 */
GGPO_API GGPOErrorCode GGPO_CALL ggpo_set_max_frame_delay(GGPOSession *,
                                                        int max_frame_delay);

/*
 * ggpo_idle --
 * Should be called periodically by your application to give GGPO.net
 * a chance to do some work.  Most packet transmissions and rollbacks occur
 * in ggpo_idle.
 *
 * timeout - The amount of time GGPO.net is allowed to spend in this function,
 * in milliseconds.
 */
GGPO_API GGPOErrorCode GGPO_CALL ggpo_idle(GGPOSession *,
                                         int timeout);

/*
 * ggpo_add_local_input --
 *
 * Used to notify GGPO.net of inputs that should be trasmitted to remote
 * players.  ggpo_add_local_input must be called once every frame for
 * all player of type GGPO_PLAYERTYPE_LOCAL.
 *
 * player - The player handle returned for this player when you called
 * ggpo_add_player.
 *
 * values - The controller inputs for this player.
 *
 * size - The size of the controller inputs.  This must be exactly equal to the
 * size passed into ggpo_start_session.  Since 1.1.0 a P2P session returns
 * GGPO_ERRORCODE_INVALID_REQUEST for any other size or a NULL values.
 */
GGPO_API GGPOErrorCode GGPO_CALL ggpo_add_local_input(GGPOSession *,
                                                    GGPOPlayerHandle player,
                                                    void *values,
                                                    int size);

/*
 * ggpo_synchronize_input --
 *
 * You should call ggpo_synchronize_input before every frame of execution,
 * including those frames which happen during rollback.
 *
 * values - When the function returns, the values parameter will contain
 * inputs for this frame for all players.  The values array must be at
 * least (size * players) large.
 *
 * size - The size of the values array.  Since 1.1.0 a NULL values, or a size
 * below input_size * players (P2P and spectator) or below 0 (SyncTest),
 * returns GGPO_ERRORCODE_INVALID_REQUEST.
 *
 * disconnect_flags - Indicated whether the input in slot (1 << flag) is
 * valid.  If a player has disconnected, the input in the values array for
 * that player will be zeroed and the i-th flag will be set, counting players
 * from 0.  For example, if only player 3 has disconnected, disconnect flags
 * will be 4 (i.e. 1 << 2).
 */
GGPO_API GGPOErrorCode GGPO_CALL ggpo_synchronize_input(GGPOSession *,
                                                      void *values,
                                                      int size,
                                                      int *disconnect_flags);

/*
 * ggpo_disconnect_player --
 *
 * Disconnects a remote player from a game.  Will return GGPO_ERRORCODE_PLAYER_DISCONNECTED
 * if you try to disconnect a player who has already been disconnected.
 */
GGPO_API GGPOErrorCode GGPO_CALL ggpo_disconnect_player(GGPOSession *,
                                                      GGPOPlayerHandle player);

/*
 * ggpo_advance_frame --
 *
 * You should call ggpo_advance_frame to notify GGPO.net that you have
 * advanced your gamestate by a single frame.  You should call this everytime
 * you advance the gamestate by a frame, even during rollbacks.  GGPO.net
 * may call your save_state callback before this function returns.
 */
GGPO_API GGPOErrorCode GGPO_CALL ggpo_advance_frame(GGPOSession *);

/*
 * ggpo_get_network_stats --
 *
 * Used to fetch some statistics about the quality of the network connection.
 *
 * player - The player handle returned from the ggpo_add_player function you used
 * to add the remote player.
 *
 * stats - Out parameter to the network statistics.
 */
GGPO_API GGPOErrorCode GGPO_CALL ggpo_get_network_stats(GGPOSession *,
                                                      GGPOPlayerHandle player,
                                                      GGPONetworkStats *stats);

/*
 * ggpo_set_disconnect_timeout --
 *
 * Sets the disconnect timeout.  The session will automatically disconnect
 * from a remote peer if it has not received a packet in the timeout window.
 * The timeout applies once the peer is running, not while synchronizing.
 * Players and spectators added later get the current value; a change
 * reaches players already added, but not spectators already added.
 * You will be notified of the disconnect via a GGPO_EVENTCODE_DISCONNECTED_FROM_PEER
 * event.
 *
 * Setting a timeout value of 0 will disable automatic disconnects and the
 * GGPO_EVENTCODE_CONNECTION_INTERRUPTED events.
 *
 * timeout - The time in milliseconds to wait before disconnecting a peer.
 */
GGPO_API GGPOErrorCode GGPO_CALL ggpo_set_disconnect_timeout(GGPOSession *,
                                                           int timeout);

/*
 * ggpo_set_disconnect_notify_start --
 *
 * The time to wait before the first GGPO_EVENTCODE_CONNECTION_INTERRUPTED
 * event will be sent.  It reaches existing players and spectators the same
 * way as the disconnect timeout.
 *
 * timeout - The time in milliseconds which needs to elapse without receiving
 *           a packet before the GGPO_EVENTCODE_CONNECTION_INTERRUPTED event
 *           is sent.
 */
GGPO_API GGPOErrorCode GGPO_CALL ggpo_set_disconnect_notify_start(GGPOSession *,
                                                                int timeout);

/*
 * ggpo_log --
 *
 * Used to write to the GGPO log.  Nothing is written unless the
 * "ggpo.log" environment variable is 1 (or true) and "ggpo.log.ignore" is
 * not; the output goes to log-<pid>.log in the working directory, and
 * "ggpo.log.timestamps=1" prefixes each line with the elapsed time.
 */
GGPO_API void GGPO_CALL ggpo_log(GGPOSession *,
                               const char *fmt, ...);
/*
 * ggpo_logv --
 *
 * A varargs compatible version of ggpo_log.  See ggpo_log for
 * more details.
 */
GGPO_API void GGPO_CALL ggpo_logv(GGPOSession *,
                                const char *fmt,
                                va_list args);

/*
 * Diagnostics (since 1.1.0) --
 *
 * Events the library reports to the game instead of only to its own log.
 *
 * GGPO_DIAGNOSTIC_ASSERTION - An internal invariant failed. After the handler
 *    returns, Windows shows a message box unless the handler returned
 *    non-zero; Linux, macOS and Android always write a stderr line.  Then the
 *    process exits.
 *
 * GGPO_DIAGNOSTIC_SEND_FAILED - A UDP send failed; the packet was dropped.
 *
 * GGPO_DIAGNOSTIC_RECEIVE_FAILED - A UDP receive failed; the receive loop
 *    goes on.
 *
 * GGPO_DIAGNOSTIC_SYNCTEST_MISMATCH - A SyncTest session found a frame whose
 *    replay differs from the original. The same reporting as an assertion
 *    follows, and the session continues.
 *
 * Network kinds are rate-limited per kind: the first 10, then every 100th.
 */
typedef enum {
   GGPO_DIAGNOSTIC_ASSERTION         = 0,
   GGPO_DIAGNOSTIC_SEND_FAILED       = 1,
   GGPO_DIAGNOSTIC_RECEIVE_FAILED    = 2,
   GGPO_DIAGNOSTIC_SYNCTEST_MISMATCH = 3
} GGPODiagnosticKind;

typedef struct {
   GGPODiagnosticKind kind;
   const char        *message;  /* valid only during the handler call */
} GGPODiagnostic;

/*
 * Returns non-zero to skip the default UI for the kinds that have one. Runs
 * on the thread that called into GGPO; it must not call back into a session.
 */
typedef int (GGPO_CALL *GGPODiagnosticHandler)(const GGPODiagnostic *diagnostic,
                                               void *user);

/*
 * ggpo_set_diagnostic_handler --
 *
 * Installs one process-wide handler (assertions can fire outside any
 * session). Pass NULL to remove it. Set it before starting sessions.
 */
GGPO_API void GGPO_CALL ggpo_set_diagnostic_handler(GGPODiagnosticHandler handler,
                                                  void *user);

/*
 * SyncTest results (since 1.1.0) --
 *
 * mismatches - Frames whose replay differed from the original so far.
 * first_mismatch_frame - The first such frame, or -1 if none.
 */
typedef struct {
   int mismatches;
   int first_mismatch_frame;
} GGPOSyncTestResult;

/*
 * ggpo_get_synctest_result --
 *
 * Fills result for a session started with ggpo_start_synctest. Other
 * sessions return GGPO_ERRORCODE_UNSUPPORTED.
 */
GGPO_API GGPOErrorCode GGPO_CALL ggpo_get_synctest_result(GGPOSession *,
                                                        GGPOSyncTestResult *result);

/*
 * ggpo_set_synctest_logging --
 *
 * Enables (non-zero) or disables the per-frame SyncTest logs under
 * synclogs/ in the working directory. Off by default. Other sessions return
 * GGPO_ERRORCODE_UNSUPPORTED.
 */
GGPO_API GGPOErrorCode GGPO_CALL ggpo_set_synctest_logging(GGPOSession *,
                                                         int enabled);

/*
 * Application messages (since 1.1.0) --
 *
 * Small game-defined messages (chat, rematch requests, ...) sent to the
 * remote players over the session's own socket. They never enter the inputs,
 * the saved state or the checksum, so they cannot cause a rollback. Delivery
 * is not guaranteed and there is no acknowledgement: the game owns it.
 *
 * Off by default, per player: nothing is sent to a player, and nothing is
 * accepted from one, until ggpo_enable_app_messages enables it. Enable it
 * only for peers that support it (for example, as agreed by a lobby);
 * releases before 1.1.0 drop the message type, and some older builds end the
 * process on it. Peer-to-peer sessions only; spectator and SyncTest sessions
 * return GGPO_ERRORCODE_UNSUPPORTED.
 */

/*
 * ggpo_enable_app_messages --
 *
 * Enables (non-zero) or disables messages to and from one remote player.
 * Disabling discards that player's waiting messages.  A remote player who has
 * left keeps its handle here (since 1.1.0).
 */
GGPO_API GGPOErrorCode GGPO_CALL ggpo_enable_app_messages(GGPOSession *,
                                                        GGPOPlayerHandle player,
                                                        int enabled);

/*
 * ggpo_send_app_message --
 *
 * player - A remote player, or GGPO_INVALID_HANDLE for every remote player
 *          that is enabled and running.
 * channel - 0..255 and tag - 0..65535: opaque to GGPO.
 * data, len - Up to GGPO_MAX_APP_MESSAGE_BYTES bytes.
 *
 * Returns GGPO_ERRORCODE_INVALID_REQUEST for bad arguments or a player that
 * is not enabled, and GGPO_ERRORCODE_NOT_SYNCHRONIZED for a player that is
 * not running (still synchronizing or disconnected).
 */
GGPO_API GGPOErrorCode GGPO_CALL ggpo_send_app_message(GGPOSession *,
                                                     GGPOPlayerHandle player,
                                                     int channel,
                                                     int tag,
                                                     const void *data,
                                                     int len);

/*
 * ggpo_poll_app_message --
 *
 * Takes one waiting message. Returns 1 and fills the outputs, or 0 when none
 * is waiting. data must hold GGPO_MAX_APP_MESSAGE_BYTES bytes; the other
 * outputs may be NULL. Each player keeps the newest 16 messages; older ones
 * are dropped. Call it after ggpo_idle, which receives them.
 */
GGPO_API int GGPO_CALL ggpo_poll_app_message(GGPOSession *,
                                           GGPOPlayerHandle *player,
                                           int *channel,
                                           int *tag,
                                           void *data,
                                           int *len);

#ifdef __cplusplus
}
#endif

#endif
