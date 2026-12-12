# Queues, heaps and slice algorithms (development)

**English** · [Русский](ru/stdlib-algorithms.ru.md)

Import `std:algorithms` for operations beyond `std:collections`' growable
lists, maps, ordered sets and existing int/string sort routines.

- `new_deque<T>(capacity)` creates a fixed-capacity double-ended queue;
  `deque_push_back` plus `deque_pop_front` give ordinary FIFO. Both ends
  support push, pop and peek in O(1). The capacity and length queries and
  `deque_clear` do not allocate additional buffers. Use the same supported
  element types as in generic lists (for example `int` or `string`).
- `new_min_heap<T>(capacity)` creates a fixed-capacity priority queue for
  comparable scalar values, such as `int` or `f64`. Push and pop are
  O(log n), peek is O(1), duplicates are allowed, and ties have no stability
  guarantee. `heap_clear` keeps the allocated storage.
- Capacities range from 1 to 65,536. An invalid constructor request returns
  a disabled container, with zero capacity; it cannot be pushed or cleared.
  Push returns `Added`, `Full`, `InvalidState` (including a wrong arena
  epoch) or `Unordered` for a NaN heap key. Pop and peek return `None`
  for empty or inaccessible state. Failed operations do not change the
  container. Allocation failures follow the ordinary `new` runtime rules.
- Like `std:collections`' arena containers, use a container only in the
  epoch that created it. This applies even when the owner could otherwise
  read data from an outer epoch. Take a single mutable owner: copying a
  container copies its counters but can share the backing buffer. Copies
  are not independent; never mutate or mix them. Fields are implementation
  details, and these containers are not synchronized.
- `sort_in_place<T>` is ascending heapsort with O(n log n) worst-case
  time and O(1) algorithmic scratch space; it is not stable. The method
  returns false without changes on any NaN and true for an empty slice.
- `lower_bound<T>`, `upper_bound<T>` and `binary_find<T>` require an
  ascending slice with no NaN. They take O(log n). The first two return
  insertion positions before/after equal values (possibly the length);
  a NaN key returns -1. `binary_find` returns the first matching index
  or `None`. Unsorted input is not validated. Slice algorithms do not
  copy or retain the slice.

The development fixture covers wrapping, full and empty cases, arena
ownership, fixed-width values, repeated keys and several hundred
operations compared with Python's reference collections and sorting.
