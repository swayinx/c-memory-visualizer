#!/usr/bin/env node
/**
 * tests/test_adversarial_m1_2.js - Empirical Adversarial Challenge Suite (JavaScript)
 * Milestone M1: Language Classification Engine & Compiler Diagnostics Parser
 */

const { spawnSync } = require('child_process');
const path = require('path');
const g = require('../js/guardrails.js');

class AdversarialRunnerJS {
  constructor() {
    this.results = [];
  }

  record(testId, name, passed, details) {
    this.results.push({ id: testId, name, passed, details });
    const status = passed ? '[PASS]' : '[FAIL]';
    console.log(`  ${status} ${testId}: ${name}`);
    if (!passed && details && details.finding) {
      console.log(`         Finding: ${details.finding}`);
    }
  }

  runAll() {
    console.log('=== EXECUTING ADVERSARIAL CHALLENGE TEST SUITE (JS - M1_2) ===\n');

    console.log('Category 1: C Programs Confusing Language Classification');

    // 1.1 Bitwise AND
    const cBitwise = `#include <stdio.h>\nint main() {\n  int flags = 0x0F;\n  int mask = 0x01;\n  int res = flags & mask;\n  printf("%d\\n", res);\n  return 0;\n}`;
    const gcc1 = spawnSync('gcc', ['-x', 'c', '-std=c11', '-c', '-', '-o', '/dev/null'], { input: cBitwise });
    const det1 = g.detectLanguage(cBitwise);
    this.record(
      'CHALLENGE_1_1',
      "Bitwise AND in C ('flags & mask') classified as C",
      gcc1.status === 0 && det1.detected === 'c',
      {
        gccStatus: gcc1.status,
        detected: det1.detected,
        hasDecisiveCpp: det1.hasDecisiveCpp,
        reasons: det1.reasons,
        finding: `Classified as '${det1.detected}' because regex matched reference variable rule 'flags & mask' as decisive C++`
      }
    );

    // 1.2 Bitwise AND on struct members
    const cStructBitwise = `#include <stdio.h>\n#include <stdlib.h>\nstruct Node {\n  int data;\n  struct Node* next;\n};\nint main() {\n  struct Node* n = (struct Node*)malloc(sizeof(struct Node));\n  n->data = 15;\n  int mask = 1;\n  if (n->data & mask) printf("odd\\n");\n  free(n);\n  return 0;\n}`;
    const gcc2 = spawnSync('gcc', ['-x', 'c', '-std=c11', '-c', '-', '-o', '/dev/null'], { input: cStructBitwise });
    const det2 = g.detectLanguage(cStructBitwise);
    this.record(
      'CHALLENGE_1_2',
      "Struct member bitwise AND ('data & mask') in C classified as C",
      gcc2.status === 0 && det2.detected === 'c',
      {
        gccStatus: gcc2.status,
        detected: det2.detected,
        hasDecisiveCpp: det2.hasDecisiveCpp,
        reasons: det2.reasons,
        finding: `Classified as '${det2.detected}' due to member bitwise AND`
      }
    );

    // 1.3 Typedef named 'class' in C
    const cTypedefClass = `#include <stdio.h>\ntypedef int class;\nint main() {\n  class my_var = 10;\n  printf("%d\\n", my_var);\n  return 0;\n}`;
    const gcc3 = spawnSync('gcc', ['-x', 'c', '-std=c11', '-c', '-', '-o', '/dev/null'], { input: cTypedefClass });
    const det3 = g.detectLanguage(cTypedefClass);
    this.record(
      'CHALLENGE_1_3',
      "Typedef identifier named 'class' in C classified as C",
      gcc3.status === 0 && det3.detected === 'c',
      {
        gccStatus: gcc3.status,
        detected: det3.detected,
        reasons: det3.reasons,
        finding: `Valid C11 code using identifier 'class' misclassified as '${det3.detected}'`
      }
    );

    // 1.4 Comparison with template <
    const cTemplateCmp = `#include <stdio.h>\nint main() {\n  int template = 3;\n  int max_val = 10;\n  if (template < max_val) printf("ok\\n");\n  return 0;\n}`;
    const gcc4 = spawnSync('gcc', ['-x', 'c', '-std=c11', '-c', '-', '-o', '/dev/null'], { input: cTemplateCmp });
    const det4 = g.detectLanguage(cTemplateCmp);
    this.record(
      'CHALLENGE_1_4',
      "Comparison with variable named 'template' ('template < max_val') in C",
      gcc4.status === 0 && det4.detected === 'c',
      {
        gccStatus: gcc4.status,
        detected: det4.detected,
        reasons: det4.reasons,
        finding: `Valid C11 comparison 'template < max_val' matched as template declaration and classified as '${det4.detected}'`
      }
    );

    // 1.5 Function named new in C
    const cFuncNew = `#include <stdio.h>\nint new(int x) { return x + 1; }\nint main() {\n  printf("%d\\n", new(5));\n  return 0;\n}`;
    const gcc5 = spawnSync('gcc', ['-x', 'c', '-std=c11', '-c', '-', '-o', '/dev/null'], { input: cFuncNew });
    const det5 = g.detectLanguage(cFuncNew);
    this.record(
      'CHALLENGE_1_5',
      "Function named 'new' ('int new(int x)') in C classified as C",
      gcc5.status === 0 && det5.detected === 'c',
      {
        gccStatus: gcc5.status,
        detected: det5.detected,
        reasons: det5.reasons,
        finding: `Function named 'new' matched as operator 'new' and classified as '${det5.detected}'`
      }
    );

    // 1.6 Comment with line continuation splice
    const cCommentSplice = `// comment with line continuation \\\nnullptr\n#include <stdio.h>\nint main() { return 0; }`;
    const gcc6 = spawnSync('gcc', ['-x', 'c', '-std=c11', '-c', '-', '-o', '/dev/null'], { input: cCommentSplice });
    const det6 = g.detectLanguage(cCommentSplice);
    this.record(
      'CHALLENGE_1_6',
      "Comment line-continuation splice hiding 'nullptr' in C",
      gcc6.status === 0 && det6.detected === 'c',
      {
        gccStatus: gcc6.status,
        detected: det6.detected,
        reasons: det6.reasons,
        finding: "Sanitizer stopped line comment on \\n without checking for trailing backslash line continuation"
      }
    );

    // 1.7 C string literal with C++ keywords
    const cStrKeywords = `#include <stdio.h>\nint main() {\n  const char* s = "class Foo { public: using namespace std; auto x = new Node; delete x; nullptr; };";\n  printf("%s\\n", s);\n  return 0;\n}`;
    const det7 = g.detectLanguage(cStrKeywords);
    this.record(
      'CHALLENGE_1_7',
      "C string literal containing C++ keywords classified as C",
      det7.detected === 'c',
      { detected: det7.detected, reasons: det7.reasons }
    );

    // 1.8 C block comment with C++ keywords
    const cBlockComment = `/*\n * C++ snippet:\n * std::cout << nullptr << std::endl;\n * template<typename T> class Stack {};\n */\n#include <stdio.h>\nint main() { return 0; }`;
    const det8 = g.detectLanguage(cBlockComment);
    this.record(
      'CHALLENGE_1_8',
      "C block comment containing C++ keywords classified as C",
      det8.detected === 'c',
      { detected: det8.detected, reasons: det8.reasons }
    );

    console.log('\nCategory 2: C++ Programs Disguised as C');

    // 2.1 C++ bare tag pointer
    const cppBareTag = `#include <stdio.h>\n#include <stdlib.h>\nstruct Node {\n  int data;\n  Node* next;\n};\nint main() {\n  Node* n = (Node*)malloc(sizeof(Node));\n  n->data = 10;\n  n->next = NULL;\n  free(n);\n  return 0;\n}`;
    const gpp1 = spawnSync('g++', ['-x', 'c++', '-std=c++17', '-c', '-', '-o', '/dev/null'], { input: cppBareTag });
    const detCpp1 = g.detectLanguage(cppBareTag);
    this.record(
      'CHALLENGE_2_1',
      "C++ struct bare tag pointer ('Node* next') without typedef",
      gpp1.status === 0 && detCpp1.detected === 'cpp',
      {
        gppStatus: gpp1.status,
        detected: detCpp1.detected,
        cScore: detCpp1.cScore,
        cppScore: detCpp1.cppScore,
        finding: `Classified as '${detCpp1.detected}' because it used stdio/malloc/free, but GCC fails to compile bare tag 'Node*'`
      }
    );

    // 2.2 C++ member method with C stdio
    const cppMethod = `#include <stdio.h>\n#include <stdlib.h>\nstruct Node {\n  int data;\n  struct Node* next;\n  void print() { printf("%d\\n", data); }\n};\nint main() {\n  struct Node* n = (struct Node*)malloc(sizeof(struct Node));\n  n->data = 1;\n  n->next = NULL;\n  n->print();\n  free(n);\n  return 0;\n}`;
    const gpp2 = spawnSync('g++', ['-x', 'c++', '-std=c++17', '-c', '-', '-o', '/dev/null'], { input: cppMethod });
    const detCpp2 = g.detectLanguage(cppMethod);
    this.record(
      'CHALLENGE_2_2',
      "C++ struct with member method using C stdio",
      gpp2.status === 0 && detCpp2.detected === 'cpp',
      {
        gppStatus: gpp2.status,
        detected: detCpp2.detected,
        finding: `Valid C++ struct method classified as '${detCpp2.detected}' due to C stdio markers; GCC fails on member function`
      }
    );

    // 2.3 C++ bool/true/false without <stdbool.h>
    const cppBool = `#include <stdio.h>\nbool is_valid(int x) { return x > 0 ? true : false; }\nint main() {\n  if (is_valid(5)) printf("valid\\n");\n  return 0;\n}`;
    const gpp3 = spawnSync('g++', ['-x', 'c++', '-std=c++17', '-c', '-', '-o', '/dev/null'], { input: cppBool });
    const detCpp3 = g.detectLanguage(cppBool);
    this.record(
      'CHALLENGE_2_3',
      "C++ bool/true/false without <stdbool.h>",
      gpp3.status === 0 && detCpp3.detected === 'cpp',
      {
        gppStatus: gpp3.status,
        detected: detCpp3.detected,
        finding: `C++ built-in bool/true/false classified as '${detCpp3.detected}', GCC fails with unknown type name 'bool'`
      }
    );

    // 2.4 C++ function overloading with C stdio
    const cppOverload = `#include <stdio.h>\nvoid log_val(int x) { printf("int: %d\\n", x); }\nvoid log_val(double x) { printf("float: %f\\n", x); }\nint main() {\n  log_val(42);\n  log_val(3.14);\n  return 0;\n}`;
    const gpp4 = spawnSync('g++', ['-x', 'c++', '-std=c++17', '-c', '-', '-o', '/dev/null'], { input: cppOverload });
    const detCpp4 = g.detectLanguage(cppOverload);
    this.record(
      'CHALLENGE_2_4',
      "C++ function overloading with C stdio",
      gpp4.status === 0 && detCpp4.detected === 'cpp',
      {
        gppStatus: gpp4.status,
        detected: detCpp4.detected,
        finding: `Overloaded functions classified as '${detCpp4.detected}', GCC fails with conflicting types`
      }
    );

    // 2.5 C++ raw string literal with odd quotes
    const cppRawStr = `#include <iostream>\nint main() {\n  const char* s = R"(He said "Hello)";\n  struct Bad1 { struct Other b; };\n  return 0;\n}`;
    const cleanRaw = g.sanitizeCodePreservingOffsets(cppRawStr);
    const rawPassed = cleanRaw.includes('struct Bad1');
    this.record(
      'CHALLENGE_2_5',
      "C++ raw string literal with odd quotes sanitization",
      rawPassed,
      {
        cleanSnippet: cleanRaw,
        finding: 'Sanitizer toggles inString on unescaped quote inside raw string literal, blanking out subsequent code and bypassing guardrails'
      }
    );

    // 2.6 Malloc alongside new confidence
    const cppMallocNew = `#include <stdio.h>\n#include <stdlib.h>\nstruct Node { int data; struct Node* next; };\nint main() {\n  struct Node* a = (struct Node*)malloc(sizeof(struct Node));\n  struct Node* b = new Node;\n  return 0;\n}`;
    const detCpp6 = g.detectLanguage(cppMallocNew);
    const passed2_6 = detCpp6.detected === 'cpp' && detCpp6.confidence >= 0.5;
    this.record(
      'CHALLENGE_2_6',
      "C++ code using malloc alongside new (confidence assessment)",
      passed2_6,
      {
        detected: detCpp6.detected,
        confidence: detCpp6.confidence,
        finding: `Confidence was ${detCpp6.confidence} (< 0.50) despite decisive C++ 'new' keyword`
      }
    );

    console.log('\nCategory 3: Compiler Diagnostics Parser Stress Tests');

    // 3.1 Real GCC compilation error
    const gccErrCode = `#include <stdio.h>\nint main() {\n  int a = 10\n  int b = 20;\n  return 0;\n}`;
    const gccErrProc = spawnSync('gcc', ['-x', 'c', '-std=c11', '-c', '-', '-o', '/dev/null'], { input: gccErrCode });
    const diags1 = g.parseCompilerDiagnostics(gccErrProc.stderr.toString());
    this.record(
      'CHALLENGE_3_1',
      "Real GCC compilation error (missing semicolon line 3/4)",
      diags1.length > 0 && diags1[0].line === 4 && diags1[0].severity === 'error',
      { count: diags1.length, first: diags1[0] }
    );

    // 3.2 Real G++ member error
    const gppErrCode = `#include <vector>\nint main() {\n  std::vector<int> v;\n  v.nonexistent_method_xyz();\n  return 0;\n}`;
    const gppErrProc = spawnSync('g++', ['-x', 'c++', '-std=c++17', '-c', '-', '-o', '/dev/null'], { input: gppErrCode });
    const diags2 = g.parseCompilerDiagnostics(gppErrProc.stderr.toString());
    this.record(
      'CHALLENGE_3_2',
      "Real G++ member/template compilation error",
      diags2.length > 0 && diags2.some(d => d.severity === 'error' && d.text.includes('nonexistent_method_xyz')),
      { count: diags2.length, first: diags2[0] }
    );

    // 3.3 Fatal error normalization
    const gppFatalCode = `#include <nonexistent_xyz_123.hpp>\nint main() { return 0; }`;
    const gppFatalProc = spawnSync('g++', ['-x', 'c++', '-std=c++17', '-c', '-', '-o', '/dev/null'], { input: gppFatalCode });
    const diags3 = g.parseCompilerDiagnostics(gppFatalProc.stderr.toString());
    this.record(
      'CHALLENGE_3_3',
      "Fatal error normalization ('fatal error' -> 'error')",
      diags3.length > 0 && diags3[0].severity === 'error',
      { count: diags3.length, severity: diags3[0] ? diags3[0].severity : null }
    );

    // 3.4 Filepath containing '+'
    const sampleStderrPlus = "/tmp/c++_build_dir/test.cpp:14:8: error: expected ';' before '}' token";
    const diagsPlus = g.parseCompilerDiagnostics(sampleStderrPlus);
    this.record(
      'CHALLENGE_3_4',
      "Compiler diagnostic filepath containing '+' character (/tmp/c++_build_dir/)",
      diagsPlus.length === 1 && diagsPlus[0].line === 14 && diagsPlus[0].column === 8,
      {
        count: diagsPlus.length,
        finding: "Regex [\\w\\./\\-]+ failed to match '+' in filepath, resulting in 0 parsed diagnostics"
      }
    );

    // 3.5 Filepath containing spaces
    const sampleStderrSpace = "/home/chris/My Projects/main.c:10:5: error: undeclared identifier 'x'";
    const diagsSpace = g.parseCompilerDiagnostics(sampleStderrSpace);
    this.record(
      'CHALLENGE_3_5',
      "Compiler diagnostic filepath containing spaces (/home/chris/My Projects/)",
      diagsSpace.length === 1 && diagsSpace[0].line === 10 && diagsSpace[0].column === 5,
      {
        count: diagsSpace.length,
        finding: "Regex failed to match filepaths with spaces, resulting in 0 parsed diagnostics"
      }
    );

    // 3.6 ANSI colored stderr diagnostics
    const ansiErrCode = "int main() { int x = 5 return 0; }\n";
    const gccAnsiProc = spawnSync('gcc', ['-x', 'c', '-std=c11', '-fdiagnostics-color=always', '-c', '-', '-o', '/dev/null'], { input: ansiErrCode });
    const diagsAnsi = g.parseCompilerDiagnostics(gccAnsiProc.stderr.toString());
    this.record(
      'CHALLENGE_3_6',
      "Compiler stderr with ANSI escape color codes",
      diagsAnsi.length > 0,
      {
        count: diagsAnsi.length,
        finding: "Regex failed completely when ANSI escape codes are present in stderr (-fdiagnostics-color=always)"
      }
    );

    // 3.7 Diagnostic without column
    const sampleStderrNoCol = "main.c:25: error: conflicting types for 'foo'";
    const diagsNoCol = g.parseCompilerDiagnostics(sampleStderrNoCol);
    this.record(
      'CHALLENGE_3_7',
      "Diagnostic without column number (defaults column to 1)",
      diagsNoCol.length === 1 && diagsNoCol[0].line === 25 && diagsNoCol[0].column === 1,
      { count: diagsNoCol.length, first: diagsNoCol[0] }
    );

    // 3.8 Empty, null, garbage inputs
    const dEmpty = g.parseCompilerDiagnostics("");
    const dNull = g.parseCompilerDiagnostics(null);
    const dGarbage = g.parseCompilerDiagnostics("make: *** [all] Error 2\nCompilation finished.");
    this.record(
      'CHALLENGE_3_8',
      "Graceful handling of empty, null, and garbage inputs",
      dEmpty.length === 0 && dNull.length === 0 && dGarbage.length === 0,
      { emptyLen: dEmpty.length, nullLen: dNull.length, garbageLen: dGarbage.length }
    );

    const passedCount = this.results.filter(r => r.passed).length;
    const totalCount = this.results.length;
    const failedCount = totalCount - passedCount;
    console.log('\n' + '='.repeat(60));
    console.log(`ADVERSARIAL SUITE SUMMARY (JS): ${passedCount}/${totalCount} PASSED, ${failedCount} FAILURES.`);
    console.log('='.repeat(60));
  }
}

const runner = new AdversarialRunnerJS();
runner.runAll();
