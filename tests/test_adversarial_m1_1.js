#!/usr/bin/env node
/**
 * tests/test_adversarial_m1_1.js - Empirical Adversarial Challenge Suite (JS)
 * Milestone M1: Pedagogical Struct Guardrail Validator
 */

const g = require('../js/guardrails.js');

class AdversarialChallengeJS {
  constructor() {
    this.results = [];
    this.bypasses = [];
  }

  record(testId, category, name, passed, isBypass, details) {
    this.results.push({
      id: testId,
      category,
      name,
      passed,
      isBypass,
      details
    });
    if (isBypass) {
      this.bypasses.push({ id: testId, name, details });
    }
    const status = passed ? '[PASS]' : '[FAIL]';
    const bypassTag = isBypass ? ' -> VULNERABILITY/BYPASS' : '';
    console.log(`  ${status} ${testId}: ${name}${bypassTag}`);
    if (!passed) {
      console.log(`         Finding: ${details.finding}`);
    }
  }

  runAll() {
    console.log('=== EXECUTING ADVERSARIAL CHALLENGE TEST SUITE (JS: Struct Guardrails) ===\n');

    // ---------------------------------------------------------
    // Category 1: Union Bypasses
    // ---------------------------------------------------------
    console.log('Category 1: Union Bypasses (Nested Unions, Anonymous Unions, Multiple Unions)');

    // 1.1: Nested anonymous union inside struct Node
    const code_1_1 = `
struct Node {
    int data;
    union {
        int int_val;
        double dbl_val;
    } payload;
    struct Node* next;
};
`;
    const res_1_1 = g.validateStructGuardrails(code_1_1);
    this.record(
      'CHALLENGE-1.1',
      'Union Bypasses',
      'Nested anonymous union inside struct Node',
      !res_1_1.valid,
      res_1_1.valid,
      {
        valid: res_1_1.valid,
        members: res_1_1.members,
        finding: res_1_1.valid ? 'Anonymous union inside struct parsed as primitive and allowed to execute' : 'Rejected'
      }
    );

    // 1.2: Nested named union definition inside struct Node
    const code_1_2 = `
struct Node {
    int data;
    union Payload {
        int i;
        char c;
    } val;
    struct Node* next;
};
`;
    const res_1_2 = g.validateStructGuardrails(code_1_2);
    this.record(
      'CHALLENGE-1.2',
      'Union Bypasses',
      'Nested named union definition inside struct Node',
      !res_1_2.valid,
      res_1_2.valid,
      {
        valid: res_1_2.valid,
        members: res_1_2.members,
        finding: res_1_2.valid ? 'Named union definition inside struct parsed as primitive and allowed' : 'Rejected'
      }
    );

    // 1.4: Multiple union definitions
    const code_1_4 = `
union U1 { int a; double b; };
union U2 { char c; long d; };
int main() { return 0; }
`;
    const res_1_4 = g.validateStructGuardrails(code_1_4);
    this.record(
      'CHALLENGE-1.4',
      'Union Bypasses',
      'Multiple union definitions (bypassing max 1 user struct)',
      !res_1_4.valid,
      res_1_4.valid,
      {
        valid: res_1_4.valid,
        structCount: res_1_4.structCount,
        finding: res_1_4.valid ? 'Multiple unions permitted because findStructDefinitions only matches struct/class' : 'Rejected'
      }
    );

    // 1.5: Union defined alongside valid struct Node
    const code_1_5 = `
union Meta { int id; float score; };
struct Node {
    int data;
    struct Node* next;
};
`;
    const res_1_5 = g.validateStructGuardrails(code_1_5);
    this.record(
      'CHALLENGE-1.5',
      'Union Bypasses',
      'Union defined alongside valid struct Node',
      !res_1_5.valid,
      res_1_5.valid,
      {
        valid: res_1_5.valid,
        structCount: res_1_5.structCount,
        finding: res_1_5.valid ? 'Allows union + struct concurrently without error' : 'Rejected'
      }
    );

    // ---------------------------------------------------------
    // Category 2: Macro Bypasses
    // ---------------------------------------------------------
    console.log('\nCategory 2: Macro Bypasses (#define and Preprocessor Tricks)');

    // 2.1: Macro token concatenation creating struct keyword
    const code_2_1 = `
#define CONCAT(a, b) a ## b
CONCAT(str, uct) Node1 {
    int x;
};
CONCAT(str, uct) Node2 {
    int y;
};
`;
    const res_2_1 = g.validateStructGuardrails(code_2_1);
    this.record(
      'CHALLENGE-2.1',
      'Macro Bypasses',
      'Macro token concatenation CONCAT(str, uct) defining multiple structs',
      !res_2_1.valid,
      res_2_1.valid,
      {
        valid: res_2_1.valid,
        structCount: res_2_1.structCount,
        finding: res_2_1.valid ? "Unexpanded token concatenation evades regex search for 'struct'" : 'Rejected'
      }
    );

    // 2.2: Macro instantiating multiple struct definitions
    const code_2_2 = `
#define MAKE_NODE(T) struct T { int val; struct T* next; };
MAKE_NODE(Node1)
MAKE_NODE(Node2)
`;
    const res_2_2 = g.validateStructGuardrails(code_2_2);
    this.record(
      'CHALLENGE-2.2',
      'Macro Bypasses',
      'Macro instantiating multiple distinct struct definitions (MAKE_NODE)',
      !res_2_2.valid,
      res_2_2.valid,
      {
        valid: res_2_2.valid,
        structCount: res_2_2.structCount,
        finding: res_2_2.valid ? 'Multiple struct instantiations via macro bypass guardrail (evaluates only template struct T)' : 'Rejected'
      }
    );

    // 2.3: Macro hiding composite field by value
    const code_2_3 = `
#define COMPOSITE_FIELD struct Point pt;
struct Node {
    int data;
    COMPOSITE_FIELD
    struct Node* next;
};
`;
    const res_2_3 = g.validateStructGuardrails(code_2_3);
    this.record(
      'CHALLENGE-2.3',
      'Macro Bypasses',
      'Macro hiding composite field by value inside struct Node',
      !res_2_3.valid,
      res_2_3.valid,
      {
        valid: res_2_3.valid,
        finding: !res_2_3.valid ? 'Successfully blocked because COMPOSITE_FIELD is not recognized as primitive' : 'Bypassed'
      }
    );

    // ---------------------------------------------------------
    // Category 3: Obfuscated Comments, Strings, Trigraphs, Line Continuations
    // ---------------------------------------------------------
    console.log('\nCategory 3: Obfuscated Comments, Strings, Trigraphs, Line Continuations');

    // 3.1: Obfuscated block comment containing closing braces and second struct
    const code_3_1 = `
struct Node {
    int data;
    /* } struct Fake { int a; }; */
    struct Node* next;
};
`;
    const res_3_1 = g.validateStructGuardrails(code_3_1);
    this.record(
      'CHALLENGE-3.1',
      'Obfuscation',
      'Block comment with brace and fake struct inside struct Node',
      res_3_1.valid && res_3_1.structCount === 1,
      false,
      {
        valid: res_3_1.valid,
        structCount: res_3_1.structCount,
        finding: 'Sanitization correctly preserved brace depth and ignored comment struct'
      }
    );

    // 3.3: Line continuation splitting struct keyword
    const code_3_3 = "str" + "\\\n" + "uct Node {\n    int data;\n    struct Node* next;\n};\nstr" + "\\\n" + "uct Other {\n    int val;\n};\n";
    const res_3_3 = g.validateStructGuardrails(code_3_3);
    this.record(
      'CHALLENGE-3.3',
      'Obfuscation',
      "Backslash-newline line continuation splitting 'str\\uct' keyword",
      !res_3_3.valid,
      res_3_3.valid,
      {
        valid: res_3_3.valid,
        structCount: res_3_3.structCount,
        finding: res_3_3.valid ? 'Backslash line continuation in keyword evades regex and reports structCount=0' : 'Rejected'
      }
    );

    // ---------------------------------------------------------
    // Category 4: Complex Declarators & Function Pointers
    // ---------------------------------------------------------
    console.log('\nCategory 4: Complex Declarators & Function Pointers');

    // 4.1: Function pointer returning struct Node*
    const code_4_1 = `
struct Node {
    int data;
    struct Node *(*get_next)(int);
    struct Node* next;
};
`;
    const res_4_1 = g.validateStructGuardrails(code_4_1);
    this.record(
      'CHALLENGE-4.1',
      'Complex Declarators',
      'Self-referential function pointer (struct Node *(*get_next)(int))',
      !res_4_1.valid,
      res_4_1.valid,
      {
        valid: res_4_1.valid,
        members: res_4_1.members,
        finding: res_4_1.valid ? 'Function pointer accepted without member name extraction' : 'Rejected'
      }
    );

    // 4.2: Primitive function pointer (void (*callback)(int))
    const code_4_2 = `
struct Node {
    int data;
    void (*callback)(int);
    struct Node* next;
};
`;
    const res_4_2 = g.validateStructGuardrails(code_4_2);
    this.record(
      'CHALLENGE-4.2',
      'Complex Declarators',
      'Primitive function pointer (void (*callback)(int))',
      !res_4_2.valid,
      res_4_2.valid,
      {
        valid: res_4_2.valid,
        members: res_4_2.members,
        finding: res_4_2.valid ? 'Function pointer accepted under primitive rule without member name extraction' : 'Rejected'
      }
    );

    // 4.3: Mixed declarators: pointer and value in same statement
    const code_4_3 = `
struct Node {
    int data;
    struct Node *next, invalid_val;
};
`;
    const res_4_3 = g.validateStructGuardrails(code_4_3);
    this.record(
      'CHALLENGE-4.3',
      'Complex Declarators',
      'Mixed declarators in self-struct statement (*next, invalid_val)',
      !res_4_3.valid,
      res_4_3.valid,
      {
        valid: !res_4_3.valid,
        finding: !res_4_3.valid ? 'Rejected as expected (allPointers check failed)' : 'Bypassed'
      }
    );

    // ---------------------------------------------------------
    // Category 5: Mutually Recursive Structs & Multiple Structs
    // ---------------------------------------------------------
    console.log('\nCategory 5: Mutually Recursive Structs & Multiple Structs');

    // 5.1: Mutually recursive struct definitions
    const code_5_1 = `
struct A {
    int data;
    struct B* b;
};
struct B {
    int data;
    struct A* a;
};
`;
    const res_5_1 = g.validateStructGuardrails(code_5_1);
    this.record(
      'CHALLENGE-5.1',
      'Mutually Recursive Structs',
      'Mutually recursive struct definitions (struct A and struct B)',
      !res_5_1.valid && res_5_1.structCount === 2,
      res_5_1.valid,
      {
        valid: res_5_1.valid,
        structCount: res_5_1.structCount,
        finding: !res_5_1.valid ? 'Correctly detected 2 struct definitions and blocked' : 'Bypassed'
      }
    );

    // 5.2: Mutually recursive forward declaration with single definition
    const code_5_2 = `
struct B;
struct A {
    int data;
    struct B* b;
};
`;
    const res_5_2 = g.validateStructGuardrails(code_5_2);
    this.record(
      'CHALLENGE-5.2',
      'Mutually Recursive Structs',
      'Forward-declared foreign struct pointer (struct B* b inside struct A)',
      !res_5_2.valid,
      res_5_2.valid,
      {
        valid: res_5_2.valid,
        finding: !res_5_2.valid ? 'Correctly rejected as foreign struct pointer' : 'Bypassed'
      }
    );

    // ---------------------------------------------------------
    // Category 6: Verbatim Spanish Error Message & Coordinates
    // ---------------------------------------------------------
    console.log('\nCategory 6: Verbatim Spanish Error Message & Coordinates');

    const test_codes_for_msg = [
      ["Multiple structs", "struct A { int x; }; struct B { int y; };"],
      ["Foreign pointer", "struct Node { int d; struct Other* p; };"],
      ["Nested struct", "struct Node { int d; struct In { int x; } in; };"],
      ["Composite by value", "struct Node { int d; struct Other val; };"],
      ["Self by value", "struct Node { int d; struct Node next; };"],
      ["Non-primitive member", "struct Node { int d; std::string name; };"]
    ];

    let allVerbatim = true;
    for (const [label, c] of test_codes_for_msg) {
      const r = g.validateStructGuardrails(c);
      if (r.valid || r.error !== g.GUARDRAIL_ERROR_ES) {
        allVerbatim = false;
      }
    }

    this.record(
      'CHALLENGE-6.1',
      'Verbatim Spanish Error Message',
      'Verbatim byte-for-byte Spanish error message check across all rejection types',
      allVerbatim,
      false,
      {
        allVerbatim,
        expected: g.GUARDRAIL_ERROR_ES,
        finding: allVerbatim ? 'All rejections return verbatim GUARDRAIL_ERROR_ES without variation' : 'Divergence found'
      }
    );

    console.log('\n=======================================================');
    const total = this.results.length;
    const passedCount = this.results.filter(r => r.passed).length;
    const bypassesCount = this.bypasses.length;
    console.log(`SUMMARY: ${passedCount}/${total} challenge tests passed. Bypasses found: ${bypassesCount}`);
    console.log('=======================================================\n');
    return { results: this.results, bypasses: this.bypasses };
  }
}

const runner = new AdversarialChallengeJS();
const { bypasses } = runner.runAll();
if (bypasses.length > 0) {
  console.log('CRITICAL FINDINGS - IDENTIFIED BYPASSES:');
  for (const b of bypasses) {
    console.log(`  - [${b.id}] ${b.name}: ${b.details.finding}`);
  }
  process.exit(1);
}
process.exit(0);
