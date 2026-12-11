# Concept notes: structures, trees, graphs, and search

Original teaching notes written for this project (corpus `concept-notes-v1`).

# stack

## Recognition
Items must wait until a later matching event resolves them: closing brackets match opening ones, an operator waits for its operands, or the most recent unfinished item is always the one to resolve next. Nested structure is the strongest signal.

## Core idea
Keep unresolved items in last-in-first-out order. When a resolving event arrives, it always concerns the most recent unresolved item, which sits on top.

## Data structure
A dynamic array used as a stack. Store whatever the resolution needs: characters, indices, partial results, or pairs of value and running minimum.

## Complexity
Each item is pushed and popped at most once, giving linear time and linear space in the worst case.

## Invariant
The stack holds exactly the items that are still waiting, ordered from oldest at the bottom to newest at the top. An item leaves only when its pending condition is resolved.

## Pitfalls
Popping from an empty stack on unmatched closers, forgetting to check that the stack is empty at the end, and mixing up operand order when evaluating expressions.

## Variants
Valid parentheses, min stack with an auxiliary minimum, evaluating reverse Polish notation, decoding nested strings, simplifying file paths, and iterative DFS.

# monotonic_stack

## Recognition
For each element you need the next or previous greater or smaller element, a span, or the largest rectangle bounded by heights. A brute force scans outward from every index.

## Core idea
When a new value arrives, earlier candidates that it dominates can never be an answer for anyone later, so discard them. The remaining candidates stay in monotonic order, and each popped candidate learns its answer at the moment it is popped.

## Data structure
A stack of indices whose referenced values are strictly or non-strictly increasing or decreasing. Storing indices rather than values makes distances and widths computable.

## Complexity
Every index is pushed and popped once, so the total time is linear despite the nested loop shape.

## Invariant
The values referenced by the stack stay monotonic from bottom to top. Pop exactly while the new value resolves the top under the chosen strictness, then push the new index.

## Pitfalls
Choosing strict versus non-strict comparison wrongly when values repeat, which double-counts or misses spans; forgetting elements that never get popped and need a default answer; and circular arrays, which need a second pass.

## Variants
Next greater element, daily temperatures, stock span, largest rectangle in a histogram, maximal rectangle in a binary matrix, trapping rain water, and sum of subarray minimums.

# heap_priority_queue

## Recognition
You repeatedly need the current smallest or largest item while the set of candidates changes: top k elements, merging k sorted streams, scheduling by earliest deadline, or a running median.

## Core idea
A heap exposes the best item in constant time and supports insertion and removal in logarithmic time, so you never re-sort the whole candidate set.

## Data structure
A binary min-heap; negate keys or use tuples for a max-heap. A size-k min-heap keeps the k largest items seen so far. Two heaps, one max and one min, balance around a median.

## Complexity
Logarithmic time per push and pop. Top k with a size-k heap costs n log k.

## Invariant
The heap contains exactly the active candidates, possibly plus stale entries that are skipped when they reach the top because a newer record supersedes them.

## Pitfalls
Comparing tuples whose second field is not comparable, forgetting lazy deletion of stale entries, keeping the wrong heap direction for top k, and unbalanced two-heap sizes for medians.

## Variants
Kth largest element, top k frequent elements, merge k sorted lists, task scheduler, find median from a data stream, meeting rooms counting concurrent intervals, and Dijkstra's algorithm.

# intervals

## Recognition
Inputs are ranges with a start and an end, and the question asks about overlap, merging, coverage, gaps, or the maximum number of concurrent ranges.

## Core idea
Sort by start or by end so overlapping intervals become adjacent, then sweep once while maintaining the current merged boundary or the set of active intervals.

## Data structure
A sorted list of intervals and a running merged interval; a min-heap of end times for concurrency counting; or separate sorted lists of starts and ends for a sweep line.

## Complexity
Sorting costs n log n; the sweep itself is linear, or n log n with a heap.

## Invariant
The accumulated interval covers exactly the processed prefix of sorted intervals, and the next interval either overlaps it or starts a new group.

## Pitfalls
Whether touching endpoints count as overlapping, nested intervals that end before the current boundary, sorting by the wrong endpoint for removal problems, and zero-length intervals.

## Variants
Merge intervals, insert an interval, non-overlapping intervals by removing the fewest, meeting rooms, minimum arrows to burst balloons, and interval list intersections.

# greedy

## Recognition
At each step there is an obvious locally best move, and the problem asks for a minimum count, a maximum profit, or feasibility. Sorting is often the first step.

## Core idea
Commit to the locally best choice when you can justify that some optimal solution makes the same choice. An exchange argument shows that swapping an optimal solution's choice for the greedy one never makes it worse.

