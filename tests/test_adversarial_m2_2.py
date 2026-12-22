"""
tests/test_adversarial_m2_2.py - Adversarial Test Suite for Milestone M2
Empirically stress-tests:
1. Cyclic and circular linked lists (BFS reachability, cycle detection, dock routing).
2. Disconnected orphan nodes and memory leak identification (isLeak, LEAK_REF).
3. Compiler fallback and edge cases (mixed syntax, comments/strings, notes, macros).
4. HTTP server API robustness (malformed JSON, non-object payloads, non-string fields, endpoints, verbs, large payloads).
5. SVG dock routing and multi-pointer stack-to-heap and stack-to-stack aliases.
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
    RUNTIME_C_OBJ,
    RUNTIME_CPP_OBJ,
)
from server.guardrails import classify_language, detect_language_details, parse_compiler_diagnostics


class TestAdversarialM2CircularityAndBFS(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        CompilerManager.ensure_runtime_objects()

    def test_circular_singly_linked_list_single_node(self):
        """Self-cycle (head->next = head): verify BFS terminates without recursion and generates proper dock/alias."""
        code = """#include <stdlib.h>
struct Node {
    int data;
    struct Node* next;
};
int main() {
    struct Node* head = (struct Node*)malloc(sizeof(struct Node));
    head->data = 10;
    head->next = head;
    return 0;
}
"""
        with tempfile.TemporaryDirectory() as td:
            res = CompilerManager.compile(code, "c", td)
            self.assertTrue(res["success"], f"Compilation failed: {res}")
            trace = SandboxExecutor.run_tracer(res["bin_path"], td)
            self.assertTrue(trace["success"], f"Tracing failed: {trace}")
            steps, addr_map = TracePostProcessor.process(trace["raw_steps"])
            self.assertGreater(len(steps), 0)

            last_step = steps[-1]
            self.assertEqual(len(last_step["heap"]), 1)
            block = last_step["heap"][0]
            self.assertFalse(block["isLeak"], "Self-referencing node should be reachable from head")
            self.assertIn("*head", block["aliases"])
            self.assertIn("*(head->next)", block["aliases"])

            # Verify circular next arrow from right dock to left dock
            next_arrows = [a for a in last_step["arrows"] if a["from"] == f"{block['id']}-next"]
            self.assertEqual(len(next_arrows), 1)
            arrow = next_arrows[0]
            self.assertEqual(arrow["to"], block["id"])
            self.assertEqual(arrow["fromDock"], "right")
            self.assertEqual(arrow["toDock"], "left")

    def test_circular_singly_linked_list_multi_node(self):
        """3-node cycle (head -> mid -> tail -> head): verify BFS reaches all nodes and deduces cyclic aliases."""
        code = """#include <stdlib.h>
struct Node {
    int data;
    struct Node* next;
};
int main() {
    struct Node* head = (struct Node*)malloc(sizeof(struct Node));
    struct Node* mid = (struct Node*)malloc(sizeof(struct Node));
    struct Node* tail = (struct Node*)malloc(sizeof(struct Node));
    head->data = 1; head->next = mid;
    mid->data = 2; mid->next = tail;
    tail->data = 3; tail->next = head;
    return 0;
}
"""
        with tempfile.TemporaryDirectory() as td:
            res = CompilerManager.compile(code, "c", td)
            self.assertTrue(res["success"])
            trace = SandboxExecutor.run_tracer(res["bin_path"], td)
            self.assertTrue(trace["success"])
            steps, _ = TracePostProcessor.process(trace["raw_steps"])
            last_step = steps[-1]

            self.assertEqual(len(last_step["heap"]), 3)
            for b in last_step["heap"]:
                self.assertFalse(b["isLeak"])

            b_head = last_step["heap"][0]
            b_mid = last_step["heap"][1]
            b_tail = last_step["heap"][2]

            self.assertIn("*head", b_head["aliases"])
            self.assertIn("*(tail->next)", b_head["aliases"])
            self.assertIn("*mid", b_mid["aliases"])
            self.assertIn("*(head->next)", b_mid["aliases"])
            self.assertIn("*tail", b_tail["aliases"])
            self.assertIn("*(mid->next)", b_tail["aliases"])

            # Verify 6 arrows (3 stack pointers + 3 next links)
            self.assertEqual(len(last_step["arrows"]), 6)

    def test_circular_doubly_linked_list(self):
        """Circular doubly-linked list (A <-> B with both next and prev forming cycles)."""
        code = """#include <stdlib.h>
