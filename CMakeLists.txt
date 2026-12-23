# 3.13: target_link_options (MinGW static runtime).
cmake_minimum_required(VERSION 3.13)

# Since 1.1.0 the MSVC runtime comes from CMAKE_MSVC_RUNTIME_LIBRARY (or the
# MSVC_RUNTIME_LIBRARY property), so a consumer can build GGPO with /MT.
# CMake 3.13 and 3.14 keep the /MD in their default flags.
if(POLICY CMP0091)
	cmake_policy(SET CMP0091 NEW)
endif()

# macOS binaries load on macOS 11 Big Sur and later. Must precede project().
if(CMAKE_HOST_SYSTEM_NAME STREQUAL "Darwin" AND NOT DEFINED CMAKE_OSX_DEPLOYMENT_TARGET)
	set(CMAKE_OSX_DEPLOYMENT_TARGET "11.0" CACHE STRING "Minimum macOS version")
endif()

# TODO: SDK Versioning.
project(GGPO VERSION 1.0.0)

# Since 1.1.0, a project that adds GGPO with add_subdirectory gets the library
# alone: GGPO leaves its build types, install prefix, CTest and CPack settings
# as they are, and builds no tests or samples unless asked.
if(CMAKE_SOURCE_DIR STREQUAL PROJECT_SOURCE_DIR)
	set(GGPO_IS_TOP_LEVEL ON)
else()
	set(GGPO_IS_TOP_LEVEL OFF)
endif()

if(GGPO_IS_TOP_LEVEL)
	include(CTest)

	# Remove RelWithDebInfo and MinSizeRelease build types to match the original Visual Studio Project.
	set(CMAKE_CONFIGURATION_TYPES "Debug;Release" CACHE STRING "" FORCE)
endif()

include(src/cmake/properties.cmake)
include(src/cmake/helper_methods.cmake)

# 32-bit GCC defaults to x87 floating point (80-bit intermediates), which rounds
# differently from SSE2 used by MSVC x86, every x64 compiler, and Linux. Match
# them so deterministic simulations agree across peers. MSVC x86 already
# requires SSE2 by default.
if(MINGW AND CMAKE_SIZEOF_VOID_P EQUAL 4)
	add_compile_options(-msse2 -mfpmath=sse)
endif()

# Android (ARM in particular) contracts a*b+c into fused multiply-add, which
# rounds differently from x86 and broke Vector War's frozen checksum on arm64.
# Apple Clang contracts the same way on arm64 Macs.
# Apply to every target: library, tests, and samples.
if(ANDROID OR APPLE)
	add_compile_options(-ffp-contract=off)
endif()

if(WIN32 AND GGPO_IS_TOP_LEVEL)
	## Prevent the CMake trying to install GGPO in Program Files on Windows
	if (CMAKE_INSTALL_PREFIX_INITIALIZED_TO_DEFAULT)
		set (CMAKE_INSTALL_PREFIX "${CMAKE_BINARY_DIR}/installed" CACHE PATH "Default install path" FORCE)
	endif()
endif()

# What do we want to build?
option(GGPO_BUILD_SDK "Enable the build of the GGPO SDK" ON)
# Vector War's Windows frontend is MSVC-only; MinGW builds the SDK alone.
if(MINGW OR NOT GGPO_IS_TOP_LEVEL)
	set(GGPO_BUILD_VECTORWAR_DEFAULT OFF)
else()
	set(GGPO_BUILD_VECTORWAR_DEFAULT ON)
endif()
option(GGPO_BUILD_VECTORWAR "Enable the build of the Vector War example app" ${GGPO_BUILD_VECTORWAR_DEFAULT})
option(GGPO_BUILD_VECTORWAR_GUI "Enable the interactive Vector War frontend" ON)
if(MINGW AND GGPO_BUILD_VECTORWAR)
	message(FATAL_ERROR "Vector War is not supported with MinGW; configure with -DGGPO_BUILD_VECTORWAR=OFF")
endif()
# Linkage: leave BUILD_SHARED_LIBS unset to build both shared and static GGPO,
# or pass -DBUILD_SHARED_LIBS=ON/OFF for one flavor (see src/CMakeLists.txt).
# Cross-compiled tests (Android) cannot run on the build host.
if(CMAKE_CROSSCOMPILING OR NOT GGPO_IS_TOP_LEVEL)
	set(GGPO_RUN_TESTS_ON_BUILD_DEFAULT OFF)
else()
	set(GGPO_RUN_TESTS_ON_BUILD_DEFAULT ON)
