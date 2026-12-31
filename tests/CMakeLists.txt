# A PASS_REGULAR_EXPRESSION makes CTest ignore the exit status, so every
# such test also fails on a sanitizer report printed after its pass line.
set(GGPO_SANITIZER_FAIL_REGEX "ERROR: (Address|Leak|Thread|Memory)Sanitizer|runtime error:")

# FindPythonInterp is removed in CMake 4 (CMP0148); FindPython3 needs 3.12.
# A PYTHON_EXECUTABLE passed in wins: the macOS workflow passes the bare name
# python3 so its Intel test runners, whose Homebrew lives elsewhere, find
# their own (until audit pass 4 the build machine's absolute path replaced it).
if(NOT PYTHON_EXECUTABLE)
    find_package(Python3 COMPONENTS Interpreter REQUIRED)
    set(PYTHON_EXECUTABLE ${Python3_EXECUTABLE})
endif()

# The CMake and compilers the build contracts below drive. They default to
# this build's own; the macOS workflow passes the bare names cmake, cc and c++
# (STRING, so they stay names) because its Intel test runners keep Homebrew and
# Xcode elsewhere than the arm64 build machine: until #98 every contract there
# failed on /opt/homebrew/bin/cmake (run 51887047738), as Python did before
# audit pass 4.
if(NOT GGPO_TEST_CMAKE)
    set(GGPO_TEST_CMAKE ${CMAKE_COMMAND})
endif()
if(NOT GGPO_TEST_C_COMPILER)
    set(GGPO_TEST_C_COMPILER ${CMAKE_C_COMPILER})
endif()
if(NOT GGPO_TEST_CXX_COMPILER)
    set(GGPO_TEST_CXX_COMPILER ${CMAKE_CXX_COMPILER})
endif()

# Validate the platform-neutral result schema and its independent state oracle.
add_test(NAME cross_host_result_contract
    COMMAND ${PYTHON_EXECUTABLE}
            ${CMAKE_CURRENT_SOURCE_DIR}/e2e/test_result_schema.py
)
set_tests_properties(cross_host_result_contract PROPERTIES LABELS "portable;e2e")

# Reject incomplete matrices and unauthenticated or unsafe control requests.
add_test(NAME cross_host_orchestration_contract
    COMMAND ${PYTHON_EXECUTABLE}
            ${CMAKE_CURRENT_SOURCE_DIR}/e2e/test_orchestration.py
)
set_tests_properties(cross_host_orchestration_contract PROPERTIES LABELS "portable;e2e")

# Vector War matchmaking server: protocol vectors, pairing rules, loopback UDP.
add_test(NAME matchmaking_server_contract
    COMMAND ${PYTHON_EXECUTABLE} -m unittest discover -s tests -t .
    WORKING_DIRECTORY ${PROJECT_SOURCE_DIR}/services/matchmaking
)
set_tests_properties(matchmaking_server_contract PROPERTIES LABELS "portable;matchmaking")

# The loopback tests' server helper: free contiguous ports, waits until the
# server listens, restarts it if a port was taken, reports its output.
add_test(NAME vectorwar_matchmaking_server_start
    COMMAND ${PYTHON_EXECUTABLE} -m unittest discover -s tests/vectorwar -p test_matchmaking_server.py
    WORKING_DIRECTORY ${PROJECT_SOURCE_DIR}
)
set_tests_properties(vectorwar_matchmaking_server_start PROPERTIES LABELS "portable;matchmaking")

# CI area rules: which workflows a changed path must run.
add_test(NAME ci_area_rules_contract
    COMMAND ${PYTHON_EXECUTABLE} -m unittest discover -s .github/ci/tests
    WORKING_DIRECTORY ${PROJECT_SOURCE_DIR}
)
set_tests_properties(ci_area_rules_contract PROPERTIES LABELS "portable;ci")

# Prove the run-scoped Deployment record fails closed on stale/duplicate data.
add_test(NAME cross_host_rendezvous_contract
    COMMAND ${PYTHON_EXECUTABLE}
            ${CMAKE_CURRENT_SOURCE_DIR}/e2e/test_rendezvous.py
)
set_tests_properties(cross_host_rendezvous_contract PROPERTIES LABELS "portable;e2e")

# End-of-run cleanup removes exactly this run's rendezvous deployments.
add_test(NAME cross_host_rendezvous_cleanup_contract
    COMMAND ${PYTHON_EXECUTABLE}
            ${CMAKE_CURRENT_SOURCE_DIR}/e2e/test_rendezvous_cleanup.py
)
set_tests_properties(cross_host_rendezvous_cleanup_contract PROPERTIES LABELS "portable;e2e")

# The embedder-contract harness prints each run's output and results whenever
# an outcome differs from the expected one (peers stubbed, no build needed).
add_test(NAME embedder_contract_harness
    COMMAND ${PYTHON_EXECUTABLE}
            ${CMAKE_CURRENT_SOURCE_DIR}/smoke/test_embedder_contracts.py
)
set_tests_properties(embedder_contract_harness PROPERTIES LABELS "portable;embedder")

# Public multi-platform game harness: server parsing, peer command line and
# the validator that decides whether the live match converged.
add_test(NAME public_multiplatform_game_contract
    COMMAND ${PYTHON_EXECUTABLE} -m unittest tests.e2e.test_public_multiplatform_game
    WORKING_DIRECTORY ${PROJECT_SOURCE_DIR}
)
set_tests_properties(public_multiplatform_game_contract PROPERTIES LABELS "portable;matchmaking")

set(GGPO_SMOKE_COMMON
    smoke/smoke_session.cpp
    smoke/smoke_session.h
)

function(ggpo_configure_test target)
    add_common_flags(${target})
    if(MSVC)
        target_compile_options(${target} PRIVATE "/W4")
    else()
        target_compile_options(${target} PRIVATE -Wall -Wextra)
    endif()
    target_include_directories(${target} PRIVATE
        ${PROJECT_SOURCE_DIR}/src/include
        ${PROJECT_SOURCE_DIR}/src/lib/ggpo
        ${CMAKE_CURRENT_SOURCE_DIR}/smoke
    )
    # GGPO_SHARED_LIB (Windows dllimport) arrives through GGPO::shared's
    # interface, so tests linked to GGPO::static never receive it.
endfunction()

# Configure fixtures that compile GGPO sources directly into a static target.
function(ggpo_configure_static_test target)
    add_common_flags(${target})
    if(MSVC)
        target_compile_options(${target} PRIVATE "/W4")
    else()
        target_compile_options(${target} PRIVATE -Wall -Wextra)
    endif()
    target_include_directories(${target} PRIVATE
        ${PROJECT_SOURCE_DIR}/src/include
        ${PROJECT_SOURCE_DIR}/src/lib/ggpo
        ${CMAKE_CURRENT_SOURCE_DIR}/smoke
    )
endfunction()

# Compile-time/public-data contracts; neither test opens a socket.
if(WIN32)
    add_executable(ggpo_windows_public_layout
        baseline/windows/public_layout.cpp
    )
    ggpo_configure_test(ggpo_windows_public_layout)
    add_test(NAME windows_public_layout COMMAND ggpo_windows_public_layout)
    set_tests_properties(windows_public_layout PROPERTIES LABELS "native;abi")

    add_executable(ggpo_windows_packet_layout
        baseline/windows/packet_layout.cpp
        ${PROJECT_SOURCE_DIR}/src/lib/ggpo/diagnostics.cpp
        platform/fake/platform_fake.cpp
        platform/fake/platform_fake.h
    )
    ggpo_configure_test(ggpo_windows_packet_layout)
    target_include_directories(ggpo_windows_packet_layout PRIVATE
        ${CMAKE_CURRENT_SOURCE_DIR}/platform/fake
    )
    add_test(NAME windows_packet_layout COMMAND ggpo_windows_packet_layout)
    set_tests_properties(windows_packet_layout PROPERTIES LABELS "native;abi;protocol")
    set(GGPO_SMOKE_PREFIX windows)
