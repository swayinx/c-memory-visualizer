"""
server/trace_extractor.py - GDB Python Automated Memory Trace Extractor

Executed via:
    gdb -batch -x server/trace_extractor.py ./user_binary

Environment Variables (Optional):
    VISUALIZER_OUTPUT      : Destination file path for JSON trace output.
    VISUALIZER_STRUCT_NAME : Struct type name hint (e.g. "Node" or "struct Node").
    VISUALIZER_MAX_STEPS   : Maximum stepping steps cap (default: 150).
    VISUALIZER_MAX_LOOPS   : Maximum loop guard for non-user code stepping (default: 1000).

Outputs:
    1. If VISUALIZER_OUTPUT is set (via env or gdb.TRACE_OUT), writes formatted JSON to the file.
    2. Always emits JSON to stdout delimited by:
       __VISUALIZER_TRACE_START__
       { ... }
       __VISUALIZER_TRACE_END__
"""

import os
import sys
import json
import re
import gdb


# ==============================================================================
# 1. Configuration & Signal Event Handlers
# ==============================================================================

def get_config():
    out_file = getattr(gdb, "TRACE_OUT", None) or os.environ.get("VISUALIZER_OUTPUT", "").strip()
    struct_hint = getattr(gdb, "STRUCT_NAME_HINT", None) or os.environ.get("VISUALIZER_STRUCT_NAME", "").strip()
    max_steps_val = getattr(gdb, "MAX_STEPS", None) or os.environ.get("VISUALIZER_MAX_STEPS", "150")
    max_loops_val = getattr(gdb, "MAX_LOOPS", None) or os.environ.get("VISUALIZER_MAX_LOOPS", "1000")
    return str(out_file), str(struct_hint), int(max_steps_val), int(max_loops_val)

stop_signal = None
exit_code = None

def on_stop(event):
    global stop_signal
    if isinstance(event, gdb.SignalEvent):
        stop_signal = getattr(event, "stop_signal", None)

def on_exited(event):
    global exit_code
    exit_code = getattr(event, "exit_code", 0)

try:
    gdb.events.stop.connect(on_stop)
    gdb.events.exited.connect(on_exited)
except Exception:
    pass


# ==============================================================================
# 2. GDB Initialization & Inferior Startup
# ==============================================================================

def initialize_gdb():
    """Sets GDB parameters for quiet, non-interactive execution and skips runtime wrappers."""
    gdb.execute("set confirm off")
    gdb.execute("set pagination off")
    gdb.execute("set print pretty off")
    gdb.execute("set print array off")
    try:
        gdb.execute("set debuginfod enabled off")
    except Exception:
        pass
    try:
        gdb.execute("skip -file tracer_runtime.c")
    except Exception:
        pass
    try:
        gdb.execute("skip -file tracer_runtime.cpp")
    except Exception:
        pass


def run_to_main():
    """Sets breakpoint on main and launches the inferior."""
    try:
        gdb.execute("break main")
        gdb.execute("run")
    except gdb.error as e:
        return False, f"Failed to run inferior to main: {e}"

    try:
        cur_frame = gdb.selected_frame()
        sal = cur_frame.find_sal()
        if not sal or not sal.symtab:
            return False, "Could not locate source symbol table at main"
        user_source_realpath = os.path.realpath(sal.symtab.filename)
        return True, user_source_realpath
    except Exception as e:
        return False, f"Error inspecting main frame: {e}"


def find_main_line(source_path):
    """Returns the source line containing main's declaration, if available."""
    try:
        with open(source_path, "r", encoding="utf-8", errors="replace") as source_file:
            source = source_file.read()
        source = re.sub(r'/\*[\s\S]*?\*/|//[^\n]*|"(?:\\.|[^"\\])*"|\'(?:\\.|[^\'\\])*\'', " ", source)
        match = re.search(r"\bmain\s*\(", source)
        return source.count("\n", 0, match.start()) + 1 if match else None
    except OSError:
        return None


# ==============================================================================
# 3. DWARF Type Reflection & Struct Field Introspection
# ==============================================================================

