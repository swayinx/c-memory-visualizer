# E2E Test Infra: MemoryVisualizer C/C++ Execution & Tracing Engine

## Test Philosophy
- Opaque-box, requirement-driven testing derived from `ORIGINAL_REQUEST.md` (R1, R2, R3, R4) and user-facing specifications.
- Independent of implementation internals: tests verify language selection, syntax fallback, compiler diagnostics, struct guardrails, sandboxed execution limits, and dynamic memory trace generation.
- Systematic 4-tier methodology: Category-Partition, Boundary Value Analysis, Pairwise Combinatorial, and Real-World Application Workloads.

## Feature Inventory & Test Coverage Goals
| # | Feature | Requirement Source | Tier 1 (Feature) | Tier 2 (Boundaries) | Tier 3 (Cross-Feature) | Tier 4 (Workloads) |
|---|---------|-------------------|:----------------:|:-------------------:|:----------------------:|:------------------:|
| F1 | Language Support (C & C++) | ORIGINAL_REQUEST § R1 | ≥ 5 | ≥ 5 | ✓ | ✓ |
| F2 | Language Selector & Fallback | ORIGINAL_REQUEST § R1 | ≥ 5 | ≥ 5 | ✓ | ✓ |
| F3 | Compiler Stderr Diagnostic Capture | ORIGINAL_REQUEST § R2 | ≥ 5 | ≥ 5 | ✓ | ✓ |
| F4 | Terminal Output Panel | ORIGINAL_REQUEST § R2 | ≥ 5 | ≥ 5 | ✓ | ✓ |
| F5 | Execution Halt & Line Highlight | ORIGINAL_REQUEST § R2 | ≥ 5 | ≥ 5 | ✓ | ✓ |
| F6 | Single Self-Referential Struct Guardrail | ORIGINAL_REQUEST § R3 | ≥ 5 | ≥ 5 | ✓ | ✓ |
| F7 | Composite Struct Rejection & Spanish Message | ORIGINAL_REQUEST § R3 | ≥ 5 | ≥ 5 | ✓ | ✓ |
| F8 | Sandboxed Runner Limits (3s, 32MB) | ORIGINAL_REQUEST § R4 | ≥ 5 | ≥ 5 | ✓ | ✓ |
| F9 | Step-by-Step Call Stack Tracing | ORIGINAL_REQUEST § R4 | ≥ 5 | ≥ 5 | ✓ | ✓ |
| F10 | Dynamic Allocation Tracking (malloc/new/free/delete) | ORIGINAL_REQUEST § R4 | ≥ 5 | ≥ 5 | ✓ | ✓ |
| F11 | Active Pointer Links & Aliases | ORIGINAL_REQUEST § R4 | ≥ 5 | ≥ 5 | ✓ | ✓ |
| F12 | ExecutionStep[] Generation | ORIGINAL_REQUEST § R4 | ≥ 5 | ≥ 5 | ✓ | ✓ |
| F13 | Interactive Code Editor | ORIGINAL_REQUEST § R1, R2 | ≥ 5 | ≥ 5 | ✓ | ✓ |
| F14 | Dynamic Memory Rendering | ORIGINAL_REQUEST § R4 | ≥ 5 | ≥ 5 | ✓ | ✓ |
| F15 | Stepper Playback Synchronization | ORIGINAL_REQUEST § R4 | ≥ 5 | ≥ 5 | ✓ | ✓ |
| F16 | Synchronized Mockups (index.html == demo.html) | ORIGINAL_REQUEST § R1 | ≥ 5 | ≥ 5 | ✓ | ✓ |

## Test Architecture
- **Test Runner Location**: `tests/run_all_tests.sh` / `tests/test_runner.py`
- **Invocation**: `python3 tests/run_all_tests.py` or `./tests/run_all_tests.sh`
- **Pass/Fail Semantics**: Exit code 0 if all tests pass; non-zero on any failure.
- **Test Categories**:
  - `tests/tier1_features/`: Feature isolation tests
  - `tests/tier2_boundaries/`: Boundary conditions, empty inputs, limits, overflows, NULL dereference, timeout loops, memory exhaustion
  - `tests/tier3_combinations/`: Cross-feature interactions (e.g. C++ templates + struct guardrail, C recursion + malloc + compiler warnings)
  - `tests/tier4_scenarios/`: Real-world linked-list algorithms (singly linked list push/pop/reverse, doubly linked list insert/delete/traverse, circular detection, memory leak diagnosis)

## Real-World Application Scenarios (Tier 4)
| # | Scenario | Features Exercised | Complexity |
|---|----------|--------------------|------------|
| 1 | Singly Linked List PushFront & Traverse (C11) | F1, F6, F9, F10, F11, F12, F14, F15 | Medium |
| 2 | Doubly Linked List InsertSorted & Delete (C++17) | F1, F2, F6, F10, F11, F12, F14, F15 | High |
| 3 | Orphaned Node Memory Leak Detection | F9, F10, F11, F12, F14 | Medium |
| 4 | Pointer Swapping & Reversal In-Place | F6, F9, F11, F12, F14, F15 | High |
| 5 | Nested Struct Composition Educational Rejection | F6, F7, F4, F5 | Low |
| 6 | Compiler Syntax Error Halting & Line Marking | F3, F4, F5, F13 | Low |
| 7 | Infinite Loop Timeout Enforcement (3s limit) | F8, F4, F5 | Medium |
| 8 | Large Allocation Rejection (32MB limit) | F8, F10, F4 | Medium |

## Coverage Thresholds
- Tier 1: ≥ 5 test cases per feature (16 × 5 = 80 tests)
- Tier 2: ≥ 5 boundary test cases per feature (16 × 5 = 80 tests)
- Tier 3: ≥ 16 cross-feature interaction test cases
- Tier 4: ≥ 8 complete pedagogical scenario test cases
- **Total Minimum Target: ≥ 184 test cases**
