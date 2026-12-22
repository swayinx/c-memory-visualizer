/**
 * Comprehensive Unit Test Suite for js/guardrails.js
 * MemoryVisualizer - Milestone M1 (Guardrail & Language Engine)
 *
 * Usage:
 *   node tests/test_guardrails.js
 */

const assert = require('assert');
const path = require('path');
const guardrails = require('../js/guardrails.js');

let totalTests = 0;
let passedTests = 0;
let failedTests = 0;

function test(name, fn) {
  totalTests++;
  try {
    fn();
    passedTests++;
    console.log(`  [PASS] ${name}`);
  } catch (err) {
    failedTests++;
    console.error(`  [FAIL] ${name}: ${err.message}`);
  }
}

const EXPECTED_SPANISH_MSG =
  "El visualizador está optimizado para estructuras autorreferenciales de listas enlazadas (un único struct con punteros). Estructuras compuestas o anidadas no están soportadas en este escenario pedagógico.";

console.log("=== EXECUTING TEST SUITE: tests/test_guardrails.js ===\n");

// --- Group 1: Constants & Exports ---
console.log("1. Module Exports & Constants:");
test("GUARDRAIL_ERROR_ES constant matches verbatim requirement", () => {
  assert.strictEqual(guardrails.GUARDRAIL_ERROR_ES, EXPECTED_SPANISH_MSG);
});

test("Public API functions are exposed", () => {
  assert.strictEqual(typeof guardrails.validateStructGuardrails, 'function');
  assert.strictEqual(typeof guardrails.validateGuardrails, 'function');
  assert.strictEqual(typeof guardrails.detectLanguage, 'function');
  assert.strictEqual(typeof guardrails.classifyLanguage, 'function');
  assert.strictEqual(typeof guardrails.parseCompilerDiagnostics, 'function');
  assert.strictEqual(typeof guardrails.sanitizeCodePreservingOffsets, 'function');
  assert.strictEqual(typeof guardrails.getLineAndCol, 'function');
});

// --- Group 2: Valid Linked List Structs ---
console.log("\n2. Valid Struct Scenarios:");
test("Valid C Singly-Linked List", () => {
  const code = `
#include <stdio.h>
#include <stdlib.h>

struct Node {
    int data;
    struct Node* next;
};

int main() {
    struct Node* head = malloc(sizeof(struct Node));
    head->data = 10;
    head->next = NULL;
    return 0;
}
`;
  const res = guardrails.validateStructGuardrails(code);
  assert.strictEqual(res.valid, true);
  assert.strictEqual(res.structCount, 1);
  assert.strictEqual(res.structName, "Node");
  assert.strictEqual(res.members.length, 2);
  assert.strictEqual(res.members[0].name, "data");
  assert.strictEqual(res.members[0].type, "primitive");
  assert.strictEqual(res.members[1].name, "next");
  assert.strictEqual(res.members[1].type, "self_pointer");
});

test("Valid C Doubly-Linked List with separate lines", () => {
  const code = `
struct Node {
    struct Node* prev;
    int data;
    struct Node* next;
};
`;
  const res = guardrails.validateStructGuardrails(code);
  assert.strictEqual(res.valid, true);
  assert.strictEqual(res.structCount, 1);
  assert.strictEqual(res.members.length, 3);
  assert.strictEqual(res.members[0].name, "prev");
  assert.strictEqual(res.members[0].type, "self_pointer");
  assert.strictEqual(res.members[1].name, "data");
  assert.strictEqual(res.members[1].type, "primitive");
  assert.strictEqual(res.members[2].name, "next");
  assert.strictEqual(res.members[2].type, "self_pointer");
});

test("Valid C Doubly-Linked List with multiple pointer declarators", () => {
  const code = `
struct DNode {
    int value;
    struct DNode *prev, *next;
};
`;
  const res = guardrails.validateStructGuardrails(code);
  assert.strictEqual(res.valid, true);
  assert.strictEqual(res.members.length, 3);
  const names = res.members.map(m => m.name);
  assert.ok(names.includes("value"));
  assert.ok(names.includes("prev"));
  assert.ok(names.includes("next"));
});

test("Valid C Typedef Struct with alias", () => {
  const code = `
typedef struct Node {
    int data;
    struct Node* next;
} Node;
`;
  const res = guardrails.validateStructGuardrails(code);
  assert.strictEqual(res.valid, true);
  assert.strictEqual(res.structCount, 1);
  assert.strictEqual(res.structName, "Node");
  assert.strictEqual(res.members.length, 2);
});

