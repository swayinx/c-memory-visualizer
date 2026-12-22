"""
server/runner_server.py - Sandboxed Execution Server & Memory Trace Post-Processor

Exposes POST /api/trace and static file serving for MemoryVisualizer.
Implements:
1. AST/Token Guardrail pre-check via server.guardrails.validate_guardrails()
2. Language detection and compilation (gcc C11 / g++ C++17) with dual-direction fallback
3. bwrap sandboxed execution with 3.0s timeout and 32MB inferior memory limit
4. BFS pointer reachability, orphan/leak detection, and shortest member aliases
5. Active SVG arrow link routing (Stack-to-Stack, Stack-to-Heap, Heap-to-Heap)
6. Canonical pedagogical addrMap generation (S100, H100)
"""

import argparse
from collections import defaultdict
import http.server
import json
import os
from pathlib import Path
import re
import shutil
import socketserver
import subprocess
import sys
import tempfile
from typing import Any, Dict, List, Optional, Set, Tuple

# Import guardrail validator from same server package or repo root
try:
    from server.guardrails import (
        GUARDRAIL_ERROR_ES,
        classify_language,
        parse_compiler_diagnostics,
        validate_guardrails,
    )
except ImportError:
    # Fallback if invoked with server/ as working directory
    try:
        from guardrails import (
            GUARDRAIL_ERROR_ES,
            classify_language,
            parse_compiler_diagnostics,
            validate_guardrails,
        )
    except ImportError:
        # Fallback relative to file location
        sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
        from server.guardrails import (
            GUARDRAIL_ERROR_ES,
            classify_language,
            parse_compiler_diagnostics,
            validate_guardrails,
        )

PROJECT_ROOT = Path(__file__).resolve().parent.parent
SERVER_DIR = Path(__file__).resolve().parent
RUNTIME_C_SRC = SERVER_DIR / "tracer_runtime.c"
RUNTIME_CPP_SRC = SERVER_DIR / "tracer_runtime.cpp"
RUNTIME_C_OBJ = SERVER_DIR / "tracer_runtime_c.o"
RUNTIME_CPP_OBJ = SERVER_DIR / "tracer_runtime_cpp.o"
TRACE_EXTRACTOR_SCRIPT = SERVER_DIR / "trace_extractor.py"


# ==============================================================================
# 1. COMPILER MANAGER (C11 / C++17 + Automatic Dual Fallback)
# ==============================================================================

