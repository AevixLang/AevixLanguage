cmake_minimum_required(VERSION 3.10)
project(AevixBackend C CXX)

set(CMAKE_CXX_STANDARD 17)
set(CMAKE_CXX_STANDARD_REQUIRED ON)

# --- Locate LLVM ---
# Priority: user-provided LLVM_DIR > llvm-config > env var LLVM_ROOT > known paths

if(NOT DEFINED LLVM_DIR)
    # 1) Try llvm-config --cmakedir (works everywhere LLVM is properly installed)
    find_program(_LLVM_CONFIG llvm-config)
    if(_LLVM_CONFIG)
        execute_process(
            COMMAND ${_LLVM_CONFIG} --cmakedir
            OUTPUT_VARIABLE _LLVM_CMAKEDIR
            OUTPUT_STRIP_TRAILING_WHITESPACE
            ERROR_QUIET
        )
        if(_LLVM_CMAKEDIR AND EXISTS "${_LLVM_CMAKEDIR}/LLVMConfig.cmake")
            set(LLVM_DIR "${_LLVM_CMAKEDIR}")
        endif()
    endif()
endif()

if(NOT DEFINED LLVM_DIR)
    # 2) Check LLVM_ROOT / LLVM_DIR environment variables
    if(DEFINED ENV{LLVM_DIR})
        set(LLVM_DIR "$ENV{LLVM_DIR}")
    elseif(DEFINED ENV{LLVM_ROOT})
        set(LLVM_DIR "$ENV{LLVM_ROOT}/lib/cmake/llvm")
    endif()
endif()

if(NOT DEFINED LLVM_DIR OR NOT EXISTS "${LLVM_DIR}/LLVMConfig.cmake")
    # 3) Search known installation paths
    set(_LLVM_SEARCH_PATHS "")

    if(APPLE)
        list(APPEND _LLVM_SEARCH_PATHS
            "/opt/homebrew/opt/llvm/lib/cmake/llvm"       # macOS Homebrew ARM
            "/usr/local/opt/llvm/lib/cmake/llvm"          # macOS Homebrew Intel
            "/opt/local/libexec/llvm-devel/lib/cmake/llvm" # macOS MacPorts
        )
    elseif(UNIX)
        file(GLOB _LINUX_LLVM_DIRS /usr/lib/llvm-*/lib/cmake/llvm /usr/lib64/cmake/llvm /usr/lib/cmake/llvm)
        list(APPEND _LLVM_SEARCH_PATHS ${_LINUX_LLVM_DIRS})
    elseif(WIN32)
        list(APPEND _LLVM_SEARCH_PATHS
            "C:/Program Files/LLVM/lib/cmake/llvm"
            "C:/LLVM/lib/cmake/llvm"
            "$ENV{PROGRAMFILES}/LLVM/lib/cmake/llvm"
        )
    endif()

    foreach(_PATH IN LISTS _LLVM_SEARCH_PATHS)
        if(EXISTS "${_PATH}/LLVMConfig.cmake")
            set(LLVM_DIR "${_PATH}")
            break()
        endif()
    endforeach()
endif()

find_package(LLVM REQUIRED CONFIG)
message(STATUS "Found LLVM ${LLVM_PACKAGE_VERSION}")
message(STATUS "Using LLVMConfig.cmake in: ${LLVM_DIR}")

include_directories(${LLVM_INCLUDE_DIRS})
add_definitions(${LLVM_DEFINITIONS})

add_executable(aevix-backend
    src/main.cpp
    src/json_reader.cpp
    src/native_signatures.cpp
    src/codegen.cpp
    src/source_debug.cpp
)

# Static semantic analysis: ast.json -> diagnostics (no side effects).
find_path(NLOHMANN_INCLUDE_DIR nlohmann/json.hpp
    HINTS /opt/homebrew/include /usr/local/include
)
if(NOT NLOHMANN_INCLUDE_DIR)
    message(FATAL_ERROR "nlohmann/json.hpp was not found. Install nlohmann-json development headers.")
endif()
add_executable(aevix-sema
    sema/sema.cpp
    src/json_reader.cpp
    src/native_signatures.cpp
)
target_include_directories(aevix-sema PRIVATE include ${NLOHMANN_INCLUDE_DIR})

# Arena runtime object, linked into every final Aevix binary (tests + Go CLI).
set(RUNTIME_OBJ ${CMAKE_BINARY_DIR}/runtime.o)
# Unlike a normal CMake target, this custom compile has no implicit SDK flags.
set(AEVIX_RUNTIME_SDK_FLAGS)
if(APPLE AND IS_ABSOLUTE "${CMAKE_OSX_SYSROOT}")
    list(APPEND AEVIX_RUNTIME_SDK_FLAGS -isysroot "${CMAKE_OSX_SYSROOT}")
endif()
add_custom_command(
    OUTPUT ${RUNTIME_OBJ}
    COMMAND ${CMAKE_C_COMPILER} ${AEVIX_RUNTIME_SDK_FLAGS} -c ${CMAKE_CURRENT_SOURCE_DIR}/src/aevix_runtime.c -o ${RUNTIME_OBJ}
    DEPENDS src/aevix_runtime.c src/aevix_terminal_input.inc src/aevix_process.inc src/aevix_net_tcp.inc src/aevix_net_udp.inc src/aevix_net_udp.h src/aevix_dns.inc src/aevix_dns.h src/aevix_https.inc src/aevix_gzip.inc src/aevix_hash.inc src/aevix_fs.inc src/aevix_rooted_output.inc src/aevix_task_pair.inc src/aevix_scalar_pool.inc src/aevix_fifo_input.inc
)
add_custom_target(aevix-runtime ALL DEPENDS ${RUNTIME_OBJ})
add_custom_command(OUTPUT ${RUNTIME_OBJ} APPEND DEPENDS src/aevix_wallclock.inc)

