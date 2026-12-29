# SC4NEON.dll - alternative to SC4NEON.sln. Build with Visual Studio 2022, 32-bit (SimCity 4 is a 32-bit game):
#   cmake -S . -B build -A Win32
#   cmake --build build --config Release
cmake_minimum_required(VERSION 3.20)
project(SC4NEON LANGUAGES CXX)

if(NOT CMAKE_SIZEOF_VOID_P EQUAL 4)
  message(FATAL_ERROR "SimCity 4 is 32-bit: configure with -A Win32")
endif()

set(CMAKE_CONFIGURATION_TYPES Release CACHE STRING "" FORCE)
set(CMAKE_CXX_STANDARD 20)
set(CMAKE_CXX_STANDARD_REQUIRED ON)
set(GZCOM ${CMAKE_SOURCE_DIR}/vendor/gzcom-dll/gzcom-dll)
if(NOT EXISTS ${GZCOM}/include/cRZCOMDllDirector.h)
  message(FATAL_ERROR "Missing vendor/gzcom-dll: run git submodule update --init --remote")
endif()

set(SC4NEON_SOURCES
  src/NeonDllDirector.cpp
  src/NeonEnforcement.cpp
  src/NeonEnforcementPatch.cpp
  src/NeonGridModel.cpp
  src/NeonLog.cpp
  src/NeonLua.cpp
  src/NeonQuery.cpp
  src/NeonRules.cpp
)
set(GZCOM_SOURCES
  ${GZCOM}/src/cRZBaseString.cpp
  ${GZCOM}/src/cRZBaseVariant.cpp
  ${GZCOM}/src/cRZCOMDllDirector.cpp
  ${GZCOM}/src/SC4String.cpp
  ${GZCOM}/src/SCLuaUtil.cpp
  ${GZCOM}/src/SCPropertyUtil.cpp
  ${GZCOM}/src/StringResourceManager.cpp
  ${GZCOM}/src/STLPORTCharString.cpp
)
add_library(SC4NEON SHARED ${SC4NEON_SOURCES} ${GZCOM_SOURCES})
target_include_directories(SC4NEON PRIVATE
  src
  ${GZCOM}/include
  ${CMAKE_SOURCE_DIR}/vendor/sc4-query-ui-hooks/include
  ${CMAKE_SOURCE_DIR}/vendor/sc4-resource-loading-hooks/include)
target_compile_definitions(SC4NEON PRIVATE WIN32 _WINDOWS _USRDLL NOMINMAX)
target_compile_options(SC4NEON PRIVATE /permissive- /utf-8)
# All warnings for SC4NEON's own code; none for the gzcom-dll submodule, which is not changed here.
set_source_files_properties(${SC4NEON_SOURCES} PROPERTIES COMPILE_OPTIONS $<$<CXX_COMPILER_ID:MSVC>:/W4>)
set_source_files_properties(${GZCOM_SOURCES} PROPERTIES COMPILE_OPTIONS $<$<CXX_COMPILER_ID:MSVC>:/W0>)
# Static runtime: players do not need to install the Visual C++ redistributable.
set_property(TARGET SC4NEON PROPERTY MSVC_RUNTIME_LIBRARY "MultiThreaded")

# Host-side tests (any compiler): the C++ model against the original Lua, see tests/.
add_executable(neon_model_driver EXCLUDE_FROM_ALL tests/model_driver.cpp src/NeonGridModel.cpp)
add_executable(neon_rules_test EXCLUDE_FROM_ALL tests/rules_test.cpp src/NeonRules.cpp src/NeonGridModel.cpp)
