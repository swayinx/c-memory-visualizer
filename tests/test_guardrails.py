"""
Comprehensive Unit Test Suite for server/guardrails.py
MemoryVisualizer - Milestone M1 (Guardrail & Language Engine)

Usage:
    python3 tests/test_guardrails.py
"""

import sys
import os
import unittest

# Ensure repository root is on Python module search path
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

from server.guardrails import (
    GUARDRAIL_ERROR_ES,
    PRIMITIVE_TYPES,
    Diagnostic,
    GuardrailResult,
    sanitize_code,
    get_line_col,
    find_struct_definitions,
    validate_guardrails,
    classify_language,
    detect_language_details,
    parse_compiler_diagnostics
)

EXPECTED_SPANISH_MSG = (
    "El visualizador está optimizado para estructuras autorreferenciales de "
    "listas enlazadas (un único struct con punteros). Estructuras compuestas "
    "o anidadas no están soportadas en este escenario pedagógico."
)


class TestGuardrailConstantsAndExports(unittest.TestCase):
    def test_verbatim_spanish_message(self):
        self.assertEqual(GUARDRAIL_ERROR_ES, EXPECTED_SPANISH_MSG)

    def test_primitive_types_completeness(self):
        self.assertIn('int', PRIMITIVE_TYPES)
        self.assertIn('char', PRIMITIVE_TYPES)
        self.assertIn('float', PRIMITIVE_TYPES)
        self.assertIn('double', PRIMITIVE_TYPES)
        self.assertIn('size_t', PRIMITIVE_TYPES)
        self.assertIn('void', PRIMITIVE_TYPES)
        self.assertIn('int64_t', PRIMITIVE_TYPES)
        self.assertIn('uint32_t', PRIMITIVE_TYPES)


class TestValidStructGuardrails(unittest.TestCase):
    def test_valid_c_singly_linked_list(self):
        code = """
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
"""
        res = validate_guardrails(code)
        self.assertTrue(res.valid)
        self.assertEqual(res.struct_count, 1)
        self.assertEqual(res.struct_name, "Node")
        self.assertEqual(len(res.members), 2)
        self.assertEqual(res.members[0]["name"], "data")
        self.assertEqual(res.members[0]["type"], "primitive")
        self.assertEqual(res.members[1]["name"], "next")
        self.assertEqual(res.members[1]["type"], "self_pointer")

    def test_valid_c_doubly_linked_list(self):
        code = """
struct Node {
    struct Node* prev;
    int data;
    struct Node* next;
};
"""
        res = validate_guardrails(code)
        self.assertTrue(res.valid)
        self.assertEqual(res.struct_count, 1)
        self.assertEqual(len(res.members), 3)
        self.assertEqual(res.members[0]["name"], "prev")
        self.assertEqual(res.members[0]["type"], "self_pointer")
        self.assertEqual(res.members[1]["name"], "data")
        self.assertEqual(res.members[1]["type"], "primitive")
        self.assertEqual(res.members[2]["name"], "next")
        self.assertEqual(res.members[2]["type"], "self_pointer")

    def test_valid_multiple_pointer_declarators(self):
        code = """
struct DNode {
    int value;
    struct DNode *prev, *next;
};
"""
        res = validate_guardrails(code)
        self.assertTrue(res.valid)
        names = [m["name"] for m in res.members]
        self.assertIn("value", names)
        self.assertIn("prev", names)
        self.assertIn("next", names)

    def test_valid_c_typedef_struct(self):
        code = """
typedef struct Node {
    int data;
    struct Node* next;
} Node;
"""
        res = validate_guardrails(code)
        self.assertTrue(res.valid)
        self.assertEqual(res.struct_count, 1)
        self.assertEqual(res.struct_name, "Node")
        self.assertEqual(len(res.members), 2)

    def test_valid_cpp_struct_and_constructor(self):
        code = """
#include <iostream>
struct Node {
    int data;
    Node* next;
    Node* prev;
    Node(int val) : data(val), next(nullptr), prev(nullptr) {}
};
"""
        res = validate_guardrails(code)
        self.assertTrue(res.valid)
        self.assertEqual(res.struct_count, 1)
        self.assertEqual(res.struct_name, "Node")
        self.assertEqual(len(res.members), 3)

    def test_valid_cpp_class_and_destructor(self):
        code = """
class Node {
public:
    int val;
    Node* next;
    ~Node() {}
};
"""
        res = validate_guardrails(code)
        self.assertTrue(res.valid)
        self.assertEqual(res.struct_count, 1)
        self.assertEqual(res.struct_name, "Node")
        self.assertEqual(len(res.members), 2)

    def test_allow_zero_structs(self):
        code = """
#include <stdio.h>
int main() {
    int a = 1;
    int b = 2;
    int c = a + b;
    return 0;
}
"""
        res = validate_guardrails(code)
        self.assertTrue(res.valid)
        self.assertEqual(res.struct_count, 0)
        self.assertEqual(len(res.members), 0)

    def test_allow_forward_declaration_before_definition(self):
        code = """
struct Node;

struct Node {
    int data;
    struct Node* next;
};
"""
        res = validate_guardrails(code)
        self.assertTrue(res.valid)
        self.assertEqual(res.struct_count, 1)
        self.assertEqual(res.struct_name, "Node")

    def test_allow_helper_functions_with_struct_pointers(self):
        code = """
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
"""
        res = validate_guardrails(code)
        self.assertTrue(res.valid)
        self.assertEqual(res.struct_count, 1)

    def test_valid_struct_with_bitfield_members(self):
        code = """
struct Node {
    unsigned int is_head : 1;
    unsigned int flags : 7;
    int data;
    struct Node* next;
};
"""
        res = validate_guardrails(code)
        self.assertTrue(res.valid)
        names = [m["name"] for m in res.members]
        self.assertIn("is_head", names)
        self.assertIn("flags", names)
        self.assertIn("data", names)
        self.assertIn("next", names)