else()
    # POSIX platforms (Linux, Android, macOS) name native tests by platform.
    if(ANDROID)
        set(GGPO_SMOKE_PREFIX android)
    elseif(APPLE)
        set(GGPO_SMOKE_PREFIX macos)
    else()
        set(GGPO_SMOKE_PREFIX linux)
    endif()
    # Linux and Android counterparts reuse the same frozen assertions: the public layout
    # matches on LP64, and the packed wire layout must be byte-identical for
    # Linux<->Windows peers to interoperate.
    add_executable(ggpo_${GGPO_SMOKE_PREFIX}_public_layout
        baseline/windows/public_layout.cpp
    )
    ggpo_configure_test(ggpo_${GGPO_SMOKE_PREFIX}_public_layout)
    add_test(NAME ${GGPO_SMOKE_PREFIX}_public_layout COMMAND ggpo_${GGPO_SMOKE_PREFIX}_public_layout)
    set_tests_properties(${GGPO_SMOKE_PREFIX}_public_layout PROPERTIES LABELS "native;abi")

    add_executable(ggpo_${GGPO_SMOKE_PREFIX}_packet_layout
        baseline/windows/packet_layout.cpp
        # UdpMsg's inline helpers ASSERT, which reports through diagnostics.
        ${PROJECT_SOURCE_DIR}/src/lib/ggpo/diagnostics.cpp
        platform/fake/platform_fake.cpp
        platform/fake/platform_fake.h
    )
    ggpo_configure_test(ggpo_${GGPO_SMOKE_PREFIX}_packet_layout)
    target_include_directories(ggpo_${GGPO_SMOKE_PREFIX}_packet_layout PRIVATE
        ${CMAKE_CURRENT_SOURCE_DIR}/platform/fake
    )
    add_test(NAME ${GGPO_SMOKE_PREFIX}_packet_layout COMMAND ggpo_${GGPO_SMOKE_PREFIX}_packet_layout)
    set_tests_properties(${GGPO_SMOKE_PREFIX}_packet_layout PROPERTIES LABELS "native;abi;protocol")

    # Shared builds freeze the dynamic ggpo_* export set like the DLL manifest.
    if(TARGET GGPO_shared)
        add_test(NAME ${GGPO_SMOKE_PREFIX}_exports
            COMMAND ${PYTHON_EXECUTABLE}
                    ${CMAKE_CURRENT_SOURCE_DIR}/baseline/linux/check_exports.py
                    $<TARGET_FILE:GGPO_shared>
                    ${CMAKE_CURRENT_SOURCE_DIR}/baseline/linux/exports.txt
        )
        set_tests_properties(${GGPO_SMOKE_PREFIX}_exports PROPERTIES LABELS "native;abi")
    endif()
endif()

# Runtime contracts: SyncTest isolates rollback, while peer loopback exercises
# the public session API through two processes and the platform's real UDP
# sockets.
set(GGPO_SYNCTEST_TARGET ggpo_${GGPO_SMOKE_PREFIX}_synctest_smoke)
add_executable(${GGPO_SYNCTEST_TARGET}
    smoke/synctest_smoke.cpp
    ${GGPO_SMOKE_COMMON}
)
ggpo_configure_test(${GGPO_SYNCTEST_TARGET})
target_link_libraries(${GGPO_SYNCTEST_TARGET} PRIVATE GGPO::GGPO)
file(MAKE_DIRECTORY ${CMAKE_CURRENT_BINARY_DIR}/synctest)
add_test(NAME ${GGPO_SMOKE_PREFIX}_synctest_smoke COMMAND ${GGPO_SYNCTEST_TARGET})
set_tests_properties(${GGPO_SMOKE_PREFIX}_synctest_smoke PROPERTIES
    WORKING_DIRECTORY ${CMAKE_CURRENT_BINARY_DIR}/synctest
    TIMEOUT 60
    LABELS "native;core"
)

set(GGPO_PEER_TARGET ggpo_${GGPO_SMOKE_PREFIX}_peer_smoke)
add_executable(${GGPO_PEER_TARGET}
    smoke/peer_smoke.cpp
    ${GGPO_SMOKE_COMMON}
)
ggpo_configure_test(${GGPO_PEER_TARGET})
target_link_libraries(${GGPO_PEER_TARGET} PRIVATE GGPO::GGPO)
# The same peer with the app-message API compiled in. Kept apart so the plain
# peer smoke imports only the frozen ABI (the Windows gate runs it against the
# baseline DLL).
set(GGPO_APP_PEER_TARGET ggpo_${GGPO_SMOKE_PREFIX}_app_peer_smoke)
add_executable(${GGPO_APP_PEER_TARGET}
    smoke/peer_smoke.cpp
    ${GGPO_SMOKE_COMMON}
)
ggpo_configure_test(${GGPO_APP_PEER_TARGET})
target_compile_definitions(${GGPO_APP_PEER_TARGET} PRIVATE GGPO_SMOKE_APP_MESSAGES)
target_link_libraries(${GGPO_APP_PEER_TARGET} PRIVATE GGPO::GGPO)
set(GGPO_PEER_PROCESS_TIMEOUT 45)
set(GGPO_PEER_CTEST_TIMEOUT 90)
if(ANDROID)
    # API 21's emulator can take substantially longer to launch two adb-backed
    # peers than current Android releases. Keep the execution bounded while
    # giving the same network contract enough time to complete.
    set(GGPO_PEER_PROCESS_TIMEOUT 120)
    set(GGPO_PEER_CTEST_TIMEOUT 180)
endif()
add_test(NAME ${GGPO_SMOKE_PREFIX}_peer_loopback
    COMMAND ${PYTHON_EXECUTABLE}
            ${CMAKE_CURRENT_SOURCE_DIR}/smoke/run_peer_smoke.py
            $<TARGET_FILE:${GGPO_PEER_TARGET}>
            --frames 180
            --timeout ${GGPO_PEER_PROCESS_TIMEOUT}
)
set_tests_properties(${GGPO_SMOKE_PREFIX}_peer_loopback PROPERTIES
    TIMEOUT ${GGPO_PEER_CTEST_TIMEOUT}
    LABELS "native;network"
)

if(WIN32)
    # The same loopback at Windows' default ~15.6 ms timer tick (no
    # timeBeginPeriod), as in a game that never raises the timer resolution.
    # About 15x slower, so it gets a longer budget.
    add_test(NAME ${GGPO_SMOKE_PREFIX}_peer_loopback_default_timer
        COMMAND ${PYTHON_EXECUTABLE}
                ${CMAKE_CURRENT_SOURCE_DIR}/smoke/run_peer_smoke.py
                $<TARGET_FILE:${GGPO_PEER_TARGET}>
                --frames 180
                --timeout 300
    )
    set_tests_properties(${GGPO_SMOKE_PREFIX}_peer_loopback_default_timer PROPERTIES
        ENVIRONMENT "GGPO_SMOKE_DEFAULT_TIMER=1"
        TIMEOUT 360
        LABELS "native;network;windows-timer"
    )
endif()

# Exercise the portable result schema and two-peer completion barrier locally.
add_test(NAME ${GGPO_SMOKE_PREFIX}_peer_schema2_loopback
    COMMAND ${PYTHON_EXECUTABLE}
            ${CMAKE_CURRENT_SOURCE_DIR}/e2e/run_schema2_loopback.py
            $<TARGET_FILE:${GGPO_PEER_TARGET}>
            --frames 180
            --timeout ${GGPO_PEER_PROCESS_TIMEOUT}
)
set_tests_properties(${GGPO_SMOKE_PREFIX}_peer_schema2_loopback PROPERTIES
    TIMEOUT ${GGPO_PEER_CTEST_TIMEOUT}
    LABELS "native;network"
)

# Negative contracts prove the runner rejects lifecycle and state failures.
add_test(NAME ${GGPO_SMOKE_PREFIX}_peer_negative_contracts
    COMMAND ${PYTHON_EXECUTABLE}
            ${CMAKE_CURRENT_SOURCE_DIR}/smoke/peer_runner_negative.py
            $<TARGET_FILE:${GGPO_PEER_TARGET}>
)
set_tests_properties(${GGPO_SMOKE_PREFIX}_peer_negative_contracts PROPERTIES
    TIMEOUT 45
    LABELS "native;negative"
)

# Since 1.1.0 a spectator learns that its host left: from the goodbye that
# ggpo_close_session sends, or after a 5-second timeout when the host goes
# silent. In-process over loopback; each case takes two ports from its base
# and its process id (spectator_smoke.cpp), so concurrent runs do not share.
set(GGPO_SPECTATOR_TARGET ggpo_${GGPO_SMOKE_PREFIX}_spectator_smoke)
add_executable(${GGPO_SPECTATOR_TARGET} smoke/spectator_smoke.cpp)
ggpo_configure_test(${GGPO_SPECTATOR_TARGET})
target_link_libraries(${GGPO_SPECTATOR_TARGET} PRIVATE GGPO::GGPO)
add_test(NAME ${GGPO_SMOKE_PREFIX}_spectator_host_close
    COMMAND ${GGPO_SPECTATOR_TARGET} close 24880)
set_tests_properties(${GGPO_SMOKE_PREFIX}_spectator_host_close PROPERTIES
    PASS_REGULAR_EXPRESSION "spectator smoke close: pass"
    FAIL_REGULAR_EXPRESSION "${GGPO_SANITIZER_FAIL_REGEX}"
    TIMEOUT 60
    LABELS "native;network")