def format_gdb_value(val, val_type):
    """
    Formats a gdb.Value into a clean JSON-serializable string representation,
    returning (val_str, is_ptr, is_null).
    """
    if val_type.code == gdb.TYPE_CODE_PTR:
        try:
            p_int = int(val)
            is_null = (p_int == 0)
            return ("0x0" if is_null else hex(p_int)), True, is_null
        except Exception:
            return "0x0", True, True

    if val_type.code == gdb.TYPE_CODE_INT:
        type_str = str(val_type)
        if type_str == 'char' or 'char' in type_str:
            try:
                c_int = int(val)
                if 32 <= c_int <= 126:
                    return f"'{chr(c_int)}'", False, False
                return str(c_int), False, False
            except Exception:
                return str(val), False, False
        try:
            return str(int(val)), False, False
        except Exception:
            return str(val), False, False

    if val_type.code == gdb.TYPE_CODE_FLT:
        try:
            return str(float(val)), False, False
        except Exception:
            return str(val), False, False

    if val_type.code == gdb.TYPE_CODE_BOOL:
        try:
            return ("true" if int(val) else "false"), False, False
        except Exception:
            return str(val), False, False

    return str(val), False, False


def resolve_struct_type(hint_name=None):
    """
    Finds the user struct type in DWARF debug symbols.
    Tries the hint name first (with and without 'struct ' prefix),
    then scans local variables in the current frame stack for any struct pointer target.
    """
    candidates = []
    if hint_name:
        candidates.append(hint_name)
        if hint_name.startswith("struct "):
            candidates.append(hint_name[7:])
        else:
            candidates.append(f"struct {hint_name}")
    candidates.extend(["Node", "struct Node", "List", "struct List"])

    for cand in candidates:
        try:
            t = gdb.lookup_type(cand)
            if t.code == gdb.TYPE_CODE_STRUCT:
                return t
        except Exception:
            continue

    # Fallback: scan variables in frame blocks
    try:
        f = gdb.selected_frame()
        cf = f
        while cf:
            b = cf.block()
            while b:
                for sym in b:
                    st = sym.type
                    if st.code == gdb.TYPE_CODE_PTR:
                        try:
                            target = st.target()
                            if target.code == gdb.TYPE_CODE_STRUCT:
                                return target
                        except Exception:
                            pass
                if b.function or b.is_global or b.is_static:
                    break
                b = b.superblock
            cf = cf.older()
    except Exception:
        pass

    return None


def inspect_struct_fields(struct_type):
    """
    Extracts member names, byte offsets, and types from a gdb.Type struct.
    Returns (fields_meta, is_doubly).
    """
    if not struct_type or struct_type.code != gdb.TYPE_CODE_STRUCT:
        return [], False

    fields_meta = []
    is_doubly = False
    pointer_count = 0

    try:
        for f in struct_type.fields():
            if getattr(f, "is_base_class", False):
                continue
            f_name = f.name or "unnamed"
            f_offset = f.bitpos // 8 if (hasattr(f, "bitpos") and f.bitpos is not None) else 0
            f_type = f.type
            is_ptr = (f_type.code == gdb.TYPE_CODE_PTR)
            if is_ptr:
                pointer_count += 1
            if f_name == "prev":
                is_doubly = True

            fields_meta.append({
                "name": f_name,
                "offset": f_offset,
                "type": str(f_type),
                "isPtr": is_ptr
            })
    except Exception:
        pass

    if pointer_count >= 2 and any(m["name"] == "prev" for m in fields_meta):
        is_doubly = True

    return fields_meta, is_doubly


# ==============================================================================
# 4. Heap Allocation & Chunk Member Decoding
# ==============================================================================

def read_visualizer_allocs():
    """
    Reads active allocations from inferior's __visualizer_allocs table.
    Scans all 256 slots to ensure holes from freed blocks are properly skipped.
    Returns list of (address_int, size_bytes).
    """
    allocs = []
    try:
        table = gdb.parse_and_eval("__visualizer_allocs")
        for i in range(256):
            try:
                entry = table[i]
                if int(entry['active']) == 1:
                    addr = int(entry['addr'])
                    size = int(entry['size'])
                    if addr != 0:
                        allocs.append((addr, size))
            except Exception:
                continue
    except Exception:
        pass

    return allocs


def decode_heap_chunk(addr, size, struct_type, fields_meta, is_doubly_default, initialized_member_addresses=None):
    """
    Casts a heap chunk address to struct pointer and extracts field values.
    """
    hex_addr = hex(addr)
    members = []
    is_doubly = is_doubly_default
    initialized_member_addresses = initialized_member_addresses or set()

    if struct_type and fields_meta:
        try:
            chunk_val = gdb.Value(addr).cast(struct_type.pointer()).dereference()
            for f_meta in fields_meta:
                f_name = f_meta["name"]
                f_offset = f_meta["offset"]
                f_type_str = f_meta["type"]
                try:
                    field_val = chunk_val[f_name]
                    val_str, is_ptr, is_null = format_gdb_value(field_val, field_val.type)
                except Exception:
                    val_str = "?"
                    is_ptr = f_meta["isPtr"]
                    is_null = False

                members.append({
                    "name": f_name,
                    "offset": f_offset,
                    "value": val_str,
                    "type": f_type_str,
                    "isPtr": is_ptr,
                    "isNull": is_null,
                    "isInitialized": addr + f_offset in initialized_member_addresses
                })
        except Exception:
            for f_meta in fields_meta:
                members.append({
                    "name": f_meta["name"],
                    "offset": f_meta["offset"],
                    "value": "?",
                    "type": f_meta["type"],
                    "isPtr": f_meta["isPtr"],
                    "isNull": False,
                    "isInitialized": addr + f_meta["offset"] in initialized_member_addresses
                })

    return {
        "id": f"h-{hex_addr[2:]}",
        "addr": hex_addr,
        "size": f"{size} B",
        "sizeBytes": size,
        "isDoubly": is_doubly,
        "members": members
    }


