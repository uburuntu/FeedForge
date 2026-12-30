include_guard(GLOBAL)

# Separate namespaces let a test compare all eligible implementations.
function(feedforge_link_replay_profiles target projection)
  set(_variants portable_checked replay_checked)
  if(projection STREQUAL "matches" OR projection STREQUAL "reordered")
    list(APPEND _variants inline_visitor)
  endif()
  foreach(_variant IN LISTS _variants)
    set(_name "${projection}_${_variant}")
    if(NOT TARGET "FeedForge::generated::${_name}")
      set(_profile "${_variant}")
      set(_options "")
      if(_variant STREQUAL "inline_visitor")
        set(_profile replay_checked)
        set(_options INLINE_VISITOR)
      endif()
      set(_pipeline "${CMAKE_CURRENT_BINARY_DIR}/${_name}.toml")
      configure_file(
        "${CMAKE_CURRENT_FUNCTION_LIST_DIR}/${projection}.toml.in"
        "${_pipeline}" @ONLY
      )
      feedforge_generate(
        NAME "${_name}"
        SCHEMA nasdaq_totalview_itch_5_0
        PIPELINE "${_pipeline}"
        ${_options}
      )
    endif()
    target_link_libraries("${target}" PRIVATE "FeedForge::generated::${_name}")
  endforeach()
endfunction()
