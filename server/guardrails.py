"""
server/guardrails.py - Backend Guardrail Validator, Language Classifier & Compiler Diagnostic Parser

Provides backend mirror validation of user-submitted C and C++ code for MemoryVisualizer:
1. Pedagogical struct validation (<= 1 user-defined struct, primitive fields and self-referential pointers only).
2. Immediate rejection of nested or composite structs with exact verbatim Spanish message.
3. Language classification (C11 vs C++17) using weighted syntax tokens and comment/string isolation.
4. Parsing of GCC/G++/Clang compiler stderr into structured diagnostics.
"""

from dataclasses import dataclass, field
from typing import List, Optional, Dict, Any, Tuple, Set
import re

GUARDRAIL_ERROR_ES: str = (
    "El visualizador está optimizado para estructuras autorreferenciales de "
    "listas enlazadas (un único struct con punteros). Estructuras compuestas "
    "o anidadas no están soportadas en este escenario pedagógico."
)

PRIMITIVE_TYPES: Set[str] = {
    'int', 'unsigned', 'signed', 'short', 'long', 'char', 'float', 'double',
    'bool', '_Bool', 'size_t', 'ssize_t', 'int8_t', 'uint8_t', 'int16_t',
    'uint16_t', 'int32_t', 'uint32_t', 'int64_t', 'uint64_t', 'uintptr_t',
    'intptr_t', 'ptrdiff_t', 'void', 'wchar_t', 'char16_t', 'char32_t'
}


@dataclass
class Diagnostic:
    """Represents a compiler diagnostic (error, warning, or note)."""
    line: int
    column: int
    severity: str
    text: str

    def to_dict(self) -> Dict[str, Any]:
        return {
            "line": self.line,
            "column": self.column,
            "severity": self.severity,
            "text": self.text
        }


@dataclass
class GuardrailResult:
    """Result of AST/token guardrail validation."""
    valid: bool
    error_message: str = ""
    line: Optional[int] = None
    column: Optional[int] = None
    struct_name: Optional[str] = None
    struct_count: int = 0
    members: List[Dict[str, Any]] = field(default_factory=list)
    reason: Optional[str] = None
    error_type: str = "guardrail"

    @property
    def errorType(self) -> str:
        return self.error_type

    @property
    def error(self) -> str:
        return self.error_message

    @property
    def message(self) -> str:
        return self.error_message

    @property
    def structCount(self) -> int:
        return self.struct_count

    @property
    def diagnostics(self) -> List[Dict[str, Any]]:
        diags = []
        if self.line is not None:
            diags.append({
                "line": self.line,
                "column": self.column if self.column is not None else 1,
                "severity": "error",
                "text": self.error_message
            })
        return diags

    def to_error_response(self) -> Dict[str, Any]:
        """Formats the result into the standardized API error response dictionary."""
        return {
            "success": False,
            "errorType": self.error_type,
            "message": self.error_message,
            "diagnostics": self.diagnostics,
            "raw": self.reason or self.error_message
        }


