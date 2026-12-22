#!/usr/bin/env node
/**
 * tests/test_adversarial_fresh_m1_2.js - Fresh Empirical Adversarial Challenge Suite (JavaScript)
 * Milestone M1 Iteration 2: Language Classification, Raw Strings, Line Continuations & Diagnostics
 *
 * Constructed by Challenger 2 to stress-test:
 * 1. Raw string literals with complex delimiters and embedded code
 * 2. Complex bitwise operations in C (a & b & c, pointer casts with &, bitfields)
 * 3. Real compiler stderr with ANSI colors, notes, and warnings
 */

const { spawnSync } = require('child_process');
const path = require('path');
const g = require('../js/guardrails.js');

class FreshAdversarialRunnerJS {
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
    console.log('=== EXECUTING FRESH ADVERSARIAL CHALLENGE TEST SUITE (JS - M1_2) ===\n');

    // ---------------------------------------------------------
    // Category A: Raw String Literals with Complex Delimiters & Embedded Code
    // ---------------------------------------------------------
    console.log('Category A: Raw String Literals with Complex Delimiters & Embedded Code');

    // FRESH_RAW_1: Valid C++ raw string literal with C stdio
    const cppRawStdio = `#include <stdio.h>\nint main() {\n    const char* s = R"(hello world)";\n    printf("%s\\n", s);\n    return 0;\n}`;
    const gcc1 = spawnSync('gcc', ['-x', 'c', '-std=c11', '-c', '-', '-o', '/dev/null'], { input: cppRawStdio });
    const gpp1 = spawnSync('g++', ['-x', 'c++', '-std=c++17', '-c', '-', '-o', '/dev/null'], { input: cppRawStdio });
    const det1 = g.detectLanguage(cppRawStdio);
    const passedRaw1 = (gcc1.status !== 0) && (gpp1.status === 0) && (det1.detected === 'cpp');
    this.record(
      'FRESH_RAW_1',
      'C++ raw string literal with C stdio classified as C++',
      passedRaw1,
      {
        gccStatus: gcc1.status,
        gppStatus: gpp1.status,
        detected: det1.detected,
        confidence: det1.confidence,
        reasons: det1.reasons,
        finding: `C++ program with raw string R"(...)" misclassified as '${det1.detected}' because sanitizer stripped raw string before classification; GCC rejects raw strings with exit code ${gcc1.status}`
      }
    );

    // FRESH_RAW_2: 16-character maximal standard delimiter with embedded composite struct
    const raw16Delim = `#include <iostream>\nint main() {\n    const char* s = R"1234567890123456(\n    struct BadComposite {\n        struct Inner b;\n    };\n    class SecondClass {};\n    )1234567890123456";\n    struct GoodNode {\n        int data;\n        struct GoodNode* next;\n    };\n    return 0;\n}`;
    const gpp2 = spawnSync('g++', ['-x', 'c++', '-std=c++17', '-c', '-', '-o', '/dev/null'], { input: raw16Delim });
    const clean16 = g.sanitizeCodePreservingOffsets(raw16Delim);
    const val16 = g.validateStructGuardrails(raw16Delim);
    const passedRaw2 = (
      gpp2.status === 0 &&
      !clean16.includes('BadComposite') &&
      !clean16.includes('SecondClass') &&
      clean16.includes('GoodNode') &&
      val16.valid &&
      val16.structName === 'GoodNode'
    );
    this.record(
      'FRESH_RAW_2',
      '16-char max delimiter raw string isolates embedded composite structs',
      passedRaw2,
      {
        gppStatus: gpp2.status,
        valid: val16.valid,
        structName: val16.structName,
        finding: '16-char delimiter failed to isolate embedded composite struct'
      }
    );

    // FRESH_RAW_3: Raw string with custom punctuation delimiter and internal quotes
    const rawPunctDelim = `#include <iostream>\nint main() {\n    const char* s = R"===#!*===(\n    He said: "Hello)" and )==" and even )===#!*==\n    struct Hidden { int x; };\n    )===#!*===";\n    struct RealNode { int val; struct RealNode* next; };\n    return 0;\n}`;
    const gpp3 = spawnSync('g++', ['-x', 'c++', '-std=c++17', '-c', '-', '-o', '/dev/null'], { input: rawPunctDelim });
    const cleanPunct = g.sanitizeCodePreservingOffsets(rawPunctDelim);
    const valPunct = g.validateStructGuardrails(rawPunctDelim);
    const passedRaw3 = (
      gpp3.status === 0 &&
      !cleanPunct.includes('Hidden') &&
      cleanPunct.includes('RealNode') &&
      valPunct.valid &&
      valPunct.structName === 'RealNode'
    );
    this.record(
      'FRESH_RAW_3',
      'Punctuation delimiter R"===#!*===(...)===#!*===" with internal partial sequences',
      passedRaw3,
      {
        gppStatus: gpp3.status,
        valid: valPunct.valid,
        structName: valPunct.structName,
        finding: 'Failed to handle punctuation delimiter with embedded partial closing sequences'
      }
    );