class TestGuardrailRejections(unittest.TestCase):
    def test_reject_multiple_structs(self):
        code = """
struct Node {
    int data;
    struct Node* next;
};

struct Other {
    int x;
};
"""
        res = validate_guardrails(code)
        self.assertFalse(res.valid)
        self.assertEqual(res.error_message, EXPECTED_SPANISH_MSG)
        self.assertEqual(res.error, EXPECTED_SPANISH_MSG)
        self.assertEqual(res.message, EXPECTED_SPANISH_MSG)
        self.assertEqual(res.line, 7)
        self.assertEqual(res.column, 1)

        resp = res.to_error_response()
        self.assertFalse(resp["success"])
        self.assertEqual(resp["errorType"], "guardrail")
        self.assertEqual(resp["message"], EXPECTED_SPANISH_MSG)
        self.assertEqual(len(resp["diagnostics"]), 1)
        self.assertEqual(resp["diagnostics"][0]["line"], 7)
        self.assertEqual(resp["diagnostics"][0]["severity"], "error")

    def test_reject_nested_struct_definition(self):
        code = """
struct Node {
    int data;
    struct Inner {
        int val;
    } inner;
    struct Node* next;
};
"""
        res = validate_guardrails(code)
        self.assertFalse(res.valid)
        self.assertEqual(res.error_message, EXPECTED_SPANISH_MSG)
        self.assertEqual(res.line, 4)
        self.assertEqual(res.column, 5)

    def test_reject_anonymous_nested_struct(self):
        code = """
struct Node {
    int data;
    struct {
        int a;
    } anon;
    struct Node* next;
};
"""
        res = validate_guardrails(code)
        self.assertFalse(res.valid)
        self.assertEqual(res.error_message, EXPECTED_SPANISH_MSG)
        self.assertEqual(res.line, 4)
        self.assertEqual(res.column, 5)

    def test_reject_composite_struct_by_value(self):
        code = """
struct Node {
    int data;
    struct Point pt;
    struct Node* next;
};
"""
        res = validate_guardrails(code)
        self.assertFalse(res.valid)
        self.assertEqual(res.error_message, EXPECTED_SPANISH_MSG)
        self.assertEqual(res.line, 4)
        self.assertEqual(res.column, 5)

    def test_reject_foreign_struct_pointer(self):
        code = """
struct Node {
    int data;
    struct Other* p;
    struct Node* next;
};
"""
        res = validate_guardrails(code)
        self.assertFalse(res.valid)
        self.assertEqual(res.error_message, EXPECTED_SPANISH_MSG)
        self.assertEqual(res.line, 4)
        self.assertEqual(res.column, 5)

    def test_reject_self_composition_by_value(self):
        code = """
struct Node {
    int data;
    struct Node next;
};
"""
        res = validate_guardrails(code)
        self.assertFalse(res.valid)
        self.assertEqual(res.error_message, EXPECTED_SPANISH_MSG)
        self.assertEqual(res.line, 4)
        self.assertEqual(res.column, 5)

    def test_reject_unrecognized_non_primitive_member(self):
        code = """
struct Node {
    int data;
    Point pt;
    Node* next;
};
"""
        res = validate_guardrails(code)
        self.assertFalse(res.valid)
        self.assertEqual(res.error_message, EXPECTED_SPANISH_MSG)
        self.assertEqual(res.line, 4)
        self.assertEqual(res.column, 5)

    def test_reject_unclosed_struct(self):
        code = """
struct Node {
    int data;
    struct Node* next;
"""
        res = validate_guardrails(code)
        self.assertFalse(res.valid)
        self.assertEqual(res.error_type, "syntax")
        self.assertEqual(res.errorType, "syntax")
        self.assertIn("falta '}'", res.error_message)
        self.assertEqual(res.line, 2)
        self.assertEqual(res.column, 13)

        resp = res.to_error_response()
        self.assertFalse(resp["success"])
        self.assertEqual(resp["errorType"], "syntax")
        self.assertIn("falta '}'", resp["message"])
        self.assertEqual(len(resp["diagnostics"]), 1)
        self.assertEqual(resp["diagnostics"][0]["line"], 2)
        self.assertEqual(resp["diagnostics"][0]["severity"], "error")

    def test_reject_nested_union_definition(self):
        code = """
struct Node {
    int data;
    union {
        int int_val;
        double dbl_val;
    } payload;
    struct Node* next;
};
"""
        res = validate_guardrails(code)
        self.assertFalse(res.valid)
        self.assertEqual(res.error_message, EXPECTED_SPANISH_MSG)
        self.assertEqual(res.line, 4)
        self.assertEqual(res.column, 5)

    def test_reject_multiple_unions(self):
        code = """
union U1 { int a; double b; };
union U2 { char c; long d; };
"""
        res = validate_guardrails(code)
        self.assertFalse(res.valid)
        self.assertEqual(res.error_message, EXPECTED_SPANISH_MSG)
        self.assertEqual(res.struct_count, 2)

    def test_reject_union_and_struct(self):
        code = """
union U1 { int a; double b; };
struct Node {
    int val;
    struct Node* next;
};
"""
        res = validate_guardrails(code)
        self.assertFalse(res.valid)
        self.assertEqual(res.error_message, EXPECTED_SPANISH_MSG)
        self.assertEqual(res.struct_count, 2)

    def test_reject_standalone_union(self):
        code = "union Value { int i; double d; };\nint main() { return 0; }"
        res = validate_guardrails(code)
        self.assertFalse(res.valid)
        self.assertEqual(res.error_message, EXPECTED_SPANISH_MSG)
        self.assertEqual(res.struct_count, 1)