## Data structure
Often only a running variable such as the farthest reachable index or the current surplus; sometimes sorted input or a heap of candidates.

## Complexity
Usually linear or n log n with sorting.

## Invariant
After each committed choice, the remaining subproblem still admits an optimal solution consistent with all choices made so far.

## Pitfalls
Trusting an unproven rule; try a small counterexample first. Common traps are problems that look greedy but need DP, such as coin change with arbitrary denominations, and ties broken in the wrong direction.

## Variants
Jump game, gas station, best time to buy and sell stock with multiple transactions, partition labels, assign cookies, interval scheduling by earliest finish, and task scheduling.

# backtracking

## Recognition
The task asks for all combinations, permutations, subsets, or placements that satisfy constraints, and the input is small enough that exponential enumeration is acceptable.

## Core idea
Build a candidate one choice at a time, recurse, then undo the choice before trying the next sibling. Prune a branch as soon as it cannot lead to a valid result.

## Data structure
A recursion stack plus a mutable partial solution, and auxiliary sets or boolean arrays for used items, occupied columns, or diagonals.

## Complexity
Exponential in the worst case, bounded by the number of nodes in the choice tree; pruning reduces the constant, not the worst-case class.

## Invariant
Each recursive level adds exactly one legal choice, and state is fully restored before trying the sibling, so every branch starts from the same parent state.

## Pitfalls
Appending a reference to the mutable partial solution instead of a copy, duplicate results when input values repeat, invalid pruning that skips real answers, and missing base cases.

## Variants
Subsets, permutations, combination sum, N-Queens, word search on a grid, palindrome partitioning, and generating valid parentheses.

# tree_traversal

## Recognition
The input is a binary or n-ary tree and the answer depends on information flowing down from parents, up from children, or level by level.

## Core idea
Choose the traversal by how information flows: preorder passes state downward, postorder combines child results upward, and BFS processes level by level. Many problems are a single recursive function that returns one value per subtree.

## Data structure
The recursion stack or an explicit stack for DFS; a queue for BFS level order. Carry extra state such as depth or a path sum as parameters.

## Complexity
Linear time because each node is visited once; space is proportional to the height for DFS or the width for BFS.

## Invariant
The recursive function's contract states exactly what it returns for any subtree, and the combination step only relies on that contract for each child.

## Pitfalls
Confusing what a function returns with the global answer it updates, missing the empty-tree base case, recursion depth limits on skewed trees, and processing a level while the queue is still growing.

## Variants
Maximum depth, diameter, balanced check, path sum, lowest common ancestor, level order traversal, right side view, and serialising a tree.

# binary_search_tree

## Recognition
The tree satisfies left-smaller and right-larger ordering, or the question asks to validate, search, insert, find the kth smallest, or find a successor.

## Core idea
Use the ordering to discard a whole subtree at every step, and remember that an in-order traversal visits values in sorted order.

## Data structure
The tree itself, with lower and upper bounds passed down during validation, or an iterative in-order stack for kth-smallest queries.

## Complexity
Proportional to the tree height per search, which is logarithmic when balanced and linear when skewed.

## Invariant
Every node lies strictly within the bounds imposed by all of its ancestors, not only its parent.

## Pitfalls
Checking only parent-child pairs during validation, duplicate value policies, extreme integer values used as sentinel bounds, and assuming the tree is balanced.

## Variants
Validate a BST, kth smallest element, lowest common ancestor in a BST, insert and delete, convert a sorted array to a balanced BST, and BST iterator.

# graph_traversal

## Recognition
Entities connect to each other through explicit edges or implicitly through a grid, and the question asks about reachability, connected components, islands, or cloning a structure.

## Core idea
Explore from a start vertex with DFS or BFS and mark vertices as visited so each one is processed once. BFS also gives shortest paths when every edge has the same weight.

## Data structure
An adjacency list built from the edge list, a visited set or array, and a stack or queue. Grids use direction vectors instead of explicit adjacency.

## Complexity
Linear in the number of vertices plus edges.

## Invariant
Mark a vertex as visited when it is discovered and added to the frontier, not when it is processed, so no vertex enters the frontier twice.

## Pitfalls
Marking too late and enqueuing duplicates, disconnected components that need an outer loop, recursion depth limits on large grids, and directed versus undirected edge construction.

## Variants
Number of islands, flood fill, clone graph, rotting oranges with multi-source BFS, pacific atlantic water flow, word ladder, and bipartite checking.

# topological_sort

## Recognition
Tasks have prerequisites, and the question asks for a valid order, whether an order exists, or the minimum number of rounds to finish all tasks.

## Core idea
Repeatedly remove a node with no remaining incoming dependencies and emit it. If nodes remain but none has zero indegree, the graph contains a cycle.

