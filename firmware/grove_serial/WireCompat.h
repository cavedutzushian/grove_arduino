#pragma once

// Probe the actual Wire type. Some AVR cores implement these methods
// without defining a feature macro. Older cores may expose none of them.
namespace WireCompat {
namespace detail {
template<class Bus>
auto configure(Bus& bus, int) -> decltype(bus.setWireTimeout(25000UL, true), void()) {
  bus.setWireTimeout(25000UL, true);
}
template<class Bus> void configure(Bus&, long) {}

template<class Bus>
auto clear(Bus& bus, int) -> decltype(bus.clearWireTimeoutFlag(), void()) {
  bus.clearWireTimeoutFlag();
}
template<class Bus> void clear(Bus&, long) {}

template<class Bus>
auto timedOut(Bus& bus, int) -> decltype(bool(bus.getWireTimeoutFlag())) {
  return bool(bus.getWireTimeoutFlag());
}
template<class Bus> bool timedOut(Bus&, long) { return false; }
}  // namespace detail

template<class Bus> void configure(Bus& bus) { detail::configure(bus, 0); }
template<class Bus> void clear(Bus& bus) { detail::clear(bus, 0); }
template<class Bus> bool timedOut(Bus& bus) { return detail::timedOut(bus, 0); }
}  // namespace WireCompat
