# One package carries every built flavor.  A dual build produces "ggpo-sdk",
# which replaces the 0.3.0-and-earlier per-linkage packages; single-flavor
# builds keep the historical "ggpo-sdk-shared"/"ggpo-sdk-static" names.
if(GGPO_BUILD_SHARED AND GGPO_BUILD_STATIC)
    set(GGPO_PACKAGE_NAME "ggpo-sdk")
    set(GGPO_PACKAGE_SUFFIX "")
    set(GGPO_PACKAGE_SUMMARY "shared and static")
    set(GGPO_PACKAGE_CONFLICT "ggpo-sdk-shared, ggpo-sdk-static")
    # RPM expresses the upgrade with Obsoletes/Provides below instead.
    set(GGPO_PACKAGE_RPM_CONFLICT "")
elseif(GGPO_BUILD_SHARED)
    set(GGPO_PACKAGE_NAME "ggpo-sdk-shared")
    set(GGPO_PACKAGE_SUFFIX "-shared")
    set(GGPO_PACKAGE_SUMMARY "shared")
    set(GGPO_PACKAGE_CONFLICT "ggpo-sdk, ggpo-sdk-static")
    set(GGPO_PACKAGE_RPM_CONFLICT "ggpo-sdk ggpo-sdk-static")
else()
    set(GGPO_PACKAGE_NAME "ggpo-sdk-static")
    set(GGPO_PACKAGE_SUFFIX "-static")
    set(GGPO_PACKAGE_SUMMARY "static")
    set(GGPO_PACKAGE_CONFLICT "ggpo-sdk, ggpo-sdk-shared")
    set(GGPO_PACKAGE_RPM_CONFLICT "ggpo-sdk ggpo-sdk-shared")
endif()

# Since 1.1.0 the packages carry the build machine's architecture; before,
# an arm64 build was labelled x86_64/amd64.
if(CMAKE_SYSTEM_PROCESSOR MATCHES "^(x86_64|AMD64|amd64)$")
    set(GGPO_PACKAGE_ARCH "x86_64")
    set(GGPO_DEBIAN_ARCH "amd64")
elseif(CMAKE_SYSTEM_PROCESSOR MATCHES "^(aarch64|arm64|ARM64)$")
    set(GGPO_PACKAGE_ARCH "aarch64")
    set(GGPO_DEBIAN_ARCH "arm64")
else()
    message(FATAL_ERROR "Linux packages: unsupported processor ${CMAKE_SYSTEM_PROCESSOR}")
endif()

set(CPACK_PACKAGE_NAME "${GGPO_PACKAGE_NAME}")
set(CPACK_PACKAGE_VENDOR "GGPO contributors")
set(CPACK_PACKAGE_CONTACT "GGPO contributors")
set(CPACK_PACKAGE_DESCRIPTION_SUMMARY "GGPO rollback networking SDK (${GGPO_PACKAGE_SUMMARY})")
set(CPACK_PACKAGE_VERSION "${PROJECT_VERSION}")
set(CPACK_PACKAGE_FILE_NAME "ggpo-${PROJECT_VERSION}-linux-${GGPO_PACKAGE_ARCH}${GGPO_PACKAGE_SUFFIX}")
set(CPACK_PACKAGING_INSTALL_PREFIX "/usr")

set(CPACK_DEBIAN_PACKAGE_NAME "${GGPO_PACKAGE_NAME}")
set(CPACK_DEBIAN_PACKAGE_ARCHITECTURE "${GGPO_DEBIAN_ARCH}")
set(CPACK_DEBIAN_PACKAGE_MAINTAINER "GGPO contributors")
set(CPACK_DEBIAN_PACKAGE_CONFLICTS "${GGPO_PACKAGE_CONFLICT}")
# Since 1.1.0 the DEB declares the libc6 and libstdc++6 versions the built
# library needs (dpkg-shlibdeps; 2.35 for the release, built on Ubuntu 22.04),
# as rpmbuild already did for the RPM.
set(CPACK_DEBIAN_PACKAGE_SHLIBDEPS ON)
if(GGPO_PACKAGE_NAME STREQUAL "ggpo-sdk")
    # Upgrading from either 0.3.0 package swaps it for the combined SDK.
    set(CPACK_DEBIAN_PACKAGE_REPLACES "ggpo-sdk-shared, ggpo-sdk-static")
    set(CPACK_DEBIAN_PACKAGE_PROVIDES "ggpo-sdk-shared, ggpo-sdk-static")
endif()
set(CPACK_DEBIAN_FILE_NAME "${CPACK_PACKAGE_FILE_NAME}.deb")

set(CPACK_RPM_PACKAGE_NAME "${GGPO_PACKAGE_NAME}")
set(CPACK_RPM_PACKAGE_ARCHITECTURE "${GGPO_PACKAGE_ARCH}")
set(CPACK_RPM_PACKAGE_LICENSE "MIT")
set(CPACK_RPM_PACKAGE_GROUP "Development/Libraries")
set(CPACK_RPM_PACKAGE_CONFLICTS "${GGPO_PACKAGE_RPM_CONFLICT}")
if(GGPO_PACKAGE_NAME STREQUAL "ggpo-sdk")
    set(CPACK_RPM_PACKAGE_OBSOLETES "ggpo-sdk-shared ggpo-sdk-static")
    set(CPACK_RPM_PACKAGE_PROVIDES "ggpo-sdk-shared ggpo-sdk-static")
endif()
set(CPACK_RPM_FILE_NAME "${CPACK_PACKAGE_FILE_NAME}.rpm")

set(CPACK_GENERATOR "DEB;RPM")
include(CPack)
