"""
tests/test_adversarial_m2_1.py - Milestone M2 Adversarial Challenge Suite (Challenger 1)

Empirical stress tests for:
1. Memory limit enforcement (>32MB virtual address space, single & multi chunks)
2. CPU timeout enforcement (3.0s sandbox timeout & 150-step loop truncation)
3. Allocation capacity & fragmentation (256 items, overflow, hole reuse, double free)
4. Crash signal interception (SIGSEGV, SIGFPE, SIGABRT, unaligned/wild pointer)
"""

import json
import os
import shutil
import socketserver
import subprocess
import sys
import tempfile
import threading
import time
import unittest
import urllib.error
import urllib.request

PROJECT_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, PROJECT_ROOT)

from server.runner_server import (
    CompilerManager,
    SandboxExecutor,
    TracePostProcessor,
    TraceRequestHandler,
    RUNTIME_C_OBJ,
    RUNTIME_CPP_OBJ,
)

SERVER_DIR = os.path.join(PROJECT_ROOT, "server")
TRACE_EXTRACTOR = os.path.join(SERVER_DIR, "trace_extractor.py")


class BaseAdversarialTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        CompilerManager.ensure_runtime_objects()
        cls.has_bwrap = bool(shutil.which("bwrap"))

    def run_gdb_extractor(self, bin_path, tmp_dir, max_steps=150):
        out_json = os.path.join(tmp_dir, "trace.json")
        gdb_init = f"python import gdb; gdb.TRACE_OUT = '{out_json}'; gdb.MAX_STEPS = {max_steps};"

        cmd = [
            "timeout", "6s",
            "gdb", "-batch",
            "-ex", "set debuginfod enabled off",
            "-ex", gdb_init,
            "-x", TRACE_EXTRACTOR,
            bin_path
        ]
        if self.has_bwrap:
            full_cmd = [
                "bwrap",
                "--ro-bind", "/", "/",
                "--dev", "/dev",
                "--proc", "/proc",
                "--tmpfs", "/tmp",
                "--bind", tmp_dir, tmp_dir,
                "--unshare-net"
            ] + cmd
        else:
            full_cmd = cmd

        env = os.environ.copy()
        env["VISUALIZER_OUTPUT"] = out_json
        env["VISUALIZER_MAX_STEPS"] = str(max_steps)

        res = subprocess.run(full_cmd, env=env, capture_output=True, text=True, timeout=10.0)

        if os.path.exists(out_json):
            with open(out_json, "r", encoding="utf-8") as f:
                return json.load(f)

        if "__VISUALIZER_TRACE_START__" in res.stdout:
            start = res.stdout.find("__VISUALIZER_TRACE_START__") + len("__VISUALIZER_TRACE_START__")
            end = res.stdout.find("__VISUALIZER_TRACE_END__", start)
            return json.loads(res.stdout[start:end].strip())

        raise RuntimeError(f"GDB extraction failed rc={res.returncode}\nstdout:\n{res.stdout}\nstderr:\n{res.stderr}")


