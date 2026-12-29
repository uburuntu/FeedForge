#include <cstddef>
#include <cstdint>
#include <iostream>
#include <iterator>
#include <vector>

extern "C" std::uint64_t observe(const std::byte*, std::size_t, std::uint64_t*);

int main() {
    std::ios::sync_with_stdio(false);
    const std::vector<char> data{std::istreambuf_iterator<char>{std::cin}, {}};
    std::uint64_t count{};
    const auto sum = observe(reinterpret_cast<const std::byte*>(data.data()), data.size(), &count);
    std::cout << count << ' ' << sum << '\n';
}
