cmake_minimum_required(VERSION 3.16)
project(aevix-frontend CXX)

set(CMAKE_CXX_STANDARD 20)
set(CMAKE_CXX_STANDARD_REQUIRED ON)

add_executable(aevix-frontend main.cpp)
target_compile_features(aevix-frontend PRIVATE cxx_std_20)

option(AEVIX_FRONTEND_TESTS "Build native frontend unit tests" OFF)
if(AEVIX_FRONTEND_TESTS)
    enable_testing()
    add_executable(aevix-frontend-source-spans-test tests/source_spans.cpp)
    add_test(NAME frontend-source-spans COMMAND aevix-frontend-source-spans-test)
    add_executable(aevix-frontend-formatter-test tests/formatter.cpp)
    add_test(NAME frontend-formatter COMMAND aevix-frontend-formatter-test)
    add_executable(aevix-frontend-nested-result-test tests/nested_result_match.cpp)
    add_test(NAME frontend-nested-result COMMAND aevix-frontend-nested-result-test)
endif()