    // FRESH_RAW_4: Multiple prefixed raw string literals and line offset accuracy
    const rawPrefixesCode = `const char* a = u8R"delim(hello)delim";\nconst wchar_t* b = LR"(world)";\nconst char16_t* c = uR"(\nline 4\nline 5\n)";\nstruct BadAtLine8 {\n    struct Foreign f;\n};\n`;
    const valPrefix = g.validateStructGuardrails(rawPrefixesCode);
    const passedRaw4 = !valPrefix.valid && (valPrefix.line === 8 || valPrefix.line === 9);
    this.record(
      'FRESH_RAW_4',
      'Multiple prefixed raw strings (u8R, LR, uR) with exact line reporting',
      passedRaw4,
      {
        valid: valPrefix.valid,
        line: valPrefix.line,
        column: valPrefix.column,
        finding: `Line number corrupted after multiline raw string; reported line ${valPrefix.line}`
      }
    );

    // FRESH_RAW_5: Interplay between comments and raw string literals
    const rawCommentInterplay = `#include <iostream>\n/* R"( In comment struct Fake1 { int a; }; )" */\nconst char* s = R"(\n    /* In raw string */\n    // In raw string\n    struct Fake2 { int b; };\n)";\nstruct RealNode {\n    int data;\n    struct RealNode* next;\n};\nint main() { return 0; }\n`;
    const cleanInterplay = g.sanitizeCodePreservingOffsets(rawCommentInterplay);
    const valInterplay = g.validateStructGuardrails(rawCommentInterplay);
    const passedRaw5 = (
      !cleanInterplay.includes('Fake1') &&
      !cleanInterplay.includes('Fake2') &&
      cleanInterplay.includes('RealNode') &&
      valInterplay.valid &&
      valInterplay.structName === 'RealNode'
    );
    this.record(
      'FRESH_RAW_5',
      'Comment and raw string mutual nesting isolation',
      passedRaw5,
      {
        valid: valInterplay.valid,
        structName: valInterplay.structName,
        finding: 'Comment/raw-string interplay allowed fake struct definition to leak'
      }
    );

    // ---------------------------------------------------------
    // Category B: Complex Bitwise Operations, Casts & Bitfields in C
    // ---------------------------------------------------------
    console.log('\nCategory B: Complex Bitwise Operations, Casts & Bitfields in C');

    // FRESH_BITWISE_1: Chained bitwise AND in C
    const cChainedBitwise = `#include <stdio.h>\nint main() {\n    unsigned int a = 0xAA, b = 0x55, c = 0xFF, d = 0x0F;\n    unsigned int res = a & b & c & d;\n    printf("%u\\n", res);\n    return 0;\n}`;
    const gccChained = spawnSync('gcc', ['-x', 'c', '-std=c11', '-c', '-', '-o', '/dev/null'], { input: cChainedBitwise });
    const detChained = g.detectLanguage(cChainedBitwise);
    const passedBitwise1 = (gccChained.status === 0) && (detChained.detected === 'c');
    this.record(
      'FRESH_BITWISE_1',
      "Chained bitwise AND ('a & b & c & d') in C classified as C",
      passedBitwise1,
      {
        gccStatus: gccChained.status,
        detected: detChained.detected,
        reasons: detChained.reasons,
        finding: `Chained bitwise AND misclassified as '${detChained.detected}'`
      }
    );

    // FRESH_BITWISE_2: Pointer comparison with address-of ('p > &limit')
    const cPtrCmp = `#include <stdio.h>\nint main() {\n    int buf[10];\n    int* p = &buf[5];\n    int limit = 0;\n    if (p > &limit) {\n        printf("greater\\n");\n    }\n    return 0;\n}`;
    const gccPtrCmp = spawnSync('gcc', ['-x', 'c', '-std=c11', '-c', '-', '-o', '/dev/null'], { input: cPtrCmp });
    const detPtrCmp = g.detectLanguage(cPtrCmp);
    const passedBitwise2 = (gccPtrCmp.status === 0) && (detPtrCmp.detected === 'c');
    this.record(
      'FRESH_BITWISE_2',
      "Pointer greater-than comparison with address-of ('p > &limit') in C",
      passedBitwise2,
      {
        gccStatus: gccPtrCmp.status,
        detected: detPtrCmp.detected,
        hasDecisiveCpp: detPtrCmp.hasDecisiveCpp,
        reasons: detPtrCmp.reasons,
        finding: `Valid C pointer comparison 'p > &limit' matched C++ reference regex rule containing '>' and was classified as '${detPtrCmp.detected}'`
      }
    );