class TestSanitizationAndPositionMapping(unittest.TestCase):
    def test_sanitization_ignores_structs_in_comments_and_strings(self):
        code = """
#include <stdio.h>
/* struct FakeComment { int x; }; */
// struct FakeLine { int y; };
int main() {
    char* str = "struct FakeString { int z; };";
    return 0;
}
"""
        res = validate_guardrails(code)
        self.assertTrue(res.valid)
        self.assertEqual(res.struct_count, 0)

    def test_sanitization_preserves_length_and_newlines(self):
        code = "/* comment */\nint x = 5;\n// line\nchar* s = \"hello\";"
        clean = sanitize_code(code)
        self.assertEqual(len(clean), len(code))
        self.assertEqual(clean.count('\n'), code.count('\n'))

    def test_url_in_string_does_not_corrupt_line_comments(self):
        code = """
#include <stdio.h>
int main() {
    printf("http://example.com/api?val=1\\n");
    return 0;
}
"""
        clean = sanitize_code(code)
        self.assertEqual(len(clean), len(code))
        lang = classify_language(code)
        self.assertEqual(lang, "c")

    def test_crlf_line_endings_accuracy(self):
        code = "struct A {\r\n    int x;\r\n};\r\nstruct B {\r\n    int y;\r\n};\r\n"
        res = validate_guardrails(code)
        self.assertFalse(res.valid)
        self.assertEqual(res.line, 4)

    def test_raw_string_literal_sanitization(self):
        code = '''#include <iostream>
int main() {
    const char* s = R"(He said "Hello)";
    return 0;
}'''
        clean = sanitize_code(code)
        self.assertEqual(len(clean), len(code))
        self.assertNotIn("Hello", clean)
        self.assertIn("int main()", clean)

    def test_line_continuation_preserves_newlines(self):
        code = "char* s = \"line 1\\\nline 2\";\nint x = 1;"
        clean = sanitize_code(code)
        self.assertEqual(len(clean), len(code))
        self.assertEqual(clean.count('\n'), code.count('\n'))