test("Valid C++ struct with Node* pointers and constructor", () => {
  const code = `
#include <iostream>
struct Node {
    int data;
    Node* next;
    Node* prev;
    Node(int val) : data(val), next(nullptr), prev(nullptr) {}
};
`;
  const res = guardrails.validateStructGuardrails(code);
  assert.strictEqual(res.valid, true);
  assert.strictEqual(res.structCount, 1);
  assert.strictEqual(res.structName, "Node");
  assert.strictEqual(res.members.length, 3);
});

test("Valid C++ class with access specifier and destructor", () => {
  const code = `
class Node {
public:
    int val;
    Node* next;
    ~Node() {}
};
`;
  const res = guardrails.validateStructGuardrails(code);
  assert.strictEqual(res.valid, true);
  assert.strictEqual(res.structCount, 1);
  assert.strictEqual(res.structName, "Node");
  assert.strictEqual(res.members.length, 2);
});

test("Allow 0 structs (only primitives in main)", () => {
  const code = `
#include <stdio.h>
int main() {
    int a = 1;
    int b = 2;
    int c = a + b;
    return 0;
}
`;
  const res = guardrails.validateStructGuardrails(code);
  assert.strictEqual(res.valid, true);
  assert.strictEqual(res.structCount, 0);
  assert.strictEqual(res.members.length, 0);
});

test("Allow forward declaration before definition", () => {
  const code = `
struct Node;

struct Node {
    int data;
    struct Node* next;
};
`;
  const res = guardrails.validateStructGuardrails(code);
  assert.strictEqual(res.valid, true);
  assert.strictEqual(res.structCount, 1);
  assert.strictEqual(res.structName, "Node");
});

test("Allow helper functions returning or receiving struct pointers", () => {
  const code = `
#include <stdlib.h>
struct Node {
    int data;
    struct Node* next;
};

struct Node* createNode(int val) {
    struct Node* n = malloc(sizeof(struct Node));
    n->data = val;
    n->next = NULL;
    return n;
}

void printList(struct Node* head) {
    struct Node* curr = head;
    while (curr) {
        curr = curr->next;
    }
}
`;
  const res = guardrails.validateStructGuardrails(code);
  assert.strictEqual(res.valid, true);
  assert.strictEqual(res.structCount, 1);
});

test("Valid struct with bitfield members", () => {
  const code = `
struct Node {
    unsigned int is_head : 1;
    unsigned int flags : 7;
    int data;
    struct Node* next;
};
`;
  const res = guardrails.validateStructGuardrails(code);
  assert.strictEqual(res.valid, true);
  const names = res.members.map(m => m.name);
  assert.ok(names.includes("is_head"));
  assert.ok(names.includes("flags"));
  assert.ok(names.includes("data"));
  assert.ok(names.includes("next"));
});

// --- Group 3: Rejection Scenarios & Pedagogical Guardrails ---
console.log("\n3. Guardrail Rejection Scenarios (Pedagogical Scope):");
test("Reject: Multiple structs (Node and Other) -> reported line and column", () => {
  const code = `
struct Node {
    int data;
    struct Node* next;
};

struct Other {
    int x;
};
`;
  const res = guardrails.validateStructGuardrails(code);
  assert.strictEqual(res.valid, false);
  assert.strictEqual(res.errorType, "guardrail");
  assert.strictEqual(res.error, EXPECTED_SPANISH_MSG);
  assert.strictEqual(res.message, EXPECTED_SPANISH_MSG);
  assert.strictEqual(res.line, 7);
  assert.strictEqual(res.column, 1);
  assert.strictEqual(res.diagnostics.length, 1);
  assert.strictEqual(res.diagnostics[0].line, 7);
  assert.strictEqual(res.diagnostics[0].severity, "error");
});

test("Reject: Nested struct definition inside Node", () => {
  const code = `
struct Node {
    int data;
    struct Inner {
        int val;
    } inner;
    struct Node* next;
};
`;
  const res = guardrails.validateStructGuardrails(code);
  assert.strictEqual(res.valid, false);
  assert.strictEqual(res.errorType, "guardrail");
  assert.strictEqual(res.error, EXPECTED_SPANISH_MSG);
  assert.strictEqual(res.line, 4);
  assert.strictEqual(res.column, 5);
});