# Keep Unicode code/data out of ordinary program executables. The CLI supplies
# this archive only when the program's IR references the Unicode raw ABI.
add_library(aevix-unicode STATIC
    src/aevix_unicode_bridge.c src/aevix_unicode_adapter.c src/aevix_utf8proc.c)
set_target_properties(aevix-unicode PROPERTIES
    POSITION_INDEPENDENT_CODE ON
    ARCHIVE_OUTPUT_DIRECTORY "${CMAKE_BINARY_DIR}/unicode"
    ARCHIVE_OUTPUT_DIRECTORY_RELEASE "${CMAKE_BINARY_DIR}/unicode"
    ARCHIVE_OUTPUT_DIRECTORY_DEBUG "${CMAKE_BINARY_DIR}/unicode"
    ARCHIVE_OUTPUT_DIRECTORY_RELWITHDEBINFO "${CMAKE_BINARY_DIR}/unicode"
    ARCHIVE_OUTPUT_DIRECTORY_MINSIZEREL "${CMAKE_BINARY_DIR}/unicode")

add_custom_command(OUTPUT ${RUNTIME_OBJ} APPEND
    DEPENDS src/aevix_child.inc src/aevix_child.h src/aevix_child_adapter.inc)


add_custom_command(OUTPUT ${RUNTIME_OBJ} APPEND
    DEPENDS src/aevix_entropy.c src/aevix_entropy.h src/entropy-adapter.inc)

# TLS uses an explicit OpenSSL 3 prefix verified by the distribution
# builder. Plain source builds and old installed toolchains need no TLS.
set(AEVIX_OPENSSL_PREFIX "" CACHE PATH "Verified static OpenSSL 3 prefix")
if(NOT AEVIX_OPENSSL_PREFIX AND DEFINED ENV{AEVIX_OPENSSL_PREFIX})
    set(AEVIX_OPENSSL_PREFIX "$ENV{AEVIX_OPENSSL_PREFIX}")
endif()
if(UNIX AND AEVIX_OPENSSL_PREFIX)
    foreach(required include/openssl/ssl.h lib/libssl.a lib/libcrypto.a)
        if(NOT EXISTS "${AEVIX_OPENSSL_PREFIX}/${required}")
            message(FATAL_ERROR "Verified OpenSSL 3 prefix lacks ${required}")
        endif()
    endforeach()
    add_library(aevix-tls STATIC src/aevix_tls_server.c)
    target_include_directories(aevix-tls PRIVATE "${AEVIX_OPENSSL_PREFIX}/include")
    set_target_properties(aevix-tls PROPERTIES ARCHIVE_OUTPUT_DIRECTORY "${CMAKE_BINARY_DIR}/tls")
    add_custom_command(TARGET aevix-tls POST_BUILD
        COMMAND ${CMAKE_COMMAND} -E copy_if_different "${AEVIX_OPENSSL_PREFIX}/lib/libssl.a" "${CMAKE_BINARY_DIR}/tls/libssl.a"
        COMMAND ${CMAKE_COMMAND} -E copy_if_different "${AEVIX_OPENSSL_PREFIX}/lib/libcrypto.a" "${CMAKE_BINARY_DIR}/tls/libcrypto.a")
endif()

# The optional SQLite package requires an explicitly provided static build.
set(AEVIX_SQLITE_PREFIX "" CACHE PATH "Explicit SQLite static provider prefix")
if(NOT AEVIX_SQLITE_PREFIX AND DEFINED ENV{AEVIX_SQLITE_PREFIX})
    set(AEVIX_SQLITE_PREFIX "$ENV{AEVIX_SQLITE_PREFIX}")
endif()
if(UNIX AND AEVIX_SQLITE_PREFIX)
    foreach(required include/sqlite3.h lib/libsqlite3.a)
        if(NOT EXISTS "${AEVIX_SQLITE_PREFIX}/${required}")
            message(FATAL_ERROR "SQLite provider prefix lacks ${required}")
        endif()
    endforeach()
    add_library(aevix-sqlite STATIC src/aevix_sqlite.c src/aevix_sqlite_bridge.c)
    target_include_directories(aevix-sqlite PRIVATE "${AEVIX_SQLITE_PREFIX}/include")
    set_target_properties(aevix-sqlite PROPERTIES ARCHIVE_OUTPUT_DIRECTORY "${CMAKE_BINARY_DIR}/sqlite")
    configure_file("${AEVIX_SQLITE_PREFIX}/lib/libsqlite3.a"
                   "${CMAKE_BINARY_DIR}/sqlite/libsqlite3.a" COPYONLY)
endif()

llvm_map_components_to_libnames(llvm_libs core executionengine orcjit native)
target_link_libraries(aevix-backend ${llvm_libs})

target_include_directories(aevix-backend PRIVATE include ${NLOHMANN_INCLUDE_DIR})

option(AEVIX_RUNTIME_TESTS "Build native runtime unit tests" OFF)
if(UNIX AND AEVIX_RUNTIME_TESTS)
    enable_testing()
    find_package(Threads REQUIRED)
    add_executable(aevix-process-runtime-test tests/process_runtime.c src/aevix_runtime.c)
    target_link_libraries(aevix-process-runtime-test PRIVATE Threads::Threads m ${CMAKE_DL_LIBS})
    add_test(NAME bounded-process-runtime COMMAND aevix-process-runtime-test)
endif()