add_test(NAME ${GGPO_SMOKE_PREFIX}_spectator_host_silent
    COMMAND ${GGPO_SPECTATOR_TARGET} silent 24882)
set_tests_properties(${GGPO_SMOKE_PREFIX}_spectator_host_silent PROPERTIES
    PASS_REGULAR_EXPRESSION "spectator smoke silent: pass"
    FAIL_REGULAR_EXPRESSION "${GGPO_SANITIZER_FAIL_REGEX}"
    TIMEOUT 60
    LABELS "native;network")

# Embedder-support contracts (doc/planning/2026-12-14-embedder_support).
# "master-failure" passes only on the failure measured on master; the
# milestone that fixes a contract switches it to "pass".
set(GGPO_SYNCTEST_MISMATCH_TARGET ggpo_${GGPO_SMOKE_PREFIX}_synctest_mismatch)
add_executable(${GGPO_SYNCTEST_MISMATCH_TARGET}
    smoke/synctest_mismatch.cpp
    ${GGPO_SMOKE_COMMON}
)
ggpo_configure_test(${GGPO_SYNCTEST_MISMATCH_TARGET})
target_link_libraries(${GGPO_SYNCTEST_MISMATCH_TARGET} PRIVATE GGPO::GGPO)

function(ggpo_add_embedder_contract contract executable expect)
    add_test(NAME ${GGPO_SMOKE_PREFIX}_embedder_${contract}
        COMMAND ${PYTHON_EXECUTABLE}
                ${CMAKE_CURRENT_SOURCE_DIR}/smoke/embedder_contracts.py
                ${contract} $<TARGET_FILE:${executable}>
                --expect ${expect}
                --timeout ${GGPO_PEER_PROCESS_TIMEOUT}
    )
    set_tests_properties(${GGPO_SMOKE_PREFIX}_embedder_${contract} PROPERTIES
        TIMEOUT ${GGPO_PEER_CTEST_TIMEOUT}
        LABELS "native;embedder"
    )
endfunction()

# Fixed by M3 (W5): closing a session says goodbye to running peers.
ggpo_add_embedder_contract(close-notice ${GGPO_PEER_TARGET} pass)
# Fixed by M1 (W1): padded frames are sent when the delay goes up.
ggpo_add_embedder_contract(delay-increase ${GGPO_PEER_TARGET} pass)
# Fixed by audit pass 4 (L1): a raise to GGPO_MAX_FRAME_DELAY fits the
# unacknowledged history. Uses the 1.1.0 ceiling API, so the app peer build.
ggpo_add_embedder_contract(max-delay-raise ${GGPO_APP_PEER_TARGET} pass)
# Fixed by M2 (W3, W4): results are queryable and logs are opt-in. The
# fixture's handler skips the Windows dialog, so it runs everywhere.
ggpo_add_embedder_contract(synctest-mismatch
    ${GGPO_SYNCTEST_MISMATCH_TARGET} pass)
# W6: application messages between real peers (added with M4).
ggpo_add_embedder_contract(app-messages ${GGPO_APP_PEER_TARGET} pass)
# Fixed by #43 (doc/planning/2026-11-26-no_input_disconnect): a peer that
# leaves before its first input. The app peer build installs the diagnostic
# handler, so an ASSERT never waits on a Windows dialog.
ggpo_add_embedder_contract(no-input-disconnect ${GGPO_APP_PEER_TARGET} pass)
# With the logs switched on, SyncTest still writes them.
file(MAKE_DIRECTORY ${CMAKE_CURRENT_BINARY_DIR}/synctest-logs)
add_test(NAME ${GGPO_SMOKE_PREFIX}_synctest_logging_opt_in
    COMMAND ${GGPO_SYNCTEST_MISMATCH_TARGET})
set_tests_properties(${GGPO_SMOKE_PREFIX}_synctest_logging_opt_in PROPERTIES
    ENVIRONMENT "GGPO_SMOKE_SYNCTEST_LOGS=1"
    WORKING_DIRECTORY ${CMAKE_CURRENT_BINARY_DIR}/synctest-logs
    PASS_REGULAR_EXPRESSION "synctest-mismatch: frames=60 synclog_files=[1-9]"
    FAIL_REGULAR_EXPRESSION "${GGPO_SANITIZER_FAIL_REGEX}"
    TIMEOUT 60
    LABELS "native;embedder")

# Since 1.1.0: with logging on, ggpo_log lines reach the frame's synclogs/
# file, and a mismatched frame is never reported as matching.
set(GGPO_SYNCTEST_LOG_TARGET ggpo_${GGPO_SMOKE_PREFIX}_synctest_log)
add_executable(${GGPO_SYNCTEST_LOG_TARGET}
    smoke/synctest_log.cpp
    ${GGPO_SMOKE_COMMON}
)
ggpo_configure_test(${GGPO_SYNCTEST_LOG_TARGET})
target_link_libraries(${GGPO_SYNCTEST_LOG_TARGET} PRIVATE GGPO::GGPO)
file(MAKE_DIRECTORY ${CMAKE_CURRENT_BINARY_DIR}/synctest-log)
add_test(NAME ${GGPO_SMOKE_PREFIX}_synctest_log_lines
    COMMAND ${GGPO_SYNCTEST_LOG_TARGET})
set_tests_properties(${GGPO_SMOKE_PREFIX}_synctest_log_lines PROPERTIES
    WORKING_DIRECTORY ${CMAKE_CURRENT_BINARY_DIR}/synctest-log
    PASS_REGULAR_EXPRESSION "synctest-log: ok"
    FAIL_REGULAR_EXPRESSION "for frame (2[1-9]|30) matches;${GGPO_SANITIZER_FAIL_REGEX}"
    TIMEOUT 60
    LABELS "native;embedder")

# When both flavors are built, GGPO::GGPO is the shared library.  Run the
# runtime smokes against the static library too so each lane covers both.
if(TARGET GGPO_shared AND TARGET GGPO_static)
    set(GGPO_STATIC_SYNCTEST_TARGET ggpo_${GGPO_SMOKE_PREFIX}_static_synctest_smoke)
    add_executable(${GGPO_STATIC_SYNCTEST_TARGET}
        smoke/synctest_smoke.cpp
        ${GGPO_SMOKE_COMMON}
    )
    ggpo_configure_test(${GGPO_STATIC_SYNCTEST_TARGET})
    target_link_libraries(${GGPO_STATIC_SYNCTEST_TARGET} PRIVATE GGPO::static)
    file(MAKE_DIRECTORY ${CMAKE_CURRENT_BINARY_DIR}/static-synctest)
    add_test(NAME ${GGPO_SMOKE_PREFIX}_static_synctest_smoke
        COMMAND ${GGPO_STATIC_SYNCTEST_TARGET})
    set_tests_properties(${GGPO_SMOKE_PREFIX}_static_synctest_smoke PROPERTIES
        WORKING_DIRECTORY ${CMAKE_CURRENT_BINARY_DIR}/static-synctest
        TIMEOUT 60
        LABELS "native;core;static"
    )

    set(GGPO_STATIC_PEER_TARGET ggpo_${GGPO_SMOKE_PREFIX}_static_peer_smoke)
    add_executable(${GGPO_STATIC_PEER_TARGET}
        smoke/peer_smoke.cpp
        ${GGPO_SMOKE_COMMON}
    )
    ggpo_configure_test(${GGPO_STATIC_PEER_TARGET})
    target_link_libraries(${GGPO_STATIC_PEER_TARGET} PRIVATE GGPO::static)
    add_test(NAME ${GGPO_SMOKE_PREFIX}_static_peer_loopback
        COMMAND ${PYTHON_EXECUTABLE}
                ${CMAKE_CURRENT_SOURCE_DIR}/smoke/run_peer_smoke.py
                $<TARGET_FILE:${GGPO_STATIC_PEER_TARGET}>
                --frames 180
                --timeout ${GGPO_PEER_PROCESS_TIMEOUT}
    )
    set_tests_properties(${GGPO_SMOKE_PREFIX}_static_peer_loopback PROPERTIES
        TIMEOUT ${GGPO_PEER_CTEST_TIMEOUT}
        LABELS "native;network;static"
    )
    set(GGPO_STATIC_RUNTIME_TEST_TARGETS
        ${GGPO_STATIC_SYNCTEST_TARGET} ${GGPO_STATIC_PEER_TARGET})
endif()

# Build the production rollback core against a deterministic adapter. This is
# intentionally a separate static library: it proves SyncTest does not acquire
# Win32/Winsock behavior through an accidental transitive dependency.
include(${PROJECT_SOURCE_DIR}/src/CMakeSources.cmake)
set(GGPO_FAKE_CORE_RELATIVE_SOURCES ${GGPO_LIB_SRC})
list(REMOVE_ITEM GGPO_FAKE_CORE_RELATIVE_SOURCES
    "lib/ggpo/platform_windows.cpp"
    "lib/ggpo/platform_posix.cpp"
)
set(GGPO_FAKE_CORE_SOURCES)
foreach(source ${GGPO_FAKE_CORE_RELATIVE_SOURCES})
    list(APPEND GGPO_FAKE_CORE_SOURCES "${PROJECT_SOURCE_DIR}/src/${source}")