def sanitize_code(code: str, preserve_raw_markers: bool = False) -> str:
    """
    Strips comments (/* ... */ and // ...) and string/character literals,
    replacing non-newline characters with spaces to strictly preserve
    original line and column offsets.
    If preserve_raw_markers is True, preserves C++ raw string literal opening tokens
    (e.g. R"( or u8R"delim() so that language classification can decisively detect C++.
    """
    if not code:
        return ""

    chars = list(code)
    n = len(chars)
    i = 0
    in_block = False
    in_line = False
    in_str = False
    in_char = False

    while i < n:
        c = chars[i]
        nxt = chars[i + 1] if i + 1 < n else ''

        if in_block:
            if c == '*' and nxt == '/':
                chars[i] = ' '
                chars[i + 1] = ' '
                in_block = False
                i += 2
                continue
            else:
                if c != '\n':
                    chars[i] = ' '
                i += 1
                continue

        if in_line:
            if c == '\\':
                if i + 1 < n and chars[i + 1] == '\n':
                    chars[i] = ' '
                    i += 2
                    continue
                elif i + 2 < n and chars[i + 1] == '\r' and chars[i + 2] == '\n':
                    chars[i] = ' '
                    chars[i + 1] = ' '
                    i += 3
                    continue
            if c == '\n':
                in_line = False
            else:
                chars[i] = ' '
            i += 1
            continue

        if in_str:
            if c == '\\':
                chars[i] = ' '
                if i + 1 < n and chars[i + 1] != '\n':
                    chars[i + 1] = ' '
                i += 2
                continue
            elif c == '"':
                chars[i] = ' '
                in_str = False
                i += 1
                continue
            else:
                if c != '\n':
                    chars[i] = ' '
                i += 1
                continue

        if in_char:
            if c == '\\':
                chars[i] = ' '
                if i + 1 < n and chars[i + 1] != '\n':
                    chars[i + 1] = ' '
                i += 2
                continue
            elif c == "'":
                chars[i] = ' '
                in_char = False
                i += 1
                continue
            else:
                if c != '\n':
                    chars[i] = ' '
                i += 1
                continue

        # C++ Raw String Literal: R"delim(...)delim" (supporting optional u8, L, u, U prefix)
        raw_prefix_len = 0
        if not (i > 0 and (code[i - 1].isalnum() or code[i - 1] == '_')):
            if code.startswith('R"', i):
                raw_prefix_len = 1
            elif code.startswith('LR"', i) or code.startswith('uR"', i) or code.startswith('UR"', i):
                raw_prefix_len = 2
            elif code.startswith('u8R"', i):
                raw_prefix_len = 3

        if raw_prefix_len > 0:
            quote_pos = i + raw_prefix_len
            paren_pos = -1
            valid_raw = True
            delim_chars = []
            for k in range(quote_pos + 1, min(quote_pos + 18, n)):
                ch = code[k]
                if ch == '(':
                    paren_pos = k
                    break
                elif ch in ' ()\\\t\r\n\v\f"' or ord(ch) < 32:
                    valid_raw = False
                    break
                delim_chars.append(ch)

            if paren_pos != -1 and valid_raw:
                delim = ''.join(delim_chars)
                close_seq = ')' + delim + '"'
                close_pos = code.find(close_seq, paren_pos + 1)
                end_idx = close_pos + len(close_seq) - 1 if close_pos != -1 else n - 1
                start_blank = (paren_pos + 1) if preserve_raw_markers else i
                for p in range(start_blank, end_idx + 1):
                    if chars[p] != '\n':
                        chars[p] = ' '
                i = end_idx + 1
                continue

        if c == '/' and nxt == '*':
            chars[i] = ' '
            chars[i + 1] = ' '
            in_block = True
            i += 2
            continue
        elif c == '/' and nxt == '/':
            chars[i] = ' '
            chars[i + 1] = ' '
            in_line = True
            i += 2
            continue
        elif c == '"':
            chars[i] = ' '
            in_str = True
            i += 1
            continue
        elif c == "'":
            chars[i] = ' '
            in_char = True
            i += 1
            continue

        i += 1

    return ''.join(chars)


def get_line_col(code: str, index: int) -> Tuple[int, int]:
    """Returns 1-based (line, column) for a 0-based character index in code."""
    if not code:
        return 1, 1
    limit = min(max(0, index), len(code))
    prefix = code[:limit]
    line = prefix.count('\n') + 1
    last_nl = prefix.rfind('\n')
    col = (limit - last_nl) if last_nl != -1 else (limit + 1)
    return line, col


def _is_always_true_loop_condition(condition: str) -> bool:
    value = re.sub(r'\s+', '', condition)
    while value.startswith('(') and value.endswith(')'):
        depth = 0
        wraps_all = True
        for index, char in enumerate(value):
            if char == '(': depth += 1
            elif char == ')': depth -= 1
            if depth == 0 and index < len(value) - 1:
                wraps_all = False
                break
        if not wraps_all:
            break
        value = value[1:-1]
    return bool(re.fullmatch(r'(?:1[uUlL]*|true|TRUE|!0|!!1|1==1|1!=0|0==0)', value))


def _find_unconditional_loop(code: str) -> Optional[Tuple[int, int]]:
    for match in re.finditer(r'\b(while|for)\s*\(', code):
        open_paren = code.find('(', match.start())
        depth = 1
        close_paren = open_paren + 1
        while close_paren < len(code) and depth:
            if code[close_paren] == '(': depth += 1
            elif code[close_paren] == ')': depth -= 1
            close_paren += 1
        if depth:
            continue

        header = code[open_paren + 1:close_paren - 1]
        for_clauses = header.split(';')
        unconditional = (
            _is_always_true_loop_condition(header)
            if match.group(1) == 'while'
            else len(for_clauses) == 3 and (
                not for_clauses[1].strip() or _is_always_true_loop_condition(for_clauses[1])
            )
        )
        if unconditional:
            return get_line_col(code, match.start())
    return None