endif()
option(GGPO_RUN_TESTS_ON_BUILD "Run self-contained GGPO tests during the default build" ${GGPO_RUN_TESTS_ON_BUILD_DEFAULT})
# An embedding project installs GGPO only if it asks to.
option(GGPO_INSTALL "Generate GGPO's install rules" ${GGPO_IS_TOP_LEVEL})
# The tests are GGPO's own; an embedding project opts in with GGPO_BUILD_TESTS.
option(GGPO_BUILD_TESTS "Build GGPO's tests (needs BUILD_TESTING)" ${GGPO_IS_TOP_LEVEL})
# Library directory under the install prefix: lib, or lib64 for the RPM.
set(GGPO_INSTALL_LIBDIR "lib" CACHE STRING "Library directory under the install prefix")

if(GGPO_BUILD_SDK)
	add_subdirectory(src)
	if(GGPO_INSTALL)
		# The repository README's relative links point into the source tree;
		# the installed copy links to this release's files on GitHub.
		file(READ ${PROJECT_SOURCE_DIR}/README.md GGPO_README)
		set(GGPO_README_BASE "https://github.com/irregularthanis/ggpo-next")
		string(REGEX REPLACE "!\\[([^]]*)\\]\\(([^):#][^):]*)\\)"
			"![\\1](${GGPO_README_BASE}/raw/v${PROJECT_VERSION}/\\2)" GGPO_README "${GGPO_README}")
		string(REGEX REPLACE "(^|[^!])\\[([^]]*)\\]\\(([^):#][^):]*)\\)"
			"\\1[\\2](${GGPO_README_BASE}/blob/v${PROJECT_VERSION}/\\3)" GGPO_README "${GGPO_README}")
		file(WRITE ${PROJECT_BINARY_DIR}/share/README.md "${GGPO_README}")
		install(FILES LICENSE ${PROJECT_BINARY_DIR}/share/README.md DESTINATION share/GGPO)
	endif()
elseif(GGPO_BUILD_VECTORWAR)
	# Since 1.1.0 Vector War builds against an installed SDK when this tree
	# does not build one (CMAKE_PREFIX_PATH or GGPO_DIR).
	find_package(GGPO REQUIRED)
endif()

if(GGPO_BUILD_VECTORWAR)
	# The application/session core is portable; platform frontends are selected
	# inside the sample directory.
	add_subdirectory(src/apps/vectorwar)
endif()

if(BUILD_TESTING AND GGPO_BUILD_TESTS AND GGPO_BUILD_SDK)
	add_subdirectory(tests)
	if(GGPO_RUN_TESTS_ON_BUILD)
		if(ANDROID)
			set(GGPO_POSIX_TEST_PREFIX android)
		elseif(APPLE)
			set(GGPO_POSIX_TEST_PREFIX macos)
		else()
			set(GGPO_POSIX_TEST_PREFIX linux)
		endif()
		if(WIN32)
			set(GGPO_PLATFORM_TEST_TARGETS
				ggpo_windows_public_layout
				ggpo_windows_packet_layout
				ggpo_windows_synctest_smoke
				ggpo_windows_peer_smoke
				ggpo_windows_spectator_smoke)
		else()
			set(GGPO_PLATFORM_TEST_TARGETS
				ggpo_${GGPO_POSIX_TEST_PREFIX}_public_layout
				ggpo_${GGPO_POSIX_TEST_PREFIX}_packet_layout
				ggpo_${GGPO_POSIX_TEST_PREFIX}_synctest_smoke
				ggpo_${GGPO_POSIX_TEST_PREFIX}_peer_smoke
				ggpo_${GGPO_POSIX_TEST_PREFIX}_spectator_smoke)
		endif()
		# The registered frontend lifecycle test must not race its executable link.
		if(TARGET VectorWar)
			list(APPEND GGPO_PLATFORM_TEST_TARGETS VectorWar)
		endif()
		get_property(GGPO_MULTI_CONFIG GLOBAL PROPERTY GENERATOR_IS_MULTI_CONFIG)
		if(GGPO_MULTI_CONFIG)
			set(GGPO_CTEST_CONFIG_ARGS -C $<CONFIG>)
		else()
			set(GGPO_CTEST_CONFIG_ARGS)
		endif()
		add_custom_target(ggpo_check ALL
			COMMAND ${CMAKE_CTEST_COMMAND} --output-on-failure ${GGPO_CTEST_CONFIG_ARGS}
			DEPENDS
				${GGPO_PLATFORM_TEST_TARGETS}
				${GGPO_PORTABLE_TEST_TARGETS}
				ggpo_fake_core_synctest
				ggpo_fake_platform_contract
			USES_TERMINAL
		)
	endif()
endif()

# Generate native Linux SDK packages from the same install rules as consumers.
if(CMAKE_SYSTEM_NAME STREQUAL "Linux" AND GGPO_BUILD_SDK AND GGPO_IS_TOP_LEVEL)
	include(src/cmake/linux_packaging.cmake)
endif()
