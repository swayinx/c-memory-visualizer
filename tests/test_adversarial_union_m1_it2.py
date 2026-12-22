#!/usr/bin/env python3
"""
tests/test_adversarial_union_m1_it2.py
Empirical Challenger Suite: Struct and Union Guardrail Validation
Milestone M1 Iteration 2

Empirically challenges:
1. Standalone unions (named, typedef, anonymous, empty)
2. Unions with self-referential pointers (C++, typedef, explicit union keyword)
3. Anonymous and named unions inside classes and structs
4. Unions mixed with structs (global, inside functions, namespaces)
5. Composite structs (by value, typedefs, arrays, nested definitions)
6. Verbatim Spanish error message verification across all rejections
"""

import sys
import os
import unittest

sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

from server.guardrails import (
    validate_guardrails,
    GUARDRAIL_ERROR_ES
)

EXPECTED_SPANISH_MSG = (
    "El visualizador está optimizado para estructuras autorreferenciales de "
    "listas enlazadas (un único struct con punteros). Estructuras compuestas "
    "o anidadas no están soportadas en este escenario pedagógico."
)

class TestAdversarialUnionAndStructM1It2(unittest.TestCase):

    def verify_rejection(self, res, test_name: str):
        """Helper to assert rejection and verbatim Spanish message."""
        self.assertFalse(res.valid, f"BYPASS DETECTED in {test_name}: Code was accepted (valid=True)!")
        self.assertEqual(res.error_type, "guardrail", f"Expected error_type 'guardrail' in {test_name}, got {res.error_type}")
        self.assertEqual(res.error_message, EXPECTED_SPANISH_MSG, f"Spanish message mismatch in {test_name}")
        self.assertEqual(res.error, EXPECTED_SPANISH_MSG)
        self.assertEqual(res.message, EXPECTED_SPANISH_MSG)

    # -------------------------------------------------------------
    # 1. Fresh Union Challenge Cases
    # -------------------------------------------------------------

    def test_u1_standalone_named_union(self):
        code = "union Number { int i; double d; };\nint main() { return 0; }\n"
        res = validate_guardrails(code)
        self.verify_rejection(res, "U1: Standalone named union")

    def test_u2_typedef_union_without_tag(self):
        code = "typedef union { int i; float f; } Value;\nint main() { return 0; }\n"
        res = validate_guardrails(code)
        self.verify_rejection(res, "U2: Typedef union without tag")

    def test_u3_typedef_union_with_tag(self):
        code = "typedef union Data { int a; char b; } Data;\nint main() { return 0; }\n"
        res = validate_guardrails(code)
        self.verify_rejection(res, "U3: Typedef union with tag")

    def test_u4_union_with_self_referential_pointer_cpp(self):
        code = "union Node { int data; Node* next; };\nint main() { return 0; }\n"
        res = validate_guardrails(code)
        self.verify_rejection(res, "U4: Union with self-referential pointer in C++")

    def test_u5_union_with_self_referential_pointer_typedef(self):
        code = "typedef union UNode { int data; UNode* next; } UNode;\nint main() { return 0; }\n"
        res = validate_guardrails(code)
        self.verify_rejection(res, "U5: Union with self-referential pointer via typedef")

    def test_u6_union_with_self_referential_pointer_keyword(self):
        code = "union Node { int data; union Node* next; };\nint main() { return 0; }\n"
        res = validate_guardrails(code)
        self.verify_rejection(res, "U6: Union with self-referential pointer keyword")

    def test_u7_anonymous_union_global(self):
        code = "union { int x; float y; } global_u;\nint main() { return 0; }\n"
        res = validate_guardrails(code)
        self.verify_rejection(res, "U7: Anonymous union at global scope")

    def test_u8_anonymous_union_inside_class(self):
        code = """
class Node {
public:
    int id;
    union {
        int x;
        float y;
    };
    Node* next;
};
"""
        res = validate_guardrails(code)
        self.verify_rejection(res, "U8: Anonymous union inside class")

    def test_u9_anonymous_union_inside_struct(self):
        code = """
struct Node {
    int id;
    union {
        int x;
        float y;
    };
    struct Node* next;
};
"""
        res = validate_guardrails(code)
        self.verify_rejection(res, "U9: Anonymous union inside struct")

    def test_u10_named_union_inside_struct(self):
        code = """
struct Node {
    int id;
    union Inner {
        int x;
        float y;
    } u;
    struct Node* next;
};
"""
        res = validate_guardrails(code)
        self.verify_rejection(res, "U10: Named union inside struct")

    def test_u11_union_defined_alongside_struct(self):
        code = """
union Meta { int id; float score; };
struct Node {
    int data;
    struct Node* next;
};
"""
        res = validate_guardrails(code)
        self.verify_rejection(res, "U11: Union defined alongside struct")

    def test_u12_union_inside_function_with_global_struct(self):
        code = """
struct Node {
    int data;
    struct Node* next;
};
int main() {
    union Local { int a; float b; } u;
    return 0;
}
"""
        res = validate_guardrails(code)
        self.verify_rejection(res, "U12: Union inside function with global struct")

    def test_u13_union_inside_function_without_struct(self):
        code = """
int main() {
    union Local { int a; double b; } u;
    return 0;
}
"""
        res = validate_guardrails(code)
        self.verify_rejection(res, "U13: Union inside function without struct")

    def test_u14_standalone_empty_union(self):
        code = "union Empty {};\nint main() { return 0; }\n"
        res = validate_guardrails(code)
        self.verify_rejection(res, "U14: Standalone empty union")

    def test_u15_union_with_primitive_pointers(self):
        code = "union PtrUnion { int* pi; char* pc; };\nint main() { return 0; }\n"
        res = validate_guardrails(code)
        self.verify_rejection(res, "U15: Union with primitive pointers")

    def test_u16_union_with_foreign_struct_pointer(self):
        code = "struct Node; union U { int a; struct Node* p; };\n"
        res = validate_guardrails(code)
        self.verify_rejection(res, "U16: Union with foreign struct pointer")

    def test_u17_union_with_self_array(self):
        code = "union U { int x; union U arr[2]; };\n"
        res = validate_guardrails(code)
        self.verify_rejection(res, "U17: Union with self array")

    def test_u18_unclosed_union(self):
        code = "union Unclosed { int x;\n"
        res = validate_guardrails(code)
        self.assertFalse(res.valid)
        self.assertEqual(res.error_type, "syntax")
        self.assertIn("falta '}'", res.error_message)

    def test_u19_union_in_namespace(self):
        code = "namespace Test { union U { int a; float b; }; }\n"
        res = validate_guardrails(code)
        self.verify_rejection(res, "U19: Union in namespace")

    # -------------------------------------------------------------
    # 2. Fresh Struct Composition Challenge Cases
    # -------------------------------------------------------------

    def test_s1_composite_struct_by_value_foreign(self):
        code = """
struct Point { int x; int y; };
struct Node {
    int data;
    struct Point pt;
    struct Node* next;
};
"""
        res = validate_guardrails(code)
        self.verify_rejection(res, "S1: Composite struct by value foreign")

    def test_s2_composite_struct_by_value_typedef(self):
        code = """
typedef struct Point Point;
struct Node {
    int data;
    Point pt;
    struct Node* next;
};
"""
        res = validate_guardrails(code)
        self.verify_rejection(res, "S2: Composite struct by value typedef")

    def test_s3_self_composition_by_value_c(self):
        code = """
struct Node {
    int data;
    struct Node next;
};
"""
        res = validate_guardrails(code)
        self.verify_rejection(res, "S3: Self-composition by value C")

    def test_s4_self_composition_by_value_cpp(self):
        code = """
class Node {
public:
    int data;
    Node next;
};
"""
        res = validate_guardrails(code)
        self.verify_rejection(res, "S4: Self-composition by value C++")

    def test_s5_self_composition_array(self):
        code = """
struct Node {
    int data;
    struct Node next[3];
};
"""
        res = validate_guardrails(code)
        self.verify_rejection(res, "S5: Self-composition array")

    def test_s6_nested_anonymous_struct_named_member(self):
        code = """
struct Node {
    int data;
    struct {
        int a;
        int b;
    } pt;
    struct Node* next;
};
"""
        res = validate_guardrails(code)
        self.verify_rejection(res, "S6: Nested anonymous struct with member name")

    def test_s7_nested_anonymous_struct_unnamed(self):
        code = """
struct Node {
    int data;
    struct {
        int a;
        int b;
    };
    struct Node* next;
};
"""
        res = validate_guardrails(code)
        self.verify_rejection(res, "S7: Nested anonymous struct unnamed")

    def test_s8_foreign_struct_pointer(self):
        code = """
struct Other;
struct Node {
    int data;
    struct Other* p;
    struct Node* next;
};
"""
        res = validate_guardrails(code)
        self.verify_rejection(res, "S8: Foreign struct pointer")

    def test_s9_foreign_typedef_union_pointer(self):
        code = """
typedef union U Number;
struct Node {
    int data;
    Number* p;
    struct Node* next;
};
"""
        res = validate_guardrails(code)
        self.verify_rejection(res, "S9: Foreign typedef union pointer")


if __name__ == '__main__':
    unittest.main()