class StructDefsResult(list):
    """List of struct definitions with optional syntax error metadata for parity with JS."""
    def __init__(
        self,
        defs: Optional[List[Dict[str, Any]]] = None,
        error: Optional[str] = None,
        line: Optional[int] = None,
        column: Optional[int] = None
    ):
        super().__init__(defs or [])
        self.error = error
        self.line = line
        self.column = column

    @property
    def defs(self) -> List[Dict[str, Any]]:
        return list(self)


def find_struct_definitions(clean_code: str, raw_code: str = "") -> List[Dict[str, Any]]:
    """
    Finds all struct, class, and union definitions in sanitized code.
    Differentiates definitions ({ ... }) from forward declarations (;),
    variable declarations, casts, and function parameters.
    """
    pattern = re.compile(r'\b(struct|class|union)\b')
    defs = []

    for m in pattern.finditer(clean_code):
        start_idx = m.start()
        kind = m.group(1)
        sub = clean_code[m.end():]

        # Scan forward for '{' or terminating declaration token
        brace_start = -1
        is_definition = False

        for offset, ch in enumerate(sub):
            if ch == '{':
                brace_start = m.end() + offset
                is_definition = True
                break
            if ch in ';()=*':
                break

        if not is_definition or brace_start == -1:
            continue

        header = clean_code[m.end():brace_start].strip()

        # Extract tag name from header if present
        tag_match = re.search(r'^([A-Za-z_][A-Za-z0-9_]*)', header)
        tag = tag_match.group(1) if tag_match else None

        # Find matching closing brace
        depth = 1
        brace_end = -1
        for j in range(brace_start + 1, len(clean_code)):
            if clean_code[j] == '{':
                depth += 1
            elif clean_code[j] == '}':
                depth -= 1
                if depth == 0:
                    brace_end = j
                    break

        if brace_end == -1:
            line, col = get_line_col(raw_code or clean_code, brace_start)
            return StructDefsResult(
                defs=[],
                error="Estructura no cerrada (falta '}')",
                line=line,
                column=col
            )

        body = clean_code[brace_start + 1 : brace_end]

        # Look for typedef alias after closing brace: } AliasName ;
        after = clean_code[brace_end + 1 : brace_end + 150]
        alias_match = re.search(r'^\s*([A-Za-z_][A-Za-z0-9_]*)\s*;', after)
        alias = alias_match.group(1) if alias_match else None

        line, col = get_line_col(raw_code or clean_code, start_idx)

        defs.append({
            'kind': kind,
            'tag': tag or alias,
            'alias': alias,
            'header': header,
            'start_idx': start_idx,
            'brace_start': brace_start,
            'brace_end': brace_end,
            'body': body,
            'line': line,
            'column': col
        })

    return StructDefsResult(defs=defs)