class CompilerManager:
    """
    Manages compilation of user source code using gcc/g++ with runtime object
    linking, wrapping malloc/free, and automatic syntax fallback.
    """

    @classmethod
    def ensure_runtime_objects(cls) -> None:
        """Ensures tracer_runtime_c.o and tracer_runtime_cpp.o are compiled with -g."""
        if RUNTIME_C_SRC.exists() and (not RUNTIME_C_OBJ.exists() or RUNTIME_C_SRC.stat().st_mtime > RUNTIME_C_OBJ.stat().st_mtime):
            subprocess.run(
                ["gcc", "-c", "-g", "-O2", "-fPIC", str(RUNTIME_C_SRC), "-o", str(RUNTIME_C_OBJ)],
                check=True,
                capture_output=True
            )
        if RUNTIME_CPP_SRC.exists() and (not RUNTIME_CPP_OBJ.exists() or RUNTIME_CPP_SRC.stat().st_mtime > RUNTIME_CPP_OBJ.stat().st_mtime):
            subprocess.run(
                ["g++", "-c", "-g", "-O2", "-fPIC", "-std=c++17", str(RUNTIME_CPP_SRC), "-o", str(RUNTIME_CPP_OBJ)],
                check=True,
                capture_output=True
            )

    @classmethod
    def compile(cls, code: str, lang: str, tmp_dir: str) -> Dict[str, Any]:
        """
        Compiles user code into a binary in tmp_dir.
        Attempts requested/detected language; falls back across C and C++ if compilation fails.
        """
        cls.ensure_runtime_objects()

        target_lang = lang if lang in ("c", "cpp") else classify_language(code)
        bin_path = os.path.join(tmp_dir, "app")

        # First attempt
        success, compiler_out, stderr, used_lang = cls._invoke_compiler(code, target_lang, bin_path, tmp_dir)
        if success:
            return {
                "success": True,
                "bin_path": bin_path,
                "lang": used_lang,
                "compiler_out": compiler_out
            }

        # Check for cross-language fallback
        fallback_lang = None
        stderr_lower = stderr.lower()

        if target_lang == "c":
            # C -> C++: undeclared new/delete/nullptr, iostream, class, using namespace
            cpp_indicators = [
                "‘new’ undeclared", "'new' undeclared", "new undeclared",
                "‘nullptr’ undeclared", "'nullptr' undeclared", "nullptr undeclared",
                "‘delete’ undeclared", "'delete' undeclared",
                "iostream: no such file", "unknown type name ‘class’",
                "expected ‘=’, ‘,’, ‘;’, ‘asm’ or ‘__attribute__’ before ‘:’"
            ]
            if any(ind in stderr_lower for ind in cpp_indicators):
                fallback_lang = "cpp"
        elif target_lang == "cpp":
            # C++ -> C: uncasted malloc/calloc (void* to Type* error)
            c_indicators = [
                "invalid conversion from ‘void*’ to",
                "invalid conversion from 'void*' to"
            ]
            if any(ind in stderr_lower for ind in c_indicators):
                fallback_lang = "c"

        if fallback_lang:
            success_fb, compiler_out_fb, stderr_fb, used_lang_fb = cls._invoke_compiler(code, fallback_lang, bin_path, tmp_dir)
            if success_fb:
                return {
                    "success": True,
                    "bin_path": bin_path,
                    "lang": used_lang_fb,
                    "compiler_out": compiler_out_fb
                }
            stderr = stderr + "\n" + stderr_fb

        # Return structured diagnostics
        diagnostics = parse_compiler_diagnostics(stderr)
        return {
            "success": False,
            "errorType": "compiler",
            "message": "Compilation failed",
            "diagnostics": [d.to_dict() for d in diagnostics],
            "raw": stderr
        }

    @classmethod
    def _invoke_compiler(cls, code: str, lang: str, bin_path: str, tmp_dir: str) -> Tuple[bool, str, str, str]:
        src_ext = ".c" if lang == "c" else ".cpp"
        src_path = os.path.join(tmp_dir, f"main{src_ext}")
        with open(src_path, "w", encoding="utf-8") as f:
            f.write(code)

        if lang == "c":
            runtime_args = [str(RUNTIME_C_OBJ), "-Wl,--wrap=malloc", "-Wl,--wrap=free"] if RUNTIME_C_OBJ.exists() else []
            cmd = ["gcc", "-std=c11", "-g", "-O0", src_path] + runtime_args + ["-o", bin_path]
        else:
            # C++ needs BOTH tracer_runtime_c.o and tracer_runtime_cpp.o
            runtime_args = []
            if RUNTIME_C_OBJ.exists():
                runtime_args.append(str(RUNTIME_C_OBJ))
            if RUNTIME_CPP_OBJ.exists():
                runtime_args.append(str(RUNTIME_CPP_OBJ))
            if runtime_args:
                runtime_args.extend(["-Wl,--wrap=malloc", "-Wl,--wrap=free"])
            cmd = ["g++", "-std=c++17", "-g", "-O0", src_path] + runtime_args + ["-o", bin_path]

        try:
            res = subprocess.run(cmd, capture_output=True, text=True, timeout=5.0)
            success = (res.returncode == 0) and os.path.exists(bin_path)
            return success, res.stdout, res.stderr, lang
        except subprocess.TimeoutExpired:
            return False, "", "Compilation timed out after 5.0s", lang
        except Exception as e:
            return False, "", str(e), lang


# ==============================================================================
# 2. SANDBOX EXECUTOR (bwrap + GDB Python Automation)
# ==============================================================================