endforeach()

add_library(ggpo_fake_core STATIC
    ${GGPO_FAKE_CORE_SOURCES}
    platform/fake/platform_fake.cpp
    platform/fake/platform_fake.h
)
ggpo_configure_static_test(ggpo_fake_core)
if(MSVC)
    target_compile_options(ggpo_fake_core PRIVATE "/WX")
endif()
target_compile_definitions(ggpo_fake_core PRIVATE _CRT_SECURE_NO_WARNINGS)
target_include_directories(ggpo_fake_core PRIVATE
    ${PROJECT_SOURCE_DIR}/src/include
    ${PROJECT_SOURCE_DIR}/src/lib/ggpo
)

add_executable(ggpo_fake_core_synctest
    smoke/synctest_smoke.cpp
    ${GGPO_SMOKE_COMMON}
)
ggpo_configure_static_test(ggpo_fake_core_synctest)
target_include_directories(ggpo_fake_core_synctest PRIVATE
    ${PROJECT_SOURCE_DIR}/src/include
    ${PROJECT_SOURCE_DIR}/src/lib/ggpo
    ${CMAKE_CURRENT_SOURCE_DIR}/smoke
)
target_link_libraries(ggpo_fake_core_synctest PRIVATE ggpo_fake_core)
file(MAKE_DIRECTORY ${CMAKE_CURRENT_BINARY_DIR}/fake-synctest)
add_test(NAME fake_platform_synctest COMMAND ggpo_fake_core_synctest)
set_tests_properties(fake_platform_synctest PROPERTIES
    WORKING_DIRECTORY ${CMAKE_CURRENT_BINARY_DIR}/fake-synctest
    TIMEOUT 60
    LABELS "portable;core"
)

add_executable(ggpo_fake_platform_contract
    platform/fake/platform_fake_test.cpp
)
ggpo_configure_static_test(ggpo_fake_platform_contract)
target_include_directories(ggpo_fake_platform_contract PRIVATE
    ${PROJECT_SOURCE_DIR}/src/lib/ggpo
    ${CMAKE_CURRENT_SOURCE_DIR}/platform/fake
)
target_link_libraries(ggpo_fake_platform_contract PRIVATE ggpo_fake_core)
add_test(NAME fake_platform_contract COMMAND ggpo_fake_platform_contract)
set_tests_properties(fake_platform_contract PROPERTIES LABELS "portable;platform")

# Focused portable-core contracts run against production algorithms and the
# deterministic fake adapter; no native clock, socket, or filesystem is used.
function(ggpo_add_portable_contract target source test_name)
    add_executable(${target} ${source})
    ggpo_configure_static_test(${target})
    target_link_libraries(${target} PRIVATE ggpo_fake_core)
    add_test(NAME ${test_name} COMMAND ${target})
    set_tests_properties(${test_name} PROPERTIES LABELS "portable;core")
endfunction()

ggpo_add_portable_contract(ggpo_input_queue_contract
    unit/input_queue_test.cpp input_queue_contract)
ggpo_add_portable_contract(ggpo_confirmed_input_limits
    unit/confirmed_input_limits_test.cpp confirmed_input_limits)
target_compile_features(ggpo_confirmed_input_limits PRIVATE cxx_std_11)
target_include_directories(ggpo_confirmed_input_limits PRIVATE
    ${CMAKE_CURRENT_SOURCE_DIR}/platform/fake)
set_tests_properties(confirmed_input_limits PROPERTIES
    PASS_REGULAR_EXPRESSION "confirmed input limits: pass"
    FAIL_REGULAR_EXPRESSION "${GGPO_SANITIZER_FAIL_REGEX}")
ggpo_add_portable_contract(ggpo_sync_contract
    unit/sync_contract_test.cpp sync_contract)
ggpo_add_portable_contract(ggpo_timesync_contract
    unit/timesync_test.cpp timesync_contract)
ggpo_add_portable_contract(ggpo_core_utilities_contract
    unit/core_utilities_test.cpp core_utilities_contract)
ggpo_add_portable_contract(ggpo_udp_send_contract
    unit/udp_send_test.cpp udp_send_contract)
target_include_directories(ggpo_udp_send_contract PRIVATE
    ${CMAKE_CURRENT_SOURCE_DIR}/platform/fake)
# Require the explicit pass line as well as the exit status.
set_tests_properties(udp_send_contract PROPERTIES
    PASS_REGULAR_EXPRESSION "udp send contract: pass"
    FAIL_REGULAR_EXPRESSION "${GGPO_SANITIZER_FAIL_REGEX}")
ggpo_add_portable_contract(ggpo_udp_receive_contract
    unit/udp_receive_test.cpp udp_receive_contract)
target_include_directories(ggpo_udp_receive_contract PRIVATE
    ${CMAKE_CURRENT_SOURCE_DIR}/platform/fake)
# Require the explicit pass line as well as the exit status.
set_tests_properties(udp_receive_contract PROPERTIES
    PASS_REGULAR_EXPRESSION "udp receive contract: pass"
    FAIL_REGULAR_EXPRESSION "${GGPO_SANITIZER_FAIL_REGEX}")
ggpo_add_portable_contract(ggpo_goodbye_contract
    unit/goodbye_test.cpp goodbye_contract)
target_include_directories(ggpo_goodbye_contract PRIVATE
    ${CMAKE_CURRENT_SOURCE_DIR}/platform/fake)
set_tests_properties(goodbye_contract PROPERTIES
    PASS_REGULAR_EXPRESSION "goodbye contract: pass"
    FAIL_REGULAR_EXPRESSION "${GGPO_SANITIZER_FAIL_REGEX}")
ggpo_add_portable_contract(ggpo_app_message_contract
    unit/app_message_test.cpp app_message_contract)
target_include_directories(ggpo_app_message_contract PRIVATE
    ${CMAKE_CURRENT_SOURCE_DIR}/platform/fake)
set_tests_properties(app_message_contract PROPERTIES
    PASS_REGULAR_EXPRESSION "app message contract: pass"
    FAIL_REGULAR_EXPRESSION "${GGPO_SANITIZER_FAIL_REGEX}")
set_property(TEST app_message_contract APPEND PROPERTY LABELS protocol)
ggpo_add_portable_contract(ggpo_protocol_contract
    unit/protocol_test.cpp protocol_contract)
set_property(TEST protocol_contract APPEND PROPERTY LABELS protocol)
# Since 1.1.0: bad Input packets are dropped, a peer that stops
# acknowledging is disconnected, and the timers survive the clock wrap.
ggpo_add_portable_contract(ggpo_robustness_contract
    unit/robustness_test.cpp robustness_contract)
target_include_directories(ggpo_robustness_contract PRIVATE
    ${CMAKE_CURRENT_SOURCE_DIR}/platform/fake)
# Require the explicit pass line as well as the exit status.
set_tests_properties(robustness_contract PROPERTIES
    PASS_REGULAR_EXPRESSION "robustness contract: pass"
    FAIL_REGULAR_EXPRESSION "${GGPO_SANITIZER_FAIL_REGEX}")
set_property(TEST robustness_contract APPEND PROPERTY LABELS protocol)

# Public wrappers run against production backends and the fake platform so
# lifecycle/error contracts remain deterministic and socket-free.
# Since 1.1.0 a single-config configure without CMAKE_BUILD_TYPE is Release.
# Native builds only: a cross toolchain file may not configure standalone.
if(NOT CMAKE_CROSSCOMPILING)
    add_test(NAME default_build_type_contract
        COMMAND ${PYTHON_EXECUTABLE}
                ${CMAKE_CURRENT_SOURCE_DIR}/contract/default_build_type.py
                ${GGPO_TEST_CMAKE} ${CMAKE_GENERATOR} ${PROJECT_SOURCE_DIR}
                ${CMAKE_CURRENT_BINARY_DIR}
    )
    set_tests_properties(default_build_type_contract PROPERTIES
        TIMEOUT 120
        LABELS "portable;build")
endif()

