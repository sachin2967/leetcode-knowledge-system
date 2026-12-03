"""Project source topic tags onto one supported serving concept per problem."""

from .validation import CatalogValidationError

MAPPING_NOTE_PREFIX = "Mapping rationale: "

# Order specific techniques before broad container or subject labels. A match
# identifies a documented solution family, even where other approaches exist.
_RULES = (
    ("trie", ("Trie",), "store and traverse shared key prefixes"),
    (
        "shortest_paths",
        ("Shortest Path", "Dijkstra's Algorithm", "Successive Shortest Path Algorithm"),
        "minimize the cost of reaching a state through edges",
    ),
    (
        "topological_sort",
        ("Topological Sort",),
        "process graph dependencies in an admissible order",
    ),
    ("union_find", ("Union-Find",), "merge components and test connectivity"),
    (
        "segment_tree",
        ("Segment Tree",),
        "maintain hierarchical summaries for updates and range queries",
    ),
    (
        "monotonic_stack",
        ("Monotonic Stack",),
        "maintain ordered stack entries to locate useful boundaries",
    ),
    (
        "sliding_window",
        ("Sliding Window",),
        "track an incrementally updated contiguous range",
    ),
    (
        "tree_traversal",
        ("DP on Trees", "Lowest Common Ancestor", "Binary Tree", "Tree"),
        "traverse tree relationships and combine node or subtree state",
    ),
    (
        "linked_lists",
        ("Linked List", "Doubly-Linked List"),
        "follow or rewire linked nodes",
    ),
    (
        "prefix_sums",
        ("Prefix Sum",),
        "reuse prefix aggregates to compute range totals or differences",
    ),
    ("binary_search", ("Binary Search",), "halve an ordered or monotone search space"),
    (
        "two_pointers",
        ("Two Pointers",),
        "coordinate two indices while scanning a sequence",
    ),
    (
        "heap_priority_queue",
        ("Heap (Priority Queue)",),
        "maintain candidates with fast access to an extremum",
    ),
    ("stack", ("Stack", "Bracket Sequences"), "track work in last-in-first-out order"),
    (
        "backtracking",
        ("Backtracking", "Algorithm X", "Dancing Links"),
        "test choices and restore state between branches",
    ),
    (
        "dynamic_programming",
        ("Dynamic Programming", "Memoization", "Longest Common Subsequence", "Minimax"),
        "reuse subproblem states through defined transitions",
    ),
    (
        "computational_geometry",
        ("Geometry", "Convex Hull", "Polygons"),
        "use geometric coordinates, distances, or boundaries",
    ),
    (
        "bit_manipulation",
        ("Bit Manipulation", "Bitmask"),
        "encode compact state or test values using bit operations",
    ),
    (
        "graph_traversal",
        (
            "Breadth-First Search",
            "Depth-First Search",
            "Eulerian Circuit",
            "Eulerian Path",
            "Graph Theory",
        ),
        "explore vertices, edges, or reachable states",
    ),
    (
        "math_number_theory",
        (
            "Number Theory",
            "Greatest Common Divisor",
            "Euclidean Algorithm",
            "Prime Factorization",
            "Primality Test",
            "Combinatorics",
        ),
        "use arithmetic, modular, or counting properties",
    ),
    ("greedy", ("Greedy",), "make a local choice supported by a problem invariant"),
    (
        "sorting",
        ("Sorting", "Counting Sort", "Quicksort", "Merge Sort"),
        "order elements to expose structure for the next step",
    ),
    (
        "arrays_hashing",
        ("Hash Table", "Rolling Hash", "Hash Function"),
        "use indexed or keyed lookup to store and retrieve state",
    ),
    (
        "string_processing",
        (
            "String Matching",
            "Knuth–Morris–Pratt Algorithm",
            "Z Algorithm",
            "Manacher",
            "String",
        ),
        "process character order, delimiters, or matching substrings",
    ),
    ("simulation", ("Simulation",), "update explicit state in event order"),
    (
        "math_number_theory",
        ("Math",),
        "reason from an arithmetic relation or counting formula",
    ),
    (
        "arrays_hashing",
        ("Array", "Matrix"),
        "index contiguous data and inspect or update its elements",
    ),
)

