# Concept notes: foundations

Original teaching notes written for this project (corpus `concept-notes-v1`).
Each `# <concept_id>` block must use a serving taxonomy ID. Each `## <section>`
must be one of: Recognition, Core idea, Data structure, Complexity, Invariant,
Pitfalls, Variants. Sections are gated by hint level during retrieval; notes stay
in prose and never contain executable solutions.

# arrays_hashing

## Recognition
Reach for hashing when a brute force compares every pair, and the question for each element is really "have I already seen something that completes me?" Signals include finding a complement that sums to a target, detecting duplicates, grouping items that share a canonical form such as sorted letters, and counting how often each value appears.

## Core idea
Trade memory for time. Instead of rescanning earlier elements, store a compact fact about each processed value so the later question becomes a constant-time lookup. The fact might be presence, a count, the first index where a value appeared, or the group it belongs to.

## Data structure
A hash set answers membership questions. A hash map answers "what do I know about this key", such as its count or index. When keys come from a small fixed alphabet, a fixed-size counting array is faster and simpler than a map. A canonical key, such as a sorted string or a tuple of letter counts, lets equivalent items collide on purpose.

## Complexity
Expected constant time per insert and lookup gives linear time overall, with linear extra space for the stored facts. Building a canonical key by sorting costs extra per item, so letter-count keys are preferred for long strings.

## Invariant
After processing a prefix of the input, the map describes exactly that prefix. Decide whether to query before or after inserting the current element: querying first prevents an element from pairing with itself.

## Pitfalls
Pairing an element with itself, overwriting the first index when the earliest one is needed, forgetting that an empty input may have a defined answer, and using a mutable object as a key. With counts, remove a key when its count returns to zero if the number of distinct keys matters.

## Variants
Two Sum style complement lookup, frequency counting and top-k by frequency, grouping anagrams, longest consecutive run using a set and starting only at run beginnings, and prefix-sum counting where the stored key is a running total.

# two_pointers

## Recognition
The input is sorted or can be sorted, or the question asks about a pair, a palindrome, or partitioning in place. A brute force over all pairs exists, but the order of the data tells you which candidates can never be part of an answer.

## Core idea
Keep two indices that describe a candidate. At each step compare the candidate with the goal and move exactly one pointer so that the discarded candidates provably cannot improve the answer. Each pointer only moves in one direction, so the total work is linear.

## Data structure
Usually no extra structure: two integer indices over an array or string. Opposite-end pointers start at both ends and move inward; same-direction pointers act as a reader and a writer for in-place filtering or deduplication.

## Complexity
Linear time after any sorting, constant extra space. If the input must be sorted first, sorting dominates.

## Invariant
Every pair that was skipped has been ruled out by the comparison that caused the move. For a sorted pair-sum search: if the current sum is too small, no pair using the left element with any element left of the right pointer can work, so the left pointer advances.

## Pitfalls
Letting pointers cross or stop one step early, skipping duplicates incorrectly when unique tuples are required, losing original indices after sorting, and forgetting that the writer pointer in in-place filtering marks the new length.

## Variants
Pair sum in a sorted array, three-sum by fixing one element and running two pointers, container with most water, valid palindrome, removing duplicates in place, partitioning around a pivot, and merging two sorted arrays from the back.

# sliding_window

## Recognition
The question asks for the longest, shortest, or count of contiguous subarrays or substrings that satisfy a condition, and extending or shrinking the range changes the condition in a predictable direction.

## Core idea
Maintain a window between a left and a right boundary. Expand the right boundary to include new items, then shrink the left boundary until the window satisfies the condition again. Each element enters and leaves the window at most once.

## Data structure
A running summary of the window: a sum, a count map of characters, the number of distinct keys, or a monotonic deque when the window maximum or minimum is needed. The summary must update in constant time when an item enters or leaves.

## Complexity
Linear time because each boundary only moves forward; space is bounded by the size of the summary, often the alphabet size.

## Invariant
After the shrink step, the window is the best valid window ending at the current right boundary. Record the answer at the point where validity is guaranteed: after shrinking for a longest-valid window, and during shrinking for a shortest-valid window.

## Pitfalls
Using a variable window when values can be negative breaks the monotonic shrink property; prefix sums are needed instead. Other mistakes are recording the answer before restoring validity, forgetting to decrement counts when the left edge moves, and off-by-one window length calculations.

## Variants
Fixed-size windows such as a maximum average subarray, longest substring without repeating characters, minimum window containing all required characters, at-most-k distinct characters, and counting subarrays with exactly k by subtracting two at-most counts.

# prefix_sums

## Recognition
Many range-sum or range-count queries over a static array, or questions about subarrays whose sum equals, or is divisible by, a target. A two-dimensional version appears for rectangle sums in a grid.

