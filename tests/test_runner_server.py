"""
tests/test_runner_server.py - Test Suite for Runner Server, Sandboxing & Post-Processor
Tests compiler management, cross-language fallback, BFS graph reachability,
alias deduction, SVG arrow routing, canonical addrMap, and live HTTP API endpoints.
"""

import json
import os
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
    PROJECT_ROOT,
    RUNTIME_C_OBJ,
    RUNTIME_CPP_OBJ,
)
from server.guardrails import GUARDRAIL_ERROR_ES, validate_guardrails


class TestCompilerManagerAndFallback(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        CompilerManager.ensure_runtime_objects()

    def test_c_compilation_success(self):
        c_code = """#include <stdlib.h>
struct Node { int data; struct Node* next; };
int main() {
    struct Node* n = (struct Node*)malloc(sizeof(struct Node));
    free(n);
    return 0;
}
"""
        with tempfile.TemporaryDirectory() as td:
            res = CompilerManager.compile(c_code, "c", td)
            self.assertTrue(res["success"])
            self.assertEqual(res["lang"], "c")
            self.assertTrue(os.path.exists(res["bin_path"]))

    def test_cpp_compilation_success(self):
        cpp_code = """struct Node { int data; Node* next; };
int main() {
    Node* n = new Node{42, nullptr};
    delete n;
    return 0;
}
"""
        with tempfile.TemporaryDirectory() as td:
            res = CompilerManager.compile(cpp_code, "cpp", td)
            self.assertTrue(res["success"])
            self.assertEqual(res["lang"], "cpp")
            self.assertTrue(os.path.exists(res["bin_path"]))

    def test_fallback_cpp_to_c(self):
        """User requests cpp, but code uses C malloc without cast (void* conversion error)."""
        c_with_malloc = """#include <stdlib.h>
struct Node { int data; struct Node* next; };
int main() {
    struct Node* n = malloc(sizeof(struct Node));
    n->data = 100;
    free(n);
    return 0;
}
"""
        with tempfile.TemporaryDirectory() as td:
            res = CompilerManager.compile(c_with_malloc, "cpp", td)
            self.assertTrue(res["success"])
            self.assertEqual(res["lang"], "c")

    def test_fallback_c_to_cpp(self):
        """User requests c, but code uses C++ new / nullptr."""
        cpp_code = """struct Node { int data; Node* next; };
int main() {
    Node* n = new Node{1, nullptr};
    delete n;
    return 0;
}
"""
        with tempfile.TemporaryDirectory() as td:
            res = CompilerManager.compile(cpp_code, "c", td)
            self.assertTrue(res["success"])
            self.assertEqual(res["lang"], "cpp")

    def test_compilation_syntax_error(self):
        bad_code = "int main() { return undefined_var; }"
        with tempfile.TemporaryDirectory() as td:
            res = CompilerManager.compile(bad_code, "c", td)
            self.assertFalse(res["success"])
            self.assertEqual(res["errorType"], "compiler")
            self.assertGreater(len(res["diagnostics"]), 0)


class TestTracePostProcessor(unittest.TestCase):
    def test_alias_and_arrow_deduction(self):
        """Tests Stack-to-Stack, Stack-to-Heap, Heap-to-Heap arrows and alias deduction."""
        raw_steps = [
            {
                "line": 10,
                "callSite": None,
                "stack": [
                    {
                        "frame": "main()",
                        "cells": [
                            {"name": "head", "addr": "0x7ffd10", "val": "0x55a000", "bytes": 8, "isPtr": True},
                            {"name": "headRef", "addr": "0x7ffd18", "val": "0x7ffd10", "bytes": 8, "isPtr": True}
                        ]
                    }
                ],
                "heap": [
                    {
                        "addr": "0x55a000",
                        "size": "16 B",
                        "isDoubly": False,
                        "members": [
                            {"name": "data", "offset": 0, "value": "10", "isPtr": False},
                            {"name": "next", "offset": 8, "value": "0x55a010", "isPtr": True}
                        ]
                    },
                    {
                        "addr": "0x55a010",
                        "size": "16 B",
                        "isDoubly": False,
                        "members": [
                            {"name": "data", "offset": 0, "value": "20", "isPtr": False},
                            {"name": "next", "offset": 8, "value": "0x0", "isPtr": True}
                        ]
                    }
                ]
            }
        ]

        steps, addr_map = TracePostProcessor.process(raw_steps)
        self.assertEqual(len(steps), 1)
        step = steps[0]

        # 1. Stack-to-Stack alias propagation (head has alias *headRef)
        head_cell = next(c for c in step["stack"][0]["cells"] if c["name"] == "head")
        self.assertIn("*headRef", head_cell["aliases"])

        # 2. Heap block aliases
        b1 = step["heap"][0]
        b2 = step["heap"][1]
        self.assertIn("*head", b1["aliases"])
        self.assertIn("*(head->next)", b2["aliases"])

        # 3. Member access expressions
        b1_data = next(m for m in b1["members"] if m["name"] == "data")
        self.assertIn("head->data", b1_data["aliases"])

        # 4. Arrow routing
        arrow_types = [a["type"] for a in step["arrows"]]
        self.assertIn("bezier-left", arrow_types)       # Stack-to-Stack (headRef -> head)
        self.assertIn("bezier-down", arrow_types)       # Stack-to-Heap (head -> b1)
        self.assertIn("bezier-horizontal", arrow_types) # Heap-to-Heap (b1 -> b2)

        # 5. Canonical addrMap
        self.assertIn("0x7ffd10", addr_map)
        self.assertTrue(addr_map["0x7ffd10"]["segmented"].startswith("S"))
        self.assertIn("0x55a000", addr_map)
        self.assertTrue(addr_map["0x55a000"]["segmented"].startswith("H"))

    def test_memory_leak_marking(self):
        """Tests that unreachable heap blocks are flagged with isLeak and LEAK_REF."""
        raw_steps = [
            {
                "line": 15,
                "stack": [
                    {
                        "frame": "main()",
                        "cells": [
                            {"name": "head", "addr": "0x7ffd10", "val": "0x55a000", "bytes": 8, "isPtr": True}
                        ]
                    }
                ],
                "heap": [
                    {
                        "addr": "0x55a000",
                        "size": "16 B",
                        "members": [
                            {"name": "data", "offset": 0, "value": "1", "isPtr": False},
                            {"name": "next", "offset": 8, "value": "0x0", "isPtr": True}
                        ]
                    },
                    {
                        # Unreachable block (orphaned)
                        "addr": "0x55a099",
                        "size": "16 B",
                        "members": [
                            {"name": "data", "offset": 0, "value": "99", "isPtr": False},
                            {"name": "next", "offset": 8, "value": "0x0", "isPtr": True}
                        ]
                    }
                ]
            }
        ]

        steps, _ = TracePostProcessor.process(raw_steps)
        self.assertTrue(steps[0]["isLeak"])
        b_orphan = steps[0]["heap"][1]
        self.assertTrue(b_orphan["isLeak"])
        self.assertEqual(b_orphan["aliases"], ["LEAK_REF"])


class TestLiveHttpServer(unittest.TestCase):
    server = None
    server_thread = None
    port = None

    @classmethod
    def setUpClass(cls):
        # Bind to ephemeral port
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

    def test_post_trace_valid_c(self):
        c_code = """#include <stdlib.h>
struct Node { int data; struct Node* next; };
int main() {
    struct Node* h = (struct Node*)malloc(sizeof(struct Node));
    h->data = 5;
    h->next = NULL;
    free(h);
    return 0;
}
"""
        resp = self._post_trace({"code": c_code, "lang": "c"})
        self.assertEqual(resp.status, 200)
        data = json.loads(resp.read().decode("utf-8"))
        self.assertTrue(data["success"])
        self.assertEqual(data["lang"], "c")
        self.assertGreater(len(data["steps"]), 0)
        self.assertIn("addrMap", data)

    def test_post_trace_valid_cpp(self):
        cpp_code = """struct Node { int data; Node* next; };
int main() {
    Node* n = new Node{10, nullptr};
    delete n;
    return 0;
}
"""
        resp = self._post_trace({"code": cpp_code, "lang": "cpp"})
        self.assertEqual(resp.status, 200)
        data = json.loads(resp.read().decode("utf-8"))
        self.assertTrue(data["success"])
        self.assertEqual(data["lang"], "cpp")
        self.assertGreater(len(data["steps"]), 0)

    def test_post_trace_guardrail_rejection(self):
        multi_struct_code = """struct A { int x; };
struct B { int y; };
int main() { return 0; }
"""
        try:
            self._post_trace({"code": multi_struct_code, "lang": "c"})
            self.fail("Expected HTTP 400 for guardrail rejection")
        except urllib.error.HTTPError as e:
            self.assertEqual(e.code, 400)
            data = json.loads(e.read().decode("utf-8"))
            self.assertFalse(data["success"])
            self.assertEqual(data["errorType"], "guardrail")
            self.assertEqual(data["message"], GUARDRAIL_ERROR_ES)

    def test_post_trace_compiler_error(self):
        syntax_err_code = """struct Node { int data; struct Node* next; };
int main() {
    struct Node* n = invalid_syntax;
    return 0;
}
"""
        try:
            self._post_trace({"code": syntax_err_code, "lang": "c"})
            self.fail("Expected HTTP 400 for compiler error")
        except urllib.error.HTTPError as e:
            self.assertEqual(e.code, 400)
            data = json.loads(e.read().decode("utf-8"))
            self.assertFalse(data["success"])
            self.assertEqual(data["errorType"], "compiler")
            self.assertGreater(len(data["diagnostics"]), 0)

    def test_options_cors(self):
        req = urllib.request.Request(
            f"http://127.0.0.1:{self.port}/api/trace",
            method="OPTIONS"
        )
        resp = urllib.request.urlopen(req)
        self.assertEqual(resp.status, 204)
        self.assertEqual(resp.headers.get("Access-Control-Allow-Origin"), "*")

    def test_get_static_file(self):
        resp = urllib.request.urlopen(f"http://127.0.0.1:{self.port}/index.html")
        self.assertEqual(resp.status, 200)
        content = resp.read().decode("utf-8")
        self.assertIn("<html", content.lower())


if __name__ == "__main__":
    unittest.main()
