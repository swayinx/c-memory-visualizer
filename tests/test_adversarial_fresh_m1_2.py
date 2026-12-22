#!/usr/bin/env python3
"""
tests/test_adversarial_fresh_m1_2.py - Fresh Empirical Adversarial Challenge Suite
Milestone M1 Iteration 2: Language Classification, Raw Strings, Line Continuations & Diagnostics

Constructed by Challenger 2 to stress-test:
1. Raw string literals with complex delimiters and embedded code
2. Complex bitwise operations in C (a & b & c, pointer casts with &, bitfields)
3. Real compiler stderr with ANSI colors, notes, and warnings
"""

import subprocess
import sys
import os
import re

sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

from server.guardrails import (
    sanitize_code,
    detect_language_details,
    classify_language,
    parse_compiler_diagnostics,
    validate_guardrails,
    Diagnostic
)

class FreshAdversarialRunner:
    def __init__(self):
        self.results = []

    def record(self, test_id: str, name: str, passed: bool, details: dict):
        self.results.append({
            "id": test_id,
            "name": name,
            "passed": passed,
            "details": details
        })
        status = "[PASS]" if passed else "[FAIL]"
        print(f"  {status} {test_id}: {name}")
        if not passed:
            print(f"         Finding: {details.get('finding')}")

    def run_all(self):
        print("=== EXECUTING FRESH ADVERSARIAL CHALLENGE TEST SUITE (M1_2) ===\n")

        # ---------------------------------------------------------
        # Category A: Raw String Literals with Complex Delimiters & Embedded Code
        # ---------------------------------------------------------
        print("Category A: Raw String Literals with Complex Delimiters & Embedded Code")

        # FRESH_RAW_1: Valid C++ raw string literal with C stdio
        # In C11, R"(...)" is invalid syntax (undeclared 'R'). In C++17, g++ compiles it.
        # It must be classified as C++ because C compilers reject raw strings.
        cpp_raw_stdio = (
            "#include <stdio.h>\n"
            "int main() {\n"
            "    const char* s = R\"(hello world)\";\n"
            "    printf(\"%s\\n\", s);\n"
            "    return 0;\n"
            "}\n"
        )
        gcc_proc = subprocess.run(['gcc', '-x', 'c', '-std=c11', '-c', '-', '-o', '/dev/null'], input=cpp_raw_stdio.encode(), capture_output=True)
        gpp_proc = subprocess.run(['g++', '-x', 'c++', '-std=c++17', '-c', '-', '-o', '/dev/null'], input=cpp_raw_stdio.encode(), capture_output=True)
        det_info = detect_language_details(cpp_raw_stdio)
        # gcc fails (1), g++ succeeds (0). Must detect cpp so runner uses g++
        passed = (gcc_proc.returncode != 0) and (gpp_proc.returncode == 0) and (det_info['detected'] == 'cpp')
        self.record(
            "FRESH_RAW_1",
            "C++ raw string literal with C stdio classified as C++",
            passed,
            {
                "gcc_exit": gcc_proc.returncode,
                "gpp_exit": gpp_proc.returncode,
                "detected": det_info['detected'],
                "confidence": det_info['confidence'],
                "reasons": det_info['reasons'],
                "finding": f"C++ program with raw string R\"(...)\" misclassified as '{det_info['detected']}' because sanitizer stripped raw string before classification; GCC rejects raw strings with exit code {gcc_proc.returncode}"
            }
        )

        # FRESH_RAW_2: 16-character maximal standard delimiter with embedded composite struct
        raw_16_delim = (
            "#include <iostream>\n"
            "int main() {\n"
            "    const char* s = R\"1234567890123456(\n"
            "    struct BadComposite {\n"
            "        struct Inner b;\n"
            "    };\n"
            "    class SecondClass {};\n"
            "    )1234567890123456\";\n"
            "    struct GoodNode {\n"
            "        int data;\n"
            "        struct GoodNode* next;\n"
            "    };\n"
            "    return 0;\n"
            "}\n"
        )
        gpp_proc = subprocess.run(['g++', '-x', 'c++', '-std=c++17', '-c', '-', '-o', '/dev/null'], input=raw_16_delim.encode(), capture_output=True)
        clean_code = sanitize_code(raw_16_delim)
        val_res = validate_guardrails(raw_16_delim)
        passed = (
            (gpp_proc.returncode == 0) and
            ("BadComposite" not in clean_code) and
            ("SecondClass" not in clean_code) and
            ("GoodNode" in clean_code) and
            val_res.valid and
            val_res.struct_name == "GoodNode"
        )
        self.record(
            "FRESH_RAW_2",
            "16-char max delimiter raw string isolates embedded composite structs",
            passed,
            {
                "gpp_exit": gpp_proc.returncode,
                "valid": val_res.valid,
                "struct_name": val_res.struct_name,
                "finding": "16-char delimiter failed to isolate embedded composite struct" if not passed else None
            }
        )

        # FRESH_RAW_3: Raw string with custom punctuation delimiter and internal quotes
        raw_punct_delim = (
            "#include <iostream>\n"
            "int main() {\n"
            "    const char* s = R\"===#!*===(\n"
            "    He said: \"Hello)\" and )==\" and even )===#!*==\n"
            "    struct Hidden { int x; };\n"
            "    )===#!*===\";\n"
            "    struct RealNode { int val; struct RealNode* next; };\n"
            "    return 0;\n"
            "}\n"
        )
        gpp_proc = subprocess.run(['g++', '-x', 'c++', '-std=c++17', '-c', '-', '-o', '/dev/null'], input=raw_punct_delim.encode(), capture_output=True)
        clean_punct = sanitize_code(raw_punct_delim)
        val_punct = validate_guardrails(raw_punct_delim)
        passed = (
            (gpp_proc.returncode == 0) and
            ("Hidden" not in clean_punct) and
            ("RealNode" in clean_punct) and
            val_punct.valid and
            val_punct.struct_name == "RealNode"
        )
        self.record(
            "FRESH_RAW_3",
            "Punctuation delimiter R\"===#!*===(...)===#!*===\" with internal partial sequences",
            passed,
            {
                "gpp_exit": gpp_proc.returncode,
                "valid": val_punct.valid,
                "struct_name": val_punct.struct_name,
                "finding": "Failed to handle punctuation delimiter with embedded partial closing sequences" if not passed else None
            }
        )

        # FRESH_RAW_4: Multiple prefixed raw string literals and line offset accuracy
        raw_prefixes_code = (
            "const char* a = u8R\"delim(hello)delim\";\n"
            "const wchar_t* b = LR\"(world)\";\n"
            "const char16_t* c = uR\"(\n"
            "line 4\n"
            "line 5\n"
            ")\";\n"
            "struct BadAtLine8 {\n"
            "    struct Foreign f;\n"
            "};\n"
        )
        val_prefix = validate_guardrails(raw_prefixes_code)
        # Offending member 'struct Foreign f' is at line 9
        passed = (not val_prefix.valid) and (val_prefix.line in (8, 9))
        self.record(
            "FRESH_RAW_4",
            "Multiple prefixed raw strings (u8R, LR, uR) with exact line reporting",
            passed,
            {
                "valid": val_prefix.valid,
                "line": val_prefix.line,
                "column": val_prefix.column,
                "finding": f"Line number corrupted after multiline raw string; reported line {val_prefix.line}" if not passed else None
            }
        )

        # FRESH_RAW_5: Interplay between comments and raw string literals
        raw_comment_interplay = (
            "#include <iostream>\n"
            "/* R\"( In comment struct Fake1 { int a; }; )\" */\n"
            "const char* s = R\"(\n"
            "    /* In raw string */\n"
            "    // In raw string\n"
            "    struct Fake2 { int b; };\n"
            ")\";\n"
            "struct RealNode {\n"
            "    int data;\n"
            "    struct RealNode* next;\n"
            "};\n"
            "int main() { return 0; }\n"
        )
        clean_interplay = sanitize_code(raw_comment_interplay)
        val_interplay = validate_guardrails(raw_comment_interplay)
        passed = (
            ("Fake1" not in clean_interplay) and
            ("Fake2" not in clean_interplay) and
            ("RealNode" in clean_interplay) and
            val_interplay.valid and
            val_interplay.struct_name == "RealNode"
        )
        self.record(
            "FRESH_RAW_5",
            "Comment and raw string mutual nesting isolation",
            passed,
            {
                "valid": val_interplay.valid,
                "struct_name": val_interplay.struct_name,
                "finding": "Comment/raw-string interplay allowed fake struct definition to leak" if not passed else None
            }
        )

        # ---------------------------------------------------------
        # Category B: Complex Bitwise Operations, Casts & Bitfields in C
        # ---------------------------------------------------------
        print("\nCategory B: Complex Bitwise Operations, Casts & Bitfields in C")

        # FRESH_BITWISE_1: Chained bitwise AND in C
        c_chained_bitwise = (
            "#include <stdio.h>\n"
            "int main() {\n"
            "    unsigned int a = 0xAA, b = 0x55, c = 0xFF, d = 0x0F;\n"
            "    unsigned int res = a & b & c & d;\n"
            "    printf(\"%u\\n\", res);\n"
            "    return 0;\n"
            "}\n"
        )
        gcc_proc = subprocess.run(['gcc', '-x', 'c', '-std=c11', '-c', '-', '-o', '/dev/null'], input=c_chained_bitwise.encode(), capture_output=True)
        det_chained = detect_language_details(c_chained_bitwise)
        passed = (gcc_proc.returncode == 0) and (det_chained['detected'] == 'c')
        self.record(
            "FRESH_BITWISE_1",
            "Chained bitwise AND ('a & b & c & d') in C classified as C",
            passed,
            {
                "gcc_exit": gcc_proc.returncode,
                "detected": det_chained['detected'],
                "reasons": det_chained['reasons'],
                "finding": f"Chained bitwise AND misclassified as '{det_chained['detected']}'" if not passed else None
            }
        )

        # FRESH_BITWISE_2: Pointer comparison with address-of ('p > &limit')
        c_ptr_cmp = (
            "#include <stdio.h>\n"
            "int main() {\n"
            "    int buf[10];\n"
            "    int* p = &buf[5];\n"
            "    int limit = 0;\n"
            "    if (p > &limit) {\n"
            "        printf(\"greater\\n\");\n"
            "    }\n"
            "    return 0;\n"
            "}\n"
        )
        gcc_proc = subprocess.run(['gcc', '-x', 'c', '-std=c11', '-c', '-', '-o', '/dev/null'], input=c_ptr_cmp.encode(), capture_output=True)
        det_ptr_cmp = detect_language_details(c_ptr_cmp)
        passed = (gcc_proc.returncode == 0) and (det_ptr_cmp['detected'] == 'c')
        self.record(
            "FRESH_BITWISE_2",
            "Pointer greater-than comparison with address-of ('p > &limit') in C",
            passed,
            {
                "gcc_exit": gcc_proc.returncode,
                "detected": det_ptr_cmp['detected'],
                "has_decisive_cpp": det_ptr_cmp['has_decisive_cpp'],
                "reasons": det_ptr_cmp['reasons'],
                "finding": f"Valid C pointer comparison 'p > &limit' matched C++ reference regex rule containing '>' and was classified as '{det_ptr_cmp['detected']}'"
            }
        )

        # FRESH_BITWISE_3: Variable named 'string' in bitwise AND in C
        c_var_string = (
            "#include <stdio.h>\n"
            "int main() {\n"
            "    int string = 42;\n"
            "    int mask = 1;\n"
            "    int res = string & mask;\n"
            "    printf(\"%d\\n\", res);\n"
            "    return 0;\n"
            "}\n"
        )
        gcc_proc = subprocess.run(['gcc', '-x', 'c', '-std=c11', '-c', '-', '-o', '/dev/null'], input=c_var_string.encode(), capture_output=True)
        det_var_string = detect_language_details(c_var_string)
        passed = (gcc_proc.returncode == 0) and (det_var_string['detected'] == 'c')
        self.record(
            "FRESH_BITWISE_3",
            "Variable named 'string' in bitwise AND ('string & mask') in C",
            passed,
            {
                "gcc_exit": gcc_proc.returncode,
                "detected": det_var_string['detected'],
                "has_decisive_cpp": det_var_string['has_decisive_cpp'],
                "reasons": det_var_string['reasons'],
                "finding": f"Valid C variable 'string' matched C++ reference rule 'Type&' as decisive C++ and was classified as '{det_var_string['detected']}'"
            }
        )

        # FRESH_BITWISE_4: Pointer casts with '&' and type punning in C
        c_type_punning = (
            "#include <stdio.h>\n"
            "#include <stdint.h>\n"
            "int main() {\n"
            "    float f = 3.14f;\n"
            "    int i = *(int*)&f;\n"
            "    uintptr_t u = ((uintptr_t)&f & (uintptr_t)&i) & 0xFF;\n"
            "    printf(\"%d %lu\\n\", i, u);\n"
            "    return 0;\n"
            "}\n"
        )
        gcc_proc = subprocess.run(['gcc', '-x', 'c', '-std=c11', '-c', '-', '-o', '/dev/null'], input=c_type_punning.encode(), capture_output=True)
        det_punning = detect_language_details(c_type_punning)
        passed = (gcc_proc.returncode == 0) and (det_punning['detected'] == 'c')
        self.record(
            "FRESH_BITWISE_4",
            "Pointer casts with '&' and address bitwise masking in C",
            passed,
            {
                "gcc_exit": gcc_proc.returncode,
                "detected": det_punning['detected'],
                "reasons": det_punning['reasons'],
                "finding": f"Type-punning and address masking misclassified as '{det_punning['detected']}'" if not passed else None
            }
        )

        # FRESH_BITWISE_5: Struct with bitfield members in linked list
        c_bitfield_struct = (
            "#include <stdio.h>\n"
            "#include <stdlib.h>\n"
            "struct Node {\n"
            "    unsigned int is_head : 1;\n"
            "    unsigned int flags : 7;\n"
            "    int data;\n"
            "    struct Node* next;\n"
            "};\n"
            "int main() {\n"
            "    struct Node* n = (struct Node*)malloc(sizeof(struct Node));\n"
            "    n->is_head = 1;\n"
            "    n->flags = 0x7F;\n"
            "    n->data = 100;\n"
            "    n->next = NULL;\n"
            "    int res = (n->is_head & 1) & (n->flags & 0x0F);\n"
            "    printf(\"%d\\n\", res);\n"
            "    free(n);\n"
            "    return 0;\n"
            "}\n"
        )
        gcc_proc = subprocess.run(['gcc', '-x', 'c', '-std=c11', '-c', '-', '-o', '/dev/null'], input=c_bitfield_struct.encode(), capture_output=True)
        det_bitfield = detect_language_details(c_bitfield_struct)
        val_bitfield = validate_guardrails(c_bitfield_struct)
        # Check if bitfield member was parsed
        has_bitfield_member = any(m['name'] in ('is_head', 'flags') for m in val_bitfield.members)
        passed = (
            (gcc_proc.returncode == 0) and
            (det_bitfield['detected'] == 'c') and
            val_bitfield.valid and
            has_bitfield_member
        )
        self.record(
            "FRESH_BITWISE_5",
            "Struct bitfield member extraction ('unsigned int is_head : 1') in guardrails",
            passed,
            {
                "gcc_exit": gcc_proc.returncode,
                "detected": det_bitfield['detected'],
                "valid": val_bitfield.valid,
                "members": [m['name'] for m in val_bitfield.members],
                "finding": f"Guardrail validator accepted struct but dropped bitfield members from parsed member metadata (members found: {[m['name'] for m in val_bitfield.members]})"
            }
        )

        # ---------------------------------------------------------
        # Category C: Real Compiler Stderr with ANSI Colors, Notes & Warnings
        # ---------------------------------------------------------
        print("\nCategory C: Real Compiler Stderr with ANSI Colors, Notes & Warnings")

        # FRESH_DIAG_1: Real GCC ANSI output with warning, error, and note
        gcc_ansi_code = (
            "#include <stdio.h>\n"
            "void target_fn(int a) {}\n"
            "int main() {\n"
            "    int unused_local = 10;\n"
            "    target_fn();\n"
            "    foobar_undef_t x = 20;\n"
            "    return 0;\n"
            "}\n"
        )
        gcc_proc = subprocess.run(
            ['gcc', '-x', 'c', '-std=c11', '-fdiagnostics-color=always', '-Wall', '-c', '-', '-o', '/dev/null'],
            input=gcc_ansi_code.encode(),
            capture_output=True
        )
        diags_ansi = parse_compiler_diagnostics(gcc_proc.stderr.decode('utf-8', errors='replace'))
        has_error = any(d.severity == 'error' for d in diags_ansi)
        has_note = any(d.severity == 'note' for d in diags_ansi)
        has_warning = any(d.severity == 'warning' for d in diags_ansi)
        # Check that ANSI codes are absent from parsed text
        ansi_free = all('\x1b' not in d.text for d in diags_ansi)
        passed = has_error and has_note and has_warning and ansi_free and len(diags_ansi) >= 3
        self.record(
            "FRESH_DIAG_1",
            "Real GCC ANSI stderr parsing: error, warning, note with zero ANSI leak",
            passed,
            {
                "total_parsed": len(diags_ansi),
                "has_error": has_error,
                "has_note": has_note,
                "has_warning": has_warning,
                "ansi_free": ansi_free,
                "severities": [d.severity for d in diags_ansi],
                "finding": "Failed to parse error, warning, and note from real ANSI GCC stderr" if not passed else None
            }
        )

        # FRESH_DIAG_2: Real G++ template diagnostic with ANSI colors
        gpp_template_code = (
            "#include <vector>\n"
            "int main() {\n"
            "    std::vector<int> v;\n"
            "    v.push_back(\"incompatible string literal\");\n"
            "    return 0;\n"
            "}\n"
        )
        gpp_proc = subprocess.run(
            ['g++', '-x', 'c++', '-std=c++17', '-fdiagnostics-color=always', '-c', '-', '-o', '/dev/null'],
            input=gpp_template_code.encode(),
            capture_output=True
        )
        diags_gpp = parse_compiler_diagnostics(gpp_proc.stderr.decode('utf-8', errors='replace'))
        passed = (
            len(diags_gpp) > 0 and
            diags_gpp[0].line == 4 and
            diags_gpp[0].severity == 'error' and
            'push_back' in diags_gpp[0].text and
            '\x1b' not in diags_gpp[0].text
        )
        self.record(
            "FRESH_DIAG_2",
            "Real G++ template error with ANSI colors parsed to exact user line 4",
            passed,
            {
                "total_parsed": len(diags_gpp),
                "first_diag": diags_gpp[0].to_dict() if diags_gpp else None,
                "finding": "Failed to parse G++ template error to user line 4" if not passed else None
            }
        )

        # FRESH_DIAG_3: Real compiler fatal error from missing include
        gpp_fatal_code = "#include <nonexistent_xyz_98765.h>\nint main() { return 0; }\n"
        gpp_proc = subprocess.run(
            ['g++', '-x', 'c++', '-std=c++17', '-fdiagnostics-color=always', '-c', '-', '-o', '/dev/null'],
            input=gpp_fatal_code.encode(),
            capture_output=True
        )
        diags_fatal = parse_compiler_diagnostics(gpp_proc.stderr.decode('utf-8', errors='replace'))
        passed = len(diags_fatal) > 0 and diags_fatal[0].severity == 'error'
        self.record(
            "FRESH_DIAG_3",
            "Real compiler missing header fatal error normalized to 'error'",
            passed,
            {
                "total_parsed": len(diags_fatal),
                "first_diag": diags_fatal[0].to_dict() if diags_fatal else None,
                "finding": "Fatal error failed normalization to 'error'" if not passed else None
            }
        )

        # FRESH_DIAG_4: Diagnostic path with brackets, plus, and parentheses
        sample_complex_path = (
            "/var/tmp/build[debug]+dir/(v1.2)/main.cpp:42:15: error: invalid conversion from 'int' to 'void*'\n"
            "/var/tmp/build[debug]+dir/(v1.2)/main.cpp:30:1: note: previous declaration was here\n"
        )
        diags_complex_path = parse_compiler_diagnostics(sample_complex_path)
        passed = (
            len(diags_complex_path) == 2 and
            diags_complex_path[0].line == 42 and
            diags_complex_path[0].column == 15 and
            diags_complex_path[0].severity == 'error' and
            diags_complex_path[1].line == 30 and
            diags_complex_path[1].severity == 'note'
        )
        self.record(
            "FRESH_DIAG_4",
            "Compiler diagnostic paths with brackets, plus, parentheses, and version dots",
            passed,
            {
                "parsed_count": len(diags_complex_path),
                "finding": "Path regex failed on brackets or parentheses" if not passed else None
            }
        )

        # ---------------------------------------------------------
        # Summary & Exit
        # ---------------------------------------------------------
        passed_count = sum(1 for r in self.results if r['passed'])
        total_count = len(self.results)
        failed_count = total_count - passed_count
        print("\n" + "=" * 60)
        print(f"FRESH ADVERSARIAL SUITE SUMMARY: {passed_count}/{total_count} PASSED, {failed_count} FAILURES.")
        print("=" * 60)
        return self.results

if __name__ == '__main__':
    runner = FreshAdversarialRunner()
    runner.run_all()
