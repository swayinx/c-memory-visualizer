# Project: MemoryVisualizer C/C++ Execution & Tracing Engine

## Architecture
MemoryVisualizer is enhanced with a full interactive execution and automated memory tracing engine supporting C (C11/C99) and C++ (C++17/C++14).

```
┌────────────────────────────────────────────────────────────────────────┐
│                   Frontend UI (index.html)                             │
│  - Dual-mode Code Editor with line numbers & error highlighting        │
│  - Command Bar: Language selector [ C | C++ ] & Run button             │
│  - Collapsible Terminal / Output Panel (compiler stderr & diagnostics) │
│  - 3-Tier Visualizer Rendering Pipeline (renderCode, renderStack,       │
│    renderHeapBlocks, renderArrows, stepper controls)                   │
└───────────────────────────────────┬────────────────────────────────────┘
                                    │ HTTP POST /api/trace
┌───────────────────────────────────▼────────────────────────────────────┐
│                  Local Backend Runner (runner_server.py)               │
│  1. Guardrail AST/Token Validator (js/guardrails.js & backend check)   │
│     - Single self-referential struct (struct Node* next/prev)          │
│     - Rejects nested/composite structs with Spanish educational msg   │
│  2. Sandboxed Compilation & Execution (bwrap, 3s timeout, 32MB limit)  │
│     - GCC (-std=c11) & G++ (-std=c++17)                                │
│     - Runtime interceptor (tracer_runtime.c / tracer_runtime.cpp)      │
│  3. Automated Memory Tracer (GDB Python API - trace_extractor.py)      │
│     - DWARF inspection of stack frames, local variables, byte sizes   │
│     - Dynamic allocation tracking (__visualizer_allocs)                │
│     - BFS pointer reachability & shortest member access aliases        │
│  4. Post-Processor & Response Formatter                                │
│     - Emits standard ExecutionStep[] + addrMap                         │
└────────────────────────────────────────────────────────────────────────┘
```

## Feature Inventory
| # | Feature | Description | Milestone | Source |
|---|---------|-------------|-----------|--------|
| F1 | Language Support (C & C++) | Support C11/C99 (`gcc`) and C++17/C++14 (`g++`) compilation and execution | M1, M2 | ORIGINAL_REQUEST § R1 |
| F2 | Language Selector & Detection | Command bar toggle/dropdown [C \| C++] with automatic syntax fallback detection | M1, M3 | ORIGINAL_REQUEST § R1 |
| F3 | Compiler Stderr Diagnostic Capture | Intercept stderr from gcc/g++, parse line, column, severity, and description | M2, M3 | ORIGINAL_REQUEST § R2 |
| F4 | Terminal Output Panel | Dedicated collapsible panel beneath editor displaying formatted diagnostics | M3 | ORIGINAL_REQUEST § R2 |
| F5 | Execution Halt & Line Highlight | Stop execution immediately on compilation error, highlight offending line in editor | M3 | ORIGINAL_REQUEST § R2 |
| F6 | Single Self-Referential Struct Guardrail | Validate AST/tokens: allow <= 1 user struct with primitives & self-referential pointers | M1 | ORIGINAL_REQUEST § R3 |
| F7 | Composite Struct Rejection & Spanish Message | Reject nested/composite structs with verbatim educational Spanish message | M1 | ORIGINAL_REQUEST § R3 |
| F8 | Sandboxed Runner Limits | Sandboxed execution with 3.0s timeout and 32MB memory limit (via bwrap and setrlimit) | M2 | ORIGINAL_REQUEST § R4 |
| F9 | Step-by-Step Call Stack Tracing | Trace call stack frames, variables, byte sizes, physical & simulated addresses | M2 | ORIGINAL_REQUEST § R4 |
| F10 | Dynamic Allocation Tracking | Intercept malloc/free & new/delete with exact chunk addresses and member offsets | M2 | ORIGINAL_REQUEST § R4 |
| F11 | Active Pointer Links & Aliases | Extract active pointer links (from, to, docks) and top 2 direct member aliases | M2 | ORIGINAL_REQUEST § R4 |
| F12 | ExecutionStep[] Generation | Generate standardized ExecutionStep[] trace feedable directly into rendering pipeline | M2, M4 | ORIGINAL_REQUEST § R4 |
| F13 | Interactive Code Editor | Editable user input with gutter line numbers, syntax highlighting, and stepper lock | M3 | ORIGINAL_REQUEST § R1, R2 |
| F14 | Dynamic Memory Rendering | Render dynamic stack, heap blocks, FLIP animations, and SVG arrows from live trace | M4 | ORIGINAL_REQUEST § R4 |
| F15 | Stepper Playback Synchronization | Forward/backward stepping, jump-to-line, and reset over custom execution traces | M4 | ORIGINAL_REQUEST § R4 |
| F16 | Synchronized Mockups | Keep index.html and mockups/interactive-demo.html 100% byte-for-byte identical | M4 | ORIGINAL_REQUEST § R1 |
| F17 | 100% E2E Test Suite Pass | Validate all Tiers 1-4 tests across C, C++, guardrails, compilation, and tracing | M5 | Implementation Track Final |
| F18 | Tier 5 Adversarial Coverage Hardening | White-box stress-testing and edge-case hardening with Challenger agents | M5 | Implementation Track Final |

