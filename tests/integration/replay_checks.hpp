#ifndef FEEDFORGE_TESTS_INTEGRATION_REPLAY_CHECKS_HPP
#define FEEDFORGE_TESTS_INTEGRATION_REPLAY_CHECKS_HPP

#include "test_support.hpp"

#include <feedforge/result.hpp>

namespace feedforge::test {

inline void check_decode_outcome(const feedforge::decode_outcome& actual,
                                 const feedforge::decode_outcome& expected) {
  FEEDFORGE_CHECK(actual.status == expected.status);
  FEEDFORGE_CHECK(actual.message_type == expected.message_type);
  FEEDFORGE_CHECK(actual.expected_size == expected.expected_size);
  FEEDFORGE_CHECK(actual.actual_size == expected.actual_size);
}

inline void check_replay_summary(const replay_summary& actual, const replay_summary& expected) {
  FEEDFORGE_CHECK(actual.status == expected.status);
  FEEDFORGE_CHECK(actual.frames_seen == expected.frames_seen);
  FEEDFORGE_CHECK(actual.events_emitted == expected.events_emitted);
  FEEDFORGE_CHECK(actual.known_messages_skipped == expected.known_messages_skipped);
  FEEDFORGE_CHECK(actual.unknown_messages_skipped == expected.unknown_messages_skipped);
  FEEDFORGE_CHECK(actual.bytes_consumed == expected.bytes_consumed);
  FEEDFORGE_CHECK(actual.error_offset == expected.error_offset);
  FEEDFORGE_CHECK(actual.framing_error == expected.framing_error);
  check_decode_outcome(actual.decode_error, expected.decode_error);
}

} // namespace feedforge::test

#endif // FEEDFORGE_TESTS_INTEGRATION_REPLAY_CHECKS_HPP