struct Node {
    struct Node* prev;
    int data;
    struct Node* next;
};
int main() {
    struct Node* a = (struct Node*)malloc(sizeof(struct Node));
    struct Node* b = (struct Node*)malloc(sizeof(struct Node));
    a->data = 1; a->next = b; a->prev = b;
    b->data = 2; b->next = a; b->prev = a;
    return 0;
}
"""
        with tempfile.TemporaryDirectory() as td:
            res = CompilerManager.compile(code, "c", td)
            self.assertTrue(res["success"])
            trace = SandboxExecutor.run_tracer(res["bin_path"], td)
            self.assertTrue(trace["success"])
            steps, _ = TracePostProcessor.process(trace["raw_steps"])
            last_step = steps[-1]

            self.assertEqual(len(last_step["heap"]), 2)
            for b in last_step["heap"]:
                self.assertTrue(b["isDoubly"])
                self.assertFalse(b["isLeak"])

            # Verify arrows: prev arrows dock left->right, next arrows dock right->left
            prev_arrows = [a for a in last_step["arrows"] if a["from"].endswith("-prev")]
            next_arrows = [a for a in last_step["arrows"] if a["from"].endswith("-next")]
            self.assertEqual(len(prev_arrows), 2)
            self.assertEqual(len(next_arrows), 2)
            for pa in prev_arrows:
                self.assertEqual(pa["fromDock"], "left")
                self.assertEqual(pa["toDock"], "right")
            for na in next_arrows:
                self.assertEqual(na["fromDock"], "right")
                self.assertEqual(na["toDock"], "left")


class TestAdversarialM2LeaksAndOrphans(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        CompilerManager.ensure_runtime_objects()

    def test_disconnected_orphan_single_node_leak(self):
        """Single disconnected orphan node: verify isLeak: true, aliases: ['LEAK_REF'], step.isLeak: true."""
        code = """#include <stdlib.h>
struct Node { int data; struct Node* next; };
int main() {
    struct Node* head = (struct Node*)malloc(sizeof(struct Node));
    struct Node* orphan = (struct Node*)malloc(sizeof(struct Node));
    head->data = 10;
    head->next = NULL;
    orphan->data = 99;
    orphan->next = NULL;
    orphan = NULL;
    return 0;
}
"""
        with tempfile.TemporaryDirectory() as td:
            res = CompilerManager.compile(code, "c", td)
            self.assertTrue(res["success"])
            trace = SandboxExecutor.run_tracer(res["bin_path"], td)
            self.assertTrue(trace["success"])
            steps, _ = TracePostProcessor.process(trace["raw_steps"])
            last_step = steps[-1]

            self.assertTrue(last_step["isLeak"], "Step with orphan must have isLeak: True")
            self.assertEqual(len(last_step["heap"]), 2)

            reachable = [b for b in last_step["heap"] if not b["isLeak"]]
            leaks = [b for b in last_step["heap"] if b["isLeak"]]

            self.assertEqual(len(reachable), 1)
            self.assertEqual(len(leaks), 1)
            self.assertEqual(leaks[0]["aliases"], ["LEAK_REF"])

    def test_disconnected_orphan_cycle_leak(self):
        """Cyclic cluster of orphans unreachable from stack."""
        code = """#include <stdlib.h>
struct Node { int data; struct Node* next; };
int main() {
    struct Node* a = (struct Node*)malloc(sizeof(struct Node));
    struct Node* b = (struct Node*)malloc(sizeof(struct Node));
    a->data = 1; b->data = 2;
    a->next = b; b->next = a;
    a = NULL;
    b = NULL;
    return 0;
}
"""
        with tempfile.TemporaryDirectory() as td:
            res = CompilerManager.compile(code, "c", td)
            self.assertTrue(res["success"])
            trace = SandboxExecutor.run_tracer(res["bin_path"], td)
            self.assertTrue(trace["success"])
            steps, _ = TracePostProcessor.process(trace["raw_steps"])
            last_step = steps[-1]

            self.assertTrue(last_step["isLeak"])
            self.assertEqual(len(last_step["heap"]), 2)
            for b in last_step["heap"]:
                self.assertTrue(b["isLeak"])
                self.assertEqual(b["aliases"], ["LEAK_REF"])


class TestAdversarialM2CompilerAndFallback(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        CompilerManager.ensure_runtime_objects()

    def test_c_with_cpp_tokens_in_comments_and_strings(self):
        """C++ keywords in comments and strings must not corrupt C language detection or compilation."""
        code = """#include <stdio.h>
#include <stdlib.h>
struct Node { int data; struct Node* next; };
int main() {
    /* std::cout << nullptr << new int; using namespace std; class Foo {}; */
    char msg[] = "nullptr new delete std::cout <iostream>";
    struct Node* n = (struct Node*)malloc(sizeof(struct Node));
    n->data = 42;
    n->next = NULL;
    free(n);
    return 0;
}
"""
        details = detect_language_details(code)
        self.assertEqual(details["detected"], "c")
        self.assertEqual(details["cpp_score"], 0)

        with tempfile.TemporaryDirectory() as td:
            res = CompilerManager.compile(code, "auto", td)
            self.assertTrue(res["success"])
            self.assertEqual(res["lang"], "c")

    def test_compiler_fallback_cpp_to_c_with_comments(self):
        """User specifies lang='cpp', but code is C with uncasted malloc and comments."""
        code = """#include <stdio.h>