## Core idea
Store cumulative totals so the sum of any range is the difference of two prefixes. Counting subarrays with a given sum becomes counting earlier prefixes whose value is the current prefix minus the target.

## Data structure
An array of prefix totals with one extra leading zero, or a hash map from prefix value to how many times it has occurred. Two-dimensional prefix sums use inclusion and exclusion over four corners.

## Complexity
Linear preprocessing and constant time per range query. The hash map variant runs in linear time with linear space.

## Invariant
Define exactly what prefix index i contains. With a leading zero, prefix i holds the sum of the first i items, and the range from l to r inclusive is prefix r plus one minus prefix l.

## Pitfalls
Forgetting to seed the map with prefix zero occurring once, mixing inclusive and exclusive bounds, negative remainders in modular variants, and integer overflow in languages with fixed-width integers.

## Variants
Range sum queries, subarray sum equals k, continuous subarray sum divisible by k, product of array except self using prefix and suffix products, difference arrays for range increments, and 2D matrix region sums.

# binary_search

## Recognition
The data is sorted, or there is a yes/no predicate over a range of candidate answers that flips exactly once, such as "can we finish within capacity c". Phrases like minimum maximum, smallest feasible, or a very large answer range are strong signals.

## Core idea
Keep an interval that is guaranteed to contain the boundary of the predicate, test the midpoint, and discard the half that cannot contain the boundary. Binary search on the answer applies the same idea to a numeric answer space rather than an array.

## Data structure
No extra structure is needed beyond two bounds. The work lives in a feasibility check that is monotonic in the candidate value, often a greedy linear scan.

## Complexity
Logarithmic number of iterations multiplied by the cost of one predicate evaluation. Searching an answer space of size M with a linear check costs n log M.

## Invariant
Choose one convention and keep it. For example, the predicate is false everywhere left of low and true at high, and the loop stops when the interval has one candidate. Every update must preserve that statement.

## Pitfalls
Infinite loops when the midpoint rounds toward a bound that does not move, off-by-one errors between closed and half-open intervals, duplicates when the first or last occurrence is required, a predicate that is not actually monotonic, and overflow when computing the midpoint in fixed-width integers.

## Variants
Lower and upper bound searches, search in a rotated sorted array, finding a peak, minimum in a rotated array, splitting an array to minimize the largest sum, shipping capacity, Koko-style rate problems, and median of two sorted arrays.

# sorting

## Recognition
Decisions become easy once items are in order: neighbors become the only relevant comparisons, duplicates become adjacent, or a greedy choice becomes obvious. Custom orderings such as "largest concatenated number" also belong here.

## Core idea
Pay a log-linear cost once to expose structure, then process items in a single pass. The key question is which sort key makes the next decision local.

## Data structure
The sorted array itself, sometimes with original indices attached so results can be mapped back. Counting or bucket sort applies when keys come from a small range.

## Complexity
Comparison sorting costs n log n time; counting sort is linear in n plus the key range. Sorting in place may destroy the original order, which some problems require.

## Invariant
After sorting by the chosen key, any two items that must be compared are close together, or a scan in order sees every item after everything it depends on.

## Pitfalls
Ties that need a secondary key, comparators that are not transitive, losing original indices, and sorting when a hash map would be linear.

## Variants
Merge intervals after sorting by start, meeting rooms, largest number with a custom comparator, sort colors with three-way partitioning, top-k with bucket sort by frequency, and the merge step of merge sort for counting inversions.

# linked_lists

## Recognition
The input is a chain of nodes linked by next references, and the task is to reverse, merge, reorder, detect a cycle, or remove nodes without random access.

## Core idea
Work with a small number of pointers and rewire references carefully. Fast and slow pointers find midpoints and cycles; a dummy sentinel node removes special cases when the head may change.

## Data structure
Node references only: previous, current, and next for reversal; slow and fast for cycle detection and midpoints; a sentinel before the head for insertions and deletions.

## Complexity
Linear time with constant extra space for most pointer techniques. Converting to an array is simpler but costs linear extra space.

## Invariant
Before changing a node's next reference, save the reference you are about to lose. In reversal, the nodes before current are already reversed and previous points to their new head.

## Pitfalls
Losing the rest of the list by rewiring before saving next, null access on an empty or one-node list, forgetting to return the sentinel's next instead of the old head, and creating accidental cycles when reconnecting segments.

## Variants
Reverse a list or a sublist, merge two sorted lists, detect a cycle and its entry point, find the middle node, remove the nth node from the end with a gap of n, reorder a list, and copy a list with random pointers.

# string_processing

## Recognition
The input is text and the work is scanning characters, grouping runs, parsing tokens, comparing character frequencies, or building an output string piece by piece.

## Core idea
Process characters in one pass while keeping just enough state to describe the processed prefix: the current run, a pending token, or counts of characters seen so far.