def validate_guardrails(code: str) -> GuardrailResult:
    """
    Validates C/C++ code against R3 Pedagogical Guardrails.
    - Max 1 user struct allowed.
    - Primitives and self-referential pointers only.
    - Rejects nested or composite structs with exact Spanish error.
    """
    if not code or not isinstance(code, str):
        return GuardrailResult(valid=True, struct_count=0)

    clean = sanitize_code(code)
    infinite_loop = _find_unconditional_loop(clean)
    if infinite_loop:
        line, column = infinite_loop
        message = "No se permiten bucles sin una condición de salida (por ejemplo, while (1) o for (;;))."
        return GuardrailResult(
            valid=False,
            error_message=message,
            line=line,
            column=column,
            reason="Bucle incondicional detectado.",
            error_type="guardrail"
        )

    defs = find_struct_definitions(clean, code)
    if defs.error:
        return GuardrailResult(
            valid=False,
            error_message=defs.error,
            line=defs.line,
            column=defs.column,
            struct_count=0,
            error_type="syntax",
            reason=defs.error
        )

    # Rule 1: Allow at most ONE user struct definition
    if len(defs) > 1:
        # Offending line is the 2nd struct definition
        second_def = defs[1]
        line = second_def['line']
        col = second_def['column']
        names = [d['tag'] or 'anónima' for d in defs]
        return GuardrailResult(
            valid=False,
            error_message=GUARDRAIL_ERROR_ES,
            line=line,
            column=col,
            struct_count=len(defs),
            reason=f"Found {len(defs)} struct/class definitions: {', '.join(names)}"
        )

    # 0 structs is allowed (basic stack tracing without linked lists)
    if len(defs) == 0:
        return GuardrailResult(valid=True, struct_count=0)

    main_struct = defs[0]
    if main_struct.get('kind') == 'union':
        return GuardrailResult(
            valid=False,
            error_message=GUARDRAIL_ERROR_ES,
            line=main_struct['line'],
            column=main_struct['column'],
            struct_count=1,
            reason=f"Las uniones no están soportadas en este escenario pedagógico: {main_struct['header']}"
        )

    struct_name = main_struct['tag']
    alias_name = main_struct.get('alias')
    accepted_names = {n for n in (struct_name, alias_name) if n}

    body = main_struct['body']
    body_offset = main_struct['brace_start'] + 1

    # Split statements by ';' respecting parentheses and curly braces
    stmts: List[Tuple[str, int, int]] = []
    stmt_start = 0
    in_paren = 0
    in_brace = 0

    for i, ch in enumerate(body):
        if ch == '(':
            in_paren += 1
        elif ch == ')':
            in_paren = max(0, in_paren - 1)
        elif ch == '{':
            in_brace += 1
        elif ch == '}':
            in_brace = max(0, in_brace - 1)
        elif ch == ';' and in_paren == 0 and in_brace == 0:
            stmts.append((body[stmt_start:i], body_offset + stmt_start, body_offset + i))
            stmt_start = i + 1

    if stmt_start < len(body) and body[stmt_start:].strip():
        stmts.append((body[stmt_start:], body_offset + stmt_start, body_offset + len(body)))

    parsed_members = []

    for raw_stmt, start_idx, end_idx in stmts:
        leading_match = re.match(r'^\s*', raw_stmt)
        leading_len = len(leading_match.group(0)) if leading_match else 0
        effective_start = start_idx + leading_len

        stmt = raw_stmt.strip()
        if not stmt:
            continue

        # Strip C++ access labels: public:, private:, protected:
        stmt = re.sub(r'^(public|private|protected)\s*:\s*', '', stmt).strip()
        if not stmt:
            continue

        stmt_line, stmt_col = get_line_col(code, effective_start)

        # Reject nested struct or class definitions inside struct body
        if re.search(r'\b(struct|class|union)\b\s*([A-Za-z_][A-Za-z0-9_]*)?\s*\{', stmt):
            return GuardrailResult(
                valid=False,
                error_message=GUARDRAIL_ERROR_ES,
                line=stmt_line,
                column=stmt_col,
                struct_count=len(defs),
                reason=f"Definición de estructura o unión anidada detectada en el cuerpo del struct: {stmt}"
            )

        # Allow C++ constructors, destructors, or member methods
        if re.search(r'\(.*\)\s*(:\s*[^{]+)?\{', stmt) or re.search(r'~[A-Za-z_][A-Za-z0-9_]*\s*\(', stmt):
            continue

        # Case A: Self-referential pointer(s)
        is_self_ptr = False
        for name in accepted_names:
            prefix_pattern = re.compile(r'^(struct\s+)?' + re.escape(name) + r'\b')
            if prefix_pattern.search(stmt):
                rest = prefix_pattern.sub('', stmt).strip()
                declarators = [d.strip() for d in rest.split(',') if d.strip()]
                all_pointers = bool(declarators and all(d.startswith('*') for d in declarators))
                if all_pointers:
                    is_self_ptr = True
                    for d in declarators:
                        name_match = re.match(r'^\*+\s*([A-Za-z_][A-Za-z0-9_]*)', d)
                        if name_match:
                            parsed_members.append({
                                "name": name_match.group(1),
                                "type": "self_pointer",
                                "raw": stmt,
                                "line": stmt_line
                            })
                    break

        if is_self_ptr:
            continue

        # Case B: Foreign struct or direct struct composition
        other_struct_match = re.match(r'^(?:struct|class|union)\s+([A-Za-z_][A-Za-z0-9_]*)', stmt)
        if other_struct_match:
            type_tag = other_struct_match.group(1)
            reason = (
                f"Instancia directa no-puntero del propio struct detectada: {stmt}"
                if type_tag in accepted_names
                else f"Estructura externa o puntero ajeno detectado: {stmt}"
            )
            return GuardrailResult(
                valid=False,
                error_message=GUARDRAIL_ERROR_ES,
                line=stmt_line,
                column=stmt_col,
                struct_count=len(defs),
                reason=reason
            )

        # Case C: Primitive fields
        tokens = re.findall(r'[A-Za-z_][A-Za-z0-9_]*', stmt)
        has_primitive = any(tok in PRIMITIVE_TYPES for tok in tokens)

        if has_primitive:
            rest = stmt
            for pt in PRIMITIVE_TYPES:
                rest = re.sub(r'\b' + re.escape(pt) + r'\b', '', rest)
            decls = [d.strip() for d in rest.split(',') if d.strip()]
            for d in decls:
                name_match = re.search(r'([A-Za-z_][A-Za-z0-9_]*)(?:\s*\[.*\])?(?:\s*:\s*\d+)?$', d)
                if name_match:
                    parsed_members.append({
                        "name": name_match.group(1),
                        "type": "primitive",
                        "raw": stmt,
                        "line": stmt_line
                    })
            continue

        # Case D: Unsupported non-primitive member
        return GuardrailResult(
            valid=False,
            error_message=GUARDRAIL_ERROR_ES,
            line=stmt_line,
            column=stmt_col,
            struct_count=len(defs),
            reason=f"Miembro no-primitivo o composición detectada: {stmt}"
        )

    return GuardrailResult(
        valid=True,
        struct_name=struct_name,
        struct_count=1,
        members=parsed_members
    )