    // FRESH_BITWISE_3: Variable named 'string' in bitwise AND in C
    const cVarString = `#include <stdio.h>\nint main() {\n    int string = 42;\n    int mask = 1;\n    int res = string & mask;\n    printf("%d\\n", res);\n    return 0;\n}`;
    const gccVarString = spawnSync('gcc', ['-x', 'c', '-std=c11', '-c', '-', '-o', '/dev/null'], { input: cVarString });
    const detVarString = g.detectLanguage(cVarString);
    const passedBitwise3 = (gccVarString.status === 0) && (detVarString.detected === 'c');
    this.record(
      'FRESH_BITWISE_3',
      "Variable named 'string' in bitwise AND ('string & mask') in C",
      passedBitwise3,
      {
        gccStatus: gccVarString.status,
        detected: detVarString.detected,
        hasDecisiveCpp: detVarString.hasDecisiveCpp,
        reasons: detVarString.reasons,
        finding: `Valid C variable 'string' matched C++ reference rule 'Type&' as decisive C++ and was classified as '${detVarString.detected}'`
      }
    );

    // FRESH_BITWISE_4: Pointer casts with '&' and type punning in C
    const cTypePunning = `#include <stdio.h>\n#include <stdint.h>\nint main() {\n    float f = 3.14f;\n    int i = *(int*)&f;\n    uintptr_t u = ((uintptr_t)&f & (uintptr_t)&i) & 0xFF;\n    printf("%d %lu\\n", i, u);\n    return 0;\n}`;
    const gccPunning = spawnSync('gcc', ['-x', 'c', '-std=c11', '-c', '-', '-o', '/dev/null'], { input: cTypePunning });
    const detPunning = g.detectLanguage(cTypePunning);
    const passedBitwise4 = (gccPunning.status === 0) && (detPunning.detected === 'c');
    this.record(
      'FRESH_BITWISE_4',
      "Pointer casts with '&' and address bitwise masking in C",
      passedBitwise4,
      {
        gccStatus: gccPunning.status,
        detected: detPunning.detected,
        reasons: detPunning.reasons,
        finding: `Type-punning and address masking misclassified as '${detPunning.detected}'`
      }
    );

    // FRESH_BITWISE_5: Struct with bitfield members in linked list
    const cBitfieldStruct = `#include <stdio.h>\n#include <stdlib.h>\nstruct Node {\n    unsigned int is_head : 1;\n    unsigned int flags : 7;\n    int data;\n    struct Node* next;\n};\nint main() {\n    struct Node* n = (struct Node*)malloc(sizeof(struct Node));\n    n->is_head = 1;\n    n->flags = 0x7F;\n    n->data = 100;\n    n->next = NULL;\n    int res = (n->is_head & 1) & (n->flags & 0x0F);\n    printf("%d\\n", res);\n    free(n);\n    return 0;\n}`;
    const gccBitfield = spawnSync('gcc', ['-x', 'c', '-std=c11', '-c', '-', '-o', '/dev/null'], { input: cBitfieldStruct });
    const detBitfield = g.detectLanguage(cBitfieldStruct);
    const valBitfield = g.validateStructGuardrails(cBitfieldStruct);
    const hasBitfieldMember = valBitfield.members.some(m => m.name === 'is_head' || m.name === 'flags');
    const passedBitwise5 = (
      gccBitfield.status === 0 &&
      detBitfield.detected === 'c' &&
      valBitfield.valid &&
      hasBitfieldMember
    );
    this.record(
      'FRESH_BITWISE_5',
      "Struct bitfield member extraction ('unsigned int is_head : 1') in guardrails",
      passedBitwise5,
      {
        gccStatus: gccBitfield.status,
        detected: detBitfield.detected,
        valid: valBitfield.valid,
        members: valBitfield.members.map(m => m.name),
        finding: `Guardrail validator accepted struct but dropped bitfield members from parsed member metadata (members found: ${JSON.stringify(valBitfield.members.map(m => m.name))})`
      }
    );

    // ---------------------------------------------------------
    // Category C: Real Compiler Stderr with ANSI Colors, Notes & Warnings
    // ---------------------------------------------------------
    console.log('\nCategory C: Real Compiler Stderr with ANSI Colors, Notes & Warnings');

