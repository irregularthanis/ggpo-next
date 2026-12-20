#include <ggponet.h>

#include <algorithm>
#include <array>
#include <cstdint>
#include <string_view>
#include <chrono>
#include <cstdlib>
#include <cstring>
#include <iostream>
#include <thread>

using Inputs = std::array<uint16_t, 2>;
constexpr int kFrames = 3000;
struct History {
    std::array<Inputs, kFrames + 8> inputs{};
    size_t count = 0;
};

struct Peer {
    GGPOSession* session{};
    GGPOPlayerHandle local{};
    int simulation{};
    bool running{};
    unsigned rollbacks{};
};
Peer* current{};

void Check(bool ok, const char* message) {
    if (!ok) {
        std::cerr << message << '\n';
        std::exit(1);
    }
}

Inputs Step(Peer& peer) {
    current = &peer;
    Inputs inputs{};
    int flags = 0;
    Check(ggpo_synchronize_input(peer.session, inputs.data(), sizeof(inputs), &flags) == GGPO_OK,
          "unable to synchronize fighter input");
    peer.simulation += inputs[0] + inputs[1];
    Check(ggpo_advance_frame(peer.session) == GGPO_OK, "unable to advance fighter");
    return inputs;
}

GGPOSessionCallbacks Callbacks() {
    GGPOSessionCallbacks cb{};
    cb.begin_game = [](const char*) { return true; };
    cb.save_game_state = [](unsigned char** out, int* size, int* checksum, int) {
        *size = sizeof(current->simulation);
        *checksum = current->simulation;
        *out = static_cast<unsigned char*>(std::malloc(*size));
        if (!*out) return false;
        std::memcpy(*out, &current->simulation, *size);
        return true;
    };
    cb.load_game_state = [](unsigned char* state, int size) {
        if (size != sizeof(current->simulation)) return false;
        std::memcpy(&current->simulation, state, size);
        return true;
    };
    cb.log_game_state = [](char*, unsigned char*, int) { return true; };
    cb.free_buffer = [](void* memory) { std::free(memory); };
    cb.advance_frame = [](int) { ++current->rollbacks; Step(*current); return true; };
    cb.on_event = [](GGPOEvent* event) {
        if (event->code == GGPO_EVENTCODE_RUNNING) current->running = true;
        return true;
    };
    return cb;
}

void Add(Peer& peer, int number, GGPOPlayerType type, unsigned short port = 0) {
    current = &peer;
    GGPOPlayer player{};
    player.size = sizeof(player);
    player.player_num = number;
    player.type = type;
    if (type != GGPO_PLAYERTYPE_LOCAL) {
        std::memcpy(player.u.remote.ip_address, "127.0.0.1", 10);
        player.u.remote.port = port;
    }
    GGPOPlayerHandle handle{};
    Check(ggpo_add_player(peer.session, &player, &handle) == GGPO_OK, "ggpo_add_player failed");
    if (type == GGPO_PLAYERTYPE_LOCAL) peer.local = handle;
}

void Tick(Peer& peer) {
    current = &peer;
    Check(ggpo_idle(peer.session, 0) == GGPO_OK, "ggpo_idle failed");
}