def detect_language_details(code: str) -> Dict[str, Any]:
    """
    Detailed C vs C++ language detection returning confidence, scores, and matched rules.
    """
    if not code or not isinstance(code, str):
        return {
            "detected": "c",
            "confidence": 1.0,
            "c_score": 0,
            "cpp_score": 0,
            "has_decisive_cpp": False,
            "reasons": ["Código vacío"]
        }

    clean = sanitize_code(code, preserve_raw_markers=True)

    cpp_rules = [
        (re.compile(r'\bnullptr\b'), 12, "keyword 'nullptr'", True),
        (re.compile(r'(?:u8|L|u|U)?\bR"[^()\s\\]*\('), 12, "C++ raw string literal", True),
        (re.compile(r'\b(new\s+[A-Za-z_]|new\s*\(|new\s*::)'), 10, "operator 'new'", True),
        (re.compile(r'\b(delete\s+|delete\[\])'), 10, "operator 'delete'", True),
        (re.compile(r'#\s*include\s*<iostream>'), 12, "header <iostream>", True),
        (re.compile(r'#\s*include\s*<(vector|string|memory|algorithm|map|set|queue|stack|utility|list|array|tuple|functional|unordered_map|unordered_set)>'), 10, "C++ STL header", True),
        (re.compile(r'#\s*include\s*<c(stdio|stdlib|string|stdint|math|assert|stddef|limits|ctype)>'), 9, "C++ C-wrapper header", True),
        (re.compile(r'\bstd::'), 12, "namespace 'std::'", True),
        (re.compile(r'\b(cout|cin|cerr|endl)\b'), 7, "stream identifier (cout/cin/endl)", False),
        (re.compile(r'(<<\s*(std::)?endl|\b(cout|cin|cerr)\s*<<)'), 9, "stream operator << endl", True),
        (re.compile(r'\bclass\s+[A-Za-z_]'), 10, "keyword 'class'", True),
        (re.compile(r'\btemplate\s*<'), 12, "template declaration", True),
        (re.compile(r'\busing\s+namespace\s+\w+'), 12, "'using namespace ...'", True),
        (re.compile(r'\b(public|private|protected)\s*:'), 9, "access specifier", True),
        (re.compile(r'\b(constexpr|decltype|static_cast|dynamic_cast|reinterpret_cast|const_cast)\b'), 9, "C++ modern keyword / cast", True),
        (re.compile(r'\b[A-Za-z_]\w*\s*\*+\s*&\s*[A-Za-z_]\w*'), 8, "C++ pointer reference parameter/variable (Type*&)", True),
        (re.compile(r'(?:\bconst\s+[A-Za-z_]\w*|\b(?:void|int|char|bool|float|double|size_t|auto|short|long|unsigned|signed)|\bstd::string|[A-Za-z_]\w*<[^;{}()]+>)\s*(?:\*+\s*)?&\s*[A-Za-z_]\w*(?:\s*[,);=]|$)'), 8, "C++ primitive or const reference (Type&)", True),
        (re.compile(r'\b[A-Za-z_]\w*\s*(?:\*+\s*)?&\s*[A-Za-z_]\w*\s*=(?!=)'), 8, "C++ reference variable initialization (Type& var = ...)", True),
        (re.compile(r'\b(?:void|int|char|bool|float|double|size_t|[A-Za-z_]\w*)(?:\s*\*+)?\s+(?:[A-Za-z_]\w*::)?[A-Za-z_]\w*\s*\([^;{}]*\b[A-Za-z_]\w*\s*&\s*[A-Za-z_]\w*\s*[,)]'), 8, "C++ reference parameter in function signature", True),
        (re.compile(r'~[A-Za-z_][A-Za-z0-9_]*\s*\('), 8, "destructor syntax", True),
    ]

    c_rules = [
        (re.compile(r'#\s*include\s*<stdio\.h>'), 6, "header <stdio.h>"),
        (re.compile(r'#\s*include\s*<stdlib\.h>'), 5, "header <stdlib.h>"),
        (re.compile(r'#\s*include\s*<stdbool\.h>'), 6, "header <stdbool.h>"),
        (re.compile(r'\b(malloc|calloc|realloc|free)\s*\('), 7, "C allocator (malloc/free)"),
        (re.compile(r'\bNULL\b'), 5, "macro NULL"),
        (re.compile(r'\b(printf|scanf|puts|gets|snprintf)\s*\('), 5, "C stdio function"),
        (re.compile(r'\bstruct\s+[A-Za-z_][A-Za-z0-9_]*\s*\*'), 4, "explicit 'struct Type*' syntax"),
    ]

    cpp_score = 0
    cpp_matches = []
    has_decisive_cpp = False

    for pat, weight, name, decisive in cpp_rules:
        matches = pat.findall(clean)
        if matches:
            cpp_score += weight * len(matches)
            cpp_matches.append(f"{name} (x{len(matches)})")
            if decisive:
                has_decisive_cpp = True

    c_score = 0
    c_matches = []
    for pat, weight, name in c_rules:
        matches = pat.findall(clean)
        if matches:
            c_score += weight * len(matches)
            c_matches.append(f"{name} (x{len(matches)})")

    reasons = []
    if has_decisive_cpp:
        detected = "cpp"
        reasons.extend(cpp_matches)
    elif cpp_score > c_score:
        detected = "cpp"
        reasons.extend(cpp_matches)
    elif c_score > 0:
        detected = "c"
        reasons.extend(c_matches)
    else:
        detected = "c"
        reasons.append("Default fallback (no decisive C++ markers)")

    total_score = cpp_score + c_score
    confidence = (cpp_score / total_score if detected == "cpp" else c_score / total_score) if total_score > 0 else 0.5

    return {
        "detected": detected,
        "confidence": round(confidence, 2),
        "cpp_score": cpp_score,
        "c_score": c_score,
        "has_decisive_cpp": has_decisive_cpp,
        "reasons": reasons
    }