def collect_member_write_addresses(source_line, fields_meta):
    """Return addresses of struct fields explicitly assigned on this source line."""
    addresses = set()
    for field in fields_meta:
        name = re.escape(field["name"])
        pattern = re.compile(
            rf"(?P<lhs>(?:\(\s*\*\s*[A-Za-z_]\w*\s*\)|[A-Za-z_]\w*)"
            rf"(?:(?:->|\.)[A-Za-z_]\w*|\[[^\]]+\])*\s*(?:->|\.)\s*{name})"
            rf"\s*(?<![=!<>+\-*/%&|^])=(?!=)"
        )
        for match in pattern.finditer(source_line):
            try:
                address = int(gdb.parse_and_eval(f"&({match.group('lhs')})"))
                addresses.add(address)
            except Exception:
                continue
    return addresses


# ==============================================================================
# 5. Call Stack Frame & Local Variable Extraction
# ==============================================================================

def extract_stack_frames(user_source_realpath):
    """
    Iterates the call stack from newest_frame() upwards, extracting all frames
    and local/parameter variables located in user_source_realpath.
    Returns (frames_list, call_site_line).
    """
    frames = []
    call_site_line = None
    depth = 0

    try:
        cf = gdb.newest_frame()
    except Exception:
        return [], None

    while cf:
        csal = cf.find_sal()
        cfile = os.path.realpath(csal.symtab.filename) if (csal and csal.symtab) else None

        if cfile == user_source_realpath:
            depth += 1
            if depth == 2 and csal:
                call_site_line = csal.line

            cells = []
            seen_vars = set()
            try:
                block = cf.block()
                while block:
                    for sym in block:
                        if (sym.is_variable or sym.is_argument) and not sym.is_artificial:
                            if sym.name not in seen_vars:
                                seen_vars.add(sym.name)
                                try:
                                    v = sym.value(cf)
                                    vt = sym.type
                                    val_str, is_p, is_null = format_gdb_value(v, vt)
                                    addr_hex = hex(int(v.address)) if v.address else None
                                    cells.append({
                                        "name": sym.name,
                                        "id": f"c-{sym.name.lower()}",
                                        "addr": addr_hex,
                                        "bytes": vt.sizeof,
                                        "val": val_str,
                                        "type": str(vt),
                                        "isPtr": is_p,
                                        "isNull": is_null,
                                        "isArgument": sym.is_argument,
                                        "line": sym.line
                                    })
                                except Exception:
                                    pass
                    if block.function or block.is_global or block.is_static:
                        break
                    block = block.superblock
            except Exception:
                pass

            frames.append({
                "frame": f"{cf.name()}()",
                "function": cf.name(),
                "line": csal.line if csal else None,
                "cells": cells
            })
        cf = cf.older()

    return frames, call_site_line


# ==============================================================================
# 6. Main Stepping Loop
# ==============================================================================