class SandboxExecutor:
    """
    Executes compiled binary inside bwrap with 3.0s timeout and extracts
    raw execution steps via GDB Python script.
    """

    @classmethod
    def run_tracer(cls, bin_path: str, tmp_dir: str, timeout_sec: float = 3.0) -> Dict[str, Any]:
        has_bwrap = bool(shutil.which("bwrap"))
        trace_json_path = os.path.join(tmp_dir, "raw_trace.json")

        gdb_init_cmd = (
            f"python import gdb; "
            f"gdb.TRACE_OUT = '{trace_json_path}'; "
            f"gdb.MAX_STEPS = 150;"
        )

        inner_cmd = [
            "timeout", f"{timeout_sec}s",
            "gdb", "-batch",
            "-ex", "set debuginfod enabled off",
            "-ex", gdb_init_cmd,
            "-x", str(TRACE_EXTRACTOR_SCRIPT),
            bin_path
        ]

        if has_bwrap:
            full_cmd = [
                "bwrap",
                "--ro-bind", "/", "/",
                "--dev", "/dev",
                "--proc", "/proc",
                "--tmpfs", "/tmp",
                "--bind", tmp_dir, tmp_dir,
                "--unshare-net",
            ] + inner_cmd
        else:
            full_cmd = inner_cmd

        env = os.environ.copy()
        env["VISUALIZER_OUTPUT"] = trace_json_path
        env["VISUALIZER_MAX_STEPS"] = "150"

        try:
            res = subprocess.run(full_cmd, env=env, capture_output=True, text=True, timeout=timeout_sec + 1.5)
            if res.returncode == 124:
                return {
                    "success": False,
                    "errorType": "timeout",
                    "message": f"Execution timed out ({timeout_sec:.1f}s limit exceeded)",
                    "diagnostics": [],
                    "raw": "Process terminated by timeout"
                }

            # 1. Attempt reading output file
            data = None
            if os.path.exists(trace_json_path):
                try:
                    with open(trace_json_path, "r", encoding="utf-8") as f:
                        data = json.load(f)
                except Exception:
                    data = None

            # 2. Attempt parsing JSON from stdout
            if data is None and "__VISUALIZER_TRACE_START__" in res.stdout:
                try:
                    start = res.stdout.find("__VISUALIZER_TRACE_START__") + len("__VISUALIZER_TRACE_START__")
                    end = res.stdout.find("__VISUALIZER_TRACE_END__", start)
                    json_str = res.stdout[start:end].strip()
                    data = json.loads(json_str)
                except Exception:
                    data = None

            if data is not None:
                if isinstance(data, dict):
                    if data.get("success") is False:
                        return data
                    raw_steps = data.get("steps", [])
                elif isinstance(data, list):
                    raw_steps = data
                else:
                    raw_steps = []
                return {"success": True, "raw_steps": raw_steps, "raw_data": data}

            # If no trace found and returncode non-zero
            if res.returncode != 0:
                return {
                    "success": False,
                    "errorType": "runtime",
                    "message": "Runtime error or crash during execution",
                    "diagnostics": [],
                    "raw": res.stderr or res.stdout
                }

            # Fallback if empty trace
            return {"success": True, "raw_steps": [], "raw_data": {}}

        except subprocess.TimeoutExpired:
            return {
                "success": False,
                "errorType": "timeout",
                "message": f"Execution timed out ({timeout_sec:.1f}s limit exceeded)",
                "diagnostics": [],
                "raw": "Host timeout expired"
            }
        except Exception as e:
            return {
                "success": False,
                "errorType": "runtime",
                "message": f"Sandbox execution failure: {str(e)}",
                "diagnostics": [],
                "raw": str(e)
            }


# ==============================================================================
# 3. TRACE POST-PROCESSOR (BFS Reachability, Aliases, Arrows & addrMap)
# ==============================================================================

