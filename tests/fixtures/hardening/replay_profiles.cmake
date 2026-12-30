include_guard(GLOBAL)

# Generate each projection twice. Separate namespaces let a single test or
# fuzzer compare both profiles against the same input.
function(feedforge_link_replay_pair target projection)
  foreach(_profile IN ITEMS portable_checked replay_checked)
    set(_name "${projection}_${_profile}")
    if(NOT TARGET "FeedForge::generated::${_name}")
      set(_pipeline "${CMAKE_CURRENT_BINARY_DIR}/${_name}.toml")
      configure_file(
        "${CMAKE_CURRENT_FUNCTION_LIST_DIR}/${projection}.toml.in"
        "${_pipeline}" @ONLY
      )
      feedforge_generate(
        NAME "${_name}"
        SCHEMA nasdaq_totalview_itch_5_0
        PIPELINE "${_pipeline}"
      )
    endif()
    target_link_libraries("${target}" PRIVATE "FeedForge::generated::${_name}")
  endforeach()
endfunction()