class TestMemoryLimitsAdversarial(BaseAdversarialTest):
    """Adversarial stress-testing of 32MB address space limit."""

    def test_exceed_32mb_single_allocation_c(self):
        """Allocate >32MB (35MB) in a single malloc chunk in C.
        Must return NULL without crashing the inferior or tracer.
        """
        code = """#include <stdlib.h>
struct Node { int data; struct Node* next; };
int main() {
    struct Node* head = (struct Node*)malloc(sizeof(struct Node));
    head->data = 1;
    head->next = NULL;

    // Attempt single 35MB allocation (exceeds 32MB RLIMIT_AS)
    void* big = malloc(35 * 1024 * 1024);
    int alloc_failed = (big == NULL);

    free(head);
    return alloc_failed ? 0 : 1;
}
"""
        with tempfile.TemporaryDirectory() as td:
            res = CompilerManager.compile(code, "c", td)
            self.assertTrue(res["success"], f"Compilation failed: {res}")
            trace = self.run_gdb_extractor(res["bin_path"], td)
            self.assertTrue(trace["success"])
            self.assertFalse(trace["isCrash"])
            self.assertEqual(trace["exitCode"], 0)

            # Check that head was tracked, big allocation returned NULL and was not added as active chunk
            final_step = trace["steps"][-1]
            self.assertEqual(len(final_step["heap"]), 0)

    def test_exceed_32mb_multiple_allocations_c(self):
        """Allocate 35 x 1MB chunks sequentially.
        Should succeed for initial chunks then return NULL when exceeding 32MB limit.
        """
        code = """#include <stdlib.h>
struct Node { int data; struct Node* next; };
int main() {
    void* ptrs[35];
    int failed_at = -1;
    for (int i = 0; i < 35; i++) { ptrs[i] = malloc(1024 * 1024); if (!ptrs[i] && failed_at == -1) failed_at = i; }
    for (int i = 0; i < 35; i++) { if (ptrs[i]) free(ptrs[i]); }
    return (failed_at > 0 && failed_at <= 32) ? 0 : 1;
}
"""
        with tempfile.TemporaryDirectory() as td:
            res = CompilerManager.compile(code, "c", td)
            self.assertTrue(res["success"])
            trace = self.run_gdb_extractor(res["bin_path"], td)
            self.assertTrue(trace["success"])
            self.assertEqual(trace["exitCode"], 0)

    def test_exceed_32mb_cpp_nothrow_and_bad_alloc(self):
        """C++ new exceeding 32MB with std::nothrow returns nullptr,
        while standard new throws std::bad_alloc.
        """
        code = """#include <new>
struct Node { int data; Node* next; };
int main() {
    // 1. nothrow allocation
    char* p1 = new (std::nothrow) char[35 * 1024 * 1024];
    bool nothrow_failed = (p1 == nullptr);

    // 2. throwing allocation caught by try-catch
    bool caught_bad_alloc = false;
    try {
        char* p2 = new char[35 * 1024 * 1024];
        delete[] p2;
    } catch (const std::bad_alloc&) {
        caught_bad_alloc = true;
    }

    return (nothrow_failed && caught_bad_alloc) ? 0 : 1;
}
"""
        with tempfile.TemporaryDirectory() as td:
            res = CompilerManager.compile(code, "cpp", td)
            self.assertTrue(res["success"], f"C++ compilation failed: {res}")
            trace = self.run_gdb_extractor(res["bin_path"], td)
            self.assertTrue(trace["success"])
            self.assertFalse(trace["isCrash"])
            self.assertEqual(trace["exitCode"], 0)

    def test_exceed_32mb_unhandled_null_dereference(self):
        """Allocating >32MB returns NULL; code dereferences NULL without check,
        triggering SIGSEGV which must be captured on the exact dereference line.
        """
        code = """#include <stdlib.h>
struct Node { int data; struct Node* next; };
int main() {
    char* big = (char*)malloc(40 * 1024 * 1024);
    // big is NULL due to 32MB RLIMIT_AS; dereference on line 6 triggers SIGSEGV
    *big = 'X';
    return 0;
}
"""
        with tempfile.TemporaryDirectory() as td:
            res = CompilerManager.compile(code, "c", td)
            self.assertTrue(res["success"])
            trace = self.run_gdb_extractor(res["bin_path"], td)
            self.assertTrue(trace["isCrash"])
            self.assertEqual(trace["crashSignal"], "SIGSEGV")
            self.assertEqual(trace["steps"][-1]["line"], 6)


