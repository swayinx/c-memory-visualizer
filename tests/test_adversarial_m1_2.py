#!/usr/bin/env python3
"""
tests/test_adversarial_m1_2.py - Empirical Adversarial Challenge Suite
Milestone M1: Language Classification Engine & Compiler Diagnostics Parser

Executes empirical tests with real GCC/G++ compiler outputs and tricky C/C++ inputs.
"""

import subprocess
import sys
import os

sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

from server.guardrails import (
    sanitize_code,
    detect_language_details,
    classify_language,
    parse_compiler_diagnostics,
    validate_guardrails,
    Diagnostic
)

class AdversarialRunner:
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
        print("=== EXECUTING ADVERSARIAL CHALLENGE TEST SUITE (M1_2) ===\n")
        
        # ---------------------------------------------------------
        # Category 1: C inputs confusing Language Classification
        # ---------------------------------------------------------
        print("Category 1: C Programs Confusing Language Classification")

        # 1.1 Bitwise AND between variables
        c_code_bitwise = (
            "#include <stdio.h>\n"
            "int main() {\n"
            "    int flags = 0x0F;\n"
            "    int mask = 0x01;\n"
            "    int res = flags & mask;\n"
            "    printf(\"%d\\n\", res);\n"
            "    return 0;\n"
            "}\n"
        )
        gcc_proc = subprocess.run(['gcc', '-x', 'c', '-std=c11', '-c', '-', '-o', '/dev/null'], input=c_code_bitwise.encode(), capture_output=True)
        detected_info = detect_language_details(c_code_bitwise)
        # Empirical expectation: Valid C code compiled by gcc -std=c11 should be classified as 'c'
        passed = (gcc_proc.returncode == 0) and (detected_info['detected'] == 'c')
        self.record(
            "CHALLENGE_1_1",
            "Bitwise AND in C ('flags & mask') classified as C",
            passed,
            {
                "gcc_exit": gcc_proc.returncode,
                "detected": detected_info['detected'],
                "has_decisive_cpp": detected_info['has_decisive_cpp'],
                "reasons": detected_info['reasons'],
                "finding": f"Classified as '{detected_info['detected']}' because regex matched reference variable rule 'flags & mask' as decisive C++"
            }
        )

        # 1.2 Bitwise AND on struct members
        c_code_struct_bitwise = (
            "#include <stdio.h>\n"
            "#include <stdlib.h>\n"
            "struct Node {\n"
            "    int data;\n"
            "    struct Node* next;\n"
            "};\n"
            "int main() {\n"
            "    struct Node* n = (struct Node*)malloc(sizeof(struct Node));\n"
            "    n->data = 15;\n"
            "    int mask = 1;\n"
            "    if (n->data & mask) printf(\"odd\\n\");\n"
            "    free(n);\n"
            "    return 0;\n"
            "}\n"
        )
        gcc_proc = subprocess.run(['gcc', '-x', 'c', '-std=c11', '-c', '-', '-o', '/dev/null'], input=c_code_struct_bitwise.encode(), capture_output=True)
        detected_info = detect_language_details(c_code_struct_bitwise)
        passed = (gcc_proc.returncode == 0) and (detected_info['detected'] == 'c')
        self.record(
            "CHALLENGE_1_2",
            "Struct member bitwise AND ('data & mask') in C classified as C",
            passed,
            {
                "gcc_exit": gcc_proc.returncode,
                "detected": detected_info['detected'],
                "has_decisive_cpp": detected_info['has_decisive_cpp'],
                "reasons": detected_info['reasons'],
                "finding": f"Classified as '{detected_info['detected']}' due to member bitwise AND"
            }
        )

        # 1.3 Typedef named 'class' in C
        c_code_typedef_class = (
            "#include <stdio.h>\n"
            "typedef int class;\n"
            "int main() {\n"
            "    class my_var = 10;\n"
            "    printf(\"%d\\n\", my_var);\n"
            "    return 0;\n"
            "}\n"
        )
        gcc_proc = subprocess.run(['gcc', '-x', 'c', '-std=c11', '-c', '-', '-o', '/dev/null'], input=c_code_typedef_class.encode(), capture_output=True)
        gpp_proc = subprocess.run(['g++', '-x', 'c++', '-std=c++17', '-c', '-', '-o', '/dev/null'], input=c_code_typedef_class.encode(), capture_output=True)
        detected_info = detect_language_details(c_code_typedef_class)
        # gcc compiles it (0), g++ rejects it (1). It is valid C, invalid C++.
        passed = (gcc_proc.returncode == 0) and (detected_info['detected'] == 'c')
        self.record(
            "CHALLENGE_1_3",
            "Typedef identifier named 'class' in C classified as C",
            passed,
            {
                "gcc_exit": gcc_proc.returncode,
                "gpp_exit": gpp_proc.returncode,
                "detected": detected_info['detected'],
                "reasons": detected_info['reasons'],
                "finding": f"Valid C11 code using identifier 'class' misclassified as '{detected_info['detected']}' and rejected by G++"
            }
        )

        # 1.4 Variable named 'template' in comparison in C
        c_code_template_cmp = (
            "#include <stdio.h>\n"
            "int main() {\n"
            "    int template = 3;\n"
            "    int max_val = 10;\n"
            "    if (template < max_val) printf(\"ok\\n\");\n"
            "    return 0;\n"
            "}\n"
        )
        gcc_proc = subprocess.run(['gcc', '-x', 'c', '-std=c11', '-c', '-', '-o', '/dev/null'], input=c_code_template_cmp.encode(), capture_output=True)
        gpp_proc = subprocess.run(['g++', '-x', 'c++', '-std=c++17', '-c', '-', '-o', '/dev/null'], input=c_code_template_cmp.encode(), capture_output=True)
        detected_info = detect_language_details(c_code_template_cmp)
        passed = (gcc_proc.returncode == 0) and (detected_info['detected'] == 'c')
        self.record(
            "CHALLENGE_1_4",
            "Comparison with variable named 'template' ('template < max_val') in C",
            passed,
            {
                "gcc_exit": gcc_proc.returncode,
                "gpp_exit": gpp_proc.returncode,
                "detected": detected_info['detected'],
                "reasons": detected_info['reasons'],
                "finding": f"Valid C11 comparison 'template < max_val' matched as C++ template declaration and classified as '{detected_info['detected']}'"
            }
        )

        # 1.5 Function named 'new' in C
        c_code_func_new = (
            "#include <stdio.h>\n"
            "int new(int x) { return x + 1; }\n"
            "int main() {\n"
            "    printf(\"%d\\n\", new(5));\n"
            "    return 0;\n"
            "}\n"
        )
        gcc_proc = subprocess.run(['gcc', '-x', 'c', '-std=c11', '-c', '-', '-o', '/dev/null'], input=c_code_func_new.encode(), capture_output=True)
        gpp_proc = subprocess.run(['g++', '-x', 'c++', '-std=c++17', '-c', '-', '-o', '/dev/null'], input=c_code_func_new.encode(), capture_output=True)
        detected_info = detect_language_details(c_code_func_new)
        passed = (gcc_proc.returncode == 0) and (detected_info['detected'] == 'c')
        self.record(
            "CHALLENGE_1_5",
            "Function named 'new' ('int new(int x)') in C classified as C",
            passed,
            {
                "gcc_exit": gcc_proc.returncode,
                "gpp_exit": gpp_proc.returncode,
                "detected": detected_info['detected'],
                "reasons": detected_info['reasons'],
                "finding": f"Function named 'new' matched as operator 'new' and classified as '{detected_info['detected']}'"
            }
        )

        # 1.6 Escaped newline line continuation in line comment
        c_code_comment_splice = (
            "// comment with line continuation \\\n"
            "nullptr\n"
            "#include <stdio.h>\n"
            "int main() { return 0; }\n"
        )
        gcc_proc = subprocess.run(['gcc', '-x', 'c', '-std=c11', '-c', '-', '-o', '/dev/null'], input=c_code_comment_splice.encode(), capture_output=True)
        detected_info = detect_language_details(c_code_comment_splice)
        passed = (gcc_proc.returncode == 0) and (detected_info['detected'] == 'c')
        self.record(
            "CHALLENGE_1_6",
            "Comment line-continuation splice hiding 'nullptr' in C",
            passed,
            {
                "gcc_exit": gcc_proc.returncode,
                "detected": detected_info['detected'],
                "reasons": detected_info['reasons'],
                "finding": "Sanitizer stopped line comment on \\n without checking for trailing backslash line continuation"
            }
        )

        # 1.7 C string literal with C++ keywords
        c_code_str_keywords = (
            "#include <stdio.h>\n"
            "int main() {\n"
            "    const char* s = \"class Foo { public: using namespace std; auto x = new Node; delete x; nullptr; };\";\n"
            "    printf(\"%s\\n\", s);\n"
            "    return 0;\n"
            "}\n"
        )
        detected_info = detect_language_details(c_code_str_keywords)
        passed = (detected_info['detected'] == 'c')
        self.record(
            "CHALLENGE_1_7",
            "C string literal containing C++ keywords classified as C",
            passed,
            {
                "detected": detected_info['detected'],
                "reasons": detected_info['reasons'],
                "finding": "Failed to isolate C++ keywords inside standard string literal" if not passed else None
            }
        )

        # 1.8 C block comment with C++ keywords
        c_code_block_comment = (
            "/*\n"
            " * C++ snippet:\n"
            " * std::cout << nullptr << std::endl;\n"
            " * template<typename T> class Stack {};\n"
            " */\n"
            "#include <stdio.h>\n"
            "int main() { return 0; }\n"
        )
        detected_info = detect_language_details(c_code_block_comment)
        passed = (detected_info['detected'] == 'c')
        self.record(
            "CHALLENGE_1_8",
            "C block comment containing C++ keywords classified as C",
            passed,
            {
                "detected": detected_info['detected'],
                "reasons": detected_info['reasons'],
                "finding": "Failed to isolate C++ keywords inside block comment" if not passed else None
            }
        )

        print("\nCategory 2: C++ Programs Disguised as C")

        # 2.1 C++ struct with bare tag pointer (omitting 'struct' on Node* next)
        cpp_code_bare_tag = (
            "#include <stdio.h>\n"
            "#include <stdlib.h>\n"
            "struct Node {\n"
            "    int data;\n"
            "    Node* next;\n"
            "};\n"
            "int main() {\n"
            "    Node* n = (Node*)malloc(sizeof(Node));\n"
            "    n->data = 10;\n"
            "    n->next = NULL;\n"
            "    free(n);\n"
            "    return 0;\n"
            "}\n"
        )
        gcc_proc = subprocess.run(['gcc', '-x', 'c', '-std=c11', '-c', '-', '-o', '/dev/null'], input=cpp_code_bare_tag.encode(), capture_output=True)
        gpp_proc = subprocess.run(['g++', '-x', 'c++', '-std=c++17', '-c', '-', '-o', '/dev/null'], input=cpp_code_bare_tag.encode(), capture_output=True)
        detected_info = detect_language_details(cpp_code_bare_tag)
        # Empirical fact: G++ compiles it (0), GCC fails (1). If detected as 'c', execution fails!
        passed = (gpp_proc.returncode == 0) and (detected_info['detected'] == 'cpp')
        self.record(
            "CHALLENGE_2_1",
            "C++ struct bare tag pointer ('Node* next') without typedef",
            passed,
            {
                "gcc_exit": gcc_proc.returncode,
                "gpp_exit": gpp_proc.returncode,
                "detected": detected_info['detected'],
                "c_score": detected_info['c_score'],
                "cpp_score": detected_info['cpp_score'],
                "finding": f"Classified as '{detected_info['detected']}' because it used stdio/malloc/free, but GCC fails to compile bare tag 'Node*'"
            }
        )

        # 2.2 C++ struct with member method using C stdio
        cpp_code_method = (
            "#include <stdio.h>\n"
            "#include <stdlib.h>\n"
            "struct Node {\n"
            "    int data;\n"
            "    struct Node* next;\n"
            "    void print() { printf(\"%d\\n\", data); }\n"
            "};\n"
            "int main() {\n"
            "    struct Node* n = (struct Node*)malloc(sizeof(struct Node));\n"
            "    n->data = 1;\n"
            "    n->next = NULL;\n"
            "    n->print();\n"
            "    free(n);\n"
            "    return 0;\n"
            "}\n"
        )
        gcc_proc = subprocess.run(['gcc', '-x', 'c', '-std=c11', '-c', '-', '-o', '/dev/null'], input=cpp_code_method.encode(), capture_output=True)
        gpp_proc = subprocess.run(['g++', '-x', 'c++', '-std=c++17', '-c', '-', '-o', '/dev/null'], input=cpp_code_method.encode(), capture_output=True)
        detected_info = detect_language_details(cpp_code_method)
        passed = (gpp_proc.returncode == 0) and (detected_info['detected'] == 'cpp')
        self.record(
            "CHALLENGE_2_2",
            "C++ struct with member method using C stdio",
            passed,
            {
                "gcc_exit": gcc_proc.returncode,
                "gpp_exit": gpp_proc.returncode,
                "detected": detected_info['detected'],
                "finding": f"Valid C++ struct method classified as '{detected_info['detected']}' due to C stdio markers; GCC fails on member function"
            }
        )

        # 2.3 C++ bool/true/false without <stdbool.h>
        cpp_code_bool = (
            "#include <stdio.h>\n"
            "bool is_valid(int x) { return x > 0 ? true : false; }\n"
            "int main() {\n"
            "    if (is_valid(5)) printf(\"valid\\n\");\n"
            "    return 0;\n"
            "}\n"
        )
        gcc_proc = subprocess.run(['gcc', '-x', 'c', '-std=c11', '-c', '-', '-o', '/dev/null'], input=cpp_code_bool.encode(), capture_output=True)
        gpp_proc = subprocess.run(['g++', '-x', 'c++', '-std=c++17', '-c', '-', '-o', '/dev/null'], input=cpp_code_bool.encode(), capture_output=True)
        detected_info = detect_language_details(cpp_code_bool)
        passed = (gpp_proc.returncode == 0) and (detected_info['detected'] == 'cpp')
        self.record(
            "CHALLENGE_2_3",
            "C++ bool/true/false without <stdbool.h>",
            passed,
            {
                "gcc_exit": gcc_proc.returncode,
                "gpp_exit": gpp_proc.returncode,
                "detected": detected_info['detected'],
                "finding": f"C++ built-in bool/true/false classified as '{detected_info['detected']}', GCC fails with unknown type name 'bool'"
            }
        )

        # 2.4 C++ function overloading using C stdio
        cpp_code_overload = (
            "#include <stdio.h>\n"
            "void log_val(int x) { printf(\"int: %d\\n\", x); }\n"
            "void log_val(double x) { printf(\"float: %f\\n\", x); }\n"
            "int main() {\n"
            "    log_val(42);\n"
            "    log_val(3.14);\n"
            "    return 0;\n"
            "}\n"
        )
        gcc_proc = subprocess.run(['gcc', '-x', 'c', '-std=c11', '-c', '-', '-o', '/dev/null'], input=cpp_code_overload.encode(), capture_output=True)
        gpp_proc = subprocess.run(['g++', '-x', 'c++', '-std=c++17', '-c', '-', '-o', '/dev/null'], input=cpp_code_overload.encode(), capture_output=True)
        detected_info = detect_language_details(cpp_code_overload)
        passed = (gpp_proc.returncode == 0) and (detected_info['detected'] == 'cpp')
        self.record(
            "CHALLENGE_2_4",
            "C++ function overloading with C stdio",
            passed,
            {
                "gcc_exit": gcc_proc.returncode,
                "gpp_exit": gpp_proc.returncode,
                "detected": detected_info['detected'],
                "finding": f"Overloaded functions classified as '{detected_info['detected']}', GCC fails with conflicting types"
            }
        )

        # 2.5 C++ raw string literal containing odd quotes (desynchronizes string parser)
        cpp_code_raw_str = (
            "#include <iostream>\n"
            "int main() {\n"
            "    const char* s = R\"(He said \"Hello)\";\n"
            "    struct Bad1 { struct Other b; };\n"
            "    return 0;\n"
            "}\n"
        )
        clean = sanitize_code(cpp_code_raw_str)
        # Check if the subsequent struct definition was preserved and not blanked out
        passed = ("struct Bad1" in clean)
        self.record(
            "CHALLENGE_2_5",
            "C++ raw string literal with odd quotes sanitization",
            passed,
            {
                "clean_code_snippet": repr(clean),
                "finding": "Sanitizer toggles in_str on unescaped quote inside raw string literal, blanking out subsequent code and bypassing guardrails"
            }
        )

        # 2.6 C++ program using both malloc and new
        cpp_code_malloc_new = (
            "#include <stdio.h>\n"
            "#include <stdlib.h>\n"
            "struct Node { int data; struct Node* next; };\n"
            "int main() {\n"
            "    struct Node* a = (struct Node*)malloc(sizeof(struct Node));\n"
            "    struct Node* b = new Node;\n"
            "    return 0;\n"
            "}\n"
        )
        detected_info = detect_language_details(cpp_code_malloc_new)
        # It should detect cpp, but let's check confidence: is confidence >= 0.5?
        passed = (detected_info['detected'] == 'cpp') and (detected_info['confidence'] >= 0.5)
        self.record(
            "CHALLENGE_2_6",
            "C++ code using malloc alongside new (confidence assessment)",
            passed,
            {
                "detected": detected_info['detected'],
                "confidence": detected_info['confidence'],
                "cpp_score": detected_info['cpp_score'],
                "c_score": detected_info['c_score'],
                "finding": f"Confidence was {detected_info['confidence']} (< 0.50) despite decisive C++ 'new' keyword" if not passed else None
            }
        )

        print("\nCategory 3: Compiler Diagnostics Parser Stress Tests")

        # 3.1 Real GCC compilation error
        gcc_err_code = (
            "#include <stdio.h>\n"
            "int main() {\n"
            "    int a = 10\n"
            "    int b = 20;\n"
            "    return 0;\n"
            "}\n"
        )
        gcc_proc = subprocess.run(['gcc', '-x', 'c', '-std=c11', '-c', '-', '-o', '/dev/null'], input=gcc_err_code.encode(), capture_output=True)
        diags = parse_compiler_diagnostics(gcc_proc.stderr.decode())
        passed = len(diags) > 0 and diags[0].line == 4 and diags[0].severity == 'error'
        self.record(
            "CHALLENGE_3_1",
            "Real GCC compilation error (missing semicolon line 3/4)",
            passed,
            {
                "diag_count": len(diags),
                "first_diag": diags[0].to_dict() if diags else None,
                "finding": "Failed to parse real GCC diagnostic" if not passed else None
            }
        )

        # 3.2 Real G++ template compilation error
        gpp_err_code = (
            "#include <vector>\n"
            "int main() {\n"
            "    std::vector<int> v;\n"
            "    v.nonexistent_method_xyz();\n"
            "    return 0;\n"
            "}\n"
        )
        gpp_proc = subprocess.run(['g++', '-x', 'c++', '-std=c++17', '-c', '-', '-o', '/dev/null'], input=gpp_err_code.encode(), capture_output=True)
        diags = parse_compiler_diagnostics(gpp_proc.stderr.decode())
        passed = len(diags) > 0 and any(d.severity == 'error' and 'nonexistent_method_xyz' in d.text for d in diags)
        self.record(
            "CHALLENGE_3_2",
            "Real G++ member/template compilation error",
            passed,
            {
                "diag_count": len(diags),
                "first_diag": diags[0].to_dict() if diags else None,
                "finding": "Failed to extract G++ template/method error" if not passed else None
            }
        )

        # 3.3 Real G++ fatal error normalization
        gpp_fatal_code = "#include <nonexistent_xyz_123.hpp>\nint main() { return 0; }\n"
        gpp_proc = subprocess.run(['g++', '-x', 'c++', '-std=c++17', '-c', '-', '-o', '/dev/null'], input=gpp_fatal_code.encode(), capture_output=True)
        diags = parse_compiler_diagnostics(gpp_proc.stderr.decode())
        passed = len(diags) > 0 and diags[0].severity == 'error'
        self.record(
            "CHALLENGE_3_3",
            "Fatal error normalization ('fatal error' -> 'error')",
            passed,
            {
                "diag_count": len(diags),
                "severity": diags[0].severity if diags else None,
                "raw_stderr": gpp_proc.stderr.decode()[:100]
            }
        )

        # 3.4 Filepath containing '+' in compiler diagnostic
        sample_stderr_plus = "/tmp/c++_build_dir/test.cpp:14:8: error: expected ';' before '}' token"
        diags_plus = parse_compiler_diagnostics(sample_stderr_plus)
        passed = len(diags_plus) == 1 and diags_plus[0].line == 14 and diags_plus[0].column == 8
        self.record(
            "CHALLENGE_3_4",
            "Compiler diagnostic filepath containing '+' character (/tmp/c++_build_dir/)",
            passed,
            {
                "parsed_count": len(diags_plus),
                "finding": "Regex [\\w\\./\\-]+ failed to match '+' in filepath, resulting in 0 parsed diagnostics" if not passed else None
            }
        )

        # 3.5 Filepath containing spaces in compiler diagnostic
        sample_stderr_space = "/home/chris/My Projects/main.c:10:5: error: undeclared identifier 'x'"
        diags_space = parse_compiler_diagnostics(sample_stderr_space)
        passed = len(diags_space) == 1 and diags_space[0].line == 10 and diags_space[0].column == 5
        self.record(
            "CHALLENGE_3_5",
            "Compiler diagnostic filepath containing spaces (/home/chris/My Projects/)",
            passed,
            {
                "parsed_count": len(diags_space),
                "finding": "Regex failed to match filepaths with spaces, resulting in 0 parsed diagnostics" if not passed else None
            }
        )

        # 3.6 ANSI colored stderr diagnostics
        ansi_stderr_code = "int main() { int x = 5 return 0; }\n"
        gcc_ansi_proc = subprocess.run(
            ['gcc', '-x', 'c', '-std=c11', '-fdiagnostics-color=always', '-c', '-', '-o', '/dev/null'],
            input=ansi_stderr_code.encode(),
            capture_output=True
        )
        diags_ansi = parse_compiler_diagnostics(gcc_ansi_proc.stderr.decode())
        passed = len(diags_ansi) > 0
        self.record(
            "CHALLENGE_3_6",
            "Compiler stderr with ANSI escape color codes",
            passed,
            {
                "parsed_count": len(diags_ansi),
                "finding": "Regex failed completely when ANSI escape codes are present in stderr (-fdiagnostics-color=always)" if not passed else None
            }
        )

        # 3.7 Diagnostic without column number
        sample_stderr_no_col = "main.c:25: error: conflicting types for 'foo'"
        diags_no_col = parse_compiler_diagnostics(sample_stderr_no_col)
        passed = len(diags_no_col) == 1 and diags_no_col[0].line == 25 and diags_no_col[0].column == 1
        self.record(
            "CHALLENGE_3_7",
            "Diagnostic without column number (defaults column to 1)",
            passed,
            {
                "parsed_count": len(diags_no_col),
                "line": diags_no_col[0].line if diags_no_col else None,
                "column": diags_no_col[0].column if diags_no_col else None
            }
        )

        # 3.8 Empty, null, and garbage inputs
        d_empty = parse_compiler_diagnostics("")
        d_none = parse_compiler_diagnostics(None)
        d_garbage = parse_compiler_diagnostics("make: *** [all] Error 2\nCompilation finished.")
        passed = len(d_empty) == 0 and len(d_none) == 0 and len(d_garbage) == 0
        self.record(
            "CHALLENGE_3_8",
            "Graceful handling of empty, None, and garbage inputs",
            passed,
            {"empty_len": len(d_empty), "none_len": len(d_none), "garbage_len": len(d_garbage)}
        )

        # ---------------------------------------------------------
        # Summary & Exit
        # ---------------------------------------------------------
        passed_count = sum(1 for r in self.results if r['passed'])
        total_count = len(self.results)
        failed_count = total_count - passed_count
        print("\n" + "=" * 60)
        print(f"ADVERSARIAL SUITE SUMMARY: {passed_count}/{total_count} PASSED, {failed_count} FAILURES.")
        print("=" * 60)
        return self.results

if __name__ == '__main__':
    runner = AdversarialRunner()
    runner.run_all()
