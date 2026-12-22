/**
 * MemoryVisualizer - Pedagogical Guardrail & Language Engine
 * File: js/guardrails.js
 *
 * Responsibilities:
 * 1. Single self-referential linked list struct AST/token validation (R3).
 * 2. Rejection of nested/composite structs with exact Spanish educational message.
 * 3. 1-based Line & Column diagnostic reporting for editor integration (R2).
 * 4. Fast (< 0.1ms), pure client-side execution with zero dependencies.
 * 5. C (C11) vs C++ (C++17) heuristic syntax detection (R1).
 * 6. Parsing of compiler stderr diagnostics into structured objects.
 */

(function (root, factory) {
  if (typeof define === 'function' && define.amd) {
    define([], factory);
  } else if (typeof module === 'object' && module.exports) {
    module.exports = factory();
  } else {
    root.MemoryGuardrails = factory();
  }
}(typeof self !== 'undefined' ? self : this, function () {
  'use strict';

  /**
   * Exact Spanish educational error message required by pedagogical specification (R3).
   */
  const GUARDRAIL_ERROR_ES =
    "El visualizador está optimizado para estructuras autorreferenciales de listas enlazadas (un único struct con punteros). Estructuras compuestas o anidadas no están soportadas en este escenario pedagógico.";

  /**
   * Recognized primitive types in standard C (C99/C11) and C++ (C++14/C++17).
   */
  const PRIMITIVE_TYPES = new Set([
    'int', 'unsigned', 'signed', 'short', 'long', 'char', 'float', 'double',
    'bool', '_Bool', 'size_t', 'ssize_t', 'int8_t', 'uint8_t', 'int16_t',
    'uint16_t', 'int32_t', 'uint32_t', 'int64_t', 'uint64_t', 'uintptr_t',
    'intptr_t', 'ptrdiff_t', 'void', 'wchar_t', 'char16_t', 'char32_t'
  ]);

  /**
   * Strips comments (block and line) and string/char literals from code
   * while preserving exact character offsets and newlines (1-to-1 position mapping).
   *
   * @param {string} code Source code to sanitize
   * @returns {string} Sanitized code with same length and newline positions
   */
  function sanitizeCodePreservingOffsets(code, preserveRawMarkers = false) {
    if (!code || typeof code !== 'string') return '';

    let inBlockComment = false;
    let inLineComment = false;
    let inString = false;
    let inChar = false;
    const out = [];

    for (let i = 0; i < code.length; i++) {
      const c = code[i];
      const next = code[i + 1];

      if (inBlockComment) {
        if (c === '*' && next === '/') {
          inBlockComment = false;
          out.push(' ', ' ');
          i++;
        } else {
          out.push(c === '\n' ? '\n' : ' ');
        }
        continue;
      }

      if (inLineComment) {
        if (c === '\\') {
          if (i + 1 < code.length && code[i + 1] === '\n') {
            out.push(' ', '\n');
            i++;
            continue;
          } else if (i + 2 < code.length && code[i + 1] === '\r' && code[i + 2] === '\n') {
            out.push(' ', ' ', '\n');
            i += 2;
            continue;
          }
        }
        if (c === '\n') {
          inLineComment = false;
          out.push('\n');
        } else {
          out.push(' ');
        }
        continue;
      }

      if (inString) {
        if (c === '\\') {
          if (i + 1 < code.length) {
            out.push(' ');
            out.push(code[i + 1] === '\n' ? '\n' : ' ');
            i++;
          } else {
            out.push(' ');
          }
        } else if (c === '"') {
          inString = false;
          out.push(' ');
        } else {
          out.push(c === '\n' ? '\n' : ' ');
        }
        continue;
      }

      if (inChar) {
        if (c === '\\') {
          if (i + 1 < code.length) {
            out.push(' ');
            out.push(code[i + 1] === '\n' ? '\n' : ' ');
            i++;
          } else {
            out.push(' ');
          }
        } else if (c === "'") {
          inChar = false;
          out.push(' ');
        } else {
          out.push(c === '\n' ? '\n' : ' ');
        }
        continue;
      }

      // C++ Raw String Literal: R"delim(...)delim" (supporting optional u8, L, u, U prefix)
      let rawPrefixLen = 0;
      if (!(i > 0 && /[A-Za-z0-9_]/.test(code[i - 1]))) {
        if (code.startsWith('R"', i)) {
          rawPrefixLen = 1;
        } else if (code.startsWith('LR"', i) || code.startsWith('uR"', i) || code.startsWith('UR"', i)) {
          rawPrefixLen = 2;
        } else if (code.startsWith('u8R"', i)) {
          rawPrefixLen = 3;
        }
      }

      if (rawPrefixLen > 0) {
        const quotePos = i + rawPrefixLen;
        let parenPos = -1;
        let validRaw = true;
        const delimMax = Math.min(quotePos + 18, code.length);
        for (let k = quotePos + 1; k < delimMax; k++) {
          const ch = code[k];
          if (ch === '(') {
            parenPos = k;
            break;
          } else if (ch === ' ' || ch === '(' || ch === ')' || ch === '\\' || ch === '\t' || ch === '\r' || ch === '\n' || ch === '\v' || ch === '\f' || ch === '"' || ch.charCodeAt(0) < 32) {
            validRaw = false;
            break;
          }
        }

        if (parenPos !== -1 && validRaw) {
          const delim = code.slice(quotePos + 1, parenPos);
          const closeSeq = ')' + delim + '"';
          const closeIdx = code.indexOf(closeSeq, parenPos + 1);
          const endIdx = closeIdx !== -1 ? (closeIdx + closeSeq.length - 1) : (code.length - 1);

          if (preserveRawMarkers) {
            for (let p = i; p <= parenPos; p++) {
              out.push(code[p]);
            }
            for (let p = parenPos + 1; p <= endIdx; p++) {
              out.push(code[p] === '\n' ? '\n' : ' ');
            }
          } else {
            for (let p = i; p <= endIdx; p++) {
              out.push(code[p] === '\n' ? '\n' : ' ');
            }
          }
          i = endIdx;
          continue;
        }
      }

      if (c === '/' && next === '*') {
        inBlockComment = true;
        out.push(' ', ' ');
        i++;
      } else if (c === '/' && next === '/') {
        inLineComment = true;
        out.push(' ', ' ');
        i++;
      } else if (c === '"') {
        inString = true;
        out.push(' ');
      } else if (c === "'") {
        inChar = true;
        out.push(' ');
      } else {
        out.push(c);
      }
    }

    return out.join('');
  }

  /**
   * Converts a 0-based character index in code into 1-based { line, column }.
   * Handles both LF (\n) and CRLF (\r\n) line terminators accurately.
   *
   * @param {string} code Source code
   * @param {number} charIndex 0-based character offset
   * @returns {{ line: number, column: number }} 1-based coordinates
   */
  function getLineAndCol(code, charIndex) {
    if (!code) return { line: 1, column: 1 };
    let line = 1;
    let lastNewline = -1;
    const limit = Math.min(Math.max(0, charIndex), code.length);

    for (let i = 0; i < limit; i++) {
      if (code[i] === '\n') {
        line++;
        lastNewline = i;
      }
    }
    const column = (limit - lastNewline);
    return { line, column };
  }

  function isAlwaysTrueLoopCondition(condition) {
    let value = condition.replace(/\s+/g, '');
    while (value.startsWith('(') && value.endsWith(')')) {
      let depth = 0;
      let wrapsAll = true;
      for (let i = 0; i < value.length; i++) {
        if (value[i] === '(') depth++;
        else if (value[i] === ')') depth--;
        if (depth === 0 && i < value.length - 1) { wrapsAll = false; break; }
      }
      if (!wrapsAll) break;
      value = value.slice(1, -1);
    }
    return /^(?:1[uUlL]*|true|TRUE|!0|!!1|1==1|1!=0|0==0)$/.test(value);
  }

  function findUnconditionalLoop(code) {
    const loopPattern = /\b(while|for)\s*\(/g;
    let match;
    while ((match = loopPattern.exec(code)) !== null) {
      const open = code.indexOf('(', match.index);
      let depth = 1;
      let close = open + 1;
      for (; close < code.length && depth > 0; close++) {
        if (code[close] === '(') depth++;
        else if (code[close] === ')') depth--;
      }
      if (depth !== 0) continue;

      const header = code.slice(open + 1, close - 1);
      const forClauses = header.split(';');
      const unconditional = match[1] === 'while'
        ? isAlwaysTrueLoopCondition(header)
        : forClauses.length === 3 && (!forClauses[1].trim() || isAlwaysTrueLoopCondition(forClauses[1]));
      if (unconditional) return getLineAndCol(code, match.index);
    }
    return null;
  }

  /**
   * Scans sanitized code to locate all struct and class definitions with `{ ... }`.
   * Filters out forward declarations (`struct Node;`), variable declarations (`struct Node* p;`),
   * and function signatures with return types or parameters (`struct Node* create(int val) {`).
   *
   * @param {string} clean Sanitized code
   * @param {string} rawCode Original source code for position mapping
   * @returns {{ defs: Array, error?: string, line?: number, column?: number }}
   */
  function findStructDefinitions(clean, rawCode) {
    const structRegex = /\b(struct|class|union)\b/g;
    let match;
    const defs = [];

    while ((match = structRegex.exec(clean)) !== null) {
      const keywordIndex = match.index;
      const kind = match[1];

      let idx = keywordIndex + kind.length;
      while (idx < clean.length && /\s/.test(clean[idx])) idx++;

      let tag = null;
      const tagMatch = clean.slice(idx).match(/^([A-Za-z_][A-Za-z0-9_]*)/);
      if (tagMatch) {
        tag = tagMatch[1];
        idx += tag.length;
      }

      // Check if definition with '{' or declaration with ';'
      let braceStart = -1;
      let isDefinition = false;

      for (let i = idx; i < clean.length; i++) {
        const ch = clean[i];
        if (ch === '{') {
          braceStart = i;
          isDefinition = true;
          break;
        }
        if (ch === ';' || ch === '(' || ch === '=' || ch === ')' || ch === '*' || ch === ',') {
          break;
        }
      }

      if (!isDefinition) {
        continue;
      }

      // Match closing brace
      let depth = 1;
      let endBrace = -1;
      for (let i = braceStart + 1; i < clean.length; i++) {
        if (clean[i] === '{') depth++;
        else if (clean[i] === '}') {
          depth--;
          if (depth === 0) {
            endBrace = i;
            break;
          }
        }
      }

      if (endBrace === -1) {
        const pos = getLineAndCol(rawCode, braceStart);
        return {
          error: "Estructura no cerrada (falta '}')",
          line: pos.line,
          column: pos.column,
          defs: []
        };
      }

      // Check for typedef alias: `} AliasName;`
      const afterBrace = clean.slice(endBrace + 1, endBrace + 150);
      const typedefMatch = afterBrace.match(/^\s*([A-Za-z_][A-Za-z0-9_]*)\s*;/);
      const alias = typedefMatch ? typedefMatch[1] : null;

      const body = clean.slice(braceStart + 1, endBrace);
      const pos = getLineAndCol(rawCode, keywordIndex);

      defs.push({
        kind,
        tag: tag || alias,
        alias,
        rawTag: tag,
        body,
        startIndex: keywordIndex,
        braceStartIndex: braceStart,
        endIndex: endBrace,
        line: pos.line,
        column: pos.column
      });
    }

    return { defs };
  }

  /**
   * Validates source code against R3 Pedagogical Guardrails:
   * - At most 1 user-defined struct/class.
   * - Members must be primitive types or self-referential pointers.
   * - Rejects composite/nested structs with exact Spanish educational message.
   *
   * @param {string} code C or C++ source code
   * @returns {Object} GuardrailResult
   */
  function validateStructGuardrails(code) {
    if (!code || typeof code !== 'string') {
      return {
        valid: true,
        error_message: "",
        error: "",
        message: "",
        structCount: 0,
        struct_count: 0,
        members: [],
        diagnostics: []
      };
    }

    const clean = sanitizeCodePreservingOffsets(code);
    const infiniteLoop = findUnconditionalLoop(clean);
    if (infiniteLoop) {
      const message = "No se permiten bucles sin una condición de salida (por ejemplo, while (1) o for (;;)).";
      return {
        valid: false,
        errorType: "guardrail",
        error: message,
        message,
        error_message: message,
        line: infiniteLoop.line,
        column: infiniteLoop.column,
        structCount: 0,
        struct_count: 0,
        members: [],
        diagnostics: [{ line: infiniteLoop.line, column: infiniteLoop.column, severity: "error", text: message }]
      };
    }
    const { defs, error, line: errLine, column: errCol } = findStructDefinitions(clean, code);

    if (error) {
      return {
        valid: false,
        errorType: "syntax",
        error,
        message: error,
        error_message: error,
        line: errLine,
        column: errCol,
        structCount: 0,
        struct_count: 0,
        members: [],
        diagnostics: [{
          line: errLine,
          column: errCol,
          severity: "error",
          text: error
        }]
      };
    }

    // Rule 1: Allow at most ONE user-defined struct/class
    if (defs.length > 1) {
      const offending = defs[1];
      return {
        valid: false,
        errorType: "guardrail",
        error: GUARDRAIL_ERROR_ES,
        message: GUARDRAIL_ERROR_ES,
        error_message: GUARDRAIL_ERROR_ES,
        line: offending.line,
        column: offending.column,
        structCount: defs.length,
        struct_count: defs.length,
        members: [],
        diagnostics: [{
          line: offending.line,
          column: offending.column,
          severity: "error",
          text: GUARDRAIL_ERROR_ES
        }],
        reason: `Detectadas múltiples estructuras (${defs.map(d => d.tag || 'anónima').join(', ')}). Sólo se permite 1 estructura en este visualizador.`
      };
    }

    if (defs.length === 0) {
      return {
        valid: true,
        error_message: "",
        error: "",
        message: "",
        structCount: 0,
        struct_count: 0,
        members: [],
        diagnostics: []
      };
    }

    const mainStruct = defs[0];
    if (mainStruct.kind === 'union') {
      return {
        valid: false,
        errorType: "guardrail",
        error: GUARDRAIL_ERROR_ES,
        message: GUARDRAIL_ERROR_ES,
        error_message: GUARDRAIL_ERROR_ES,
        line: mainStruct.line,
        column: mainStruct.column,
        structCount: 1,
        struct_count: 1,
        members: [],
        diagnostics: [{
          line: mainStruct.line,
          column: mainStruct.column,
          severity: "error",
          text: GUARDRAIL_ERROR_ES
        }],
        reason: "Las uniones no están soportadas en este escenario pedagógico."
      };
    }

    const acceptedNames = new Set([mainStruct.tag, mainStruct.alias].filter(Boolean));
    const bodyOffset = mainStruct.braceStartIndex + 1;
    const body = mainStruct.body;

    // Split statements by ';' respecting nested parentheses and blocks
    let stmtStart = 0;
    let inParenDepth = 0;
    let inBraceDepth = 0;
    const stmts = [];

    for (let i = 0; i < body.length; i++) {
      const ch = body[i];
      if (ch === '(') inParenDepth++;
      else if (ch === ')') inParenDepth = Math.max(0, inParenDepth - 1);
      else if (ch === '{') inBraceDepth++;
      else if (ch === '}') inBraceDepth = Math.max(0, inBraceDepth - 1);
      else if (ch === ';' && inParenDepth === 0 && inBraceDepth === 0) {
        stmts.push({
          raw: body.slice(stmtStart, i),
          startIdx: bodyOffset + stmtStart,
          endIdx: bodyOffset + i
        });
        stmtStart = i + 1;
      }
    }

    if (stmtStart < body.length && body.slice(stmtStart).trim()) {
      stmts.push({
        raw: body.slice(stmtStart),
        startIdx: bodyOffset + stmtStart,
        endIdx: bodyOffset + body.length
      });
    }

    const parsedMembers = [];

    for (const stmtObj of stmts) {
      const rawStmt = stmtObj.raw;
      const leadingMatch = rawStmt.match(/^\s*/);
      const leadingLen = leadingMatch ? leadingMatch[0].length : 0;
      const effectiveStartIdx = stmtObj.startIdx + leadingLen;

      let stmt = rawStmt.trim();
      if (!stmt) continue;

      // Strip C++ access labels
      const accessMatch = stmt.match(/^(public|private|protected)\s*:\s*/);
      if (accessMatch) {
        stmt = stmt.slice(accessMatch[0].length).trim();
      }
      if (!stmt) continue;

      // Reject nested struct or class definitions inside struct body
      if (/\b(struct|class|union)\b\s*([A-Za-z_][A-Za-z0-9_]*)?\s*\{/.test(stmt)) {
        const pos = getLineAndCol(code, effectiveStartIdx);
        return {
          valid: false,
          errorType: "guardrail",
          error: GUARDRAIL_ERROR_ES,
          message: GUARDRAIL_ERROR_ES,
          error_message: GUARDRAIL_ERROR_ES,
          line: pos.line,
          column: pos.column,
          structCount: defs.length,
          struct_count: defs.length,
          members: [],
          diagnostics: [{
            line: pos.line,
            column: pos.column,
            severity: "error",
            text: GUARDRAIL_ERROR_ES
          }],
          reason: "Definición de estructura anidada detectada en el cuerpo del struct."
        };
      }

      // Allow C++ constructor, destructor, or member method
      if (/\(.*\)\s*(\:\s*[^{]+)?\{/.test(stmt) || /~[A-Za-z_][A-Za-z0-9_]*\s*\(/.test(stmt)) {
        continue;
      }

      // Check Case A: Self-referential pointer(s)
      let isSelfPtr = false;
      for (const name of acceptedNames) {
        const prefixRegex = new RegExp(`^(struct\\s+)?${name}\\b`);
        if (prefixRegex.test(stmt)) {
          const rest = stmt.replace(prefixRegex, '').trim();
          const declarators = rest.split(',').map(d => d.trim());
          const allPointers = declarators.every(d => d.startsWith('*'));
          if (allPointers && declarators.length > 0) {
            isSelfPtr = true;
            for (const d of declarators) {
              const nameMatch = d.match(/^\*+\s*([A-Za-z_][A-Za-z0-9_]*)/);
              if (nameMatch) {
                parsedMembers.push({
                  name: nameMatch[1],
                  type: 'self_pointer',
                  raw: stmt,
                  line: getLineAndCol(code, effectiveStartIdx).line
                });
              }
            }
            break;
          }
        }
      }
      if (isSelfPtr) continue;

      // Check Case B: Foreign struct or direct struct composition
      const otherStructMatch = stmt.match(/^(?:struct|class|union)\s+([A-Za-z_][A-Za-z0-9_]*)/);
      if (otherStructMatch) {
        const typeTag = otherStructMatch[1];
        const pos = getLineAndCol(code, effectiveStartIdx);
        return {
          valid: false,
          errorType: "guardrail",
          error: GUARDRAIL_ERROR_ES,
          message: GUARDRAIL_ERROR_ES,
          error_message: GUARDRAIL_ERROR_ES,
          line: pos.line,
          column: pos.column,
          structCount: defs.length,
          struct_count: defs.length,
          members: [],
          diagnostics: [{
            line: pos.line,
            column: pos.column,
            severity: "error",
            text: GUARDRAIL_ERROR_ES
          }],
          reason: acceptedNames.has(typeTag)
            ? `Instancia directa no-puntero del propio struct detectada: ${stmt}`
            : `Estructura externa o puntero ajeno detectado: ${stmt}`
        };
      }

      // Check Case C: Primitive fields (e.g. int data, char val, unsigned long key, arrays)
      const tokens = stmt.split(/[\s*]+/);
      const hasPrimitive = tokens.some(t => PRIMITIVE_TYPES.has(t));

      if (hasPrimitive) {
        let rest = stmt;
        for (const pt of PRIMITIVE_TYPES) {
          rest = rest.replace(new RegExp(`\\b${pt}\\b`, 'g'), '');
        }
        const decls = rest.split(',').map(d => d.trim()).filter(Boolean);
        for (const d of decls) {
          const nameMatch = d.match(/([A-Za-z_][A-Za-z0-9_]*)(?:\s*\[.*\])?(?:\s*:\s*\d+)?$/);
          if (nameMatch) {
            parsedMembers.push({
              name: nameMatch[1],
              type: 'primitive',
              raw: stmt,
              line: getLineAndCol(code, effectiveStartIdx).line
            });
          }
        }
        continue;
      }

      // Case D: Unsupported non-primitive member (e.g. Point pt, std::string name)
      const pos = getLineAndCol(code, effectiveStartIdx);
      return {
        valid: false,
        errorType: "guardrail",
        error: GUARDRAIL_ERROR_ES,
        message: GUARDRAIL_ERROR_ES,
        error_message: GUARDRAIL_ERROR_ES,
        line: pos.line,
        column: pos.column,
        structCount: defs.length,
        struct_count: defs.length,
        members: [],
        diagnostics: [{
          line: pos.line,
          column: pos.column,
          severity: "error",
          text: GUARDRAIL_ERROR_ES
        }],
        reason: `Miembro no-primitivo o composición detectada: ${stmt}`
      };
    }

    return {
      valid: true,
      error_message: "",
      error: "",
      message: "",
      structCount: 1,
      struct_count: 1,
      structName: mainStruct.tag,
      struct_name: mainStruct.tag,
      members: parsedMembers,
      diagnostics: []
    };
  }

  /**
   * Detects whether source code is C or C++ based on weighted syntax markers.
   * Strips comments and string literals to prevent false positives.
   *
   * @param {string} code Source code to analyze
   * @returns {{ detected: "c" | "cpp", confidence: number, cppScore: number, cScore: number, hasDecisiveCpp: boolean, reasons: string[] }}
   */
  function detectLanguage(code) {
    if (!code || typeof code !== 'string') {
      return { detected: "c", confidence: 1.0, cScore: 0, cppScore: 0, hasDecisiveCpp: false, reasons: ["Código vacío"] };
    }

    const clean = sanitizeCodePreservingOffsets(code, true);

    const cppRules = [
      { pattern: /\b(nullptr)\b/g, weight: 12, name: "keyword 'nullptr'", decisive: true },
      { pattern: /(?:u8|L|u|U)?\bR"[^()\s\\]*\(/g, weight: 12, name: "C++ raw string literal", decisive: true },
      { pattern: /\b(new\s+[A-Za-z_]|new\s*\(|new\s*::)/g, weight: 10, name: "operator 'new'", decisive: true },
      { pattern: /\b(delete\s+|delete\[\])/g, weight: 10, name: "operator 'delete'", decisive: true },
      { pattern: /#\s*include\s*<iostream>/g, weight: 12, name: "header <iostream>", decisive: true },
      { pattern: /#\s*include\s*<(vector|string|memory|algorithm|map|set|queue|stack|utility|list|array|tuple|functional|unordered_map|unordered_set)>/g, weight: 10, name: "C++ STL header", decisive: true },
      { pattern: /#\s*include\s*<c(stdio|stdlib|string|stdint|math|assert|stddef|limits|ctype)>/g, weight: 9, name: "C++ C-wrapper header", decisive: true },
      { pattern: /\bstd::/g, weight: 12, name: "namespace 'std::'", decisive: true },
      { pattern: /\b(cout|cin|cerr|endl)\b/g, weight: 7, name: "stream identifier (cout/cin/endl)" },
      { pattern: /(<<\s*(std::)?endl|\b(cout|cin|cerr)\s*<<)/g, weight: 9, name: "stream operator << endl", decisive: true },
      { pattern: /\b(class)\s+[A-Za-z_]/g, weight: 10, name: "keyword 'class'", decisive: true },
      { pattern: /\b(template\s*<)/g, weight: 12, name: "template declaration", decisive: true },
      { pattern: /\b(using\s+namespace\s+\w+)/g, weight: 12, name: "'using namespace ...'", decisive: true },
      { pattern: /\b(public|private|protected)\s*:/g, weight: 9, name: "access specifier (public/private/protected)", decisive: true },
      { pattern: /\b(constexpr|decltype|static_cast|dynamic_cast|reinterpret_cast|const_cast)\b/g, weight: 9, name: "C++ modern keyword / cast", decisive: true },
      { pattern: /\b[A-Za-z_]\w*\s*\*+\s*&\s*[A-Za-z_]\w*/g, weight: 8, name: "C++ pointer reference parameter/variable (Type*&)", decisive: true },
      { pattern: /(?:\bconst\s+[A-Za-z_]\w*|\b(?:void|int|char|bool|float|double|size_t|auto|short|long|unsigned|signed)|\bstd::string|[A-Za-z_]\w*<[^;{}()]+>)\s*(?:\*+\s*)?&\s*[A-Za-z_]\w*(?:\s*[,);=]|$)/g, weight: 8, name: "C++ primitive or const reference (Type&)", decisive: true },
      { pattern: /\b[A-Za-z_]\w*\s*(?:\*+\s*)?&\s*[A-Za-z_]\w*\s*=(?!=)/g, weight: 8, name: "C++ reference variable initialization (Type& var = ...)", decisive: true },
      { pattern: /\b(?:void|int|char|bool|float|double|size_t|[A-Za-z_]\w*)(?:\s*\*+)?\s+(?:[A-Za-z_]\w*::)?[A-Za-z_]\w*\s*\([^;{}]*\b[A-Za-z_]\w*\s*&\s*[A-Za-z_]\w*\s*[,)]/g, weight: 8, name: "C++ reference parameter in function signature", decisive: true },
      { pattern: /~[A-Za-z_][A-Za-z0-9_]*\s*\(/g, weight: 8, name: "destructor syntax", decisive: true }
    ];

    const cRules = [
      { pattern: /#\s*include\s*<stdio\.h>/g, weight: 6, name: "header <stdio.h>" },
      { pattern: /#\s*include\s*<stdlib\.h>/g, weight: 5, name: "header <stdlib.h>" },
      { pattern: /#\s*include\s*<stdbool\.h>/g, weight: 6, name: "header <stdbool.h>" },
      { pattern: /\b(malloc|calloc|realloc|free)\s*\(/g, weight: 7, name: "C allocator (malloc/free)" },
      { pattern: /\bNULL\b/g, weight: 5, name: "macro NULL" },
      { pattern: /\b(printf|scanf|puts|gets|snprintf)\s*\(/g, weight: 5, name: "C stdio function" },
      { pattern: /\bstruct\s+[A-Za-z_][A-Za-z0-9_]*\s*\*/g, weight: 4, name: "explicit 'struct Type*' syntax" }
    ];

    let cppScore = 0;
    const cppMatches = [];
    let hasDecisiveCpp = false;

    for (const rule of cppRules) {
      const matches = clean.match(rule.pattern);
      if (matches && matches.length > 0) {
        const pts = rule.weight * matches.length;
        cppScore += pts;
        cppMatches.push(`${rule.name} (x${matches.length})`);
        if (rule.decisive) hasDecisiveCpp = true;
      }
    }

    let cScore = 0;
    const cMatches = [];
    for (const rule of cRules) {
      const matches = clean.match(rule.pattern);
      if (matches && matches.length > 0) {
        const pts = rule.weight * matches.length;
        cScore += pts;
        cMatches.push(`${rule.name} (x${matches.length})`);
      }
    }

    let detected;
    const reasons = [];

    if (hasDecisiveCpp) {
      detected = "cpp";
      reasons.push(...cppMatches);
    } else if (cppScore > cScore) {
      detected = "cpp";
      reasons.push(...cppMatches);
    } else if (cScore > 0) {
      detected = "c";
      reasons.push(...cMatches);
    } else {
      detected = "c";
      reasons.push("Default fallback (no decisive C++ markers)");
    }

    const totalScore = cppScore + cScore;
    const confidence = totalScore > 0 ? (detected === "cpp" ? cppScore / totalScore : cScore / totalScore) : 0.5;

    return {
      detected,
      confidence: Math.round(confidence * 100) / 100,
      cppScore,
      cScore,
      hasDecisiveCpp,
      reasons
    };
  }

  /**
   * Parses GCC / G++ / Clang compiler stderr into structured diagnostics.
   *
   * @param {string} stderrText Raw stderr from compiler
   * @returns {Array<{ line: number, column: number, severity: string, text: string }>}
   */
  function parseCompilerDiagnostics(stderrText) {
    if (!stderrText || typeof stderrText !== 'string') return [];
    const cleanStderr = stderrText.replace(/\x1b\[[0-9;?]*[a-zA-Z]|\x1b\][^\x07\x1b]*(?:\x07|\x1b\\)/g, '');
    const diagRegex = /^\s*(?:<stdin>|(?:[a-zA-Z]:)?[^:\r\n]+):(\d+):(?:(\d+):)?\s*(error|warning|fatal error|note):\s*(.+)$/gm;
    const diagnostics = [];
    let m;
    while ((m = diagRegex.exec(cleanStderr)) !== null) {
      const line = parseInt(m[1], 10);
      const column = m[2] ? parseInt(m[2], 10) : 1;
      let severity = m[3];
      if (severity === 'fatal error') severity = 'error';
      const text = m[4].trim();
      diagnostics.push({ line, column, severity, text });
    }
    return diagnostics;
  }

  return {
    GUARDRAIL_ERROR_ES,
    PRIMITIVE_TYPES,
    sanitizeCodePreservingOffsets,
    getLineAndCol,
    findStructDefinitions,
    validateStructGuardrails,
    validateGuardrails: validateStructGuardrails,
    detectLanguage,
    classifyLanguage: (code) => detectLanguage(code).detected,
    parseCompilerDiagnostics
  };
}));