class TestTimeoutEnforcementAdversarial(BaseAdversarialTest):
    """Adversarial stress-testing of 3.0s CPU and sandbox timeout."""

    def test_cpu_bound_heavy_computation_timeout(self):
        """Single-statement CPU loop executing billions of iterations:
        GDB cannot advance source lines, triggering the 3.0s timeout layer.
        """
        code = """int main() {
    for (volatile long long i = 0; i < 5000000000LL; i++);
    return 0;
}"""
        with tempfile.TemporaryDirectory() as td:
            res = CompilerManager.compile(code, "c", td)
            self.assertTrue(res["success"])
            t0 = time.time()
            trace_res = SandboxExecutor.run_tracer(res["bin_path"], td, timeout_sec=3.0)
            elapsed = time.time() - t0

            self.assertFalse(trace_res["success"])
            self.assertEqual(trace_res["errorType"], "timeout")
            self.assertGreaterEqual(elapsed, 2.5)
            self.assertLessEqual(elapsed, 5.0)

    def test_blocking_call_sleep_timeout(self):
        """Blocking syscall (sleep 5s) triggers the 3.0s timeout layer cleanly."""
        code = """#include <unistd.h>
int main() {
    sleep(5);
    return 0;
}"""
        with tempfile.TemporaryDirectory() as td:
            res = CompilerManager.compile(code, "c", td)
            self.assertTrue(res["success"])
            t0 = time.time()
            trace_res = SandboxExecutor.run_tracer(res["bin_path"], td, timeout_sec=3.0)
            elapsed = time.time() - t0

            self.assertFalse(trace_res["success"])
            self.assertEqual(trace_res["errorType"], "timeout")
            self.assertGreaterEqual(elapsed, 2.5)
            self.assertLessEqual(elapsed, 5.0)

    def test_single_line_loop_timeout(self):
        """Single-line loop body: GDB step cannot see a different source line.
        Must be terminated by the 3.0s sandbox timeout layer.
        """
        code = """int main() {
    volatile int x = 0;
    while (1) {
        x++;
    }
    return 0;
}"""
        with tempfile.TemporaryDirectory() as td:
            res = CompilerManager.compile(code, "c", td)
            self.assertTrue(res["success"])
            t0 = time.time()
            trace_res = SandboxExecutor.run_tracer(res["bin_path"], td, timeout_sec=3.0)
            elapsed = time.time() - t0

            self.assertFalse(trace_res["success"])
            self.assertEqual(trace_res["errorType"], "timeout")
            self.assertGreaterEqual(elapsed, 2.5)
            self.assertLessEqual(elapsed, 5.0)

    def test_infinite_loop_stepping_truncation(self):
        """Multi-line stepping infinite loop: GDB step advances on each iteration between lines.
        Must be intercepted and truncated cleanly at 150 steps in < 1.0s without timing out.
        """
        code = """int main() {
    volatile int x = 0;
    while (1) {
        x++;
        x += 2;
    }
    return 0;
}"""
        with tempfile.TemporaryDirectory() as td:
            res = CompilerManager.compile(code, "c", td)
            self.assertTrue(res["success"])
            t0 = time.time()
            trace = self.run_gdb_extractor(res["bin_path"], td, max_steps=150)
            elapsed = time.time() - t0

            self.assertTrue(trace["success"])
            self.assertTrue(trace["isTruncated"])
            self.assertEqual(trace["totalSteps"], 150)
            self.assertLessEqual(elapsed, 2.0)


class TestAllocationCapacityAndFragmentation(BaseAdversarialTest):
    """Adversarial stress-testing of 256-entry allocation table, overflow, and fragmentation."""

    def test_exact_256_allocations(self):
        """Allocate exactly 256 nodes in a single line loop.
        All 256 must be tracked in __visualizer_allocs without dropping any.
        """
        code = """#include <stdlib.h>
struct Node { int data; struct Node* next; };
int main() {
    struct Node* nodes[256];
    for (int i = 0; i < 256; i++) nodes[i] = (struct Node*)malloc(sizeof(struct Node));
    for (int i = 0; i < 256; i++) free(nodes[i]);
    return 0;
}
"""
        with tempfile.TemporaryDirectory() as td:
            res = CompilerManager.compile(code, "c", td)
            self.assertTrue(res["success"])
            trace = self.run_gdb_extractor(res["bin_path"], td)
            self.assertTrue(trace["success"])
            # Peak heap allocation count should reach 256
            peak_heap = max(len(s["heap"]) for s in trace["steps"])
            self.assertEqual(peak_heap, 256)

            # Final step should have 0 active heap blocks
            final_step = trace["steps"][-1]
            self.assertEqual(len(final_step["heap"]), 0)

    def test_exceed_256_allocations_capacity_overflow(self):
        """Allocate 270 items (> 256 table capacity).
        Runtime must NOT buffer-overflow __visualizer_allocs[256].
        Inferior should proceed safely; visualizer caps at 256 tracked items.
        """
        code = """#include <stdlib.h>
struct Node { int data; struct Node* next; };
int main() {
    void* items[270];
    for (int i = 0; i < 270; i++) items[i] = malloc(16);
    for (int i = 0; i < 270; i++) free(items[i]);
    return 0;
}
"""
        with tempfile.TemporaryDirectory() as td:
            res = CompilerManager.compile(code, "c", td)
            self.assertTrue(res["success"])
            trace = self.run_gdb_extractor(res["bin_path"], td)
            self.assertTrue(trace["success"])
            self.assertFalse(trace["isCrash"])
            peak_heap = max(len(s["heap"]) for s in trace["steps"])
            # Tracked heap blocks should cap at exactly 256
            self.assertEqual(peak_heap, 256)

    def test_fragmented_free_and_hole_reuse(self):
        """Allocate 256 items, free 128 alternate items (creating 128 holes),
        verify remaining 128 items stay tracked, then re-allocate 64 items to test hole reuse.
        """
        code = """#include <stdlib.h>
struct Node { int data; struct Node* next; };
int main() {
    void* items[256];
    for (int i = 0; i < 256; i++) items[i] = malloc(16);
    for (int i = 0; i < 256; i += 2) { free(items[i]); items[i] = NULL; }
    void* new_items[64];
    for (int i = 0; i < 64; i++) new_items[i] = malloc(32);
    for (int i = 1; i < 256; i += 2) free(items[i]);
    for (int i = 0; i < 64; i++) free(new_items[i]);
    return 0;
}
"""
        with tempfile.TemporaryDirectory() as td:
            res = CompilerManager.compile(code, "c", td)
            self.assertTrue(res["success"])
            trace = self.run_gdb_extractor(res["bin_path"], td)
            self.assertTrue(trace["success"])
            self.assertFalse(trace["isCrash"])
            self.assertEqual(trace["exitCode"], 0)

            # Verify active counts along execution
            heap_counts = [len(s["heap"]) for s in trace["steps"]]
            self.assertIn(256, heap_counts)  # Peak full table
            self.assertIn(128, heap_counts)  # 128 holes created
            self.assertIn(192, heap_counts)  # 64 holes filled
            self.assertEqual(heap_counts[-1], 0)  # All freed

    def test_double_free_trapping(self):
        """Double-freeing a pointer causes glibc abort.
        Verify system catches SIGABRT with isCrash: true.
        """
        code = """#include <stdlib.h>
struct Node { int data; struct Node* next; };
int main() {
    struct Node* p = (struct Node*)malloc(sizeof(struct Node));
    free(p);
    free(p); // Double free: triggers SIGABRT
    return 0;
}
"""
        with tempfile.TemporaryDirectory() as td:
            res = CompilerManager.compile(code, "c", td)
            self.assertTrue(res["success"])
            trace = self.run_gdb_extractor(res["bin_path"], td)
            self.assertTrue(trace["isCrash"])
            self.assertEqual(trace["crashSignal"], "SIGABRT")