def execute_trace(user_source_realpath, struct_type, fields_meta, is_doubly, max_steps, max_loops):
    """
    Steps through the inferior line-by-line, capturing stack and heap states.
    Handles function calls, returns, crashes, and step truncation caps.
    """
    global stop_signal
    raw_steps = []
    loop_guard = 0
    is_truncated = False
    truncation_reason = None
    has_crash = False
    crash_sig = None
    initialized_member_addresses = set()
    try:
        with open(user_source_realpath, "r", encoding="utf-8", errors="replace") as source_file:
            source_text = source_file.read()
        source_text = re.sub(
            r'/\*[\s\S]*?\*/|//[^\n]*|"(?:\\.|[^"\\])*"|\'(?:\\.|[^\'\\])*\'',
            lambda match: "\n" * match.group(0).count("\n"),
            source_text
        )
        source_lines = source_text.splitlines()
    except OSError:
        source_lines = []

    while len(raw_steps) < max_steps and loop_guard < max_loops:
        loop_guard += 1
        stop_signal = None

        try:
            f = gdb.selected_frame()
        except Exception:
            # Inferior exited or lost frame
            break

        sal = f.find_sal()
        if not sal or not sal.symtab:
            try:
                gdb.execute("step")
            except Exception:
                break
            continue

        sf = os.path.realpath(sal.symtab.filename)
        if sf != user_source_realpath:
            try:
                gdb.execute("step")
            except Exception:
                break
            continue

        cur_line = sal.line
        cur_func = f.name()

        # Dynamic struct resolution if not resolved at start
        if struct_type is None:
            struct_type = resolve_struct_type()
            if struct_type:
                fields_meta, is_doubly = inspect_struct_fields(struct_type)

        # 1. Extract frames & variables
        frames, call_site = extract_stack_frames(user_source_realpath)

        # 2. Extract active heap chunks & decode members
        allocs = read_visualizer_allocs()
        active_member_addresses = {
            addr + field["offset"]
            for addr, _size in allocs
            for field in fields_meta
        }
        initialized_member_addresses.intersection_update(active_member_addresses)
        heap_blocks = [
            decode_heap_chunk(addr, size, struct_type, fields_meta, is_doubly, initialized_member_addresses)
            for (addr, size) in allocs
        ]

        step_dict = {
            "stepIndex": len(raw_steps),
            "line": cur_line,
            "function": cur_func,
            "depth": len(frames),
            "callSite": call_site,
            "isCallEntry": False,
            "isExiting": False,
            "isCrash": False,
            "crashSignal": None,
            "stack": frames,
            "heap": heap_blocks
        }
        raw_steps.append(step_dict)

        # 3. Advance inferior
        source_line = source_lines[cur_line - 1] if 0 < cur_line <= len(source_lines) else ""
        pending_member_writes = collect_member_write_addresses(source_line, fields_meta)
        try:
            gdb.execute("step")
            if not stop_signal:
                initialized_member_addresses.update(pending_member_writes)
        except Exception:
            break

        # 4. Check for crash signals (e.g. SIGSEGV, SIGFPE)
        if stop_signal:
            has_crash = True
            crash_sig = stop_signal
            try:
                cf = gdb.selected_frame()
                csal = cf.find_sal()
                crash_line = csal.line if (csal and csal.symtab) else cur_line
                crash_frames, crash_call_site = extract_stack_frames(user_source_realpath)
                crash_allocs = read_visualizer_allocs()
                crash_heap = [
                    decode_heap_chunk(addr, size, struct_type, fields_meta, is_doubly, initialized_member_addresses)
                    for (addr, size) in crash_allocs
                ]
                raw_steps.append({
                    "stepIndex": len(raw_steps),
                    "line": crash_line,
                    "function": cf.name(),
                    "depth": len(crash_frames),
                    "callSite": crash_call_site,
                    "isCallEntry": False,
                    "isExiting": False,
                    "isCrash": True,
                    "crashSignal": crash_sig,
                    "stack": crash_frames,
                    "heap": crash_heap
                })
            except Exception:
                pass
            break

    if len(raw_steps) >= max_steps:
        is_truncated = True
        truncation_reason = f"Execution exceeded maximum limit of {max_steps} steps (infinite loop guardrail)."

    # GDB's first stop is before main's first statement, but its DWARF scope can
    # already expose later locals. Start at the main declaration with no locals,
    # then associate each subsequent snapshot with the statement just executed.
    if raw_steps and raw_steps[0].get("function") == "main":
        main_line = find_main_line(user_source_realpath)
        if main_line is not None:
            first_main_step = raw_steps[0]
            entry_step = {
                "stepIndex": 0,
                "line": main_line,
                "function": "main",
                "depth": 1,
                "callSite": None,
                "isCallEntry": False,
                "isExiting": False,
                "isCrash": False,
                "crashSignal": None,
                "stack": [],
                "heap": []
            }
            aligned_steps = [entry_step]
            previous_line = raw_steps[0]["line"]
            previous_function = raw_steps[0].get("function")
            for step in raw_steps[1:]:
                current_line = step["line"]
                if previous_function == step.get("function") == "main":
                    step["line"] = previous_line
                step["stepIndex"] = len(aligned_steps)
                aligned_steps.append(step)
                previous_line = current_line
                previous_function = step.get("function")
            raw_steps = aligned_steps

    # 5. Mark call entry, return, and exit flags
    for i in range(len(raw_steps)):
        if i > 0 and raw_steps[i]["depth"] > raw_steps[i - 1]["depth"]:
            raw_steps[i]["isCallEntry"] = True
            if raw_steps[i]["callSite"] is not None:
                raw_steps[i]["returnTo"] = raw_steps[i]["callSite"] + 1

        if i < len(raw_steps) - 1 and raw_steps[i]["depth"] > raw_steps[i + 1]["depth"]:
            raw_steps[i]["isExiting"] = True

    # Keep each frame's locals synchronized with the statement that has run.
    # GDB exposes the whole lexical scope as soon as a function is entered, so
    # declaration lines must be filtered separately for every live frame.
    previous_frame_lines = {}
    previous_top_key = None
    for step in raw_steps:
        frames = step.get("stack", [])
        frame_keys = [
            (frame.get("function", frame.get("frame")), len(frames) - index)
            for index, frame in enumerate(frames)
        ]
        live_frame_keys = set(frame_keys)
        previous_frame_lines = {
            key: line for key, line in previous_frame_lines.items()
            if key in live_frame_keys
        }

        active_key = frame_keys[0] if frame_keys else None
        active_previous_line = previous_frame_lines.get(active_key)
        active_raw_line = frames[0].get("line") if frames else None
        resuming_same_callsite = (
            active_previous_line is not None
            and active_key != previous_top_key
            and active_raw_line == active_previous_line
        )
        if (
            active_previous_line is not None
            and not step.get("isCallEntry")
            and not step.get("isExiting")
            and not resuming_same_callsite
        ):
            step["line"] = active_previous_line

        for index, (frame, frame_key) in enumerate(zip(frames, frame_keys)):
            is_active_frame = index == 0
            if is_active_frame:
                if step.get("isCallEntry"):
                    visible_line = None
                elif step.get("function") == "main":
                    visible_line = step.get("line")
                elif step.get("isExiting"):
                    visible_line = step.get("line")
                elif resuming_same_callsite:
                    visible_line = active_raw_line
                else:
                    visible_line = active_previous_line

                frame["cells"] = [
                    cell for cell in frame.get("cells", [])
                    if cell.get("isArgument") or cell.get("line") is None
                    or (
                        visible_line is not None
                        and (
                            cell["line"] < visible_line
                            if resuming_same_callsite
                            else cell["line"] <= visible_line
                        )
                    )
                ]
            else:
                # A caller suspended on a call line has not finished creating
                # a local declared by that same call expression yet.
                caller_line = frame.get("line")
                frame["cells"] = [
                    cell for cell in frame.get("cells", [])
                    if cell.get("isArgument") or cell.get("line") is None
                    or (caller_line is not None and cell["line"] < caller_line)
                ]

            if frame.get("line") is not None:
                previous_frame_lines[frame_key] = frame["line"]
        previous_top_key = active_key

    return {
        "success": True,
        "sourceFile": os.path.basename(user_source_realpath),
        "structName": struct_type.name if struct_type else None,
        "structSize": struct_type.sizeof if struct_type else 0,
        "isDoubly": is_doubly,
        "exitCode": exit_code,
        "isCrash": has_crash,
        "crashSignal": crash_sig,
        "isTruncated": is_truncated,
        "truncationReason": truncation_reason,
        "totalSteps": len(raw_steps),
        "steps": raw_steps
    }


