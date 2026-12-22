/**
 * tests/test_adversarial_union_m1_it2.js
 * Empirical Challenger Suite: Struct and Union Guardrail Validation
 * Milestone M1 Iteration 2
 *
 * Empirically challenges:
 * 1. Standalone unions (named, typedef, anonymous, empty)
 * 2. Unions with self-referential pointers (C++, typedef, explicit union keyword)
 * 3. Anonymous and named unions inside classes and structs
 * 4. Unions mixed with structs (global, inside functions, namespaces)
 * 5. Composite structs (by value, typedefs, arrays, nested definitions)
 * 6. Verbatim Spanish error message verification across all rejections
 */

const assert = require('assert');
const g = require('../js/guardrails.js');

const EXPECTED_SPANISH_MSG =
  "El visualizador está optimizado para estructuras autorreferenciales de " +
  "listas enlazadas (un único struct con punteros). Estructuras compuestas " +
  "o anidadas no están soportadas en este escenario pedagógico.";

let passCount = 0;
let failCount = 0;
const failures = [];

function recordTest(testName, fn) {
  try {
    fn();
    passCount++;
    console.log(`  [PASS] ${testName}`);
  } catch (err) {
    failCount++;
    failures.push({ testName, error: err.message });
    console.log(`  [FAIL] ${testName}: ${err.message}`);
  }
}

function verifyRejection(res, testName) {
  assert.strictEqual(res.valid, false, `BYPASS DETECTED in ${testName}: Code was accepted (valid=true)!`);
  assert.strictEqual(res.errorType, 'guardrail', `Expected errorType 'guardrail' in ${testName}, got ${res.errorType}`);
  assert.strictEqual(res.error, EXPECTED_SPANISH_MSG, `Spanish message mismatch in ${testName}`);
  assert.strictEqual(res.error_message, EXPECTED_SPANISH_MSG, `Spanish message mismatch in ${testName}`);
  assert.strictEqual(res.message, EXPECTED_SPANISH_MSG, `Spanish message mismatch in ${testName}`);
}

console.log('=== EXECUTING ADVERSARIAL UNION & STRUCT CHALLENGE SUITE (JS) ===\n');

// 1. Fresh Union Challenge Cases
console.log('1. Fresh Union Challenge Cases:');

recordTest('U1: Standalone named union', () => {
  const code = 'union Number { int i; double d; };\nint main() { return 0; }\n';
  const res = g.validateStructGuardrails(code);
  verifyRejection(res, 'U1: Standalone named union');
});

recordTest('U2: Typedef union without tag', () => {
  const code = 'typedef union { int i; float f; } Value;\nint main() { return 0; }\n';
  const res = g.validateStructGuardrails(code);
  verifyRejection(res, 'U2: Typedef union without tag');
});

recordTest('U3: Typedef union with tag', () => {
  const code = 'typedef union Data { int a; char b; } Data;\nint main() { return 0; }\n';
  const res = g.validateStructGuardrails(code);
  verifyRejection(res, 'U3: Typedef union with tag');
});

recordTest('U4: Union with self-referential pointer in C++', () => {
  const code = 'union Node { int data; Node* next; };\nint main() { return 0; }\n';
  const res = g.validateStructGuardrails(code);
  verifyRejection(res, 'U4: Union with self-referential pointer in C++');
});

recordTest('U5: Union with self-referential pointer via typedef', () => {
  const code = 'typedef union UNode { int data; UNode* next; } UNode;\nint main() { return 0; }\n';
  const res = g.validateStructGuardrails(code);
  verifyRejection(res, 'U5: Union with self-referential pointer via typedef');
});

recordTest('U6: Union with self-referential pointer keyword', () => {
  const code = 'union Node { int data; union Node* next; };\nint main() { return 0; }\n';
  const res = g.validateStructGuardrails(code);
  verifyRejection(res, 'U6: Union with self-referential pointer keyword');
});

recordTest('U7: Anonymous union at global scope', () => {
  const code = 'union { int x; float y; } global_u;\nint main() { return 0; }\n';
  const res = g.validateStructGuardrails(code);
  verifyRejection(res, 'U7: Anonymous union at global scope');
});

recordTest('U8: Anonymous union inside class', () => {
  const code = `
class Node {
public:
    int id;
    union {
        int x;
        float y;
    };
    Node* next;
};
`;
  const res = g.validateStructGuardrails(code);
  verifyRejection(res, 'U8: Anonymous union inside class');
});

recordTest('U9: Anonymous union inside struct', () => {
  const code = `
struct Node {
    int id;
    union {
        int x;
        float y;
    };
    struct Node* next;
};
`;
  const res = g.validateStructGuardrails(code);
  verifyRejection(res, 'U9: Anonymous union inside struct');
});

recordTest('U10: Named union inside struct', () => {
  const code = `
struct Node {
    int id;
    union Inner {
        int x;
        float y;
    } u;
    struct Node* next;
};
`;
  const res = g.validateStructGuardrails(code);
  verifyRejection(res, 'U10: Named union inside struct');
});

recordTest('U11: Union defined alongside struct', () => {
  const code = `
union Meta { int id; float score; };
struct Node {
    int data;
    struct Node* next;
};
`;
  const res = g.validateStructGuardrails(code);
  verifyRejection(res, 'U11: Union defined alongside struct');
});