class TestCrashSignalInterception(BaseAdversarialTest):
    """Adversarial testing of crash signal capture (SIGSEGV, SIGFPE, SIGABRT, wild pointers)."""

    def test_null_pointer_dereference_sigsegv(self):
        """Dereferencing a NULL pointer triggers SIGSEGV with exact line number."""
        code = """#include <stdlib.h>
struct Node { int data; struct Node* next; };
int main() {
    struct Node* ptr = NULL;
    ptr->data = 999;
    return 0;
}
"""
        with tempfile.TemporaryDirectory() as td:
            res = CompilerManager.compile(code, "c", td)
            self.assertTrue(res["success"])
            trace = self.run_gdb_extractor(res["bin_path"], td)
            self.assertTrue(trace["isCrash"])
            self.assertEqual(trace["crashSignal"], "SIGSEGV")
            last_step = trace["steps"][-1]
            self.assertTrue(last_step["isCrash"])
            self.assertEqual(last_step["line"], 5)

    def test_wild_pointer_dereference_sigsegv(self):
        """Dereferencing a non-canonical / unmapped wild pointer triggers SIGSEGV."""
        code = """#include <stdlib.h>
struct Node { int data; struct Node* next; };
int main() {
    struct Node* wild = (struct Node*)0xdeadbeefULL;
    wild->data = 123;
    return 0;
}
"""
        with tempfile.TemporaryDirectory() as td:
            res = CompilerManager.compile(code, "c", td)
            self.assertTrue(res["success"])
            trace = self.run_gdb_extractor(res["bin_path"], td)
            self.assertTrue(trace["isCrash"])
            self.assertEqual(trace["crashSignal"], "SIGSEGV")
            self.assertEqual(trace["steps"][-1]["line"], 5)

    def test_integer_divide_by_zero_sigfpe(self):
        """Integer division by zero triggers SIGFPE with exact line number."""
        code = """#include <stdlib.h>
struct Node { int data; struct Node* next; };
int main() {
    volatile int numerator = 100;
    volatile int zero = 0;
    volatile int result = numerator / zero;
    return 0;
}
"""
        with tempfile.TemporaryDirectory() as td:
            res = CompilerManager.compile(code, "c", td)
            self.assertTrue(res["success"])
            trace = self.run_gdb_extractor(res["bin_path"], td)
            self.assertTrue(trace["isCrash"])
            self.assertEqual(trace["crashSignal"], "SIGFPE")
            self.assertEqual(trace["steps"][-1]["line"], 6)

    def test_integer_modulo_by_zero_sigfpe(self):
        """Integer modulo by zero triggers SIGFPE."""
        code = """#include <stdlib.h>
struct Node { int data; struct Node* next; };
int main() {
    volatile int a = 50;
    volatile int b = 0;
    volatile int rem = a % b;
    return 0;
}
"""
        with tempfile.TemporaryDirectory() as td:
            res = CompilerManager.compile(code, "c", td)
            self.assertTrue(res["success"])
            trace = self.run_gdb_extractor(res["bin_path"], td)
            self.assertTrue(trace["isCrash"])
            self.assertEqual(trace["crashSignal"], "SIGFPE")
            self.assertEqual(trace["steps"][-1]["line"], 6)

    def test_crash_with_allocated_heap_preserved(self):
        """Allocate 2 linked nodes, then trigger a crash on line 12.
        Verify that prior allocations (heap nodes) and stack variables are preserved in crash snapshot.
        """
        code = """#include <stdlib.h>
struct Node { int data; struct Node* next; };
int main() {
    struct Node* head = (struct Node*)malloc(sizeof(struct Node));
    head->data = 10;
    head->next = (struct Node*)malloc(sizeof(struct Node));
    head->next->data = 20;
    head->next->next = NULL;

    // Crash after allocations
    struct Node* bad = NULL;
    bad->data = 999;
    return 0;
}
"""
        with tempfile.TemporaryDirectory() as td:
            res = CompilerManager.compile(code, "c", td)
            self.assertTrue(res["success"])
            trace = self.run_gdb_extractor(res["bin_path"], td)
            self.assertTrue(trace["isCrash"])
            self.assertEqual(trace["crashSignal"], "SIGSEGV")

            crash_step = trace["steps"][-1]
            self.assertTrue(crash_step["isCrash"])
            self.assertEqual(crash_step["line"], 12)
            # The 2 allocated heap nodes must be present in the crash step
            self.assertEqual(len(crash_step["heap"]), 2)
            # 'head' variable must be present in stack
            has_head = any(
                any(c["name"] == "head" for c in f["cells"])
                for f in crash_step["stack"]
            )
            self.assertTrue(has_head)