# Since 1.1.0: embedding with add_subdirectory, a changed BUILD_SHARED_LIBS,
# GGPO_BUILD_SDK=OFF against an installed SDK, and ggpo_check's dependencies
# (tests/contract/cmake_contract.py).  Each section configures, and some
# build, a scratch tree of their own.
if(NOT CMAKE_CROSSCOMPILING)
    if(CMAKE_GENERATOR_PLATFORM)
        set(GGPO_CONTRACT_PLATFORM ${CMAKE_GENERATOR_PLATFORM})
    else()
        set(GGPO_CONTRACT_PLATFORM -)
    endif()
    set(GGPO_CMAKE_SECTIONS embed shared-libs check-deps python embed-output embed-tests test-tools)
    # Vector War, which sdk-off configures, doesn't build with MinGW.
    if(NOT MINGW)
        list(APPEND GGPO_CMAKE_SECTIONS sdk-off)
    endif()
    # Audit pass 4: a /MT parent embeds static GGPO (MSVC only).
    if(MSVC)
        list(APPEND GGPO_CMAKE_SECTIONS embed-mt)
    endif()
    foreach(GGPO_CMAKE_SECTION ${GGPO_CMAKE_SECTIONS})
        add_test(NAME cmake_${GGPO_CMAKE_SECTION}_contract
            COMMAND ${PYTHON_EXECUTABLE}
                    ${CMAKE_CURRENT_SOURCE_DIR}/contract/cmake_contract.py
                    ${GGPO_TEST_CMAKE} ${CMAKE_GENERATOR} ${GGPO_CONTRACT_PLATFORM}
                    ${PROJECT_SOURCE_DIR}
                    ${CMAKE_CURRENT_BINARY_DIR}/cmake-${GGPO_CMAKE_SECTION}
                    ${GGPO_TEST_C_COMPILER} ${GGPO_TEST_CXX_COMPILER}
                    -- ${GGPO_CMAKE_SECTION}
        )
        set_tests_properties(cmake_${GGPO_CMAKE_SECTION}_contract PROPERTIES
            PASS_REGULAR_EXPRESSION "cmake contract: pass"
            FAIL_REGULAR_EXPRESSION "cmake contract failed"
            TIMEOUT 900
            LABELS "portable;build")
    endforeach()
endif()

add_executable(ggpo_public_api_contract
    contract/public_api_contract_test.cpp
)
ggpo_configure_static_test(ggpo_public_api_contract)
target_link_libraries(ggpo_public_api_contract PRIVATE ggpo_fake_core)
add_test(NAME public_api_contract COMMAND ggpo_public_api_contract)
set_tests_properties(public_api_contract PROPERTIES LABELS "portable;api")

# Diagnostic handler and SyncTest results (embedder plan W3, W4). A failed
# ASSERT exits with EXIT_FAILURE; the cases below that predate that require
# their explicit result line, and the *_exit cases add the exit status.
add_executable(ggpo_diagnostics_contract contract/diagnostics_contract_test.cpp)
ggpo_configure_static_test(ggpo_diagnostics_contract)
target_include_directories(ggpo_diagnostics_contract PRIVATE
    ${CMAKE_CURRENT_SOURCE_DIR}/platform/fake)
target_link_libraries(ggpo_diagnostics_contract PRIVATE ggpo_fake_core)
add_test(NAME diagnostics_contract
    COMMAND ggpo_diagnostics_contract network)
set_tests_properties(diagnostics_contract PROPERTIES
    PASS_REGULAR_EXPRESSION "diagnostics contract network: pass"
    FAIL_REGULAR_EXPRESSION "${GGPO_SANITIZER_FAIL_REGEX}"
    LABELS "portable;api")
add_test(NAME diagnostics_assert_suppressed_contract
    COMMAND ggpo_diagnostics_contract assert-suppress)
set_tests_properties(diagnostics_assert_suppressed_contract PROPERTIES
    PASS_REGULAR_EXPRESSION "assertion: handler_calls=1 kind=0 default_ui=0 message_ok=1"
    FAIL_REGULAR_EXPRESSION "unreachable;${GGPO_SANITIZER_FAIL_REGEX}"
    LABELS "portable;api")
add_test(NAME diagnostics_assert_default_contract
    COMMAND ggpo_diagnostics_contract assert-default)
set_tests_properties(diagnostics_assert_default_contract PROPERTIES
    PASS_REGULAR_EXPRESSION "assertion: handler_calls=1 kind=0 default_ui=1 message_ok=1"
    FAIL_REGULAR_EXPRESSION "unreachable;${GGPO_SANITIZER_FAIL_REGEX}"
    LABELS "portable;api")
# The platform's trace is reported whether or not the handler took over, and
# the process exits with EXIT_FAILURE (1) in both cases.
set(GGPO_ASSERTION_PROCESS ${CMAKE_CURRENT_SOURCE_DIR}/contract/assertion_process.py)
add_test(NAME diagnostics_assert_suppressed_exit
    COMMAND ${PYTHON_EXECUTABLE} ${GGPO_ASSERTION_PROCESS} --exit 1
            --expect "handler_calls=1 kind=0 default_ui=0 message_ok=1 reports=1"
            --reject "unreachable"
            -- $<TARGET_FILE:ggpo_diagnostics_contract> assert-suppress)
add_test(NAME diagnostics_assert_default_exit
    COMMAND ${PYTHON_EXECUTABLE} ${GGPO_ASSERTION_PROCESS} --exit 1
            --expect "handler_calls=1 kind=0 default_ui=1 message_ok=1 reports=1"
            --reject "unreachable"
            -- $<TARGET_FILE:ggpo_diagnostics_contract> assert-default)
set_tests_properties(diagnostics_assert_suppressed_exit diagnostics_assert_default_exit
    PROPERTIES LABELS "portable;api")

# Application-message API error codes (embedder plan W6).
add_executable(ggpo_app_message_api_contract contract/app_message_api_test.cpp)
ggpo_configure_static_test(ggpo_app_message_api_contract)
target_include_directories(ggpo_app_message_api_contract PRIVATE
    ${CMAKE_CURRENT_SOURCE_DIR}/platform/fake)
target_link_libraries(ggpo_app_message_api_contract PRIVATE ggpo_fake_core)
add_test(NAME app_message_api_contract COMMAND ggpo_app_message_api_contract)
set_tests_properties(app_message_api_contract PROPERTIES
    PASS_REGULAR_EXPRESSION "app message api contract: pass"
    FAIL_REGULAR_EXPRESSION "${GGPO_SANITIZER_FAIL_REGEX}"
    LABELS "portable;api")

# Compile one assertion source against both the fake and selected native
# adapters so platform drift cannot hide behind OS-specific test logic.
add_executable(ggpo_fake_platform_conformance
    platform/conformance/platform_conformance_test.cpp)
ggpo_configure_static_test(ggpo_fake_platform_conformance)
target_link_libraries(ggpo_fake_platform_conformance PRIVATE ggpo_fake_core)
add_test(NAME fake_platform_conformance COMMAND ggpo_fake_platform_conformance)
set_tests_properties(fake_platform_conformance PROPERTIES LABELS "portable;platform")

add_executable(ggpo_native_platform_conformance
    platform/conformance/platform_conformance_test.cpp)
ggpo_configure_test(ggpo_native_platform_conformance)
# Exercise the selected adapter directly.  Platform helpers are internal
# implementation details and therefore are not exported by the Windows DLL.
ggpo_configure_platform(ggpo_native_platform_conformance)
add_test(NAME ${GGPO_SMOKE_PREFIX}_platform_conformance
    COMMAND ggpo_native_platform_conformance)

# W8: a send to a closed port must not fail the next receive (real sockets).
add_executable(ggpo_native_receive_contract platform/native_receive_test.cpp)
ggpo_configure_test(ggpo_native_receive_contract)
ggpo_configure_platform(ggpo_native_receive_contract)
add_test(NAME ${GGPO_SMOKE_PREFIX}_native_receive_contract
    COMMAND ggpo_native_receive_contract)
set_tests_properties(${GGPO_SMOKE_PREFIX}_native_receive_contract PROPERTIES
    PASS_REGULAR_EXPRESSION "native receive contract: pass"
    FAIL_REGULAR_EXPRESSION "${GGPO_SANITIZER_FAIL_REGEX}"
    LABELS "native;platform;network")
set_tests_properties(${GGPO_SMOKE_PREFIX}_platform_conformance
    PROPERTIES LABELS "native;platform")

# A failed ASSERT on the real adapter (W3, D1): exit status 1, and on POSIX
# the stderr trace even when the handler took over. Windows runs only the
# handler case, since the default opens a modal message box.
add_executable(ggpo_native_assert_contract
    platform/native_assert_test.cpp
    ${PROJECT_SOURCE_DIR}/src/lib/ggpo/diagnostics.cpp
    ${PROJECT_SOURCE_DIR}/src/lib/ggpo/log.cpp)
