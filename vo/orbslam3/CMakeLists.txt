# Builds mono_folder against an ORB-SLAM3 tree built by its own build script (see vo/README.md).
#   cmake -S vo/orbslam3 -B vo/orbslam3/build -DORB_SLAM3_DIR=... -DPangolin_DIR=.../lib/cmake/Pangolin
cmake_minimum_required(VERSION 3.16)
project(uie_bench_vo CXX)

set(CMAKE_CXX_STANDARD 17)
set(CMAKE_CXX_STANDARD_REQUIRED ON)
if(NOT CMAKE_BUILD_TYPE)
  set(CMAKE_BUILD_TYPE Release)
endif()

set(ORB_SLAM3_DIR "" CACHE PATH "root of a built ORB-SLAM3 tree")
if(NOT EXISTS "${ORB_SLAM3_DIR}/lib/libORB_SLAM3.so")
  message(FATAL_ERROR "ORB_SLAM3_DIR must point at a built ORB-SLAM3 tree (lib/libORB_SLAM3.so)")
endif()

find_package(OpenCV 4 REQUIRED)
find_package(Eigen3 3.1.0 REQUIRED)
find_package(Pangolin REQUIRED)

add_executable(mono_folder mono_folder.cc)
# ORB-SLAM3's headers use COMPILEDWITHC11 to pick std::chrono::steady_clock; its own build defines it.
target_compile_definitions(mono_folder PRIVATE COMPILEDWITHC11)
target_include_directories(mono_folder PRIVATE
  ${ORB_SLAM3_DIR}
  ${ORB_SLAM3_DIR}/include
  ${ORB_SLAM3_DIR}/include/CameraModels
  ${ORB_SLAM3_DIR}/Thirdparty/Sophus
  ${EIGEN3_INCLUDE_DIR}
  ${Pangolin_INCLUDE_DIRS})
target_link_libraries(mono_folder PRIVATE
  ${ORB_SLAM3_DIR}/lib/libORB_SLAM3.so
  ${ORB_SLAM3_DIR}/Thirdparty/DBoW2/lib/libDBoW2.so
  ${ORB_SLAM3_DIR}/Thirdparty/g2o/lib/libg2o.so
  ${OpenCV_LIBS}
  ${Pangolin_LIBRARIES}
  -lboost_serialization -lcrypto)