class TestLanguageClassification(unittest.TestCase):
    def test_classify_c_code(self):
        code = """
#include <stdio.h>
#include <stdlib.h>
int main() {
    int* p = (int*)malloc(sizeof(int));
    *p = 42;
    printf("%d\\n", *p);
    free(p);
    return 0;
}
"""
        self.assertEqual(classify_language(code), "c")
        details = detect_language_details(code)
        self.assertEqual(details["detected"], "c")
        self.assertFalse(details["has_decisive_cpp"])
        self.assertGreater(details["c_score"], 0)

    def test_classify_modern_cpp_code(self):
        code = """
#include <iostream>
struct Node { int d; Node* next; };
int main() {
    Node* n = new Node();
    n->next = nullptr;
    std::cout << "Hello" << std::endl;
    delete n;
    return 0;
}
"""
        self.assertEqual(classify_language(code), "cpp")
        details = detect_language_details(code)
        self.assertEqual(details["detected"], "cpp")
        self.assertTrue(details["has_decisive_cpp"])

    def test_classify_cpp_using_namespace(self):
        code = """
#include <iostream>
using namespace std;
int main() {
    cout << "test" << endl;
    return 0;
}
"""
        self.assertEqual(classify_language(code), "cpp")

    def test_classify_cpp_class(self):
        code = """
class Node {
public:
    int data;
    Node* next;
};
"""
        self.assertEqual(classify_language(code), "cpp")

    def test_classify_cpp_reference_param(self):
        code = """
struct Node { int data; Node* next; };
void push(Node*& head, int val) {
    head = nullptr;
}
"""
        self.assertEqual(classify_language(code), "cpp")

    def test_classify_cpp_c_wrapper_header(self):
        code = """
#include <cstdio>
int main() { return 0; }
"""
        self.assertEqual(classify_language(code), "cpp")

    def test_classify_c_with_cpp_keywords_in_comments_and_strings(self):
        code = """
#include <stdio.h>
// nullptr new delete class <iostream>
int main() {
    printf("template <class T> using namespace std;\\n");
    return 0;
}
"""
        self.assertEqual(classify_language(code), "c")

    def test_classify_neutral_code(self):
        code = """
int main() {
    int a = 10;
    int b = 20;
    return a + b;
}
"""
        self.assertEqual(classify_language(code), "c")

    def test_classify_c_bitwise_and(self):
        code1 = "int main() { int flags = 5; int mask = 1; int res = flags & mask; return res; }"
        self.assertEqual(classify_language(code1), "c")
        code2 = "struct Node { int data; struct Node* next; }; int check(struct Node* n) { return n->data & 1; }"
        self.assertEqual(classify_language(code2), "c")

    def test_classify_cpp_raw_string_literal(self):
        code = '#include <stdio.h>\nint main() { const char* s = R"(hello world)"; printf("%s\\n", s); return 0; }'
        self.assertEqual(classify_language(code), "cpp")

    def test_classify_c_pointer_comparison_with_address_of(self):
        code = '#include <stdio.h>\nint main() { int* p = NULL; int limit = 0; if (p > &limit) return 1; return 0; }'
        self.assertEqual(classify_language(code), "c")

    def test_classify_c_variable_named_string_bitwise_and(self):
        code = '#include <stdio.h>\nint main() { int string = 42; int mask = 1; int res = string & mask; return res; }'
        self.assertEqual(classify_language(code), "c")