## Data structure
Index pointers into the string, a fixed-size count array for a small alphabet, and a list of pieces joined at the end instead of repeated string concatenation.

## Complexity
Linear time in the string length when each character is handled a constant number of times. Repeated concatenation of immutable strings can become quadratic.

## Invariant
After each step, the state describes exactly the prefix already scanned, and any group still open is flushed once the scan ends.

## Pitfalls
Forgetting the final group after the loop, case and whitespace handling, Unicode assumptions when using a 26-letter array, and off-by-one errors at the first and last positions.

## Variants
Run-length style compression, valid anagram, longest common prefix, string to integer parsing, reversing words, and checking whether one string is a subsequence of another.

# simulation

## Recognition
The statement describes a process step by step, and following the rules directly is fast enough. There is no hidden optimization; correctness depends on applying every rule in the right order.

## Core idea
Model the state explicitly and apply events one at a time, updating every affected part of the state exactly once per event.

## Data structure
Whatever represents the state compactly: counters, a grid, a queue of pending events, or a map of positions. Direction vectors keep grid movement readable.

## Complexity
Proportional to the number of simulated steps times the cost per step. If the number of steps is huge, look for a cycle or a closed-form shortcut instead.

## Invariant
Between events, the stored state matches the process described in the statement after exactly that many events.

## Pitfalls
Updating a grid in place when the next state depends on the old state, applying rules in the wrong order, boundary conditions at grid edges, and forgetting the final partial step.

## Variants
Game of Life style grid updates, spiral matrix traversal, robot movement on a grid, queue-based process scheduling, and exchange problems such as trading empty bottles for full ones.

# math_number_theory

## Recognition
Constraints are too large to enumerate, or the statement involves divisibility, remainders, primes, digits, or counting arrangements. An arithmetic identity can replace a loop.

## Core idea
Find the mathematical property that preserves the quantity you need: gcd structure, modular arithmetic, a closed-form count, or a sieve that precomputes primality.

## Data structure
Usually scalars. A sieve array marks primes up to a limit; precomputed factorials and modular inverses support combinatorial counts.

## Complexity
Euclid's gcd runs in logarithmic time, a sieve up to n runs in n log log n, and fast exponentiation runs in logarithmic time in the exponent.

## Invariant
Every transformation must keep the target quantity unchanged, for example gcd of a and b equals gcd of b and a mod b. Apply the modulus consistently after each operation when results are requested modulo a prime.

## Pitfalls
Overflow before taking a modulus, negative remainders, treating zero and one as primes, division under a modulus without an inverse, and floating-point error in square roots.

## Variants
Greatest common divisor and least common multiple, counting primes, power with fast exponentiation, happy number cycle detection, digit sums, factorial trailing zeros, and combinations modulo a prime.

# bit_manipulation

## Recognition
Values are small sets that fit in a machine word, the problem mentions XOR, single or missing numbers, powers of two, or counting set bits, or a subset must be enumerated compactly.

## Core idea
Represent a set or a state as a bit mask and use bitwise operations to test, set, clear, or combine members in constant time. XOR cancels equal values, which isolates an unpaired element.

## Data structure
Integer masks. Bit i represents membership of item i. Lowest-set-bit tricks and shifts navigate masks; arrays indexed by mask store DP state over subsets.

## Complexity
Constant time per bitwise operation; enumerating all subsets of n items costs two to the n.

## Invariant
Document what each bit position means before operating on it, and keep that meaning fixed across the whole algorithm.

## Pitfalls
Sign extension and negative numbers in languages with fixed-width integers, operator precedence between shifts and comparisons, the zero mask, and assuming Python integers overflow like 32-bit integers.

## Variants
Single number with XOR, missing number, counting bits with DP over masks, power of two check, reverse bits, sum of two integers without the plus operator, and bitmask DP for small travelling-salesman style states.

# computational_geometry

## Recognition
Inputs are points, lines, rectangles, or circles, and the question involves distance, overlap, orientation, collinearity, or area.

## Core idea
Reduce geometry to exact arithmetic: compare squared distances instead of distances, use cross products for orientation, and normalise slopes as reduced integer pairs instead of floating-point ratios.

## Data structure
Point tuples, maps keyed by a normalised slope or by coordinates, and sorted point lists for sweep or hull algorithms.

## Complexity
Pairwise comparisons cost quadratic time; sorting-based sweeps and hulls cost n log n.

## Invariant
Choose one boundary convention, inclusive or exclusive, and one coordinate convention, and use them consistently for every comparison.

## Pitfalls
Floating-point equality, duplicate points, vertical lines with undefined slope, collinear points on a hull, and points exactly on a boundary.

## Variants
Maximum points on a line, rectangle overlap and area, k closest points to the origin, valid square, and convex hull.