def classify_language(code: str) -> str:
    """
    Classifies code as 'c' (C11) or 'cpp' (C++17) based on syntax heuristics.
    Strips comments and strings before analyzing.
    """
    return detect_language_details(code)["detected"]


def parse_compiler_diagnostics(stderr_text: str) -> List[Diagnostic]:
    """
    Parses standard GCC, G++, or Clang compiler stderr messages into
    structured Diagnostic objects with line, column, severity, and text.
    """
    if not stderr_text or not isinstance(stderr_text, str):
        return []

    clean_stderr = re.sub(r'\x1b\[[0-9;?]*[a-zA-Z]|\x1b\][^\x07\x1b]*(?:\x07|\x1b\\)', '', stderr_text)
    diag_regex = re.compile(
        r'^\s*(?:<stdin>|(?:[a-zA-Z]:)?[^:\r\n]+):(\d+):(?:(\d+):)?\s*(error|warning|fatal error|note):\s*(.+)$',
        re.MULTILINE
    )
    diagnostics = []
    for m in diag_regex.finditer(clean_stderr):
        line = int(m.group(1))
        col = int(m.group(2)) if m.group(2) else 1
        severity = m.group(3)
        if severity == 'fatal error':
            severity = 'error'
        text = m.group(4).strip()
        diagnostics.append(Diagnostic(line=line, column=col, severity=severity, text=text))

    return diagnostics