class TracePostProcessor:
    """
    Post-processes raw GDB snapshots into standardized ExecutionStep[]:
    - Stack cell IDs (c-{name}) and color classes.
    - Heap block IDs (h-{addr}) and member offsets.
    - BFS pointer reachability from stack roots.
    - Top 2 shortest direct aliases per block (*head, *(tail->prev)).
    - Memory leak identification (isLeak: true, aliases: ["LEAK_REF"]).
    - Shortest member access expressions (head->data, tail->prev).
    - Active SVG arrow links with accurate docks and trajectory types.
    - Canonical pedagogical addrMap (S100, H100).
    """

    COLOR_PALETTE = [
        ("ptr-color-head", "ptr-head"),
        ("ptr-color-tail", "ptr-tail"),
        ("ptr-color-newnode", "ptr-newnode"),
        ("ptr-color-headref", "ptr-headref"),
    ]

    @classmethod
    def process(cls, raw_steps: Any) -> Tuple[List[Dict[str, Any]], Dict[str, Dict[str, str]]]:
        if isinstance(raw_steps, dict):
            raw_steps = raw_steps.get("steps", [])

        if not raw_steps or not isinstance(raw_steps, list):
            return [], cls._generate_default_addr_map()

        # Step 1: Build canonical addrMap across all execution steps
        addr_map = cls._build_canonical_addr_map(raw_steps)

        # Step 2: Transform each step
        processed_steps: List[Dict[str, Any]] = []

        for step_idx, raw_s in enumerate(raw_steps):
            processed = cls._process_step(raw_s, step_idx, raw_steps, addr_map)
            processed_steps.append(processed)

        return processed_steps, addr_map

    @classmethod
    def _get_cell_color(cls, name: str, idx: int) -> Tuple[str, str]:
        n = name.lower()
        if "headref" in n:
            return "ptr-color-headref", "ptr-headref"
        if "head" in n:
            return "ptr-color-head", "ptr-head"
        if "tail" in n:
            return "ptr-color-tail", "ptr-tail"
        if "newnode" in n or "node" in n:
            return "ptr-color-newnode", "ptr-newnode"
        return cls.COLOR_PALETTE[idx % len(cls.COLOR_PALETTE)]

    @classmethod
    def _build_canonical_addr_map(cls, raw_steps: List[Dict[str, Any]]) -> Dict[str, Dict[str, str]]:
        addr_map: Dict[str, Dict[str, str]] = {
            "0x0": {"segmented": "0x0", "human-hex": "0x0"},
            "NULL": {"segmented": "NULL", "human-hex": "0x0"},
            "0": {"segmented": "0x0", "human-hex": "0x0"}
        }

        # 1. Collect all stack variable addresses in order of appearance
        stack_addrs_order: List[str] = []
        seen_stack: Set[str] = set()
        for s in raw_steps:
            for frame in s.get("stack", []):
                for cell in frame.get("cells", []):
                    addr = cell.get("addr")
                    if addr and addr not in addr_map and addr not in seen_stack:
                        seen_stack.add(addr)
                        stack_addrs_order.append(addr)

        s_base = 100
        h_hex_base = 0x7038
        for i, a in enumerate(stack_addrs_order):
            addr_map[a] = {
                "segmented": f"S{s_base + i * 8}",
                "human-hex": f"0x{h_hex_base + i * 8:x}"
            }

        # 2. Collect all heap chunk addresses in chronological order of allocation
        heap_alloc_order: List[str] = []
        seen_heap: Set[str] = set()

        for s in raw_steps:
            for b in s.get("heap", []):
                addr = b.get("addr")
                if addr and addr not in seen_heap:
                    seen_heap.add(addr)
                    heap_alloc_order.append(addr)

        h_base = 100
        h_chunk_hex = 0x2010
        for i, chunk_addr in enumerate(heap_alloc_order):
            seg_chunk = f"H{h_base + i * 16}"
            hex_chunk = f"0x{h_chunk_hex + i * 16:x}"
            addr_map[chunk_addr] = {
                "segmented": seg_chunk,
                "human-hex": hex_chunk
            }
            # Member offsets
            if chunk_addr.startswith("0x"):
                try:
                    num_addr = int(chunk_addr, 16)
                    for offset in [0, 4, 8, 16, 24]:
                        m_addr = f"0x{num_addr + offset:x}"
                        if m_addr not in addr_map:
                            addr_map[m_addr] = {
                                "segmented": f"H{h_base + i * 16 + offset}",
                                "human-hex": f"0x{h_chunk_hex + i * 16 + offset:x}"
                            }
                except ValueError:
                    pass

        return addr_map

    @classmethod
    def _generate_default_addr_map(cls) -> Dict[str, Dict[str, str]]:
        return {
            "0x0": {"segmented": "0x0", "human-hex": "0x0"},
            "NULL": {"segmented": "NULL", "human-hex": "0x0"}
        }

    @classmethod
    def _process_step(
        cls,
        raw_s: Dict[str, Any],
        step_idx: int,
        all_raw_steps: List[Dict[str, Any]],
        addr_map: Dict[str, Dict[str, str]]
    ) -> Dict[str, Any]:
        line = raw_s.get("line", 1)
        call_site = raw_s.get("callSite")
        return_to = raw_s.get("returnTo")
        after_call = raw_s.get("afterCall")
        is_call_entry = raw_s.get("isCallEntry", False)
        is_exiting = raw_s.get("isExiting", False)
        is_crash = raw_s.get("isCrash", False)
        crash_signal = raw_s.get("crashSignal", None)

        # 1. Process Stack Frames & Cells
        processed_stack = []
        stack_cells_by_addr: Dict[str, Dict[str, Any]] = {}
        all_stack_cells: List[Dict[str, Any]] = []

        raw_stack = raw_s.get("stack", [])
        for f_idx, frame in enumerate(raw_stack):
            p_cells = []
            for c_idx, cell in enumerate(frame.get("cells", [])):
                name = cell.get("name", f"var{c_idx}")
                c_id = f"c-{name.lower().replace('_', '')}"
                addr = cell.get("addr", "0x0")
                val = cell.get("val", "0")
                is_ptr = cell.get("isPtr", False)
                is_null = is_ptr and (val in ("0x0", "0", "NULL", None))
                ptr_class, arrow_class = cls._get_cell_color(name, c_idx)

                p_cell = {
                    "id": c_id,
                    "name": name,
                    "addr": addr,
                    "val": val,
                    "bytes": cell.get("bytes", 8 if is_ptr else 4),
                    "aliases": [name],
                    "isPtr": is_ptr,
                    "isNull": is_null,
                    "ptrClass": ptr_class if is_ptr else None,
                    "arrowClass": arrow_class if is_ptr else None
                }
                p_cells.append(p_cell)
                all_stack_cells.append(p_cell)
                if addr:
                    stack_cells_by_addr[addr] = p_cell

            processed_stack.append({
                "frame": frame.get("frame", f"frame_{f_idx}"),
                "isExiting": frame.get("isExiting", False),
                "cells": p_cells
            })

        # Stack-to-Stack alias propagation (e.g. headRef pointing to &head gives head alias *headRef)
        for cell in all_stack_cells:
            if cell["isPtr"] and not cell["isNull"] and cell["val"] in stack_cells_by_addr:
                target_cell = stack_cells_by_addr[cell["val"]]
                target_alias = f"*{cell['name']}"
                if target_alias not in target_cell["aliases"]:
                    target_cell["aliases"].append(target_alias)

        # 2. Process Heap Blocks & Members
        raw_heap = raw_s.get("heap", [])
        processed_heap: List[Dict[str, Any]] = []
        heap_by_addr: Dict[str, Dict[str, Any]] = {}

        for b in raw_heap:
            addr = b.get("addr", "0x0")
            clean_addr = addr.lower().replace("0x", "")
            b_id = f"h-{clean_addr}"
            size = b.get("size", "16 B")
            if isinstance(size, int):
                size = f"{size} B"

            members = []
            has_prev = False
            has_next = False

            for m in b.get("members", []):
                m_name = m.get("name", "data")
                m_offset = m.get("offset", 0)
                m_is_initialized = m.get("isInitialized", True)
                m_val = str(m.get("value", "0")) if m_is_initialized else "?"
                m_is_ptr = m.get("isPtr", False)
                m_is_null = m_is_ptr and m_is_initialized and (m_val in ("0x0", "0", "NULL", None))

                ptr_cls = None
                if m_is_ptr:
                    if m_name.lower() in ("next", "siguiente"):
                        ptr_cls = "ptr-color-next"
                        has_next = True
                    elif m_name.lower() in ("prev", "previous", "anterior"):
                        ptr_cls = "ptr-color-prev"
                        has_prev = True
                    else:
                        ptr_cls = "ptr-color-next"

                members.append({
                    "name": m_name,
                    "offset": m_offset,
                    "value": m_val,
                    "isPtr": m_is_ptr,
                    "isNull": m_is_null,
                    "isInitialized": m_is_initialized,
                    "ptrClass": ptr_cls,
                    "aliases": []
                })

            p_block = {
                "id": b_id,
                "addr": addr,
                "size": size,
                "isDoubly": (has_prev and has_next) or b.get("isDoubly", False),
                "isLeak": False,
                "aliases": [],
                "members": members
            }
            processed_heap.append(p_block)
            heap_by_addr[addr] = p_block

        # 3. BFS Pointer Reachability from Stack Roots
        queue: List[Dict[str, Any]] = []
        for cell in all_stack_cells:
            if cell["isPtr"] and not cell["isNull"] and cell["val"] in heap_by_addr:
                queue.append({
                    "addr": cell["val"],
                    "path": cell["name"],
                    "depth": 0
                })

        paths_by_block: Dict[str, List[str]] = defaultdict(list)
        visited_states: Set[str] = set()

        while queue:
            curr = queue.pop(0)
            c_addr = curr["addr"]
            c_path = curr["path"]
            c_depth = curr["depth"]

            state_key = f"{c_path}:{c_addr}"
            if state_key in visited_states:
                continue
            visited_states.add(state_key)

            paths_by_block[c_addr].append(c_path)

            if c_depth < 2:  # Traverse up to 2 hops
                block = heap_by_addr.get(c_addr)
                if block:
                    for m in block["members"]:
                        if m["isPtr"] and not m["isNull"] and m["value"] in heap_by_addr:
                            tgt_addr = m["value"]
                            # Prevent immediate backtracking
                            if c_path.endswith("->prev") and m["name"] == "next":
                                continue
                            if c_path.endswith("->next") and m["name"] == "prev":
                                continue

                            queue.append({
                                "addr": tgt_addr,
                                "path": f"{c_path}->{m['name']}",
                                "depth": c_depth + 1
                            })

        # 4. Alias Deduction & Leak Detection
        step_has_leak = False

        for block in processed_heap:
            b_addr = block["addr"]
            raw_paths = paths_by_block.get(b_addr, [])

            if not raw_paths:
                # Orphaned memory leak
                block["isLeak"] = True
                block["aliases"] = ["LEAK_REF"]
                step_has_leak = True
            else:
                block["isLeak"] = False
                # Prefer forward list traversal when paths have the same number of hops.
                # This makes *(primero->siguiente) easier to read than *(tercero->anterior).
                sorted_paths = sorted(
                    list(set(raw_paths)),
                    key=lambda p: (
                        p.count("->"),
                        sum(part in ("prev", "previous", "anterior") for part in p.split("->")[1:]),
                        len(p),
                        p,
                    )
                )
                # Format dereference aliases
                formatted_aliases = [
                    f"*({p})" if "->" in p else f"*{p}" for p in sorted_paths
                ]
                block["aliases"] = formatted_aliases[:2]

                # Calculate member access expressions (top 2 shortest direct)
                for m in block["members"]:
                    m_exprs = []
                    for p in sorted_paths:
                        expr = f"{p}->{m['name']}"
                        if expr.count("->") <= 2:
                            m_exprs.append(expr)
                    m_exprs = sorted(list(set(m_exprs)), key=lambda x: (x.count("->"), len(x), x))
                    m["aliases"] = m_exprs[:2]

        # 5. Active Arrow Links Calculation
        arrows: List[Dict[str, Any]] = []

        # A. Stack-to-Stack (Pointer-to-pointer, e.g. headRef -> head)
        for cell in all_stack_cells:
            if cell["isPtr"] and not cell["isNull"] and cell["val"] in stack_cells_by_addr:
                target_cell = stack_cells_by_addr[cell["val"]]
                arrows.append({
                    "from": cell["id"],
                    "fromDock": "left",
                    "to": target_cell["id"],
                    "toDock": "right",
                    "type": "bezier-left",
                    "colorClass": cell["arrowClass"]
                })

        # B. Stack-to-Heap
        block_dock_allocations: Dict[str, List[str]] = defaultdict(list)
        for cell in all_stack_cells:
            if cell["isPtr"] and not cell["isNull"] and cell["val"] in heap_by_addr:
                target_b = heap_by_addr[cell["val"]]
                c_id = cell["id"]

                # Dock selection logic matching index.html
                if c_id.endswith("head"):
                    to_dock = "top-left"
                elif c_id.endswith("tail"):
                    to_dock = "top"
                else:
                    used = block_dock_allocations[target_b["id"]]
                    if "top-left" not in used:
                        to_dock = "top-left"
                    elif "top" not in used:
                        to_dock = "top"
                    else:
                        to_dock = "top-right"

                block_dock_allocations[target_b["id"]].append(to_dock)

                arrows.append({
                    "from": cell["id"],
                    "fromDock": "bottom",
                    "to": target_b["id"],
                    "toDock": to_dock,
                    "type": "bezier-down",
                    "colorClass": cell["arrowClass"]
                })

        # C. Heap-to-Heap
        for block in processed_heap:
            for m in block["members"]:
                if m["isPtr"] and not m["isNull"] and m["value"] in heap_by_addr:
                    target_b = heap_by_addr[m["value"]]
                    member_name = m["name"].lower()
                    normalized_member = member_name.replace("_", "")
                    tree_left_names = ("left", "leftchild", "izquierda", "izquierdo", "hijoizquierdo")
                    tree_right_names = ("right", "rightchild", "derecha", "derecho", "hijoderecho")
                    if normalized_member in tree_left_names:
                        arrows.append({
                            "from": f"{block['id']}-{m['name']}",
                            "fromDock": "bottom",
                            "to": target_b["id"],
                            "toDock": "top",
                            "type": "tree-child",
                            "colorClass": "ptr-next"
                        })
                    elif normalized_member in tree_right_names:
                        arrows.append({
                            "from": f"{block['id']}-{m['name']}",
                            "fromDock": "bottom",
                            "to": target_b["id"],
                            "toDock": "top",
                            "type": "tree-child",
                            "colorClass": "ptr-prev"
                        })
                    elif member_name in ("next", "siguiente"):
                        arrows.append({
                            "from": f"{block['id']}-{m['name']}",
                            "fromDock": "right",
                            "to": target_b["id"],
                            "toDock": "left",
                            "type": "bezier-horizontal",
                            "colorClass": "ptr-next"
                        })
                    elif member_name in ("prev", "previous", "anterior"):
                        arrows.append({
                            "from": f"{block['id']}-{m['name']}",
                            "fromDock": "left",
                            "to": target_b["id"],
                            "toDock": "right",
                            "type": "bezier-horizontal",
                            "colorClass": "ptr-prev"
                        })
                    else:
                        arrows.append({
                            "from": f"{block['id']}-{m['name']}",
                            "fromDock": "right",
                            "to": target_b["id"],
                            "toDock": "left",
                            "type": "bezier-horizontal",
                            "colorClass": "ptr-next"
                        })

        return {
            "line": line,
            "callSite": call_site,
            "returnTo": return_to,
            "afterCall": after_call,
            "isCallEntry": is_call_entry,
            "isExiting": is_exiting,
            "isLeak": step_has_leak,
            "isCrash": is_crash,
            "crashSignal": crash_signal,
            "stack": processed_stack,
            "heap": processed_heap,
            "arrows": arrows
        }