class TestCompilerDiagnosticParsing(unittest.TestCase):
    def test_parse_compiler_diagnostics(self):
        stderr = """
main.c:5:12: error: expected ';' before 'return'
main.c:8:5: warning: unused variable 'temp' [-Wunused-variable]
<stdin>:12:1: fatal error: cstdio: No such file or directory
"""
        diags = parse_compiler_diagnostics(stderr)
        self.assertEqual(len(diags), 3)

        self.assertEqual(diags[0].line, 5)
        self.assertEqual(diags[0].column, 12)
        self.assertEqual(diags[0].severity, "error")
        self.assertIn("expected ';'", diags[0].text)
        self.assertEqual(diags[0].to_dict()["line"], 5)

        self.assertEqual(diags[1].line, 8)
        self.assertEqual(diags[1].column, 5)
        self.assertEqual(diags[1].severity, "warning")
        self.assertIn("unused variable", diags[1].text)

        self.assertEqual(diags[2].line, 12)
        self.assertEqual(diags[2].column, 1)
        self.assertEqual(diags[2].severity, "error")  # normalized fatal error
        self.assertIn("No such file or directory", diags[2].text)

    def test_parse_empty_diagnostics(self):
        self.assertEqual(parse_compiler_diagnostics(""), [])
        self.assertEqual(parse_compiler_diagnostics(None), [])

    def test_parse_ansi_escape_diagnostics(self):
        stderr = "\x1b[01m\x1b[K<stdin>:1:24:\x1b[m\x1b[K \x1b[01;31m\x1b[Kerror: \x1b[m\x1b[Kexpected ';' before 'return'\n"
        diags = parse_compiler_diagnostics(stderr)
        self.assertEqual(len(diags), 1)
        self.assertEqual(diags[0].line, 1)
        self.assertEqual(diags[0].column, 24)
        self.assertEqual(diags[0].severity, "error")
        self.assertIn("expected ';'", diags[0].text)

    def test_parse_paths_with_plus_and_spaces(self):
        stderr = """
/tmp/c++_build_dir/test.cpp:14:8: error: expected ';'
/home/chris/My Projects/main.c:10:5: error: undeclared identifier
"""
        diags = parse_compiler_diagnostics(stderr)
        self.assertEqual(len(diags), 2)
        self.assertEqual(diags[0].line, 14)
        self.assertEqual(diags[0].column, 8)
        self.assertEqual(diags[1].line, 10)
        self.assertEqual(diags[1].column, 5)


if __name__ == '__main__':
    unittest.main(verbosity=2)