test("Reject: Anonymous nested struct inside Node", () => {
  const code = `
struct Node {
    int data;
    struct {
        int a;
    } anon;
    struct Node* next;
};
`;
  const res = guardrails.validateStructGuardrails(code);
  assert.strictEqual(res.valid, false);
  assert.strictEqual(res.errorType, "guardrail");
  assert.strictEqual(res.error, EXPECTED_SPANISH_MSG);
  assert.strictEqual(res.line, 4);
  assert.strictEqual(res.column, 5);
});

test("Reject: Composite struct by value (struct Point pt)", () => {
  const code = `
struct Node {
    int data;
    struct Point pt;
    struct Node* next;
};
`;
  const res = guardrails.validateStructGuardrails(code);
  assert.strictEqual(res.valid, false);
  assert.strictEqual(res.error, EXPECTED_SPANISH_MSG);
  assert.strictEqual(res.line, 4);
  assert.strictEqual(res.column, 5);
});

test("Reject: Foreign struct pointer (struct Other* p)", () => {
  const code = `
struct Node {
    int data;
    struct Other* p;
    struct Node* next;
};
`;
  const res = guardrails.validateStructGuardrails(code);
  assert.strictEqual(res.valid, false);
  assert.strictEqual(res.error, EXPECTED_SPANISH_MSG);
  assert.strictEqual(res.line, 4);
  assert.strictEqual(res.column, 5);
});

test("Reject: Self-composition by value (struct Node next; without pointer)", () => {
  const code = `
struct Node {
    int data;
    struct Node next;
};
`;
  const res = guardrails.validateStructGuardrails(code);
  assert.strictEqual(res.valid, false);
  assert.strictEqual(res.error, EXPECTED_SPANISH_MSG);
  assert.strictEqual(res.line, 4);
  assert.strictEqual(res.column, 5);
});

test("Reject: Unrecognized non-primitive member (Point pt;)", () => {
  const code = `
struct Node {
    int data;
    Point pt;
    Node* next;
};
`;
  const res = guardrails.validateStructGuardrails(code);
  assert.strictEqual(res.valid, false);
  assert.strictEqual(res.error, EXPECTED_SPANISH_MSG);
  assert.strictEqual(res.line, 4);
  assert.strictEqual(res.column, 5);
});

test("Reject: Unclosed struct syntax error (missing '}')", () => {
  const code = `
struct Node {
    int data;
    struct Node* next;
`;
  const res = guardrails.validateStructGuardrails(code);
  assert.strictEqual(res.valid, false);
  assert.strictEqual(res.errorType, "syntax");
  assert.ok(res.error.includes("falta '}'"));
});

test("Reject: Nested union definition inside Node", () => {
  const code = `
struct Node {
    int data;
    union {
        int int_val;
        double dbl_val;
    } payload;
    struct Node* next;
};
`;
  const res = guardrails.validateStructGuardrails(code);
  assert.strictEqual(res.valid, false);
  assert.strictEqual(res.error, EXPECTED_SPANISH_MSG);
  assert.strictEqual(res.line, 4);
  assert.strictEqual(res.column, 5);
});

test("Reject: Multiple union definitions", () => {
  const code = `
union U1 { int a; double b; };
union U2 { char c; long d; };
`;
  const res = guardrails.validateStructGuardrails(code);
  assert.strictEqual(res.valid, false);
  assert.strictEqual(res.error, EXPECTED_SPANISH_MSG);
  assert.strictEqual(res.structCount, 2);
});

test("Reject: Union and struct defined together", () => {
  const code = `
union U1 { int a; double b; };
struct Node {
    int val;
    struct Node* next;
};
`;
  const res = guardrails.validateStructGuardrails(code);
  assert.strictEqual(res.valid, false);
  assert.strictEqual(res.error, EXPECTED_SPANISH_MSG);
  assert.strictEqual(res.structCount, 2);
});

test("Reject: Standalone union definition", () => {
  const code = "union Value { int i; double d; };\nint main() { return 0; }";
  const res = guardrails.validateStructGuardrails(code);
  assert.strictEqual(res.valid, false);
  assert.strictEqual(res.error, EXPECTED_SPANISH_MSG);
  assert.strictEqual(res.structCount, 1);
});

// --- Group 4: Sanitization & Offset Preservation ---
console.log("\n4. Sanitization & Position Mapping Edge Cases:");
test("Sanitization ignores structs in comments and strings", () => {
  const code = `
#include <stdio.h>
/* struct FakeComment { int x; }; */
// struct FakeLine { int y; };
int main() {
    char* str = "struct FakeString { int z; };";
    return 0;
}
`;
  const res = guardrails.validateStructGuardrails(code);
  assert.strictEqual(res.valid, true);
  assert.strictEqual(res.structCount, 0);
});