ggpo_configure_test(ggpo_native_assert_contract)
ggpo_configure_platform(ggpo_native_assert_contract)
set(GGPO_ASSERT_TRACE "GGPO assertion failed: Assertion: 1 == 2")
if(WIN32)
    add_test(NAME ${GGPO_SMOKE_PREFIX}_native_assert_suppressed
        COMMAND ${PYTHON_EXECUTABLE} ${GGPO_ASSERTION_PROCESS} --exit 1
                --expect "native assertion: handler_calls=1"
                --reject "unreachable" --reject "${GGPO_ASSERT_TRACE}"
                -- $<TARGET_FILE:ggpo_native_assert_contract> suppress)
    set_tests_properties(${GGPO_SMOKE_PREFIX}_native_assert_suppressed
        PROPERTIES LABELS "native;platform;api")
else()
    add_test(NAME ${GGPO_SMOKE_PREFIX}_native_assert_suppressed
        COMMAND ${PYTHON_EXECUTABLE} ${GGPO_ASSERTION_PROCESS} --exit 1
                --expect "native assertion: handler_calls=1"
                --expect "${GGPO_ASSERT_TRACE}"
                --reject "unreachable" --reject "stopped for a debugger"
                -- $<TARGET_FILE:ggpo_native_assert_contract> suppress)
    add_test(NAME ${GGPO_SMOKE_PREFIX}_native_assert_default
        COMMAND ${PYTHON_EXECUTABLE} ${GGPO_ASSERTION_PROCESS} --exit 1
                --expect "native assertion: handler_calls=0"
                --expect "${GGPO_ASSERT_TRACE}"
                --reject "unreachable" --reject "stopped for a debugger"
                -- $<TARGET_FILE:ggpo_native_assert_contract> default)
    # ggpo.debugger.wait stops the process (SIGSTOP) after the trace, even
    # when the handler took over; SIGCONT lets it exit. Skipped (77) under
    # the Android device launcher, which cannot stop a remote process.
    add_test(NAME ${GGPO_SMOKE_PREFIX}_native_assert_debugger_wait
        COMMAND ${PYTHON_EXECUTABLE} ${GGPO_ASSERTION_PROCESS} --exit 1
                --debugger-wait
                --expect "native assertion: handler_calls=1"
                --expect "${GGPO_ASSERT_TRACE}"
                --expect "process [0-9]+ stopped for a debugger"
                --reject "unreachable"
                -- $<TARGET_FILE:ggpo_native_assert_contract> suppress)
    set_tests_properties(
        ${GGPO_SMOKE_PREFIX}_native_assert_suppressed
        ${GGPO_SMOKE_PREFIX}_native_assert_default
        ${GGPO_SMOKE_PREFIX}_native_assert_debugger_wait
        PROPERTIES LABELS "native;platform;api")
    set_tests_properties(${GGPO_SMOKE_PREFIX}_native_assert_debugger_wait
        PROPERTIES SKIP_RETURN_CODE 77 TIMEOUT 120)
endif()

# SyncTest mismatches take the same path: the fixture's handler takes over,
# so Windows shows no message box, while POSIX still writes each mismatch to
# stderr. The session runs on and the fixture exits 0.
file(MAKE_DIRECTORY ${CMAKE_CURRENT_BINARY_DIR}/synctest-trace)
if(WIN32)
    set(GGPO_MISMATCH_TRACE_CHECK --reject "GGPO assertion failed: Checksum for frame")
else()
    set(GGPO_MISMATCH_TRACE_CHECK --expect "GGPO assertion failed: Checksum for frame 30 ")
endif()
add_test(NAME ${GGPO_SMOKE_PREFIX}_synctest_mismatch_trace
    COMMAND ${PYTHON_EXECUTABLE} ${GGPO_ASSERTION_PROCESS} --exit 0
            --expect "synctest-mismatch: frames=60"
            ${GGPO_MISMATCH_TRACE_CHECK}
            -- $<TARGET_FILE:${GGPO_SYNCTEST_MISMATCH_TARGET}>)
set_tests_properties(${GGPO_SMOKE_PREFIX}_synctest_mismatch_trace PROPERTIES
    WORKING_DIRECTORY ${CMAKE_CURRENT_BINARY_DIR}/synctest-trace
    TIMEOUT 60
    LABELS "native;embedder")

# Exercise the sample's real deterministic simulation without a window. This
# freezes the state path before the interactive host is made portable.
add_executable(ggpo_vectorwar_state_contract
    vectorwar/gamestate_contract_test.cpp
    ${PROJECT_SOURCE_DIR}/src/apps/vectorwar/gamestate.cpp
    ${PROJECT_SOURCE_DIR}/src/apps/vectorwar/state_contract.cpp
)
ggpo_configure_static_test(ggpo_vectorwar_state_contract)
target_include_directories(ggpo_vectorwar_state_contract PRIVATE
    ${PROJECT_SOURCE_DIR}/src/apps/vectorwar
)
target_link_libraries(ggpo_vectorwar_state_contract PRIVATE ggpo_fake_core)
add_test(NAME vectorwar_state_contract COMMAND ggpo_vectorwar_state_contract)
set_tests_properties(vectorwar_state_contract PROPERTIES
    LABELS "portable;sample;vectorwar-gameplay")

# Shared gameplay layer: exact cardinal initialization must be bit-stable on
# every supported compiler before networking or platform services participate.
# Vector War networking: matchmaking codec checked against the server's
# shared protocol vectors, SipHash, hole-punching probes and the path selector.
include(${PROJECT_SOURCE_DIR}/src/apps/vectorwar/CMakeSources.cmake)
set(GGPO_VECTORWAR_NET_SOURCES)
foreach(source ${GGPO_EXAMPLES_VECTORWAR_NET_SRC})
    list(APPEND GGPO_VECTORWAR_NET_SOURCES "${PROJECT_SOURCE_DIR}/src/apps/vectorwar/${source}")
endforeach()
set(GGPO_NET_VECTORS_JSON ${PROJECT_SOURCE_DIR}/services/matchmaking/protocol_vectors.json)
set(GGPO_NET_VECTORS_INC ${CMAKE_CURRENT_BINARY_DIR}/vectorwar/net_vectors.inc)
add_custom_command(
    OUTPUT ${GGPO_NET_VECTORS_INC}
    COMMAND ${CMAKE_COMMAND} -E make_directory ${CMAKE_CURRENT_BINARY_DIR}/vectorwar
    COMMAND ${PYTHON_EXECUTABLE} ${CMAKE_CURRENT_SOURCE_DIR}/vectorwar/gen_net_vectors.py
            ${GGPO_NET_VECTORS_JSON} ${GGPO_NET_VECTORS_INC}
    DEPENDS ${CMAKE_CURRENT_SOURCE_DIR}/vectorwar/gen_net_vectors.py ${GGPO_NET_VECTORS_JSON}
    COMMENT "Generating Vector War protocol vector checks"
)
add_executable(ggpo_vectorwar_net_contract
    vectorwar/net_contract_test.cpp
    ${GGPO_NET_VECTORS_INC}
    ${GGPO_VECTORWAR_NET_SOURCES}
)
ggpo_configure_static_test(ggpo_vectorwar_net_contract)
target_include_directories(ggpo_vectorwar_net_contract PRIVATE
    ${PROJECT_SOURCE_DIR}/src/apps/vectorwar/net
    ${CMAKE_CURRENT_BINARY_DIR}/vectorwar
)
add_test(NAME vectorwar_net_contract COMMAND ggpo_vectorwar_net_contract)
set_tests_properties(vectorwar_net_contract PROPERTIES
    LABELS "portable;sample;matchmaking")

# The in-game legend: row text, platform numbering, colors and the font.
add_executable(ggpo_vectorwar_legend_contract
    vectorwar/legend_contract_test.cpp
    ${PROJECT_SOURCE_DIR}/src/apps/vectorwar/vw_legend.cpp
)
ggpo_configure_static_test(ggpo_vectorwar_legend_contract)
target_include_directories(ggpo_vectorwar_legend_contract PRIVATE
    ${PROJECT_SOURCE_DIR}/src/apps/vectorwar
    ${PROJECT_SOURCE_DIR}/src/apps/vectorwar/net
)
add_test(NAME vectorwar_legend_contract COMMAND ggpo_vectorwar_legend_contract)
set_tests_properties(vectorwar_legend_contract PROPERTIES
    LABELS "portable;sample;legend")

# The start screen's fields map to the command-line arguments.
add_executable(ggpo_vectorwar_start_form_contract
    vectorwar/start_form_contract_test.cpp
    ${PROJECT_SOURCE_DIR}/src/apps/vectorwar/vw_start_form.cpp
)
ggpo_configure_static_test(ggpo_vectorwar_start_form_contract)
target_include_directories(ggpo_vectorwar_start_form_contract PRIVATE
    ${PROJECT_SOURCE_DIR}/src/apps/vectorwar
)
if(MSVC)
    target_compile_definitions(ggpo_vectorwar_start_form_contract PRIVATE _CRT_SECURE_NO_WARNINGS)
