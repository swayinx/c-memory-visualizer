<div align="center">
  <img src="assets/favicon.svg" alt="PtrScope logo" width="76" height="76" />
  <h1>PtrScope</h1>
  <p><strong>Interactive C &amp; C++ Pointer, Stack &amp; Heap Memory Visualizer</strong></p>
  <p>Step through live stack frames, heap allocations, pointer arrows, dereference aliases, and memory leaks — directly in your browser or powered by GCC/G++ &amp; GDB.</p>

  <p>
    <a href="https://c-memory-visualizer-six.vercel.app/"><img src="https://img.shields.io/badge/Live%20Demo-PtrScope-7aa2f7?style=for-the-badge&logo=vercel&logoColor=white" alt="Live Demo" /></a>
    <a href="https://github.com/swayinx/c-memory-visualizer/blob/main/LICENSE"><img src="https://img.shields.io/badge/License-MIT-9ece6a?style=for-the-badge" alt="MIT License" /></a>
    <img src="https://img.shields.io/badge/C11%20%7C%20C%2B%2B17-Pointers-bb9af7?style=for-the-badge" alt="C11 and C++17" />
    <img src="https://img.shields.io/badge/Engine-Browser%20%2B%20GDB-7dcfff?style=for-the-badge" alt="Dual Engine" />
    <img src="https://img.shields.io/badge/Tests-180%2B%20Passing-34d399?style=for-the-badge" alt="Tests" />
  </p>

  <p>
    <a href="#features">Features</a> ·
    <a href="#gallery">Gallery</a> ·
    <a href="#architecture">Architecture</a> ·
    <a href="#quickstart">Quickstart</a> ·
    <a href="#keyboard-shortcuts">Shortcuts</a>
  </p>
</div>

<p align="center">
  <img src="docs/screenshots/hero-tokyo-night.png" alt="PtrScope visualizing a C singly linked list with stack frames, heap blocks, pointer arrows, and aliases in Tokyo Night theme" width="100%" />
</p>

---

## Why PtrScope?

Understanding pointers (`*p`, `**headRef`), heap lifetimes (`malloc`/`free`, `new`/`delete`), and why memory leaks happen is one of the hardest hurdles in learning C and C++. **PtrScope** turns every line of execution into an interactive memory diagram:

- **Zero setup in the browser:** Open the site and step through singly linked lists, doubly linked lists, binary trees, or C++ `new`/`delete` immediately using the built-in browser tracer.
- **Real compiler & debugger parity locally:** Run the included Python + Docker backend to compile with `gcc`/`g++` inside a `bubblewrap` sandbox and trace real x86_64 DWARF stack/heap state via **GDB Python API**.

---

## Features

- **Live Stack & Heap Visualization** — Separate LIFO call stack frames (`main()`, `Push()`, etc.) and dynamic heap chunks with exact byte sizes, member offsets, and uninitialized (`?`) state before assignment.
- **Color-Coded SVG Pointer Arrows** — Interactive Bézier links for stack-to-stack (`headRef → head`), stack-to-heap, and heap-to-heap (`next`, `prev`, `left`, `right`) relationships. Hover any cell or arrow to isolate its target.
- **Automatic Alias Deduction & Leak Detection** — BFS reachability from active stack roots computes shortest access paths (`*head`, `*(root->left)`) and immediately flags orphaned heap blocks in red with `(0 live references)`.
- **Pedagogical vs. Short-Hex Addresses** — Toggle between clean `S100 / H100` segmented labels and short hexadecimal addresses (`0x7038 / 0x2010`).
- **Dual-Engine Execution** — Automatically tries `/api/trace` (GCC/G++ + GDB) and falls back transparently to the client-side pedagogical C/C++ interpreter (`js/browser_tracer.js`) on static hosts like Vercel.
- **Playback Controls & CodeMirror + Vim** — Timeline scrubber, auto-play with `0.5x / 1x / 2x` speed control, curated presets, optional Vim keybindings, collapsible compiler diagnostics terminal, and keyboard shortcuts modal (`?`).
- **3 Themes & Bilingual UI** — Switch instantly between **Tokyo Night**, **Dark Pro**, and **Clean Light**, in **English** or **Spanish** (persisted locally).

---

## Gallery