test("Sanitization preserves exact string length and newlines", () => {
  const code = "/* comment */\nint x = 5;\n// line\nchar* s = \"hello\";";
  const clean = guardrails.sanitizeCodePreservingOffsets(code);
  assert.strictEqual(clean.length, code.length);
  assert.strictEqual(clean.split('\n').length, code.split('\n').length);
});

test("URL inside string does not break line comments", () => {
  const code = `
#include <stdio.h>
int main() {
    printf("http://example.com/api?val=1\\n");
    return 0;
}
`;
  const clean = guardrails.sanitizeCodePreservingOffsets(code);
  assert.strictEqual(clean.length, code.length);
  const lang = guardrails.detectLanguage(code);
  assert.strictEqual(lang.detected, "c");
});

test("CRLF line endings reporting accurate line numbers", () => {
  const code = "struct A {\r\n    int x;\r\n};\r\nstruct B {\r\n    int y;\r\n};\r\n";
  const res = guardrails.validateStructGuardrails(code);
  assert.strictEqual(res.valid, false);
  assert.strictEqual(res.line, 4);
});

test("Sanitization handles raw string literals", () => {
  const code = `#include <iostream>
int main() {
    const char* s = R"(He said "Hello)";
    return 0;
}`;
  const clean = guardrails.sanitizeCodePreservingOffsets(code);
  assert.strictEqual(clean.length, code.length);
  assert.strictEqual(clean.includes("Hello"), false);
  assert.strictEqual(clean.includes("int main()"), true);
});

test("Sanitization preserves newlines in line continuation", () => {
  const code = "char* s = \"line 1\\\nline 2\";\nint x = 1;";
  const clean = guardrails.sanitizeCodePreservingOffsets(code);
  assert.strictEqual(clean.length, code.length);
  assert.strictEqual(clean.split('\n').length, code.split('\n').length);
});

// --- Group 5: Language Detection & Classification ---
console.log("\n5. Language Classification (C vs C++):");
test("Classify C code with stdio, malloc, NULL", () => {
  const code = `
#include <stdio.h>
#include <stdlib.h>
int main() {
    int* p = (int*)malloc(sizeof(int));
    *p = 42;
    printf("%d\\n", *p);
    free(p);
    return 0;
}
`;
  const res = guardrails.detectLanguage(code);
  assert.strictEqual(res.detected, "c");
  assert.strictEqual(guardrails.classifyLanguage(code), "c");
  assert.strictEqual(res.hasDecisiveCpp, false);
  assert.ok(res.cScore > 0);
});

test("Classify C++ code with iostream, nullptr, new, delete", () => {
  const code = `
#include <iostream>
struct Node { int d; Node* next; };
int main() {
    Node* n = new Node();
    n->next = nullptr;
    std::cout << "Hello" << std::endl;
    delete n;
    return 0;
}
`;
  const res = guardrails.detectLanguage(code);
  assert.strictEqual(res.detected, "cpp");
  assert.strictEqual(guardrails.classifyLanguage(code), "cpp");
  assert.strictEqual(res.hasDecisiveCpp, true);
});

test("Classify C++ code with using namespace std", () => {
  const code = `
#include <iostream>
using namespace std;
int main() {
    cout << "test" << endl;
    return 0;
}
`;
  assert.strictEqual(guardrails.classifyLanguage(code), "cpp");
});

test("Classify C++ code with class and access specifier", () => {
  const code = `
class Node {
public:
    int data;
    Node* next;
};
`;
  assert.strictEqual(guardrails.classifyLanguage(code), "cpp");
});

test("Classify C++ code with reference parameter Node*&", () => {
  const code = `
struct Node { int data; Node* next; };
void push(Node*& head, int val) {
    head = nullptr;
}
`;
  assert.strictEqual(guardrails.classifyLanguage(code), "cpp");
});

test("Classify C++ code with <cstdio> header", () => {
  const code = `
#include <cstdio>
int main() { return 0; }
`;
  assert.strictEqual(guardrails.classifyLanguage(code), "cpp");
});

test("Classify C code with C++ keywords in comments/strings", () => {
  const code = `
#include <stdio.h>
// nullptr new delete class <iostream>
int main() {
    printf("template <class T> using namespace std;\\n");
    return 0;
}
`;
  assert.strictEqual(guardrails.classifyLanguage(code), "c");
});