# Specific standard approaches for cases where the general tags don't identify
# the intended granularity or where selecting the first rule would mislead.
_OVERRIDES = {
    28: (
        "string_processing",
        "Reuse the longest matching prefix when a mismatch interrupts the substring search.",
    ),
    127: (
        "shortest_paths",
        "Search the unweighted word graph by layers so the first arrival uses the fewest transformations.",
    ),
    240: (
        "two_pointers",
        "Start at a corner and use row and column order to discard one row or column after each comparison.",
    ),
    332: (
        "graph_traversal",
        "Build an Eulerian trail by walking unused tickets and adding airports after their outgoing tickets are exhausted.",
    ),
    752: (
        "shortest_paths",
        "Search lock states in layers so the first arrival uses the fewest wheel turns.",
    ),
    976: (
        "greedy",
        "Check consecutive triples in descending length order and take the first triangle that satisfies the triangle inequality.",
    ),
    1018: (
        "math_number_theory",
        "Update the modulo-five remainder when appending a bit to a binary prefix.",
    ),
    1288: (
        "intervals",
        "Order intervals by start and descending end, then track the farthest end to detect coverage.",
    ),
    1345: (
        "shortest_paths",
        "Search indices by distance, expanding equal-value groups once to avoid repeated edge work.",
    ),
    1461: (
        "bit_manipulation",
        "Slide a masked binary integer across the string and count its distinct length-k encodings.",
    ),
    1464: ("arrays_hashing", "Track the two largest values during an indexed scan."),
    1545: (
        "string_processing",
        "Resolve a character position using the recursive string's inversion and mirror structure.",
    ),
    1851: (
        "intervals",
        "Consider intervals as their starts are reached and discard those whose ends precede the active query.",
    ),
    2011: (
        "simulation",
        "Apply the increment or decrement from each operation to a running state.",
    ),
    2054: (
        "intervals",
        "Pair each event with the best event that starts strictly after its end.",
    ),
    2125: (
        "arrays_hashing",
        "Count occupied cells by indexed row and multiply the counts of consecutive nonempty rows.",
    ),
    3186: (
        "dynamic_programming",
        "Combine best totals on sorted damage values while skipping conflicting neighbors.",
    ),
    3508: (
        "simulation",
        "Track packet arrivals and FIFO removals while keeping destination histories synchronized.",
    ),
    4: (
        "binary_search",
        "Find a partition in the shorter array whose two sides are ordered across both arrays.",
    ),
    5: ("two_pointers", "Expand symmetrically from each possible palindrome center."),
    43: (
        "math_number_theory",
        "Multiply digit pairs into place-value positions and propagate carries.",
    ),
    54: (
        "simulation",
        "Maintain four active boundaries and move one inward after each edge sweep.",
    ),
    55: (
        "greedy",
        "Track the farthest reachable index while visiting each reachable position.",
    ),
    120: (
        "dynamic_programming",
        "Combine each triangle cell with the least costly reachable child.",
    ),
    168: ("math_number_theory", "Extract base-26 digits using a one-based alphabet."),
    198: (
        "dynamic_programming",
        "Reuse prefix optima for the cases that take or skip the current house.",
    ),
    647: ("two_pointers", "Expand two endpoints outward around each possible center."),
    729: (
        "intervals",
        "Keep bookings ordered and test a proposed half-open interval for overlap with its neighbors.",
    ),
    877: (
        "interval_dp",
        "Compare score differences after taking either endpoint of a remaining interval.",
    ),
    1291: (
        "string_processing",
        "Take bounded contiguous slices of the ascending digit string to enumerate candidates.",
    ),
    1584: (
        "union_find",
        "Kruskal's method merges components in increasing edge-cost order and skips cycles.",
    ),
    1621: (
        "dynamic_programming",
        "Count segment placements over a position and a remaining segment count.",
    ),
    1653: (
        "dynamic_programming",
        "Compare deleting the current character with deleting earlier out-of-order characters.",
    ),
    2257: ("simulation", "Trace sight lines until a wall or guard blocks them."),
    2801: (
        "digit_dp",
        "Track the prior digit and upper-bound tightness during digit-wise counting.",
    ),
    2827: (
        "digit_dp",
        "Track remainder, odd-even balance, and bound tightness over digit prefixes.",
    ),
    3855: (
        "math_number_theory",
        "Each digit occurs equally often at each position. Multiply its repeated contribution by the geometric series of place values.",
    ),
    3883: (
        "dynamic_programming",
        "Count nondecreasing sequences by reusing states indexed by position and a monotone value bound.",
    ),
}

# These seven problems are newer than the pinned tag archive. Topics and methods
# below were derived from their linked first-party descriptions and hints.
PUBLIC_PAGE_TAGS = {
    4078: ("Math", "Fibonacci Sequence"),
    4079: ("Greedy", "Number Theory", "Sieve of Eratosthenes"),
    4080: ("Design", "Simulation", "Array"),
    4081: ("Dynamic Programming", "Knapsack", "Number Theory"),
    4088: ("Array", "Simulation"),
    4089: ("Array", "Sliding Window", "Counting"),
    4090: ("String", "Counting", "Hash Table"),
}

_PAGE_MAPPINGS = {
    4078: (
        "math_number_theory",
        "Use the Fibonacci recurrence to reduce a consecutive triple sum to twice its last term.",
    ),
    4079: (
        "greedy",
        "Take available primes in ascending order so each chosen cardinality has the smallest possible total.",
    ),
    4080: (
        "simulation",
        "Store each booking's cost at the time it is made and update aggregate counts when a booking is toggled.",
    ),
    4081: (
        "knapsack_dp",
        "Treat each distinct prime as a single-use item and track attainable target sums.",
    ),
    4088: (
        "arrays_hashing",
        "Compare each interior array entry with its two adjacent entries using strict inequalities.",
    ),
    4089: (
        "sliding_window",
        "Track the current run of in-range values and count valid subarrays ending at each position.",
    ),
    4090: (
        "arrays_hashing",
        "Count substrings by their number of distinct characters on each side of a split.",
    ),
}


def project_topic(problem_id: int, tags: tuple[str, ...]) -> tuple[str, str]:
    """Return the concept and its evidence, failing on unsupported tag sets."""
    specific = _PAGE_MAPPINGS.get(problem_id) or _OVERRIDES.get(problem_id)
    if specific:
        concept, reason = specific
        return concept, MAPPING_NOTE_PREFIX + reason
    for concept, matching_tags, reasoning in _RULES:
        for tag in matching_tags:
            if tag in tags:
                return (
                    concept,
                    f"{MAPPING_NOTE_PREFIX}Source topic {tag} identifies a solution family that can {reasoning}.",
                )
    raise CatalogValidationError(
        f"No supported concept for problem {problem_id}: {tags}"
    )