    // FRESH_DIAG_1: Real GCC ANSI output with warning, error, and note
    const gccAnsiCode = `#include <stdio.h>\nvoid target_fn(int a) {}\nint main() {\n    int unused_local = 10;\n    target_fn();\n    foobar_undef_t x = 20;\n    return 0;\n}`;
    const gccAnsiProc = spawnSync(
      'gcc',
      ['-x', 'c', '-std=c11', '-fdiagnostics-color=always', '-Wall', '-c', '-', '-o', '/dev/null'],
      { input: gccAnsiCode }
    );
    const diagsAnsi = g.parseCompilerDiagnostics(gccAnsiProc.stderr.toString());
    const hasError = diagsAnsi.some(d => d.severity === 'error');
    const hasNote = diagsAnsi.some(d => d.severity === 'note');
    const hasWarning = diagsAnsi.some(d => d.severity === 'warning');
    const ansiFree = diagsAnsi.every(d => !d.text.includes('\x1b'));
    const passedDiag1 = hasError && hasNote && hasWarning && ansiFree && diagsAnsi.length >= 3;
    this.record(
      'FRESH_DIAG_1',
      'Real GCC ANSI stderr parsing: error, warning, note with zero ANSI leak',
      passedDiag1,
      {
        totalParsed: diagsAnsi.length,
        hasError,
        hasNote,
        hasWarning,
        ansiFree,
        severities: diagsAnsi.map(d => d.severity),
        finding: 'Failed to parse error, warning, and note from real ANSI GCC stderr'
      }
    );

    // FRESH_DIAG_2: Real G++ template diagnostic with ANSI colors
    const gppTemplateCode = `#include <vector>\nint main() {\n    std::vector<int> v;\n    v.push_back("incompatible string literal");\n    return 0;\n}`;
    const gppTemplateProc = spawnSync(
      'g++',
      ['-x', 'c++', '-std=c++17', '-fdiagnostics-color=always', '-c', '-', '-o', '/dev/null'],
      { input: gppTemplateCode }
    );
    const diagsGpp = g.parseCompilerDiagnostics(gppTemplateProc.stderr.toString());
    const passedDiag2 = (
      diagsGpp.length > 0 &&
      diagsGpp[0].line === 4 &&
      diagsGpp[0].severity === 'error' &&
      diagsGpp[0].text.includes('push_back') &&
      !diagsGpp[0].text.includes('\x1b')
    );
    this.record(
      'FRESH_DIAG_2',
      'Real G++ template error with ANSI colors parsed to exact user line 4',
      passedDiag2,
      {
        totalParsed: diagsGpp.length,
        firstDiag: diagsGpp[0] || null,
        finding: 'Failed to parse G++ template error to user line 4'
      }
    );

    // FRESH_DIAG_3: Real compiler fatal error from missing include
    const gppFatalCode = `#include <nonexistent_xyz_98765.h>\nint main() { return 0; }\n`;
    const gppFatalProc = spawnSync(
      'g++',
      ['-x', 'c++', '-std=c++17', '-fdiagnostics-color=always', '-c', '-', '-o', '/dev/null'],
      { input: gppFatalCode }
    );
    const diagsFatal = g.parseCompilerDiagnostics(gppFatalProc.stderr.toString());
    const passedDiag3 = diagsFatal.length > 0 && diagsFatal[0].severity === 'error';
    this.record(
      'FRESH_DIAG_3',
      "Real compiler missing header fatal error normalized to 'error'",
      passedDiag3,
      {
        totalParsed: diagsFatal.length,
        firstDiag: diagsFatal[0] || null,
        finding: "Fatal error failed normalization to 'error'"
      }
    );

    // FRESH_DIAG_4: Diagnostic path with brackets, plus, and parentheses
    const sampleComplexPath = `/var/tmp/build[debug]+dir/(v1.2)/main.cpp:42:15: error: invalid conversion from 'int' to 'void*'\n/var/tmp/build[debug]+dir/(v1.2)/main.cpp:30:1: note: previous declaration was here\n`;
    const diagsComplexPath = g.parseCompilerDiagnostics(sampleComplexPath);
    const passedDiag4 = (
      diagsComplexPath.length === 2 &&
      diagsComplexPath[0].line === 42 &&
      diagsComplexPath[0].column === 15 &&
      diagsComplexPath[0].severity === 'error' &&
      diagsComplexPath[1].line === 30 &&
      diagsComplexPath[1].severity === 'note'
    );
    this.record(
      'FRESH_DIAG_4',
      'Compiler diagnostic paths with brackets, plus, parentheses, and version dots',
      passedDiag4,
      {
        parsedCount: diagsComplexPath.length,
        finding: 'Path regex failed on brackets or parentheses'
      }
    );

    const passedCount = this.results.filter(r => r.passed).length;
    const totalCount = this.results.length;
    const failedCount = totalCount - passedCount;
    console.log('\n' + '='.repeat(60));
    console.log(`FRESH ADVERSARIAL SUITE SUMMARY (JS): ${passedCount}/${totalCount} PASSED, ${failedCount} FAILURES.`);
    console.log('='.repeat(60));
  }
}

const runner = new FreshAdversarialRunnerJS();
runner.runAll();