class TestLiveHttpServerAdversarial(BaseAdversarialTest):
    """End-to-end HTTP POST /api/trace adversarial challenge."""

    server = None
    server_thread = None
    port = None

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.server = socketserver.ThreadingTCPServer(("127.0.0.1", 0), TraceRequestHandler)
        cls.port = cls.server.server_address[1]
        cls.server_thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.server_thread.start()
        time.sleep(0.2)

    @classmethod
    def tearDownClass(cls):
        if cls.server:
            cls.server.shutdown()
            cls.server.server_close()

    def _post_trace(self, payload):
        req = urllib.request.Request(
            f"http://127.0.0.1:{self.port}/api/trace",
            data=json.dumps(payload).encode("utf-8"),
            headers={"Content-Type": "application/json"}
        )
        return urllib.request.urlopen(req)

    def test_http_crash_handling_returns_200_with_crash_step(self):
        """Crash code sent to HTTP API must return 200 OK with steps containing isCrash: true,
        enabling visualizer to render the crash step in the GUI.
        """
        crash_code = """#include <stdlib.h>
struct Node { int data; struct Node* next; };
int main() {
    struct Node* h = (struct Node*)malloc(sizeof(struct Node));
    h->data = 1;
    h->next = NULL;
    struct Node* invalid = NULL;
    invalid->data = 100;
    return 0;
}
"""
        resp = self._post_trace({"code": crash_code, "lang": "c"})
        self.assertEqual(resp.status, 200)
        data = json.loads(resp.read().decode("utf-8"))
        self.assertTrue(data["success"])
        steps = data["steps"]
        self.assertGreater(len(steps), 0)
        last_step = steps[-1]
        self.assertTrue(last_step["isCrash"])
        self.assertEqual(last_step["crashSignal"], "SIGSEGV")

    def test_http_timeout_returns_400(self):
        """Heavy computation or blocking code sent to HTTP API must return HTTP 400 with errorType: 'timeout'."""
        infinite_code = """#include <unistd.h>
int main() { sleep(5); return 0; }"""
        try:
            self._post_trace({"code": infinite_code, "lang": "c"})
            self.fail("Expected HTTP 400 timeout error")
        except urllib.error.HTTPError as e:
            self.assertEqual(e.code, 400)
            data = json.loads(e.read().decode("utf-8"))
            self.assertFalse(data["success"])
            self.assertEqual(data["errorType"], "timeout")
            self.assertIn("timed out", data["message"].lower())


if __name__ == "__main__":
    unittest.main()
