## Based on https://github.com/GameFoundry/bsf/blob/master/Source/CMake/Properties.cmake
## which is covered under the MIT License, same as GGPO.

include(CheckCXXCompilerFlag)

# Configuration types. The root CMakeLists.txt sets CMAKE_CONFIGURATION_TYPES
# for every generator, so ask the generator itself (before 1.1.0 this tested
# CMAKE_CONFIGURATION_TYPES and never applied).
# An embedding project's build type is its own (since 1.1.0).
get_property(GGPO_MULTI_CONFIG GLOBAL PROPERTY GENERATOR_IS_MULTI_CONFIG)
if(NOT GGPO_MULTI_CONFIG AND GGPO_IS_TOP_LEVEL)
	if(NOT CMAKE_BUILD_TYPE)
		message(STATUS "Defaulting to release build.")
		set_property(CACHE CMAKE_BUILD_TYPE PROPERTY VALUE "Release")
	endif()
endif()

if(${CMAKE_SIZEOF_VOID_P} EQUAL 8)
	set(GGPO_64BIT true)
endif()

set(CMAKE_CXX_STANDARD 98)
set(CMAKE_CXX_STANDARD_REQUIRED TRUE)

# Enable colored output
if (CMAKE_GENERATOR STREQUAL "Ninja")
	check_cxx_compiler_flag("-fdiagnostics-color=always" F_DIAGNOSTIC_COLOR_ALWAYS)
	if (F_DIAGNOSTIC_COLOR_ALWAYS)
		add_compile_options("-fdiagnostics-color=always")
	endif()
endif()

# Output
if(GGPO_64BIT)
	set(GGPO_OUTPUT_DIR_PREFIX x64)
else()
	set(GGPO_OUTPUT_DIR_PREFIX x86)
endif()

set(GGPO_BINARY_OUTPUT_DIR ${PROJECT_BINARY_DIR}/bin/${GGPO_OUTPUT_DIR_PREFIX})
set(GGPO_LIBRARY_OUTPUT_DIR ${PROJECT_BINARY_DIR}/lib/${GGPO_OUTPUT_DIR_PREFIX})

# An embedding project's output directories are its own (since 1.1.0;
# before, GGPO's per-configuration ones replaced them, and a parent's
# program did not find a shared GGPO next to it). A parent that sets none
# keeps GGPO's, so GGPO's own tests and Vector War, when turned on, find a
# shared GGPO.dll next to them on Windows (audit pass 6).
if(GGPO_IS_TOP_LEVEL OR NOT (CMAKE_RUNTIME_OUTPUT_DIRECTORY OR
                             CMAKE_LIBRARY_OUTPUT_DIRECTORY OR
                             CMAKE_ARCHIVE_OUTPUT_DIRECTORY OR
                             CMAKE_RUNTIME_OUTPUT_DIRECTORY_DEBUG OR
                             CMAKE_RUNTIME_OUTPUT_DIRECTORY_RELEASE OR
                             CMAKE_LIBRARY_OUTPUT_DIRECTORY_DEBUG OR
                             CMAKE_LIBRARY_OUTPUT_DIRECTORY_RELEASE OR
                             CMAKE_ARCHIVE_OUTPUT_DIRECTORY_DEBUG OR
                             CMAKE_ARCHIVE_OUTPUT_DIRECTORY_RELEASE))
	set(CMAKE_RUNTIME_OUTPUT_DIRECTORY_DEBUG ${GGPO_BINARY_OUTPUT_DIR}/Debug)
	set(CMAKE_RUNTIME_OUTPUT_DIRECTORY_RELEASE ${GGPO_BINARY_OUTPUT_DIR}/Release)

	set(CMAKE_LIBRARY_OUTPUT_DIRECTORY_DEBUG ${GGPO_BINARY_OUTPUT_DIR}/Debug)
	set(CMAKE_LIBRARY_OUTPUT_DIRECTORY_RELEASE ${GGPO_BINARY_OUTPUT_DIR}/Release)

	set(CMAKE_ARCHIVE_OUTPUT_DIRECTORY_DEBUG ${GGPO_LIBRARY_OUTPUT_DIR}/Debug)
	set(CMAKE_ARCHIVE_OUTPUT_DIRECTORY_RELEASE ${GGPO_LIBRARY_OUTPUT_DIR}/Release)

	# Every other configuration (a parent's RelWithDebInfo or MinSizeRel;
	# GGPO alone has only Debug and Release) goes to the same layout. The
	# per-configuration settings above win for Debug and Release.
	set(CMAKE_RUNTIME_OUTPUT_DIRECTORY ${GGPO_BINARY_OUTPUT_DIR}/$<CONFIG>)
	set(CMAKE_LIBRARY_OUTPUT_DIRECTORY ${GGPO_BINARY_OUTPUT_DIR}/$<CONFIG>)
	set(CMAKE_ARCHIVE_OUTPUT_DIRECTORY ${GGPO_LIBRARY_OUTPUT_DIR}/$<CONFIG>)
endif()

if(GGPO_IS_TOP_LEVEL)
	set_property(GLOBAL PROPERTY USE_FOLDERS TRUE)
endif()