int main(int argc, char** argv) {
    if (argc != 3) return 2;
    const std::string_view mode(argv[2]);
    if (mode != "tap" && mode != "off") return 2;
    const bool tap = mode == "tap";
    const auto port = static_cast<unsigned short>(std::atoi(argv[1]));
    Peer first, second;
    History history;
    auto callbacks = Callbacks();
    char name[] = "confirmed-input-probe";
    current = &first;
    Check(ggpo_start_session(&first.session, &callbacks, name, 2, 2, port) == GGPO_OK, "start first fighter");
    current = &second;
    Check(ggpo_start_session(&second.session, &callbacks, name, 2, 2, port + 1) == GGPO_OK, "start second fighter");
#ifdef GGPO_HAS_CONFIRMED_INPUT_CALLBACK
    if (tap) {
        const auto callback = [](void* context, int frame, const void* samples, int bytes, int disconnected) {
            auto& state = *static_cast<History*>(context);
            Check(frame >= 0 && size_t(frame) == state.count && state.count < state.inputs.size(),
                  "missing, duplicated or out-of-order confirmed input");
            Check(bytes == sizeof(Inputs) && disconnected == 0, "unexpected confirmed input");
            std::memcpy(&state.inputs[state.count++], samples, sizeof(Inputs));
        };
        Check(ggpo_set_confirmed_input_callback(nullptr, callback, &history) == GGPO_ERRORCODE_INVALID_SESSION,
              "invalid session accepted");
        Check(ggpo_set_confirmed_input_callback(first.session, nullptr, nullptr) == GGPO_OK,
              "disable input tap");
        Check(ggpo_set_confirmed_input_callback(first.session, callback, &history) == GGPO_OK, "register input tap");
    }
#else
    Check(!tap, "the baseline has no confirmed input tap");
#endif
    Add(first, 1, GGPO_PLAYERTYPE_LOCAL);
    Add(first, 2, GGPO_PLAYERTYPE_REMOTE, port + 1);
    Add(second, 1, GGPO_PLAYERTYPE_REMOTE, port);
    Add(second, 2, GGPO_PLAYERTYPE_LOCAL);
    const auto until = std::chrono::steady_clock::now() + std::chrono::seconds(6);
    while (!first.running || !second.running) {
        Check(std::chrono::steady_clock::now() < until, "loopback synchronization timed out");
        Tick(first);
        Tick(second);
        std::this_thread::sleep_for(std::chrono::milliseconds(2));
    }

#ifdef GGPO_HAS_CONFIRMED_INPUT_CALLBACK
    Check(ggpo_set_confirmed_input_callback(first.session, nullptr, nullptr) == GGPO_ERRORCODE_INVALID_REQUEST,
          "running session allowed callback replacement");
#endif
    // Reproduce the native late-registration limit. A listener is independent
    // of the native spectator list and does not change its contract.
    GGPOPlayer late{};
    late.size = sizeof(late);
    late.type = GGPO_PLAYERTYPE_SPECTATOR;
    late.player_num = 3;
    std::memcpy(late.u.remote.ip_address, "127.0.0.1", 10);
    late.u.remote.port = port + 2;
    GGPOPlayerHandle ignored{};
    Check(ggpo_add_player(first.session, &late, &ignored) == GGPO_ERRORCODE_INVALID_REQUEST,
          "unexpected native late attach result");
    std::array<Inputs, kFrames> expected{};
    std::array<double, kFrames> elapsed{};
    constexpr size_t checkpoint_frame = 750;
    std::array<uint8_t, 8> checkpoint{};
    // Example application replay. Every consumer has a separate cursor, no
    // network acknowledgments, and a budget of four confirmed samples per tick.
    struct Viewer { size_t next; uint32_t state; };
    std::array<Viewer, 6> viewers{};
    unsigned restores = 0;
    const auto catch_up = [&](Viewer& v) {
        for (int n = 0; n < 4 && v.next < history.count; ++n) {
            const auto& sample = history.inputs[v.next++];
            v.state += sample[0] + sample[1];
        }
    };
    for (size_t frame = 0; frame < expected.size(); ++frame) {
        const auto start = std::chrono::steady_clock::now();
        expected[frame] = {static_cast<uint16_t>(frame % 17), static_cast<uint16_t>(frame % 23)};
        current = &first;
        Check(ggpo_add_local_input(first.session, first.local, &expected[frame][0], 2) == GGPO_OK, "first fighter input");
        // Delay the remote input for a single prediction every eighth frame.
        const bool predict = frame % 8 == 3;
        if (predict) Step(first);
        current = &second;
        Check(ggpo_add_local_input(second.session, second.local, &expected[frame][1], 2) == GGPO_OK, "second fighter input");
        for (unsigned i = 0; i < 3; ++i) {
            Tick(first);
            Tick(second);
        }
        if (!predict) Check(Step(first) == expected[frame], "first fighter got unexpected inputs");
        Check(Step(second) == expected[frame], "second fighter got unexpected inputs");
        elapsed[frame] = std::chrono::duration<double, std::micro>(
            std::chrono::steady_clock::now() - start).count();
        if (tap && frame >= checkpoint_frame) {
            for (size_t i = 0; i < viewers.size(); ++i) {
                // Simulate staggered arrival, drops and a disconnected reader.
                if (frame < checkpoint_frame + i * 20 || (i == 1 && frame % 3 == 0) ||
                    (i == 2 && frame >= 1000 && frame < 1300)) continue;
                auto &v = viewers[i];
                if (!v.next || v.next + 128 < frame) {
                    // Replace a stale cursor with a more recent verified state.
                    // Only use the local state when all prior inputs are known.
                    if (history.count < frame + 1) continue;
                    v = Viewer{frame + 1, uint32_t(first.simulation)};
                    ++restores;
                }
                catch_up(v);
            }
        }
        if (frame == checkpoint_frame - 1) {
            const uint32_t state = first.simulation;
            for (unsigned i = 0; i < 4; ++i) {
                checkpoint[i] = (uint32_t(checkpoint_frame) >> ((3 - i) * 8)) & 0xff;
                checkpoint[i + 4] = (state >> ((3 - i) * 8)) & 0xff;
            }
        }
    }
    for (unsigned i = 0; tap && i < 20 && history.count < kFrames; ++i) {
        Tick(first);
        Tick(second);
        for (auto& v : viewers) catch_up(v);
    }
    if (tap) {
        Check(restores >= 7, "missing recovery");
        for (const auto &v : viewers)
            Check(v.next == expected.size() && v.state == uint32_t(first.simulation), "viewer fell behind");
        Check(history.count == expected.size(), "confirmed input stream incomplete");
        Check(std::equal(expected.begin(), expected.end(), history.inputs.begin()), "confirmed inputs differ");
        // A client can start from the portable scalar checkpoint and replay
        // later frames without having a transport endpoint in either session.
        const auto decode = [&](unsigned pos) {
            uint32_t word = 0;
            for (unsigned i = 0; i < 4; ++i) word = (word << 8) | checkpoint[pos + i];
            return word;
        };
        Check(decode(0) == checkpoint_frame, "checkpoint frame lost");
        for (unsigned count : {1u, 6u}) {
            std::array<uint32_t, 6> state{};
            for (unsigned viewer = 0; viewer < count; ++viewer) {
                state[viewer] = decode(4);
                for (size_t frame = decode(0); frame < history.count; ++frame)
                    state[viewer] += history.inputs[frame][0] + history.inputs[frame][1];
                Check(state[viewer] == uint32_t(first.simulation), "late observer replay diverged");
            }
        }
    }
    Check(first.rollbacks > 0, "expected a rollback");
    Check(first.simulation == second.simulation, "fighters diverged");
    for (Peer* peer : {&second, &first}) {
        current = peer;
        ggpo_close_session(peer->session);
    }
    std::sort(elapsed.begin(), elapsed.end());
    std::cout << "rollback_steps=" << first.rollbacks << " confirmed pairs=" << history.count << " frames=" << kFrames
              << " p50_us=" << elapsed[kFrames / 2] << " p95_us=" << elapsed[kFrames * 95 / 100] << '\n';
}