test("Classify neutral code as C default", () => {
  const code = `
int main() {
    int a = 10;
    int b = 20;
    return a + b;
}
`;
  assert.strictEqual(guardrails.classifyLanguage(code), "c");
});

test("Classify C code with bitwise AND expressions", () => {
  const code1 = "int main() { int flags = 5; int mask = 1; int res = flags & mask; return res; }";
  assert.strictEqual(guardrails.classifyLanguage(code1), "c");
  const code2 = "struct Node { int data; struct Node* next; }; int check(struct Node* n) { return n->data & 1; }";
  assert.strictEqual(guardrails.classifyLanguage(code2), "c");
});

test("Classify C++ raw string literal", () => {
  const code = '#include <stdio.h>\nint main() { const char* s = R"(hello world)"; printf("%s\\n", s); return 0; }';
  assert.strictEqual(guardrails.classifyLanguage(code), "cpp");
});

test("Classify C pointer comparison with address-of ('p > &limit')", () => {
  const code = '#include <stdio.h>\nint main() { int* p = NULL; int limit = 0; if (p > &limit) return 1; return 0; }';
  assert.strictEqual(guardrails.classifyLanguage(code), "c");
});

test("Classify C variable named 'string' in bitwise AND ('string & mask')", () => {
  const code = '#include <stdio.h>\nint main() { int string = 42; int mask = 1; int res = string & mask; return res; }';
  assert.strictEqual(guardrails.classifyLanguage(code), "c");
});

// --- Group 6: Compiler Diagnostic Parsing ---
console.log("\n6. Compiler Diagnostic Parsing:");
test("Parse standard GCC/G++ stderr errors and warnings", () => {
  const stderr = `
main.c:5:12: error: expected ';' before 'return'
main.c:8:5: warning: unused variable 'temp' [-Wunused-variable]
<stdin>:12:1: fatal error: cstdio: No such file or directory
`;
  const diags = guardrails.parseCompilerDiagnostics(stderr);
  assert.strictEqual(diags.length, 3);

  assert.strictEqual(diags[0].line, 5);
  assert.strictEqual(diags[0].column, 12);
  assert.strictEqual(diags[0].severity, "error");
  assert.ok(diags[0].text.includes("expected ';'"));

  assert.strictEqual(diags[1].line, 8);
  assert.strictEqual(diags[1].column, 5);
  assert.strictEqual(diags[1].severity, "warning");
  assert.ok(diags[1].text.includes("unused variable"));

  assert.strictEqual(diags[2].line, 12);
  assert.strictEqual(diags[2].column, 1);
  assert.strictEqual(diags[2].severity, "error"); // normalized fatal error
  assert.ok(diags[2].text.includes("No such file or directory"));
});

test("Parse diagnostics with empty or null stderr returns empty array", () => {
  assert.deepStrictEqual(guardrails.parseCompilerDiagnostics(""), []);
  assert.deepStrictEqual(guardrails.parseCompilerDiagnostics(null), []);
});

test("Parse compiler diagnostics with ANSI escape color codes", () => {
  const stderr = "\x1b[01m\x1b[K<stdin>:1:24:\x1b[m\x1b[K \x1b[01;31m\x1b[Kerror: \x1b[m\x1b[Kexpected ';' before 'return'\n";
  const diags = guardrails.parseCompilerDiagnostics(stderr);
  assert.strictEqual(diags.length, 1);
  assert.strictEqual(diags[0].line, 1);
  assert.strictEqual(diags[0].column, 24);
  assert.strictEqual(diags[0].severity, "error");
  assert.ok(diags[0].text.includes("expected ';'"));
});

test("Parse compiler diagnostics with special paths (plus and spaces)", () => {
  const stderr = `
/tmp/c++_build_dir/test.cpp:14:8: error: expected ';'
/home/chris/My Projects/main.c:10:5: error: undeclared identifier
`;
  const diags = guardrails.parseCompilerDiagnostics(stderr);
  assert.strictEqual(diags.length, 2);
  assert.strictEqual(diags[0].line, 14);
  assert.strictEqual(diags[0].column, 8);
  assert.strictEqual(diags[1].line, 10);
  assert.strictEqual(diags[1].column, 5);
});

console.log("\n=======================================================");
console.log(`SUMMARY: ${passedTests}/${totalTests} tests passed (${failedTests} failures).`);
console.log("=======================================================\n");

if (failedTests > 0) {
  process.exit(1);
}
