add_executable(feedforge-demo synthetic_order_events.cpp)
add_executable(feedforge-replay replay_binary_file.cpp)

foreach(_target IN ITEMS feedforge-demo feedforge-replay)
  target_compile_features("${_target}" PRIVATE cxx_std_20)
  target_link_libraries("${_target}" PRIVATE FeedForge::generated::itch50_order_events)
  feedforge_configure_project_target("${_target}")
endforeach()