## Milestones
| # | Name | Scope | Dependencies | Status |
|---|------|-------|-------------|--------|
| M0 | E2E Test Track | Test runner, Tiers 1-4 test suites (>=184 tests), publishing TEST_READY.md | none | PLANNED |
| M1 | Guardrail & Language Engine | Pedagogical struct AST validator, Spanish error messaging, and C/C++ language classifier | none | DONE |
| M2 | Sandboxed Runner & Memory Tracer | Backend server (`runner_server.py`), runtime interceptors (`tracer_runtime.c/cpp`), GDB Python extractor (`trace_extractor.py`), sandboxing | none | PLANNED |
| M3 | Frontend UI & Compiler Terminal | Dual-mode code editor, command bar controls (Language picker, Run button), collapsible terminal diagnostics panel | none | PLANNED |
| M4 | Pipeline Integration & Rendering | Connect UI to backend runner, feed dynamic `ExecutionStep[]` into visualizer, stepper sync, file mirroring | M1, M2, M3 | PLANNED |
| M5 | Final Milestone (E2E Pass & Hardening) | Phase 1: 100% pass of E2E test suite (Tiers 1-4). Phase 2: Tier 5 adversarial coverage hardening | M4, M0 (TEST_READY.md) | PLANNED |

## Interface Contracts

### POST /api/trace
- **Request Body**:
  ```json
  {
    "code": "string",
    "lang": "c" | "cpp" | "auto"
  }
  ```
- **Success Response (200 OK)**:
  ```json
  {
    "success": true,
    "lang": "c" | "cpp",
    "steps": [ /* ExecutionStep[] */ ],
    "addrMap": {
      "0x...": { "segmented": "S100" },
      "0x...": { "segmented": "H100" }
    },
    "compilerOutput": "string (warnings if any)"
  }
  ```
- **Error Response (400 / 422)**:
  ```json
  {
    "success": false,
    "errorType": "guardrail" | "compiler" | "runtime" | "timeout",
    "message": "string",
    "diagnostics": [
      {
        "line": 5,
        "column": 12,
        "severity": "error" | "warning",
        "text": "error description"
      }
    ],
    "raw": "raw stderr output"
  }
  ```

### ExecutionStep Data Model
- `ExecutionStep`: `{ line: number, callSite?: number, isCallEntry?: boolean, returnTo?: number, afterCall?: number, isExiting?: boolean, isLeak?: boolean, stack: StackFrame[], heap: HeapBlock[], arrows: ArrowLink[] }`
- `StackFrame`: `{ frame: string, isExiting?: boolean, cells: StackCell[] }`
- `StackCell`: `{ id: string, addr: string, bytes?: number, val: string, aliases: string[], isPtr?: boolean, isNull?: boolean, ptrClass?: string, arrowClass?: string }`
- `HeapBlock`: `{ id: string, addr: string, size: string, isDoubly?: boolean, isLeak?: boolean, aliases: string[], members: HeapMember[] }`
- `HeapMember`: `{ name: string, offset: number, value: string, isPtr?: boolean, isNull?: boolean, ptrClass?: string }`
- `ArrowLink`: `{ from: string, fromDock: string, to: string, toDock: string, type: string, colorClass?: string }`

### Spanish Educational Guardrail Message (Exact Verbatim)
```text
El visualizador está optimizado para estructuras autorreferenciales de listas enlazadas (un único struct con punteros). Estructuras compuestas o anidadas no están soportadas en este escenario pedagógico.
```

## Code Layout
- `js/guardrails.js` (or embedded in `index.html`): Pure JS AST/token validator and language detector.
- `server/runner_server.py`: Local backend server exposing `POST /api/trace` and serving static files.
- `server/tracer_runtime.c`: C allocator wrapper (`__wrap_malloc`, `__wrap_free`) & constructor enforcing 32MB/3s limits.
- `server/tracer_runtime.cpp`: C++ allocator wrapper (overloaded `operator new`, `operator delete`).
- `server/trace_extractor.py`: Embedded GDB Python script performing stepping, DWARF inspection, and trace formatting.
- `index.html`: Main visualizer frontend application with editor, terminal, and rendering pipeline.
- `mockups/interactive-demo.html`: Exact byte-for-byte mirror of `index.html`.
- `tests/e2e/`: E2E test suite managed by E2E Testing Track.