endif()
add_test(NAME vectorwar_start_form_contract COMMAND ggpo_vectorwar_start_form_contract)
set_tests_properties(vectorwar_start_form_contract PROPERTIES
    LABELS "portable;sample;start-screen")

# The headless ready file: retries, failure streaks and the 2 s budget
# (audit pass 4).
add_executable(ggpo_vectorwar_ready_file_contract
    vectorwar/ready_file_contract_test.cpp
)
ggpo_configure_static_test(ggpo_vectorwar_ready_file_contract)
target_include_directories(ggpo_vectorwar_ready_file_contract PRIVATE
    ${PROJECT_SOURCE_DIR}/src/apps/vectorwar
)
add_test(NAME vectorwar_ready_file_contract COMMAND ggpo_vectorwar_ready_file_contract)
set_tests_properties(vectorwar_ready_file_contract PROPERTIES
    PASS_REGULAR_EXPRESSION "ready file contract: pass"
    LABELS "portable;sample")

# Hole punching with relay fallback end to end on loopback: the real server
# and one path proxy per player with a stand-in for GGPO. Native builds only:
# a cross-compiled tool cannot reach the host's loopback server.
if(NOT CMAKE_CROSSCOMPILING)
    set(GGPO_VECTORWAR_NET_IO_SOURCES)
    foreach(source ${GGPO_EXAMPLES_VECTORWAR_NET_IO_SRC})
        list(APPEND GGPO_VECTORWAR_NET_IO_SOURCES "${PROJECT_SOURCE_DIR}/src/apps/vectorwar/${source}")
    endforeach()
    add_executable(ggpo_vectorwar_net_proxy_tool
        vectorwar/net_proxy_tool.cpp
        ${GGPO_VECTORWAR_NET_SOURCES}
        ${GGPO_VECTORWAR_NET_IO_SOURCES}
    )
    ggpo_configure_static_test(ggpo_vectorwar_net_proxy_tool)
    target_include_directories(ggpo_vectorwar_net_proxy_tool PRIVATE
        ${PROJECT_SOURCE_DIR}/src/apps/vectorwar/net)
    if(WIN32)
        target_link_libraries(ggpo_vectorwar_net_proxy_tool PRIVATE ws2_32)
    else()
        find_package(Threads REQUIRED)
        target_link_libraries(ggpo_vectorwar_net_proxy_tool PRIVATE Threads::Threads)
    endif()
    add_test(NAME vectorwar_net_proxy_loopback
        COMMAND ${PYTHON_EXECUTABLE} ${CMAKE_CURRENT_SOURCE_DIR}/vectorwar/run_proxy_loopback.py
                $<TARGET_FILE:ggpo_vectorwar_net_proxy_tool>
                ${PROJECT_SOURCE_DIR}/services/matchmaking)
    set_tests_properties(vectorwar_net_proxy_loopback PROPERTIES
        TIMEOUT 120
        LABELS "native;network;sample;matchmaking")
    # Fifth audit pass: the path proxy routes data from a LAN address two
    # players share to the one validated there (loopback sockets only).
    add_executable(ggpo_vectorwar_path_proxy_contract
        vectorwar/path_proxy_contract_test.cpp
        ${GGPO_VECTORWAR_NET_SOURCES}
        ${GGPO_VECTORWAR_NET_IO_SOURCES}
    )
    ggpo_configure_static_test(ggpo_vectorwar_path_proxy_contract)
    target_include_directories(ggpo_vectorwar_path_proxy_contract PRIVATE
        ${PROJECT_SOURCE_DIR}/src/apps/vectorwar/net)
    if(WIN32)
        target_link_libraries(ggpo_vectorwar_path_proxy_contract PRIVATE ws2_32)
    else()
        target_link_libraries(ggpo_vectorwar_path_proxy_contract PRIVATE Threads::Threads)
    endif()
    add_test(NAME vectorwar_path_proxy_contract COMMAND ggpo_vectorwar_path_proxy_contract)
    set_tests_properties(vectorwar_path_proxy_contract PROPERTIES
        PASS_REGULAR_EXPRESSION "vectorwar-path-proxy: shared LAN candidates route"
        TIMEOUT 30
        LABELS "native;sample;matchmaking")
endif()

add_executable(ggpo_vectorwar_gameplay_contract
    vectorwar/gameplay_determinism_test.cpp
    ${PROJECT_SOURCE_DIR}/src/apps/vectorwar/gamestate.cpp
    ${PROJECT_SOURCE_DIR}/src/apps/vectorwar/state_contract.cpp
)
ggpo_configure_static_test(ggpo_vectorwar_gameplay_contract)
target_include_directories(ggpo_vectorwar_gameplay_contract PRIVATE
    ${PROJECT_SOURCE_DIR}/src/apps/vectorwar
)
target_link_libraries(ggpo_vectorwar_gameplay_contract PRIVATE ggpo_fake_core)
add_test(NAME vectorwar_gameplay_contract COMMAND ggpo_vectorwar_gameplay_contract)
set_tests_properties(vectorwar_gameplay_contract PROPERTIES
    LABELS "portable;sample;vectorwar-gameplay")

# Native-host layer: compile and execute each platform's clock/sleep branch and
# freeze the headless adapter's bounds, input, renderer and diagnostics contract.
add_executable(ggpo_vectorwar_native_host_contract
    vectorwar/native_host_contract_test.cpp
    ${PROJECT_SOURCE_DIR}/src/apps/vectorwar/headless_host.cpp
)
ggpo_configure_test(ggpo_vectorwar_native_host_contract)
target_include_directories(ggpo_vectorwar_native_host_contract PRIVATE
    ${PROJECT_SOURCE_DIR}/src/apps/vectorwar
)
target_link_libraries(ggpo_vectorwar_native_host_contract PRIVATE GGPO::GGPO)
add_test(NAME ${GGPO_SMOKE_PREFIX}_vectorwar_native_host_contract
    COMMAND ggpo_vectorwar_native_host_contract)
set_tests_properties(${GGPO_SMOKE_PREFIX}_vectorwar_native_host_contract PROPERTIES
    LABELS "native;platform;sample;vectorwar-host")

if(MSVC)
    # Built from Vector War's Win32/GDI frontend, which MinGW does not build.
    add_executable(ggpo_vectorwar_win32_host_contract
        vectorwar/win32_host_contract_test.cpp
        ${PROJECT_SOURCE_DIR}/src/apps/vectorwar/win32_host.cpp
        ${PROJECT_SOURCE_DIR}/src/apps/vectorwar/gdi_renderer.cpp
        ${PROJECT_SOURCE_DIR}/src/apps/vectorwar/ggpo_perfmon.cpp
        ${PROJECT_SOURCE_DIR}/src/apps/vectorwar/gamestate.cpp
        ${PROJECT_SOURCE_DIR}/src/apps/vectorwar/vw_legend.cpp
        ${PROJECT_SOURCE_DIR}/src/apps/vectorwar/vw_start_form.cpp
        ${PROJECT_SOURCE_DIR}/src/apps/vectorwar/win32_start_dialog.cpp
        ${PROJECT_SOURCE_DIR}/src/apps/vectorwar/VectorWar.rc
    )
    ggpo_configure_test(ggpo_vectorwar_win32_host_contract)
    target_compile_definitions(ggpo_vectorwar_win32_host_contract PRIVATE
        _UNICODE UNICODE _CRT_SECURE_NO_WARNINGS)
    target_include_directories(ggpo_vectorwar_win32_host_contract PRIVATE
        ${PROJECT_SOURCE_DIR}/src/apps/vectorwar
    )
    target_link_libraries(ggpo_vectorwar_win32_host_contract PRIVATE GGPO::GGPO)
    add_test(NAME windows_vectorwar_gui_host_contract
        COMMAND ggpo_vectorwar_win32_host_contract)
    set_tests_properties(windows_vectorwar_gui_host_contract PROPERTIES
        LABELS "native;platform;sample;vectorwar-host")