# ==============================================================================
# 4. HTTP REQUEST HANDLER (POST /api/trace & Static Files)
# ==============================================================================

class TraceRequestHandler(http.server.SimpleHTTPRequestHandler):
    """
    HTTP Request Handler serving static frontend files and the POST /api/trace endpoint.
    """

    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=str(PROJECT_ROOT), **kwargs)

    def end_headers(self):
        # Enable CORS for local testing and cross-origin tools
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "POST, GET, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type")
        super().end_headers()

    def do_OPTIONS(self):
        self.send_response(204)
        self.end_headers()

    def do_POST(self):
        if self.path != "/api/trace":
            self.send_error(404, "Endpoint not found")
            return

        content_length = int(self.headers.get("Content-Length", 0))
        if content_length == 0:
            self._send_json_error(400, "compiler", "Empty request body")
            return

        body = self.rfile.read(content_length).decode("utf-8")
        try:
            req_data = json.loads(body)
        except json.JSONDecodeError:
            self._send_json_error(400, "compiler", "Invalid JSON body")
            return

        code = req_data.get("code", "")
        lang = req_data.get("lang", "auto")

        # Step 1: Guardrail validation
        guardrail_res = validate_guardrails(code)
        if not guardrail_res.valid:
            self._send_json_response(400, guardrail_res.to_error_response())
            return

        # Execute compilation and tracing in isolated temporary directory
        with tempfile.TemporaryDirectory() as tmp_dir:
            # Step 2: Language detection & compilation
            compile_res = CompilerManager.compile(code, lang, tmp_dir)
            if not compile_res["success"]:
                self._send_json_response(400, compile_res)
                return

            bin_path = compile_res["bin_path"]
            used_lang = compile_res["lang"]

            # Step 3: Sandboxed execution via bwrap & GDB
            trace_res = SandboxExecutor.run_tracer(bin_path, tmp_dir, timeout_sec=3.0)
            if not trace_res["success"]:
                self._send_json_response(400, trace_res)
                return

            raw_steps = trace_res.get("raw_steps", [])

            # Step 4: Trace post-processing
            steps, addr_map = TracePostProcessor.process(raw_steps)

            # Step 5: Success Response
            response_payload = {
                "success": True,
                "lang": used_lang,
                "steps": steps,
                "addrMap": addr_map,
                "compilerOutput": compile_res.get("compiler_out", "")
            }
            self._send_json_response(200, response_payload)

    def _send_json_response(self, status_code: int, data: Dict[str, Any]):
        response_bytes = json.dumps(data, indent=2).encode("utf-8")
        self.send_response(status_code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(response_bytes)))
        self.end_headers()
        self.wfile.write(response_bytes)

    def _send_json_error(self, status_code: int, error_type: str, message: str):
        payload = {
            "success": False,
            "errorType": error_type,
            "message": message,
            "diagnostics": [],
            "raw": message
        }
        self._send_json_response(status_code, payload)


# ==============================================================================
# 5. MAIN ENTRY POINT
# ==============================================================================

def run_server(host: str = "127.0.0.1", port: int = 8000) -> None:
    server_address = (host, port)
    socketserver.ThreadingTCPServer.allow_reuse_address = True
    httpd = socketserver.ThreadingTCPServer(server_address, TraceRequestHandler)
    print(f"MemoryVisualizer runner server listening at http://{host}:{port}/")
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        print("\nShutting down server.")
        httpd.server_close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="MemoryVisualizer Runner Server")
    parser.add_argument("--host", default="127.0.0.1", help="Host interface (default 127.0.0.1)")
    parser.add_argument("--port", type=int, default=8000, help="Port (default 8000)")
    args = parser.parse_args()
    run_server(args.host, args.port)
