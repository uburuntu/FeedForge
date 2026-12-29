// Compile separately without LTO. Every adapter crosses this boundary once
// per complete input pass, including the untimed reference pass.
#include <array>
#include <cstddef>
#include <cstdint>

namespace measurement {
void escape(const std::byte* input, const std::array<std::uint64_t, 4>& words, std::size_t count,
            bool ok) noexcept {
  // GCC and AppleClang accept this barrier. The result is consumed and
  // the next pass cannot assume that memory behind input is unchanged.
  __asm__ __volatile__("" : : "r"(input), "m"(words), "r"(count), "r"(ok) : "memory");
}
} // namespace measurement

#ifdef ITCH_ALLOC_CHECK
// This probe counts calls to replaceable global C++ allocation functions.
// Direct malloc, custom arenas and allocations elided by the compiler are
// outside its scope. None of these replacements appear in timing binaries.
#include <atomic>
#include <cstdlib>
#include <new>

namespace {
std::atomic<bool> enabled{false};
std::atomic<std::size_t> calls{0};

void* allocate(std::size_t size, std::size_t alignment = 0) noexcept {
  if (enabled.load(std::memory_order_relaxed))
    calls.fetch_add(1, std::memory_order_relaxed);
  if (!size)
    size = 1;
  if (alignment <= alignof(std::max_align_t))
    return std::malloc(size);
  void* p = nullptr;
  return ::posix_memalign(&p, alignment, size) == 0 ? p : nullptr;
}

void* checked(void* ptr) {
  if (!ptr)
    throw std::bad_alloc{};
  return ptr;
}
} // namespace

namespace measurement {
void start_probe() noexcept {
  calls = 0;
  enabled = true;
}
std::size_t finish_probe() noexcept {
  enabled = false;
  return calls.load();
}
} // namespace measurement

void* operator new(std::size_t n) { return checked(allocate(n)); }
void* operator new[](std::size_t n) { return checked(allocate(n)); }
void* operator new(std::size_t n, std::align_val_t a) {
  return checked(allocate(n, static_cast<std::size_t>(a)));
}
void* operator new[](std::size_t n, std::align_val_t a) {
  return checked(allocate(n, static_cast<std::size_t>(a)));
}
void* operator new(std::size_t n, const std::nothrow_t&) noexcept { return allocate(n); }
void* operator new[](std::size_t n, const std::nothrow_t&) noexcept { return allocate(n); }
void* operator new(std::size_t n, std::align_val_t a, const std::nothrow_t&) noexcept {
  return allocate(n, static_cast<std::size_t>(a));
}
void* operator new[](std::size_t n, std::align_val_t a, const std::nothrow_t&) noexcept {
  return allocate(n, static_cast<std::size_t>(a));
}
void operator delete(void* p) noexcept { std::free(p); }
void operator delete[](void* p) noexcept { std::free(p); }
void operator delete(void* p, std::size_t) noexcept { std::free(p); }
void operator delete[](void* p, std::size_t) noexcept { std::free(p); }
void operator delete(void* p, std::align_val_t) noexcept { std::free(p); }
void operator delete[](void* p, std::align_val_t) noexcept { std::free(p); }
void operator delete(void* p, std::size_t, std::align_val_t) noexcept { std::free(p); }
void operator delete[](void* p, std::size_t, std::align_val_t) noexcept { std::free(p); }
void operator delete(void* p, const std::nothrow_t&) noexcept { std::free(p); }
void operator delete[](void* p, const std::nothrow_t&) noexcept { std::free(p); }
void operator delete(void* p, std::align_val_t, const std::nothrow_t&) noexcept { std::free(p); }
void operator delete[](void* p, std::align_val_t, const std::nothrow_t&) noexcept { std::free(p); }
#endif
