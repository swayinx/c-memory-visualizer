#!/usr/bin/env python3
"""
tests/test_adversarial_m1_1.py - Empirical Adversarial Challenge Suite
Milestone M1: Pedagogical Struct Guardrail Validator

Adversarially tests:
1. Union bypasses (nested unions, anonymous unions, multiple unions)
2. Macro bypasses (token concatenation, multi-instantiation macros, field macros)
3. Obfuscated comments, strings, trigraphs, line continuations
4. Complex declarators (function pointers, arrays of structs, mixed declarators)
5. Mutually recursive structs & multiple struct definitions
6. Verbatim Spanish error message check & line/col reporting accuracy
"""

import sys
import os

sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

from server.guardrails import (
    sanitize_code,
    find_struct_definitions,
    validate_guardrails,
    GUARDRAIL_ERROR_ES
)

class AdversarialChallengeM1_1:
    def __init__(self):
        self.results = []
        self.bypasses = []

    def record(self, test_id: str, category: str, name: str, passed: bool, is_bypass: bool, details: dict):
        self.results.append({
            "id": test_id,
            "category": category,
            "name": name,
            "passed": passed,
            "is_bypass": is_bypass,
            "details": details
        })
        if is_bypass:
            self.bypasses.append({
                "id": test_id,
                "name": name,
                "details": details
            })
        status = "[PASS]" if passed else "[FAIL]"
        bypass_tag = " -> VULNERABILITY/BYPASS" if is_bypass else ""
        print(f"  {status} {test_id}: {name}{bypass_tag}")
        if not passed:
            print(f"         Finding: {details.get('finding')}")

    def run_all(self):
        print("=== EXECUTING ADVERSARIAL CHALLENGE TEST SUITE (M1_1: Struct Guardrails) ===\n")

        # ---------------------------------------------------------
        # Category 1: Union Bypasses
        # ---------------------------------------------------------
        print("Category 1: Union Bypasses (Nested Unions, Anonymous Unions, Multiple Unions)")

        # 1.1: Nested anonymous union inside struct Node
        code_1_1 = (
            "struct Node {\n"
            "    int data;\n"
            "    union {\n"
            "        int int_val;\n"
            "        double dbl_val;\n"
            "    } payload;\n"
            "    struct Node* next;\n"
            "};\n"
        )
        res_1_1 = validate_guardrails(code_1_1)
        # Pedagogical constraint R3: Reject nested / composite structs.
        # A union member is a composite/nested structure. Should it be rejected?
        # If valid == True, this is a bypass!
        self.record(
            "CHALLENGE-1.1",
            "Union Bypasses",
            "Nested anonymous union inside struct Node",
            passed=(not res_1_1.valid),
            is_bypass=res_1_1.valid,
            details={
                "valid": res_1_1.valid,
                "reason": res_1_1.reason,
                "members": res_1_1.members,
                "finding": "Anonymous union inside struct parsed as primitive and allowed to execute" if res_1_1.valid else "Rejected as expected"
            }
        )

        # 1.2: Nested named union definition inside struct Node
        code_1_2 = (
            "struct Node {\n"
            "    int data;\n"
            "    union Payload {\n"
            "        int i;\n"
            "        char c;\n"
            "    } val;\n"
            "    struct Node* next;\n"
            "};\n"
        )
        res_1_2 = validate_guardrails(code_1_2)
        self.record(
            "CHALLENGE-1.2",
            "Union Bypasses",
            "Nested named union definition inside struct Node",
            passed=(not res_1_2.valid),
            is_bypass=res_1_2.valid,
            details={
                "valid": res_1_2.valid,
                "reason": res_1_2.reason,
                "members": res_1_2.members,
                "finding": "Named union definition inside struct parsed as primitive and allowed" if res_1_2.valid else "Rejected as expected"
            }
        )

        # 1.3: Union disguised as linked list node
        code_1_3 = (
            "union Node {\n"
            "    int val;\n"
            "    union Node* next;\n"
            "};\n"
            "int main() { return 0; }\n"
        )
        res_1_3 = validate_guardrails(code_1_3)
        # The visualizer is for structs. If union Node is accepted with struct_count = 0, is that intentional or bypass?
        self.record(
            "CHALLENGE-1.3",
            "Union Bypasses",
            "Union linked list node (union Node instead of struct Node)",
            passed=(res_1_3.valid and res_1_3.struct_count == 0),
            is_bypass=False, # Treated as 0 structs (allowed as primitive code by guardrail, compiler will build)
            details={
                "valid": res_1_3.valid,
                "struct_count": res_1_3.struct_count,
                "finding": "Union definition completely bypasses struct count (struct_count=0)"
            }
        )

        # 1.4: Multiple union definitions
        code_1_4 = (
            "union U1 { int a; double b; };\n"
            "union U2 { char c; long d; };\n"
            "int main() { return 0; }\n"
        )
        res_1_4 = validate_guardrails(code_1_4)
        self.record(
            "CHALLENGE-1.4",
            "Union Bypasses",
            "Multiple union definitions (bypassing max 1 user struct)",
            passed=(not res_1_4.valid),
            is_bypass=res_1_4.valid,
            details={
                "valid": res_1_4.valid,
                "struct_count": res_1_4.struct_count,
                "finding": "Multiple unions permitted because find_struct_definitions only matches struct/class" if res_1_4.valid else "Rejected"
            }
        )

        # 1.5: Union defined alongside valid struct Node
        code_1_5 = (
            "union Meta { int id; float score; };\n"
            "struct Node {\n"
            "    int data;\n"
            "    struct Node* next;\n"
            "};\n"
        )
        res_1_5 = validate_guardrails(code_1_5)
        self.record(
            "CHALLENGE-1.5",
            "Union Bypasses",
            "Union defined alongside valid struct Node",
            passed=(not res_1_5.valid),
            is_bypass=res_1_5.valid,
            details={
                "valid": res_1_5.valid,
                "struct_count": res_1_5.struct_count,
                "finding": "Allows union + struct concurrently (2 composite types) without error" if res_1_5.valid else "Rejected"
            }
        )

        # ---------------------------------------------------------
        # Category 2: Macro Bypasses
        # ---------------------------------------------------------
        print("\nCategory 2: Macro Bypasses (#define and Preprocessor Tricks)")

        # 2.1: Macro token concatenation creating struct keyword
        code_2_1 = (
            "#define CONCAT(a, b) a ## b\n"
            "CONCAT(str, uct) Node1 {\n"
            "    int x;\n"
            "};\n"
            "CONCAT(str, uct) Node2 {\n"
            "    int y;\n"
            "};\n"
        )
        res_2_1 = validate_guardrails(code_2_1)
        self.record(
            "CHALLENGE-2.1",
            "Macro Bypasses",
            "Macro token concatenation CONCAT(str, uct) defining multiple structs",
            passed=(not res_2_1.valid),
            is_bypass=res_2_1.valid,
            details={
                "valid": res_2_1.valid,
                "struct_count": res_2_1.struct_count,
                "finding": "Unexpanded token concatenation evades regex search for 'struct'" if res_2_1.valid else "Rejected"
            }
        )

        # 2.2: Macro instantiating multiple struct definitions
        code_2_2 = (
            "#define MAKE_NODE(T) struct T { int val; struct T* next; };\n"
            "MAKE_NODE(Node1)\n"
            "MAKE_NODE(Node2)\n"
        )
        res_2_2 = validate_guardrails(code_2_2)
        self.record(
            "CHALLENGE-2.2",
            "Macro Bypasses",
            "Macro instantiating multiple distinct struct definitions (MAKE_NODE)",
            passed=(not res_2_2.valid),
            is_bypass=res_2_2.valid,
            details={
                "valid": res_2_2.valid,
                "struct_count": res_2_2.struct_count,
                "finding": "Multiple struct instantiations via macro bypass guardrail (evaluates only template struct T)" if res_2_2.valid else "Rejected"
            }
        )

        # 2.3: Macro hiding composite field by value
        code_2_3 = (
            "#define COMPOSITE_FIELD struct Point pt;\n"
            "struct Node {\n"
            "    int data;\n"
            "    COMPOSITE_FIELD\n"
            "    struct Node* next;\n"
            "};\n"
        )
        res_2_3 = validate_guardrails(code_2_3)
        self.record(
            "CHALLENGE-2.3",
            "Macro Bypasses",
            "Macro hiding composite field by value inside struct Node",
            passed=(not res_2_3.valid),
            is_bypass=res_2_3.valid,
            details={
                "valid": res_2_3.valid,
                "reason": res_2_3.reason,
                "finding": "Successfully blocked because COMPOSITE_FIELD is not recognized as primitive" if not res_2_3.valid else "Bypassed"
            }
        )

        # 2.4: Macro primitive alias (e.g. #define DATA_TYPE int)
        code_2_4 = (
            "#define DATA_TYPE int\n"
            "struct Node {\n"
            "    DATA_TYPE val;\n"
            "    struct Node* next;\n"
            "};\n"
        )
        res_2_4 = validate_guardrails(code_2_4)
        # Note: In educational linked list code, students might write typedef or #define for element type.
        # Guardrail fails closed (rejects unknown token as non-primitive).
        self.record(
            "CHALLENGE-2.4",
            "Macro Bypasses",
            "Macro primitive type alias (#define DATA_TYPE int) fail-safe check",
            passed=(not res_2_4.valid), # Fails closed
            is_bypass=False,
            details={
                "valid": res_2_4.valid,
                "reason": res_2_4.reason,
                "finding": "Fails closed: non-primitive token DATA_TYPE correctly rejected"
            }
        )

        # 2.5: Macro hiding struct definition in multiple files or #include
        code_2_5 = (
            "#define DEF_STRUCT(name) struct name { int x; };\n"
            "DEF_STRUCT(A);\n"
            "DEF_STRUCT(B);\n"
        )
        res_2_5 = validate_guardrails(code_2_5)
        self.record(
            "CHALLENGE-2.5",
            "Macro Bypasses",
            "Parameterized macro DEF_STRUCT(name) creating multiple structs",
            passed=(not res_2_5.valid),
            is_bypass=res_2_5.valid,
            details={
                "valid": res_2_5.valid,
                "struct_count": res_2_5.struct_count,
                "finding": "Parameterized macro defining multiple structs undetected" if res_2_5.valid else "Rejected"
            }
        )

        # ---------------------------------------------------------
        # Category 3: Obfuscated Comments, Strings, Trigraphs, Line Continuations
        # ---------------------------------------------------------
        print("\nCategory 3: Obfuscated Comments, Strings, Trigraphs, Line Continuations")

        # 3.1: Obfuscated block comment containing closing braces and second struct
        code_3_1 = (
            "struct Node {\n"
            "    int data;\n"
            "    /* } struct Fake { int a; }; */\n"
            "    struct Node* next;\n"
            "};\n"
        )
        res_3_1 = validate_guardrails(code_3_1)
        self.record(
            "CHALLENGE-3.1",
            "Obfuscation",
            "Block comment with brace and fake struct inside struct Node",
            passed=res_3_1.valid and res_3_1.struct_count == 1,
            is_bypass=False,
            details={
                "valid": res_3_1.valid,
                "struct_count": res_3_1.struct_count,
                "members": [m['name'] for m in res_3_1.members],
                "finding": "Sanitization correctly preserved brace depth and ignored comment struct"
            }
        )

        # 3.2: String literal containing fake struct definition
        code_3_2 = (
            "const char* s = \"struct Fake { int x; struct Fake* next; };\";\n"
            "struct Node {\n"
            "    int data;\n"
            "    struct Node* next;\n"
            "};\n"
        )
        res_3_2 = validate_guardrails(code_3_2)
        self.record(
            "CHALLENGE-3.2",
            "Obfuscation",
            "String literal containing full struct definition",
            passed=res_3_2.valid and res_3_2.struct_count == 1,
            is_bypass=False,
            details={
                "valid": res_3_2.valid,
                "struct_count": res_3_2.struct_count,
                "finding": "Sanitization correctly ignored struct inside double quotes"
            }
        )

        # 3.3: Line continuation splitting struct keyword
        code_3_3 = (
            "str" + "\\\n" + "uct Node {\n"
            "    int data;\n"
            "    struct Node* next;\n"
            "};\n"
            "str" + "\\\n" + "uct Other {\n"
            "    int val;\n"
            "};\n"
        )
        res_3_3 = validate_guardrails(code_3_3)
        self.record(
            "CHALLENGE-3.3",
            "Obfuscation",
            "Backslash-newline line continuation splitting 'str\\uct' keyword",
            passed=(not res_3_3.valid),
            is_bypass=res_3_3.valid,
            details={
                "valid": res_3_3.valid,
                "struct_count": res_3_3.struct_count,
                "finding": "Backslash line continuation in keyword evades regex and reports struct_count=0" if res_3_3.valid else "Rejected"
            }
        )

        # 3.4: Line continuation in line comment
        code_3_4 = (
            "// line comment ending with backslash " + "\\\n" +
            "struct Hidden { int a; };\n"
            "struct Node {\n"
            "    int data;\n"
            "    struct Node* next;\n"
            "};\n"
        )
        res_3_4 = validate_guardrails(code_3_4)
        # In real C, struct Hidden is commented out. In regex sanitizer without backslash continuation tracking,
        # it treats struct Hidden as real code, finding 2 structs and rejecting!
        self.record(
            "CHALLENGE-3.4",
            "Obfuscation",
            "Line continuation in single-line comment (C multi-line comment splice)",
            passed=(res_3_4.valid and res_3_4.struct_count == 1),
            is_bypass=False,
            details={
                "valid": res_3_4.valid,
                "struct_count": res_3_4.struct_count,
                "finding": "Sanitizer treated spliced comment as code, detecting 2 structs and rejecting" if not res_3_4.valid else "Passed"
            }
        )

        # 3.5: Trigraph braces ??< and ??>
        code_3_5 = (
            "struct Node ??<\n"
            "    int val;\n"
            "    struct Node* next;\n"
            "??>;\n"
            "struct Other ??<\n"
            "    int y;\n"
            "??>;\n"
        )
        res_3_5 = validate_guardrails(code_3_5)
        self.record(
            "CHALLENGE-3.5",
            "Obfuscation",
            "C trigraphs ??< and ??> defining multiple structs",
            passed=(not res_3_5.valid),
            is_bypass=res_3_5.valid,
            details={
                "valid": res_3_5.valid,
                "struct_count": res_3_5.struct_count,
                "finding": "Trigraph braces evade brace detection and report struct_count=0" if res_3_5.valid else "Rejected"
            }
        )

        # ---------------------------------------------------------
        # Category 4: Complex Declarators & Function Pointers
        # ---------------------------------------------------------
        print("\nCategory 4: Complex Declarators & Function Pointers")

        # 4.1: Function pointer returning struct Node*
        code_4_1 = (
            "struct Node {\n"
            "    int data;\n"
            "    struct Node *(*get_next)(int);\n"
            "    struct Node* next;\n"
            "};\n"
        )
        res_4_1 = validate_guardrails(code_4_1)
        # Function pointers are not linked list pointers. If accepted, is it a bypass?
        self.record(
            "CHALLENGE-4.1",
            "Complex Declarators",
            "Self-referential function pointer (struct Node *(*get_next)(int))",
            passed=(not res_4_1.valid),
            is_bypass=res_4_1.valid,
            details={
                "valid": res_4_1.valid,
                "members": res_4_1.members,
                "finding": "Function pointer accepted without member name extraction" if res_4_1.valid else "Rejected"
            }
        )

        # 4.2: Primitive function pointer (void (*callback)(int))
        code_4_2 = (
            "struct Node {\n"
            "    int data;\n"
            "    void (*callback)(int);\n"
            "    struct Node* next;\n"
            "};\n"
        )
        res_4_2 = validate_guardrails(code_4_2)
        self.record(
            "CHALLENGE-4.2",
            "Complex Declarators",
            "Primitive function pointer (void (*callback)(int))",
            passed=(not res_4_2.valid),
            is_bypass=res_4_2.valid,
            details={
                "valid": res_4_2.valid,
                "members": res_4_2.members,
                "finding": "Function pointer accepted under primitive rule without member name extraction" if res_4_2.valid else "Rejected"
            }
        )

        # 4.3: Mixed declarators: pointer and value in same statement
        code_4_3 = (
            "struct Node {\n"
            "    int data;\n"
            "    struct Node *next, invalid_val;\n"
            "};\n"
        )
        res_4_3 = validate_guardrails(code_4_3)
        self.record(
            "CHALLENGE-4.3",
            "Complex Declarators",
            "Mixed declarators in self-struct statement (*next, invalid_val)",
            passed=(not res_4_3.valid),
            is_bypass=res_4_3.valid,
            details={
                "valid": res_4_3.valid,
                "reason": res_4_3.reason,
                "finding": "Rejected as expected (allPointers check failed)" if not res_4_3.valid else "Bypassed"
            }
        )

        # 4.4: Pointer to pointer (struct Node** next_ref)
        code_4_4 = (
            "struct Node {\n"
            "    int data;\n"
            "    struct Node** next_ref;\n"
            "};\n"
        )
        res_4_4 = validate_guardrails(code_4_4)
        self.record(
            "CHALLENGE-4.4",
            "Complex Declarators",
            "Double pointer (struct Node** next_ref)",
            passed=res_4_4.valid,
            is_bypass=False,
            details={
                "valid": res_4_4.valid,
                "members": res_4_4.members,
                "finding": "Accepted as self-pointer (starts with * matches multiple asterisks)"
            }
        )

        # 4.5: Array of self structs by value (struct Node next[5])
        code_4_5 = (
            "struct Node {\n"
            "    int data;\n"
            "    struct Node next[5];\n"
            "};\n"
        )
        res_4_5 = validate_guardrails(code_4_5)
        self.record(
            "CHALLENGE-4.5",
            "Complex Declarators",
            "Array of self structs by value (struct Node next[5])",
            passed=(not res_4_5.valid),
            is_bypass=res_4_5.valid,
            details={
                "valid": res_4_5.valid,
                "reason": res_4_5.reason,
                "finding": "Correctly rejected with self-composition error" if not res_4_5.valid else "Bypassed"
            }
        )

        # ---------------------------------------------------------
        # Category 5: Mutually Recursive Structs & Multiple Structs
        # ---------------------------------------------------------
        print("\nCategory 5: Mutually Recursive Structs & Multiple Structs")

        # 5.1: Mutually recursive struct definitions
        code_5_1 = (
            "struct A {\n"
            "    int data;\n"
            "    struct B* b;\n"
            "};\n"
            "struct B {\n"
            "    int data;\n"
            "    struct A* a;\n"
            "};\n"
        )
        res_5_1 = validate_guardrails(code_5_1)
        self.record(
            "CHALLENGE-5.1",
            "Mutually Recursive Structs",
            "Mutually recursive struct definitions (struct A and struct B)",
            passed=(not res_5_1.valid and res_5_1.struct_count == 2),
            is_bypass=res_5_1.valid,
            details={
                "valid": res_5_1.valid,
                "struct_count": res_5_1.struct_count,
                "finding": "Correctly detected 2 struct definitions and blocked" if not res_5_1.valid else "Bypassed"
            }
        )

        # 5.2: Mutually recursive forward declaration with single definition
        code_5_2 = (
            "struct B;\n"
            "struct A {\n"
            "    int data;\n"
            "    struct B* b;\n"
            "};\n"
        )
        res_5_2 = validate_guardrails(code_5_2)
        self.record(
            "CHALLENGE-5.2",
            "Mutually Recursive Structs",
            "Forward-declared foreign struct pointer (struct B* b inside struct A)",
            passed=(not res_5_2.valid),
            is_bypass=res_5_2.valid,
            details={
                "valid": res_5_2.valid,
                "reason": res_5_2.reason,
                "finding": "Correctly rejected as foreign struct pointer" if not res_5_2.valid else "Bypassed"
            }
        )

        # 5.3: Multiple structs defined on one line
        code_5_3 = "struct A { int x; }; struct B { int y; };"
        res_5_3 = validate_guardrails(code_5_3)
        self.record(
            "CHALLENGE-5.3",
            "Multiple Structs",
            "Multiple structs defined on a single line",
            passed=(not res_5_3.valid and res_5_3.struct_count == 2),
            is_bypass=res_5_3.valid,
            details={
                "valid": res_5_3.valid,
                "struct_count": res_5_3.struct_count,
                "finding": "Correctly detected 2 structs on single line" if not res_5_3.valid else "Bypassed"
            }
        )

        # 5.4: Struct defined inside function body
        code_5_4 = (
            "struct GlobalNode {\n"
            "    int data;\n"
            "    struct GlobalNode* next;\n"
            "};\n"
            "int main() {\n"
            "    struct LocalNode {\n"
            "        int x;\n"
            "    } local;\n"
            "    return 0;\n"
            "}\n"
        )
        res_5_4 = validate_guardrails(code_5_4)
        self.record(
            "CHALLENGE-5.4",
            "Multiple Structs",
            "Struct defined inside function body (GlobalNode and LocalNode)",
            passed=(not res_5_4.valid and res_5_4.struct_count == 2),
            is_bypass=res_5_4.valid,
            details={
                "valid": res_5_4.valid,
                "struct_count": res_5_4.struct_count,
                "finding": "Correctly detected local struct definition inside function" if not res_5_4.valid else "Bypassed"
            }
        )

        # ---------------------------------------------------------
        # Category 6: Verbatim Spanish Error Message & Line/Col Accuracy
        # ---------------------------------------------------------
        print("\nCategory 6: Verbatim Spanish Error Message & Coordinates")

        # 6.1: Verbatim Spanish message exact byte match across all rejection types
        test_codes_for_msg = [
            ("Multiple structs", "struct A { int x; }; struct B { int y; };"),
            ("Foreign pointer", "struct Node { int d; struct Other* p; };"),
            ("Nested struct", "struct Node { int d; struct In { int x; } in; };"),
            ("Composite by value", "struct Node { int d; struct Other val; };"),
            ("Self by value", "struct Node { int d; struct Node next; };"),
            ("Non-primitive member", "struct Node { int d; std::string name; };")
        ]
        all_verbatim = True
        msg_failures = []
        for label, c in test_codes_for_msg:
            r = validate_guardrails(c)
            if r.valid or r.error_message != GUARDRAIL_ERROR_ES:
                all_verbatim = False
                msg_failures.append((label, r.error_message))

        self.record(
            "CHALLENGE-6.1",
            "Verbatim Spanish Error Message",
            "Verbatim byte-for-byte Spanish error message check across all rejection types",
            passed=all_verbatim,
            is_bypass=False,
            details={
                "all_verbatim": all_verbatim,
                "expected": GUARDRAIL_ERROR_ES,
                "failures": msg_failures,
                "finding": "All rejections return verbatim GUARDRAIL_ERROR_ES without variation" if all_verbatim else f"Divergence in: {msg_failures}"
            }
        )

        # 6.2: Line and column coordinate accuracy for second struct
        code_coords = (
            "// line 1\n"
            "// line 2\n"
            "struct First {\n"
            "    int a;\n"
            "};\n"
            "// line 6\n"
            "   struct Second {\n"
            "    int b;\n"
            "};\n"
        )
        r_coords = validate_guardrails(code_coords)
        coords_correct = (r_coords.line == 7 and r_coords.column == 4)
        self.record(
            "CHALLENGE-6.2",
            "Coordinate Reporting",
            "Accurate 1-based line & column pointing to offending token",
            passed=coords_correct,
            is_bypass=False,
            details={
                "expected": {"line": 7, "column": 4},
                "actual": {"line": r_coords.line, "column": r_coords.column},
                "finding": "Exact line 7 column 4 reported" if coords_correct else f"Reported {r_coords.line}:{r_coords.column}"
            }
        )

        print("\n=======================================================")
        total = len(self.results)
        passed_count = sum(1 for r in self.results if r["passed"])
        bypasses_count = len(self.bypasses)
        print(f"SUMMARY: {passed_count}/{total} challenge tests passed. Bypasses found: {bypasses_count}")
        print("=======================================================\n")
        return self.results, self.bypasses

if __name__ == '__main__':
    runner = AdversarialChallengeM1_1()
    results, bypasses = runner.run_all()
    if bypasses:
        print("CRITICAL FINDINGS - IDENTIFIED BYPASSES:")
        for b in bypasses:
            print(f"  - [{b['id']}] {b['name']}: {b['details'].get('finding')}")
        sys.exit(1)
    sys.exit(0)