# ==============================================================================
# 7. Entry Point
# ==============================================================================

def main():
    out_file, struct_hint, max_steps, max_loops = get_config()
    initialize_gdb()
    ok, user_source_realpath = run_to_main()
    if not ok:
        err_res = {
            "success": False,
            "errorType": "runtime",
            "message": user_source_realpath,
            "steps": []
        }
        json_str = json.dumps(err_res, indent=2)
        if out_file:
            with open(out_file, "w", encoding="utf-8") as f:
                f.write(json_str)
        print("__VISUALIZER_TRACE_START__")
        print(json_str)
        print("__VISUALIZER_TRACE_END__")
        return

    struct_type = resolve_struct_type(struct_hint)
    fields_meta, is_doubly = inspect_struct_fields(struct_type)

    trace_result = execute_trace(user_source_realpath, struct_type, fields_meta, is_doubly, max_steps, max_loops)
    json_str = json.dumps(trace_result, indent=2)

    if out_file:
        try:
            with open(out_file, "w", encoding="utf-8") as f:
                f.write(json_str)
        except Exception as e:
            sys.stderr.write(f"Failed to write output to {out_file}: {e}\n")

    print("__VISUALIZER_TRACE_START__")
    print(json_str)
    print("__VISUALIZER_TRACE_END__")


if __name__ == "__main__":
    main()
