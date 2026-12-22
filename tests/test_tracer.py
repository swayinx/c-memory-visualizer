"""
tests/test_tracer.py - Test Suite for Memory Tracer Engine
Tests C and C++ runtime interceptors, DWARF reflection, GDB stepping,
resource limits (32MB, 3s CPU), crash trapping, and memory leak detection.
"""

import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import unittest

PROJECT_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, PROJECT_ROOT)

SERVER_DIR = os.path.join(PROJECT_ROOT, "server")
RUNTIME_C_SRC = os.path.join(SERVER_DIR, "tracer_runtime.c")
RUNTIME_CPP_SRC = os.path.join(SERVER_DIR, "tracer_runtime.cpp")
RUNTIME_C_OBJ = os.path.join(SERVER_DIR, "tracer_runtime_c.o")
RUNTIME_CPP_OBJ = os.path.join(SERVER_DIR, "tracer_runtime_cpp.o")
TRACE_EXTRACTOR = os.path.join(SERVER_DIR, "trace_extractor.py")


class TestTracerEngine(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        # Precompile runtime objects if needed
        subprocess.run(
            ["gcc", "-c", "-g", "-O2", "-fPIC", RUNTIME_C_SRC, "-o", RUNTIME_C_OBJ],
            check=True
        )
        subprocess.run(
            ["g++", "-c", "-g", "-O2", "-fPIC", "-std=c++17", RUNTIME_CPP_SRC, "-o", RUNTIME_CPP_OBJ],
            check=True
        )
        cls.has_bwrap = bool(shutil.which("bwrap"))

    def _run_gdb_extractor(self, bin_path, tmp_dir, max_steps=150):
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

        raise RuntimeError(f"Failed to extract trace. rc={res.returncode}\nstdout={res.stdout}\nstderr={res.stderr}")

    def test_c_singly_linked_list_trace(self):
        """Tests C singly-linked list execution, stack variables, and heap block tracking."""
        c_code = """#include <stdlib.h>
struct Node {
    int data;
    struct Node* next;
};
int main() {
    struct Node* head = (struct Node*)malloc(sizeof(struct Node));
    head->data = 10;
    head->next = (struct Node*)malloc(sizeof(struct Node));
    head->next->data = 20;
    head->next->next = NULL;
    free(head->next);
    free(head);
    return 0;
}
"""
        with tempfile.TemporaryDirectory() as td:
            src = os.path.join(td, "main.c")
            app = os.path.join(td, "app")
            with open(src, "w") as f:
                f.write(c_code)

            subprocess.run(
                ["gcc", "-std=c11", "-g", "-O0", src, RUNTIME_C_OBJ,
                 "-Wl,--wrap=malloc", "-Wl,--wrap=free", "-o", app],
                check=True
            )

            trace = self._run_gdb_extractor(app, td)
            self.assertTrue(trace["success"])
            self.assertFalse(trace["isDoubly"])
            self.assertGreater(trace["totalSteps"], 4)

            # Check that at some step we have 2 allocated nodes
            heap_counts = [len(s["heap"]) for s in trace["steps"]]
            self.assertIn(2, heap_counts)

            # Check final step has 0 active blocks (all freed)
            final_step = trace["steps"][-1]
            self.assertEqual(len(final_step["heap"]), 0)

            # Check stack cell extraction
            has_head_var = any(
                any(c["name"] == "head" for f in s["stack"] for c in f["cells"])
                for s in trace["steps"]
            )
            self.assertTrue(has_head_var)

    def test_cpp_doubly_linked_list_trace(self):
        """Tests C++ doubly-linked list execution, operator new/delete interception, and member introspection."""
        cpp_code = """#include <iostream>
struct Node {
    int data;
    Node* prev;
    Node* next;
};
int main() {
    Node* n1 = new Node{100, nullptr, nullptr};
    Node* n2 = new Node{200, n1, nullptr};
    n1->next = n2;
    delete n1;
    delete n2;
    return 0;
}
"""
        with tempfile.TemporaryDirectory() as td:
            src = os.path.join(td, "main.cpp")
            app = os.path.join(td, "app")
            with open(src, "w") as f:
                f.write(cpp_code)

            subprocess.run(
                ["g++", "-std=c++17", "-g", "-O0", src, RUNTIME_C_OBJ, RUNTIME_CPP_OBJ,
                 "-Wl,--wrap=malloc", "-Wl,--wrap=free", "-o", app],
                check=True
            )

            trace = self._run_gdb_extractor(app, td)
            self.assertTrue(trace["success"])
            self.assertTrue(trace["isDoubly"])
            self.assertGreater(trace["totalSteps"], 4)

            # Check that members 'prev', 'data', 'next' were identified
            found_members = False
            for step in trace["steps"]:
                for block in step["heap"]:
                    names = [m["name"] for m in block["members"]]
                    if "prev" in names and "next" in names and "data" in names:
                        found_members = True
                        break
            self.assertTrue(found_members)

    def test_memory_leak_detection(self):
        """Tests that orphaned allocated nodes remain in __visualizer_allocs."""
        c_code = """#include <stdlib.h>
struct Node {
    int data;
    struct Node* next;
};
int main() {
    struct Node* h1 = (struct Node*)malloc(sizeof(struct Node));
    struct Node* h2 = (struct Node*)malloc(sizeof(struct Node));
    h1->data = 1;
    h2->data = 2;
    free(h1);
    // h2 is intentionally not freed (memory leak)
    return 0;
}
"""
        with tempfile.TemporaryDirectory() as td:
            src = os.path.join(td, "main.c")
            app = os.path.join(td, "app")
            with open(src, "w") as f:
                f.write(c_code)

            subprocess.run(
                ["gcc", "-std=c11", "-g", "-O0", src, RUNTIME_C_OBJ,
                 "-Wl,--wrap=malloc", "-Wl,--wrap=free", "-o", app],
                check=True
            )

            trace = self._run_gdb_extractor(app, td)
            self.assertTrue(trace["success"])
            final_step = trace["steps"][-1]
            # Final step must retain the leaked chunk h2
            self.assertEqual(len(final_step["heap"]), 1)

    def test_32mb_memory_limit(self):
        """Tests that RLIMIT_AS (32MB) enforces memory allocation limits."""
        c_code = """#include <stdlib.h>
int main() {
    // Attempt to allocate 40MB (exceeds 32MB RLIMIT_AS)
    void* p = malloc(40 * 1024 * 1024);
    if (p == NULL) {
        return 0; // Limit successfully enforced
    }
    free(p);
    return 1; // Limit failed
}
"""
        with tempfile.TemporaryDirectory() as td:
            src = os.path.join(td, "main.c")
            app = os.path.join(td, "app")
            with open(src, "w") as f:
                f.write(c_code)

            subprocess.run(
                ["gcc", "-std=c11", "-g", "-O0", src, RUNTIME_C_OBJ,
                 "-Wl,--wrap=malloc", "-Wl,--wrap=free", "-o", app],
                check=True
            )

            res = subprocess.run([app])
            self.assertEqual(res.returncode, 0, "malloc(40MB) should return NULL under 32MB limit")

    def test_3s_cpu_limit(self):
        """Tests that RLIMIT_CPU (3s) terminates CPU-bound loops with SIGXCPU."""
        c_code = """int main() {
    volatile unsigned long count = 0;
    while (1) {
        count++;
    }
    return 0;
}
"""
        with tempfile.TemporaryDirectory() as td:
            src = os.path.join(td, "main.c")
            app = os.path.join(td, "app")
            with open(src, "w") as f:
                f.write(c_code)

            subprocess.run(
                ["gcc", "-std=c11", "-g", "-O0", src, RUNTIME_C_OBJ,
                 "-Wl,--wrap=malloc", "-Wl,--wrap=free", "-o", app],
                check=True
            )

            t0 = time.time()
            res = subprocess.run([app], capture_output=True)
            elapsed = time.time() - t0
            # Under RLIMIT_CPU=3s, kernel sends SIGXCPU (code -24 or non-zero) around 3 seconds
            self.assertNotEqual(res.returncode, 0)
            self.assertGreaterEqual(elapsed, 2.5)
            self.assertLessEqual(elapsed, 4.5)

    def test_segfault_crash_trapping(self):
        """Tests that SIGSEGV is caught with line number and memory state intact."""
        crash_code = """#include <stdlib.h>
struct Node {
    int data;
    struct Node* next;
};
int main() {
    struct Node* ptr = NULL;
    ptr->data = 42; // Causes SIGSEGV
    return 0;
}
"""
        with tempfile.TemporaryDirectory() as td:
            src = os.path.join(td, "main.c")
            app = os.path.join(td, "app")
            with open(src, "w") as f:
                f.write(crash_code)

            subprocess.run(
                ["gcc", "-std=c11", "-g", "-O0", src, RUNTIME_C_OBJ,
                 "-Wl,--wrap=malloc", "-Wl,--wrap=free", "-o", app],
                check=True
            )

            trace = self._run_gdb_extractor(app, td)
            self.assertTrue(trace["isCrash"])
            self.assertEqual(trace["crashSignal"], "SIGSEGV")
            last_step = trace["steps"][-1]
            self.assertTrue(last_step["isCrash"])
            self.assertEqual(last_step["line"], 8)

    def test_step_truncation_cap(self):
        """Tests that multi-line infinite loops are truncated at MAX_STEPS."""
        loop_code = """int main() {
    int x = 0;
    while (x < 300) {
        x++;
        int y = x * 2;
    }
    return 0;
}
"""
        with tempfile.TemporaryDirectory() as td:
            src = os.path.join(td, "main.c")
            app = os.path.join(td, "app")
            with open(src, "w") as f:
                f.write(loop_code)

            subprocess.run(
                ["gcc", "-std=c11", "-g", "-O0", src, RUNTIME_C_OBJ,
                 "-Wl,--wrap=malloc", "-Wl,--wrap=free", "-o", app],
                check=True
            )

            trace = self._run_gdb_extractor(app, td, max_steps=50)
            self.assertTrue(trace["isTruncated"])
            self.assertLessEqual(trace["totalSteps"], 50)


if __name__ == "__main__":
    unittest.main()