recordTest('U12: Union inside function with global struct', () => {
  const code = `
struct Node {
    int data;
    struct Node* next;
};
int main() {
    union Local { int a; float b; } u;
    return 0;
}
`;
  const res = g.validateStructGuardrails(code);
  verifyRejection(res, 'U12: Union inside function with global struct');
});

recordTest('U13: Union inside function without struct', () => {
  const code = `
int main() {
    union Local { int a; double b; } u;
    return 0;
}
`;
  const res = g.validateStructGuardrails(code);
  verifyRejection(res, 'U13: Union inside function without struct');
});

recordTest('U14: Standalone empty union', () => {
  const code = 'union Empty {};\nint main() { return 0; }\n';
  const res = g.validateStructGuardrails(code);
  verifyRejection(res, 'U14: Standalone empty union');
});

recordTest('U15: Union with primitive pointers', () => {
  const code = 'union PtrUnion { int* pi; char* pc; };\nint main() { return 0; }\n';
  const res = g.validateStructGuardrails(code);
  verifyRejection(res, 'U15: Union with primitive pointers');
});

recordTest('U16: Union with foreign struct pointer', () => {
  const code = 'struct Node; union U { int a; struct Node* p; };\n';
  const res = g.validateStructGuardrails(code);
  verifyRejection(res, 'U16: Union with foreign struct pointer');
});

recordTest('U17: Union with self array', () => {
  const code = 'union U { int x; union U arr[2]; };\n';
  const res = g.validateStructGuardrails(code);
  verifyRejection(res, 'U17: Union with self array');
});

recordTest('U18: Unclosed union', () => {
  const code = 'union Unclosed { int x;\n';
  const res = g.validateStructGuardrails(code);
  assert.strictEqual(res.valid, false);
  assert.strictEqual(res.errorType, 'syntax');
  assert.ok(res.error_message.includes("falta '}'"));
});

recordTest('U19: Union in namespace', () => {
  const code = 'namespace Test { union U { int a; float b; }; }\n';
  const res = g.validateStructGuardrails(code);
  verifyRejection(res, 'U19: Union in namespace');
});

// 2. Fresh Struct Composition Challenge Cases
console.log('\n2. Fresh Struct Composition Challenge Cases:');

recordTest('S1: Composite struct by value foreign', () => {
  const code = `
struct Point { int x; int y; };
struct Node {
    int data;
    struct Point pt;
    struct Node* next;
};
`;
  const res = g.validateStructGuardrails(code);
  verifyRejection(res, 'S1: Composite struct by value foreign');
});

recordTest('S2: Composite struct by value typedef', () => {
  const code = `
typedef struct Point Point;
struct Node {
    int data;
    Point pt;
    struct Node* next;
};
`;
  const res = g.validateStructGuardrails(code);
  verifyRejection(res, 'S2: Composite struct by value typedef');
});

recordTest('S3: Self-composition by value C', () => {
  const code = `
struct Node {
    int data;
    struct Node next;
};
`;
  const res = g.validateStructGuardrails(code);
  verifyRejection(res, 'S3: Self-composition by value C');
});

recordTest('S4: Self-composition by value C++', () => {
  const code = `
class Node {
public:
    int data;
    Node next;
};
`;
  const res = g.validateStructGuardrails(code);
  verifyRejection(res, 'S4: Self-composition by value C++');
});

recordTest('S5: Self-composition array', () => {
  const code = `
struct Node {
    int data;
    struct Node next[3];
};
`;
  const res = g.validateStructGuardrails(code);
  verifyRejection(res, 'S5: Self-composition array');
});

recordTest('S6: Nested anonymous struct with member name', () => {
  const code = `
struct Node {
    int data;
    struct {
        int a;
        int b;
    } pt;
    struct Node* next;
};
`;
  const res = g.validateStructGuardrails(code);
  verifyRejection(res, 'S6: Nested anonymous struct with member name');
});

recordTest('S7: Nested anonymous struct unnamed', () => {
  const code = `
struct Node {
    int data;
    struct {
        int a;
        int b;
    };
    struct Node* next;
};
`;
  const res = g.validateStructGuardrails(code);
  verifyRejection(res, 'S7: Nested anonymous struct unnamed');
});

recordTest('S8: Foreign struct pointer', () => {
  const code = `
struct Other;
struct Node {
    int data;
    struct Other* p;
    struct Node* next;
};
`;
  const res = g.validateStructGuardrails(code);
  verifyRejection(res, 'S8: Foreign struct pointer');
});

recordTest('S9: Foreign typedef union pointer', () => {
  const code = `
typedef union U Number;
struct Node {
    int data;
    Number* p;
    struct Node* next;
};
`;
  const res = g.validateStructGuardrails(code);
  verifyRejection(res, 'S9: Foreign typedef union pointer');
});

console.log('\n=======================================================');
console.log(`SUMMARY: ${passCount}/${passCount + failCount} passed. Failures: ${failCount}`);
console.log('=======================================================');

if (failCount > 0) {
  console.log('\nFAILURES / VULNERABILITIES:');
  failures.forEach(f => console.log(`  - [${f.testName}]: ${f.error}`));
  process.exit(1);
}