#include <stdlib.h>
struct Node { int data; struct Node* next; };
int main() {
    /* std::cout << nullptr */
    char msg[] = "nullptr new delete";
    struct Node* n = malloc(sizeof(struct Node));
    n->data = 42;
    free(n);
    return 0;
}
"""
        with tempfile.TemporaryDirectory() as td:
            res = CompilerManager.compile(code, "cpp", td)
            self.assertTrue(res["success"])
            self.assertEqual(res["lang"], "c")

    def test_compiler_fallback_c_to_cpp_with_iostream(self):
        """User specifies lang='c', but code has #include <iostream>."""
        code = """#include <iostream>
struct Node { int data; Node* next; };
int main() {
    std::cout << "Hello" << std::endl;
    return 0;
}
"""
        with tempfile.TemporaryDirectory() as td:
            res = CompilerManager.compile(code, "c", td)
            self.assertTrue(res["success"])
            self.assertEqual(res["lang"], "cpp")

    def test_compiler_obscure_multiline_errors_and_notes(self):
        """Multi-line errors with notes: verify parse_compiler_diagnostics extracts both error and note."""
        code = """struct Node { int data; struct Node* next; };
void foo(int a, char* b);
int main() {
    foo(1);
    return 0;
}
"""
        with tempfile.TemporaryDirectory() as td:
            res = CompilerManager.compile(code, "c", td)
            self.assertFalse(res["success"])
            diags = res.get("diagnostics", [])
            self.assertGreaterEqual(len(diags), 2)
            severities = [d["severity"] for d in diags]
            self.assertIn("error", severities)
            self.assertIn("note", severities)

    def test_compiler_macro_expansion_diagnostic(self):
        """Errors within macro expansions must be parsed cleanly."""
        code = """#define BAD_MACRO(x) x+;
struct Node { int data; struct Node* next; };
int main() {
    int y = BAD_MACRO(5);
    return 0;
}
"""
        with tempfile.TemporaryDirectory() as td:
            res = CompilerManager.compile(code, "c", td)
            self.assertFalse(res["success"])
            diags = res.get("diagnostics", [])
            self.assertTrue(any(d["severity"] == "error" for d in diags))
            self.assertTrue(any(d["severity"] == "note" for d in diags))

    def test_compiler_linker_error_handling(self):
        """Linker errors (e.g. undefined symbol) fail cleanly and preserve raw stderr."""
        code = """struct Node { int data; struct Node* next; };
void undefined_function(void);
int main() {
    undefined_function();
    return 0;
}
"""
        with tempfile.TemporaryDirectory() as td:
            res = CompilerManager.compile(code, "c", td)
            self.assertFalse(res["success"])
            self.assertEqual(res["errorType"], "compiler")
            self.assertIn("undefined reference", res["raw"])