elseif(TARGET VectorWar)
    # find_package targets are directory-scoped; resolve SDL2 here as well.
    find_package(SDL2 REQUIRED)
    add_executable(ggpo_vectorwar_sdl_host_contract
        vectorwar/sdl_host_contract_test.cpp
        ${PROJECT_SOURCE_DIR}/src/apps/vectorwar/sdl_host.cpp
        ${PROJECT_SOURCE_DIR}/src/apps/vectorwar/sdl_renderer.cpp
        ${PROJECT_SOURCE_DIR}/src/apps/vectorwar/sdl_start_screen.cpp
        ${PROJECT_SOURCE_DIR}/src/apps/vectorwar/gamestate.cpp
        ${PROJECT_SOURCE_DIR}/src/apps/vectorwar/vw_legend.cpp
        ${PROJECT_SOURCE_DIR}/src/apps/vectorwar/vw_start_form.cpp
    )
    ggpo_configure_test(ggpo_vectorwar_sdl_host_contract)
    target_include_directories(ggpo_vectorwar_sdl_host_contract PRIVATE
        ${PROJECT_SOURCE_DIR}/src/apps/vectorwar
    )
    target_link_libraries(ggpo_vectorwar_sdl_host_contract PRIVATE
        GGPO::GGPO ${GGPO_VECTORWAR_SDL2})
    add_test(NAME ${GGPO_SMOKE_PREFIX}_vectorwar_gui_host_contract
        COMMAND ggpo_vectorwar_sdl_host_contract)
    set_tests_properties(${GGPO_SMOKE_PREFIX}_vectorwar_gui_host_contract PROPERTIES
        ENVIRONMENT "SDL_VIDEODRIVER=dummy"
        LABELS "native;platform;sample;vectorwar-host")
elseif(TARGET VectorWarAndroid)
    # The APK's SDL2 frontend, built when GGPO_ANDROID_SDL2_SOURCE_DIR supplies
    # SDL2. The test selects the dummy video driver itself; the launcher
    # pushes libSDL2.so from its build directory.
    add_executable(ggpo_vectorwar_sdl_host_contract
        vectorwar/sdl_host_contract_test.cpp
        ${PROJECT_SOURCE_DIR}/src/apps/vectorwar/sdl_host.cpp
        ${PROJECT_SOURCE_DIR}/src/apps/vectorwar/sdl_renderer.cpp
        ${PROJECT_SOURCE_DIR}/src/apps/vectorwar/sdl_start_screen.cpp
        ${PROJECT_SOURCE_DIR}/src/apps/vectorwar/gamestate.cpp
        ${PROJECT_SOURCE_DIR}/src/apps/vectorwar/vw_legend.cpp
        ${PROJECT_SOURCE_DIR}/src/apps/vectorwar/vw_start_form.cpp
    )
    ggpo_configure_test(ggpo_vectorwar_sdl_host_contract)
    target_include_directories(ggpo_vectorwar_sdl_host_contract PRIVATE
        ${PROJECT_SOURCE_DIR}/src/apps/vectorwar
    )
    target_link_libraries(ggpo_vectorwar_sdl_host_contract PRIVATE
        GGPO::GGPO SDL2::SDL2 log android)
    add_test(NAME android_vectorwar_gui_host_contract
        COMMAND ggpo_vectorwar_sdl_host_contract)
    set_tests_properties(android_vectorwar_gui_host_contract PROPERTIES
        ENVIRONMENT "GGPO_LAUNCHER_LIB_DIRS=$<TARGET_FILE_DIR:SDL2>"
        LABELS "native;platform;sample;vectorwar-host")
endif()

# Launch two instances of the real Vector War application core over native
# loopback sockets and compare their final deterministic game state.
if(TARGET VectorWarHeadless)
    add_test(NAME vectorwar_headless_loopback
        COMMAND ${PYTHON_EXECUTABLE}
                ${CMAKE_CURRENT_SOURCE_DIR}/vectorwar/run_headless_loopback.py
                $<TARGET_FILE:VectorWarHeadless>
                --timeout ${GGPO_PEER_PROCESS_TIMEOUT}
    )
    set_tests_properties(vectorwar_headless_loopback PROPERTIES
        TIMEOUT ${GGPO_PEER_CTEST_TIMEOUT}
        LABELS "native;network;sample"
    )
    # Real sessions through matchmaking: hole punching (2, 3 and 4 players,
    # every pair direct), a POSIX stall-recovery round and relay fallback,
    # reaching the frozen checksum. Native builds only: the server runs on the
    # build host's loopback.
    if(NOT CMAKE_CROSSCOMPILING)
        add_test(NAME vectorwar_matchmaking_loopback
            COMMAND ${PYTHON_EXECUTABLE}
                    ${CMAKE_CURRENT_SOURCE_DIR}/vectorwar/run_matchmaking_loopback.py
                    $<TARGET_FILE:VectorWarHeadless>
                    ${PROJECT_SOURCE_DIR}/services/matchmaking
        )
        set_tests_properties(vectorwar_matchmaking_loopback PROPERTIES
            TIMEOUT 300
            LABELS "native;network;sample;matchmaking"
        )
    endif()
    add_test(NAME vectorwar_headless_negative_contracts
        COMMAND ${PYTHON_EXECUTABLE}
                ${CMAKE_CURRENT_SOURCE_DIR}/vectorwar/headless_negative.py
                $<TARGET_FILE:VectorWarHeadless>
    )
    set_tests_properties(vectorwar_headless_negative_contracts PROPERTIES
        TIMEOUT 30
        LABELS "native;negative;sample"
    )
endif()

add_executable(ggpo_confirmed_input smoke/confirmed_input.cpp)
target_compile_features(ggpo_confirmed_input PRIVATE cxx_std_17)
target_link_libraries(ggpo_confirmed_input PRIVATE GGPO::GGPO)
add_test(NAME confirmed_input_contract COMMAND ggpo_confirmed_input 54826 tap)
set_tests_properties(confirmed_input_contract PROPERTIES
    RUN_SERIAL TRUE TIMEOUT 25 LABELS "portable;peer"
    PASS_REGULAR_EXPRESSION "confirmed pairs=3000 frames=3000")

# Export every portable contract target so the root test-on-build target builds
# the executables before invoking CTest on multi-config generators such as MSVC.
set(GGPO_PORTABLE_TEST_TARGETS
    ggpo_confirmed_input_limits
    ggpo_confirmed_input
    ggpo_vectorwar_net_contract
    ggpo_vectorwar_legend_contract
    ggpo_vectorwar_start_form_contract
    ggpo_vectorwar_ready_file_contract
	ggpo_vectorwar_state_contract
    ggpo_vectorwar_gameplay_contract
    ggpo_vectorwar_native_host_contract
    ggpo_input_queue_contract
    ggpo_sync_contract
    ggpo_timesync_contract
    ggpo_core_utilities_contract
    ggpo_protocol_contract
    ggpo_udp_send_contract
    ggpo_udp_receive_contract
    ggpo_goodbye_contract
    ggpo_app_message_contract
    ggpo_robustness_contract
    ggpo_app_message_api_contract
    ggpo_public_api_contract
    ggpo_diagnostics_contract
    ggpo_native_receive_contract
    ggpo_native_assert_contract
    ggpo_fake_platform_conformance
    ggpo_native_platform_conformance
)
if(TARGET VectorWarHeadless)
    list(APPEND GGPO_PORTABLE_TEST_TARGETS VectorWarHeadless)
endif()
if(TARGET ggpo_vectorwar_win32_host_contract)
    list(APPEND GGPO_PORTABLE_TEST_TARGETS ggpo_vectorwar_win32_host_contract)
endif()
if(GGPO_STATIC_RUNTIME_TEST_TARGETS)
    list(APPEND GGPO_PORTABLE_TEST_TARGETS ${GGPO_STATIC_RUNTIME_TEST_TARGETS})
endif()
if(TARGET ggpo_vectorwar_net_proxy_tool)
    list(APPEND GGPO_PORTABLE_TEST_TARGETS ggpo_vectorwar_net_proxy_tool)
endif()
if(TARGET ggpo_vectorwar_path_proxy_contract)
    list(APPEND GGPO_PORTABLE_TEST_TARGETS ggpo_vectorwar_path_proxy_contract)
endif()
if(TARGET ggpo_vectorwar_sdl_host_contract)
    list(APPEND GGPO_PORTABLE_TEST_TARGETS ggpo_vectorwar_sdl_host_contract)
endif()
# Since 1.1.0 every program this directory builds, so ggpo_check never starts
# a test whose executable is still linking (before, two were missing).
get_property(GGPO_TESTS_DIR_TARGETS DIRECTORY PROPERTY BUILDSYSTEM_TARGETS)
foreach(GGPO_TESTS_DIR_TARGET IN LISTS GGPO_TESTS_DIR_TARGETS)
    get_target_property(GGPO_TESTS_DIR_TARGET_TYPE ${GGPO_TESTS_DIR_TARGET} TYPE)
    if(GGPO_TESTS_DIR_TARGET_TYPE STREQUAL "EXECUTABLE")
        list(APPEND GGPO_PORTABLE_TEST_TARGETS ${GGPO_TESTS_DIR_TARGET})
    endif()
endforeach()
list(REMOVE_DUPLICATES GGPO_PORTABLE_TEST_TARGETS)
set(GGPO_PORTABLE_TEST_TARGETS ${GGPO_PORTABLE_TEST_TARGETS} PARENT_SCOPE)