<table>
  <tr>
    <td align="center" width="50%">
      <strong>Memory Leak Detection (Dark Pro)</strong><br />
      <img src="docs/screenshots/memory-leak-dark.png" alt="Memory leak detection showing orphaned heap blocks with 0 live references" />
    </td>
    <td align="center" width="50%">
      <strong>Doubly Linked List (Clean Light)</strong><br />
      <img src="docs/screenshots/clean-light-doubly.png" alt="Doubly linked list with prev and next bidirectional arrows in Clean Light theme" />
    </td>
  </tr>
  <tr>
    <td align="center" colspan="2">
      <strong>Binary Tree Layout (Tokyo Night)</strong><br />
      <img src="docs/screenshots/binary-tree-tokyo.png" alt="Binary tree visualization with left and right child links" width="85%" />
    </td>
  </tr>
</table>

---

## Architecture

```text
┌──────────────────────────────────────────────────────────────────────┐
│                         PtrScope Frontend                            │
│  CodeMirror 5 (+ Vim) · Presets · Scrubber · Auto-Play · SVG Arrows  │
└────────────────────────────────┬─────────────────────────────────────┘
                                 │
                   ┌─────────────┴─────────────┐
                   │                           │
        POST /api/trace (local/Docker)    Static host fallback (Vercel)
                   │                           │
┌──────────────────▼──────────────────┐  ┌─────▼───────────────────────┐
│   Sandboxed Runner (Python + GCC)   │  │   Browser Tracer (Pure JS)  │
│  • Guardrail AST/token validation   │  │  • C/C++ subset tokenizer   │
│  • gcc (-std=c11) / g++ (-std=c++17)│  │  • Stack/Heap interpreter   │
│  • bubblewrap (3s timeout, 32MB)    │  │  • BFS aliases & leaks      │
│  • GDB Python API DWARF extractor   │  │  • Zero network latency     │
└─────────────────────────────────────┘  └─────────────────────────────┘
```

### Curated Presets Included
| Preset | Language | Highlights |
| :--- | :---: | :--- |
| **Singly Linked List + Leak** | `C11` | Double pointer `Push(Node** headRef, int val)`, uninitialized `malloc`, and live leak on `head = NULL` |
| **Doubly Linked List** | `C11` | Bidirectional `prev` / `next` links, `head` / `tail` tracking, and forward/reverse aliases |
| **Binary Tree** | `C11` | Recursive/helper node allocation with automatic tree layout and `left`/`right` branches |
| **C++ `new` / `delete`** | `C++17` | Dynamic allocation with proper cleanup ending in `0` leaks |

---

## Quickstart

### 1. Use Online (Instant)
Open **[c-memory-visualizer.vercel.app](https://c-memory-visualizer-six.vercel.app/)** — no install required.

### 2. Run Locally with Full GCC/G++ & GDB Backend
Requires Linux with `python3`, `gcc`, `g++`, `gdb`, and `bubblewrap`:

```bash
git clone https://github.com/swayinx/c-memory-visualizer.git
cd c-memory-visualizer
python3 server/runner_server.py --port 3000
```

Then open `http://127.0.0.1:3000/`.

### 3. Run with Docker
```bash
docker build -t ptrscope .
docker run --rm -p 3000:3000 ptrscope
```

> **Tip:** You can point the hosted Vercel frontend to your own Docker/local backend by opening `?api=https://your-backend.example.com`.

---

## Keyboard Shortcuts

| Key | Action |
| :---: | :--- |
| `→` / `Space` | Next step |
| `←` | Previous step |
| `P` | Play / pause auto-stepping |
| `R` | Restart to step `0` |
| `Ctrl` + `Enter` | Run & trace current code |
| `?` | Toggle keyboard shortcuts modal |
| `Esc` | Close modal / menu |

---

## Running Tests

```bash
# Client-side pedagogical tracer (all 4 presets + loops + errors)
node tests/test_browser_tracer.mjs

# Guardrail AST/token validator & compiler diagnostic parser (46 tests)
node tests/test_guardrails.js

# Backend sandbox, compiler fallback, guardrails & GDB extractor (130+ tests)
pytest -q
```

---

## License

Released under the [MIT License](LICENSE). Built by [swayinx](https://github.com/swayinx).
