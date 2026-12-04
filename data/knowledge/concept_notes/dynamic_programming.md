# Concept notes: dynamic programming

Original teaching notes written for this project (corpus `concept-notes-v1`).

# dynamic_programming

## Recognition
The question asks for a count of ways, a minimum or maximum, or feasibility, and a brute-force recursion solves the same smaller subproblem many times. Choices at each step depend only on a compact summary of what came before.

## Core idea
Define a state that captures everything the future depends on, write a transition from smaller states, set base cases, and compute each state once with memoisation or a bottom-up table.

## Data structure
A memo dictionary for top-down recursion, or a one- or two-dimensional table. When a transition only reads the previous row or the last few states, keep rolling variables instead of the full table.

## Complexity
Number of states multiplied by the work per transition. Space can often shrink to the width of the dependency window.

## Invariant
Each state is computed only after every state it depends on has been finalised, so the iteration order must follow the dependency direction.

## Pitfalls
A state missing information the future needs, wrong base cases, iterating in an order that reads unfinished states, recursion depth limits for top-down memoisation, and returning the wrong cell of the table.

## Variants
Climbing stairs, house robber, longest increasing subsequence, longest common subsequence, edit distance, unique paths in a grid, word break, and decode ways.

# knapsack_dp

## Recognition
Each item is either taken or skipped, or taken a bounded or unbounded number of times, under a capacity or toward an exact target sum. Partition into equal sums and counting ways to reach a target are classic signals.

## Core idea
Index the state by capacity or target value and update it item by item. The question is whether an item may be reused, which decides the iteration direction over capacity.

## Data structure
A one-dimensional array indexed by capacity or target, holding the best value, a boolean reachability flag, or a count of ways.

## Complexity
Number of items times the capacity, which is pseudo-polynomial: fast when the target is small, infeasible when it is huge.

## Invariant
For 0/1 knapsack, iterate capacity from high to low so each item contributes at most once; for unbounded knapsack, iterate from low to high so an item can be reused. When counting combinations rather than permutations, put the item loop outside the capacity loop.

## Pitfalls
Iterating in the wrong direction and reusing items accidentally, counting permutations when combinations are asked, forgetting that reaching zero has exactly one way, and negative or zero-valued items.

## Variants
Partition equal subset sum, target sum with plus and minus signs, coin change minimum coins, coin change number of ways, ones and zeroes with two capacities, and last stone weight II.

# interval_dp

## Recognition
The answer for a range depends on choosing a split point or an element to process last within that range, such as bursting balloons, merging stones, or palindrome partitions over substrings.

## Core idea
Define a state over a contiguous range and compute it from strictly shorter ranges, trying every split point or last action inside it.

## Data structure
A two-dimensional table indexed by left and right endpoints.

## Complexity
Usually cubic: quadratic ranges times a linear choice of split point.

## Invariant
Process ranges in increasing length so every transition reads only shorter ranges that are already final.

## Pitfalls
Iterating by left endpoint instead of by length, off-by-one split ranges, and choosing the element processed first when processing it last makes subranges independent.

## Variants
Burst balloons, minimum cost to merge stones, longest palindromic subsequence, palindrome partitioning with minimum cuts, and matrix chain style cost minimisation.

# digit_dp

## Recognition
Count numbers up to a large bound N that satisfy a property of their digits, such as no repeated digits, a digit-sum constraint, or avoiding a certain digit.

## Core idea
Build numbers digit by digit from the most significant position while tracking whether the prefix is still tight against the bound, plus the minimal extra state the property needs.

## Data structure
Memoisation keyed by position, the tight flag, a leading-zero flag, and property state such as a mask of used digits or a running remainder.

## Complexity
Number of positions times the number of property states times ten digit choices.

## Invariant
The tight flag remains true only while every chosen digit equals the bound's digit at that position, so later choices stay within the bound.

## Pitfalls
Leading zeros counted as used digits, forgetting to handle a lower bound by subtracting count up to L minus one, memoising tight states that should not be shared, and whether zero itself counts.

## Variants
Count numbers with unique digits, numbers at most N given a digit set, count special integers, and counting digit one occurrences.