## Data structure
An adjacency list, an indegree count per node, and a queue of ready nodes. The DFS alternative uses three colours to detect back edges.

## Complexity
Linear in vertices plus edges.

## Invariant
A node is emitted only after every node it depends on has already been emitted.

## Pitfalls
Reversing the edge direction, forgetting isolated nodes, misreading a cycle as success when fewer nodes are emitted than exist, and confusing course numbering conventions.

## Variants
Course schedule feasibility and ordering, alien dictionary, parallel courses by levels, and finding the minimum height trees by peeling leaves.

# union_find

## Recognition
Edges or equivalences arrive one at a time and you need to merge groups and ask whether two items are connected, count components, or detect the edge that closes a cycle.

## Core idea
Represent each component by a root. Find walks to the root; union attaches one root under another. Path compression and union by size keep trees almost flat.

## Data structure
A parent array, plus a size or rank array, and a component counter that decreases on every successful union.

## Complexity
Nearly constant amortised time per operation with both optimisations.

## Invariant
Every element in a connected component resolves to the same representative root.

## Pitfalls
Forgetting path compression, unioning elements instead of their roots, zero versus one indexed vertices, and counting components incorrectly when a union joins items already connected.

## Variants
Number of connected components, redundant connection, accounts merge, number of provinces, and Kruskal's minimum spanning tree.

# shortest_paths

## Recognition
The question asks for a minimum cost, minimum time, or fewest steps between states, and edges carry weights, or some moves are free and others cost one.

## Core idea
Match the algorithm to the edge weights: plain BFS for uniform weights, a deque for weights of zero and one, Dijkstra with a min-heap for nonnegative weights, and Bellman-Ford when negative weights or a bounded number of edges matters.

## Data structure
Adjacency lists with weights, a distance array initialised to infinity, and a min-heap keyed by tentative distance.

## Complexity
Dijkstra with a binary heap costs roughly edges times log vertices; Bellman-Ford costs vertices times edges.

## Invariant
When Dijkstra pops a vertex whose recorded distance equals the popped distance, that distance is final because all remaining candidates are at least as large.

## Pitfalls
Using Dijkstra with negative edges, failing to skip stale heap entries, treating unreachable nodes as zero, and modelling states too coarsely when the cost depends on extra state such as stops used.

## Variants
Network delay time, path with minimum effort, cheapest flights within k stops, swim in rising water, and shortest path in a binary matrix.

# trie

## Recognition
Many queries share prefixes: autocomplete, prefix counting, word dictionaries with wildcards, or searching many words on a grid at once.

## Core idea
Store strings as paths of characters from a shared root so common prefixes are stored once and every prefix query walks at most the query length.

## Data structure
Nodes with child maps or fixed arrays, and a terminal flag or count marking the end of a word.

## Complexity
Proportional to the key length per insert or lookup; space proportional to the total characters stored.

## Invariant
The path from the root to any node spells exactly the prefix consumed so far.

## Pitfalls
Confusing prefix matches with whole-word matches, forgetting the terminal flag, wildcard search that does not branch, and memory blow-up with large fixed arrays.

## Variants
Implement a trie, word dictionary with dot wildcards, word search across a grid with many words, replace words by roots, and maximum XOR of two numbers using a bitwise trie.

# segment_tree

## Recognition
An array receives repeated point updates interleaved with range queries for sums, minimums, maximums, or another associative combination.

## Core idea
Store an aggregate for each segment in a binary tree. A query combines a logarithmic number of disjoint segments that exactly cover the requested range.

## Data structure
An array-backed tree of size about four times n, or a Fenwick tree when only prefix sums and point updates are required.

## Complexity
Logarithmic time per update and query, linear time to build.

## Invariant
Each node's aggregate equals the combination of its two children's aggregates.

## Pitfalls
Wrong identity values for the combine operation, inclusive versus exclusive range bounds, non-power-of-two sizes, and forgetting to update ancestors after a point change.

## Variants
Range sum query with updates, range minimum query, counting smaller numbers after self, and the skyline problem.

# lazy_propagation

## Recognition
A segment tree must support range updates, such as adding a value to every element in a range, together with range queries.

## Core idea
Record a pending update on a node that fully covers the update range instead of updating every leaf, and push it to the children only when a later operation needs to descend.

## Data structure
A segment tree with an additional lazy tag array storing the pending operation for each node.

## Complexity
Logarithmic time per range update and query.

## Invariant
A node's stored aggregate always reflects every update applied to its segment, including updates still pending in its lazy tag for the children.

## Pitfalls
Forgetting to push tags before descending, composing assign and add tags in the wrong order, and scaling a range-add by the segment length incorrectly.

## Variants
Range add and range sum, range assignment, and counting covered cells in interval painting problems.