class TestAdversarialM2HttpApi(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        class QuietServer(socketserver.TCPServer):
            allow_reuse_address = True
            def handle_error(self, request, client_address):
                pass

        cls.server = QuietServer(("127.0.0.1", 0), TraceRequestHandler)
        cls.port = cls.server.server_address[1]
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()
        time.sleep(0.1)

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()

    def _post(self, path: str, body: bytes, content_type: str = "application/json"):
        req = urllib.request.Request(
            f"http://127.0.0.1:{self.port}{path}",
            data=body,
            headers={"Content-Type": content_type},
            method="POST"
        )
        return urllib.request.urlopen(req)

    def test_http_empty_request_body(self):
        """Empty request body returns HTTP 400 with errorType: 'compiler'."""
        with self.assertRaises(urllib.error.HTTPError) as ctx:
            self._post("/api/trace", b"")
        self.assertEqual(ctx.exception.code, 400)
        resp_data = json.loads(ctx.exception.read().decode())
        self.assertFalse(resp_data["success"])
        self.assertEqual(resp_data["errorType"], "compiler")

    def test_http_malformed_json_syntax(self):
        """Malformed JSON syntax (unclosed string/brace) returns HTTP 400."""
        with self.assertRaises(urllib.error.HTTPError) as ctx:
            self._post("/api/trace", b'{"code": "int main()')
        self.assertEqual(ctx.exception.code, 400)
        resp_data = json.loads(ctx.exception.read().decode())
        self.assertFalse(resp_data["success"])
        self.assertEqual(resp_data["errorType"], "compiler")

    def test_http_large_payload(self):
        """2 MB payload of C code with comments succeeds without timeout or buffer overflow."""
        huge_code = "/* " + ("A" * (2 * 1024 * 1024)) + " */\nint main() { return 0; }"
        payload = json.dumps({"code": huge_code, "lang": "c"}).encode("utf-8")
        resp = self._post("/api/trace", payload)
        self.assertEqual(resp.status, 200)
        data = json.loads(resp.read().decode())
        self.assertTrue(data["success"])

    def test_http_nonexistent_endpoint_and_methods(self):
        """Non-existent endpoints return 404, unsupported methods return 501, OPTIONS returns 204."""
        # Non-existent POST endpoint
        with self.assertRaises(urllib.error.HTTPError) as ctx:
            self._post("/api/nonexistent", b"{}")
        self.assertEqual(ctx.exception.code, 404)

        # Non-existent GET file
        req_get = urllib.request.Request(f"http://127.0.0.1:{self.port}/nonexistent.html", method="GET")
        with self.assertRaises(urllib.error.HTTPError) as ctx:
            urllib.request.urlopen(req_get)
        self.assertEqual(ctx.exception.code, 404)

        # Unsupported method PUT
        req_put = urllib.request.Request(f"http://127.0.0.1:{self.port}/api/trace", data=b"{}", method="PUT")
        with self.assertRaises(urllib.error.HTTPError) as ctx:
            urllib.request.urlopen(req_put)
        self.assertEqual(ctx.exception.code, 501)

        # CORS preflight OPTIONS
        req_options = urllib.request.Request(f"http://127.0.0.1:{self.port}/api/trace", method="OPTIONS")
        with urllib.request.urlopen(req_options) as resp:
            self.assertEqual(resp.status, 204)
            self.assertEqual(resp.headers.get("Access-Control-Allow-Origin"), "*")


class TestAdversarialM2DocksAndAliases(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        CompilerManager.ensure_runtime_objects()

    def test_multi_pointer_stack_dock_distribution(self):
        """4 stack pointers pointing to same block: verify dock allocation (top-left, top, top-right, top-right)."""
        code = """#include <stdlib.h>
struct Node { int data; struct Node* next; };
int main() {
    struct Node* head = (struct Node*)malloc(sizeof(struct Node));
    struct Node* tail = head;
    struct Node* p1 = head;
    struct Node* p2 = head;
    head->data = 10;
    head->next = NULL;
    return 0;
}
"""
        with tempfile.TemporaryDirectory() as td:
            res = CompilerManager.compile(code, "c", td)
            self.assertTrue(res["success"])
            trace = SandboxExecutor.run_tracer(res["bin_path"], td)
            self.assertTrue(trace["success"])
            steps, _ = TracePostProcessor.process(trace["raw_steps"])
            last_step = steps[-1]

            stack_to_heap = [a for a in last_step["arrows"] if a["from"].startswith("c-")]
            self.assertEqual(len(stack_to_heap), 4)
            docks = [a["toDock"] for a in stack_to_heap]
            self.assertIn("top-left", docks)
            self.assertIn("top", docks)
            self.assertIn("top-right", docks)

    def test_stack_pointer_to_pointer_aliases_and_dock(self):
        """Pointer to pointer on stack (headRef -> &head): verify *headRef alias and left->right bezier arrow."""
        code = """#include <stdlib.h>
struct Node { int data; struct Node* next; };
int main() {
    struct Node* head = (struct Node*)malloc(sizeof(struct Node));
    struct Node** headRef = &head;
    head->data = 10;
    head->next = NULL;
    return 0;
}
"""
        with tempfile.TemporaryDirectory() as td:
            res = CompilerManager.compile(code, "c", td)
            self.assertTrue(res["success"])
            trace = SandboxExecutor.run_tracer(res["bin_path"], td)
            self.assertTrue(trace["success"])
            steps, _ = TracePostProcessor.process(trace["raw_steps"])
            last_step = steps[-1]

            head_cell = None
            headref_cell = None
            for f in last_step["stack"]:
                for c in f["cells"]:
                    if c["name"] == "head":
                        head_cell = c
                    elif c["name"] == "headRef":
                        headref_cell = c

            self.assertIsNotNone(head_cell)
            self.assertIsNotNone(headref_cell)
            self.assertIn("*headRef", head_cell["aliases"])

            s2s_arrows = [a for a in last_step["arrows"] if a["from"] == "c-headref"]
            self.assertEqual(len(s2s_arrows), 1)
            arrow = s2s_arrows[0]
            self.assertEqual(arrow["to"], "c-head")
            self.assertEqual(arrow["fromDock"], "left")
            self.assertEqual(arrow["toDock"], "right")
            self.assertEqual(arrow["type"], "bezier-left")


if __name__ == "__main__":
    unittest.main()
