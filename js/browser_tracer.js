/**
 * PtrScope Browser Tracer — Lightweight client-side C/C++ pedagogical interpreter.
 * Used as an automatic fallback when the GCC/GDB backend (/api/trace) is unavailable
 * (e.g. static deployments on Vercel). Emits the exact ExecutionStep[] + addrMap
 * contract produced by server/runner_server.py.
 */
(function (root) {
  "use strict";

  const MAX_STEPS = 250;
  const MAX_CALL_DEPTH = 16;
  const TYPE_KEYWORDS = new Set([
    "int", "long", "short", "char", "float", "double", "bool", "void",
    "unsigned", "signed", "const", "struct", "class", "size_t", "auto"
  ]);
  const CONTROL_KEYWORDS = new Set([
    "if", "else", "while", "for", "return", "break", "continue",
    "typedef", "sizeof", "new", "delete", "nullptr", "NULL", "true", "false"
  ]);

  /* --------------------------------------------------------------------------
   * 1. Tokenizer (preserves 1-based line & column)
   * -------------------------------------------------------------------------- */
  function tokenize(source) {
    const tokens = [];
    const lines = source.split("\n");
    let inBlockComment = false;

    for (let li = 0; li < lines.length; li++) {
      const lineNo = li + 1;
      const line = lines[li];
      let i = 0;

      while (i < line.length) {
        const ch = line[i];

        if (inBlockComment) {
          const endIdx = line.indexOf("*/", i);
          if (endIdx === -1) break;
          inBlockComment = false;
          i = endIdx + 2;
          continue;
        }

        if (ch === " " || ch === "\t" || ch === "\r") {
          i++;
          continue;
        }

        // Preprocessor line (#include, #define, etc.)
        if (ch === "#" && line.slice(0, i).trim() === "") {
          break;
        }

        // Comments
        if (ch === "/" && line[i + 1] === "/") {
          break;
        }
        if (ch === "/" && line[i + 1] === "*") {
          inBlockComment = true;
          i += 2;
          continue;
        }

        // Char literal
        if (ch === "'") {
          const start = i;
          i++;
          let val = "";
          if (line[i] === "\\") {
            const esc = line[i + 1] || "";
            const map = { n: "\n", t: "\t", "0": "\0", "\\": "\\", "'": "'" };
            val = map[esc] !== undefined ? map[esc] : esc;
            i += 2;
          } else {
            val = line[i] || "";
            i++;
          }
          if (line[i] === "'") i++;
          tokens.push({ type: "char", value: val.charCodeAt(0) || 0, line: lineNo, col: start + 1 });
          continue;
        }

        // String literal (skipped/preserved as raw text)
        if (ch === '"') {
          const start = i;
          i++;
          let str = "";
          while (i < line.length && line[i] !== '"') {
            if (line[i] === "\\") {
              str += line[i + 1] || "";
              i += 2;
            } else {
              str += line[i++];
            }
          }
          if (line[i] === '"') i++;
          tokens.push({ type: "string", value: str, line: lineNo, col: start + 1 });
          continue;
        }

        // Number literal
        if (/[0-9]/.test(ch)) {
          const start = i;
          if (ch === "0" && (line[i + 1] === "x" || line[i + 1] === "X")) {
            i += 2;
            while (i < line.length && /[0-9a-fA-F]/.test(line[i])) i++;
            tokens.push({ type: "number", value: parseInt(line.slice(start, i), 16), line: lineNo, col: start + 1 });
          } else {
            while (i < line.length && /[0-9.]/.test(line[i])) i++;
            const raw = line.slice(start, i);
            tokens.push({ type: "number", value: raw.includes(".") ? parseFloat(raw) : parseInt(raw, 10), line: lineNo, col: start + 1 });
          }
          continue;
        }

        // Identifier / keyword
        if (/[a-zA-Z_]/.test(ch)) {
          const start = i;
          while (i < line.length && /[a-zA-Z0-9_]/.test(line[i])) i++;
          const text = line.slice(start, i);
          tokens.push({ type: "ident", value: text, line: lineNo, col: start + 1 });
          continue;
        }

        // Two-char operators
        const two = line.slice(i, i + 2);
        if (["->", "==", "!=", "<=", ">=", "&&", "||", "++", "--", "+=", "-=", "*=", "/=", "<<", ">>", "::"].includes(two)) {
          tokens.push({ type: "punct", value: two, line: lineNo, col: i + 1 });
          i += 2;
          continue;
        }

        // Single-char punctuator
        if ("+-*/%<>=!&|(){}[];,.:~?".includes(ch)) {
          tokens.push({ type: "punct", value: ch, line: lineNo, col: i + 1 });
          i++;
          continue;
        }

        i++;
      }
    }
    return tokens;
  }

  /* --------------------------------------------------------------------------
   * 2. Parser (single self-referential struct + functions + C/C++ statements)
   * -------------------------------------------------------------------------- */
  function createParser(tokens) {
    let pos = 0;

    function peek(offset = 0) {
      return tokens[pos + offset] || null;
    }
    function next() {
      return tokens[pos++] || null;
    }
    function isPunct(val, offset = 0) {
      const t = peek(offset);
      return t && t.type === "punct" && t.value === val;
    }
    function isIdent(val, offset = 0) {
      const t = peek(offset);
      if (!t || t.type !== "ident") return false;
      return val === undefined ? true : t.value === val;
    }
    function expectPunct(val) {
      const t = peek();
      if (!isPunct(val)) {
        const line = t ? t.line : (tokens.length ? tokens[tokens.length - 1].line : 1);
        const col = t ? t.col : 1;
        const found = t ? `'${t.value}'` : "EOF";
        throw { line, col, message: `Expected '${val}', found ${found}` };
      }
      return next();
    }
    function expectIdent() {
      const t = peek();
      if (!t || t.type !== "ident") {
        const line = t ? t.line : 1;
        const col = t ? t.col : 1;
        throw { line, col, message: `Expected identifier, found ${t ? `'${t.value}'` : "EOF"}` };
      }
      return next().value;
    }

    const structInfo = {
      name: null,
      aliases: new Set(),
      fields: [],
      size: 0
    };
    const functions = new Map();

    function isKnownTypeName(name) {
      if (TYPE_KEYWORDS.has(name)) return true;
      if (structInfo.name && name === structInfo.name) return true;
      if (structInfo.aliases.has(name)) return true;
      return false;
    }

    function parseType() {
      let ptrDepth = 0;
      let isStruct = false;
      let base = "";
      while (peek()) {
        if (isIdent("const") || isIdent("unsigned") || isIdent("signed") || isIdent("long") || isIdent("short")) {
          const tok = next().value;
          if (!base && (tok === "unsigned" || tok === "signed" || tok === "long" || tok === "short")) base = tok;
          continue;
        }
        if (isIdent("struct") || isIdent("class")) {
          isStruct = true;
          next();
          if (isIdent() && !isPunct("{")) {
            base = next().value;
          }
          break;
        }
        if (isIdent() && isKnownTypeName(peek().value)) {
          base = next().value;
          if (base === structInfo.name || structInfo.aliases.has(base)) {
            isStruct = true;
          }
          break;
        }
        break;
      }
      while (isPunct("*")) {
        ptrDepth++;
        next();
      }
      return { base: base || "int", isStruct, ptrDepth };
    }

    function looksLikeTypeStart(offset = 0) {
      const t = peek(offset);
      if (!t || t.type !== "ident") return false;
      if (CONTROL_KEYWORDS.has(t.value)) return false;
      return isKnownTypeName(t.value);
    }

    function parseStructDef(isTypedef) {
      const startTok = next(); // struct / class
      let sName = null;
      if (isIdent()) sName = next().value;
      if (!isPunct("{")) {
        // Forward declaration or variable declaration; rewind not needed for simple typedef struct Node Node;
        if (isTypedef && sName && isIdent()) {
          structInfo.aliases.add(next().value);
          if (isPunct(";")) next();
        }
        return;
      }
      expectPunct("{");
      const fields = [];
      let offset = 0;
      while (peek() && !isPunct("}")) {
        if (isIdent("public") || isIdent("private") || isIdent("protected")) {
          next();
          if (isPunct(":")) next();
          continue;
        }
        // Check for constructor inside struct (e.g. Node(int v) : ...)
        const t0 = peek();
        const t1 = peek(1);
        if (t0 && t0.type === "ident" && (t0.value === sName || structInfo.aliases.has(t0.value)) && t1 && t1.type === "punct" && t1.value === "(") {
          // Skip constructor body
          let depth = 0;
          while (peek()) {
            if (isPunct("{")) depth++;
            else if (isPunct("}")) {
              depth--;
              next();
              if (depth === 0) break;
              continue;
            }
            next();
          }
          continue;
        }
        const fType = parseType();
        const names = [];
        while (peek()) {
          let extraPtr = 0;
          while (isPunct("*")) {
            extraPtr++;
            next();
          }
          if (!isIdent()) break;
          names.push({ name: next().value, ptrDepth: fType.ptrDepth + extraPtr });
          if (isPunct(",")) {
            next();
            continue;
          }
          break;
        }
        if (isPunct(";")) next();
        for (const n of names) {
          const isPtr = n.ptrDepth > 0;
          const bytes = isPtr ? 8 : (fType.base === "double" ? 8 : (fType.base === "char" || fType.base === "bool" ? 1 : 4));
          // Align to field size (simplified x86_64 alignment)
          const align = bytes >= 8 ? 8 : bytes;
          if (offset % align !== 0) offset += align - (offset % align);
          fields.push({ name: n.name, type: fType.base, isPtr, ptrDepth: n.ptrDepth, bytes, offset });
          offset += bytes;
        }
      }
      expectPunct("}");
      // Struct trailing padding to 8 bytes if any pointer field
      const structAlign = fields.some((f) => f.bytes === 8) ? 8 : 4;
      if (offset % structAlign !== 0) offset += structAlign - (offset % structAlign);
      if (offset === 0) offset = 8;

      if (sName) structInfo.name = sName;
      if (isTypedef) {
        while (isIdent()) {
          const alias = next().value;
          structInfo.aliases.add(alias);
          if (!structInfo.name) structInfo.name = alias;
          if (isPunct(",")) next();
          else break;
        }
      }
      if (!structInfo.name && startTok) structInfo.name = "Node";
      structInfo.fields = fields;
      structInfo.size = offset;
      if (isPunct(";")) next();
    }

    function parseParamList() {
      expectPunct("(");
      const params = [];
      if (isPunct(")")) {
        next();
        return params;
      }
      if (isIdent("void") && isPunct(")", 1)) {
        next();
        next();
        return params;
      }
      while (peek() && !isPunct(")")) {
        const type = parseType();
        if (isPunct("&")) {
          // Reference parameter not modeled directly; skip marker
          next();
        }
        const name = isIdent() ? next().value : `arg${params.length}`;
        params.push({ name, type });
        if (isPunct(",")) next();
        else break;
      }
      expectPunct(")");
      return params;
    }

    function parseBlock() {
      expectPunct("{");
      const stmts = [];
      while (peek() && !isPunct("}")) {
        if (isPunct(";")) {
          next();
          continue;
        }
        stmts.push(parseStatement());
      }
      expectPunct("}");
      return { kind: "block", stmts };
    }

    function parseStatement() {
      const t = peek();
      if (!t) return { kind: "empty", line: 1 };

      if (isPunct("{")) return parseBlock();

      if (isIdent("return")) {
        const line = next().line;
        let expr = null;
        if (!isPunct(";")) expr = parseExpression();
        expectPunct(";");
        return { kind: "return", expr, line };
      }

      if (isIdent("if")) {
        const line = next().line;
        expectPunct("(");
        const test = parseExpression();
        expectPunct(")");
        const consequent = parseStatement();
        let alternate = null;
        if (isIdent("else")) {
          next();
          alternate = parseStatement();
        }
        return { kind: "if", test, consequent, alternate, line };
      }

      if (isIdent("while")) {
        const line = next().line;
        expectPunct("(");
        const test = parseExpression();
        expectPunct(")");
        const body = parseStatement();
        return { kind: "while", test, body, line };
      }

      if (isIdent("for")) {
        const line = next().line;
        expectPunct("(");
        let init = null;
        if (!isPunct(";")) {
          if (looksLikeTypeStart()) {
            init = parseVarDecl(true);
          } else {
            init = { kind: "expr", expr: parseExpression(), line };
            expectPunct(";");
          }
        } else {
          next();
        }
        let test = null;
        if (!isPunct(";")) test = parseExpression();
        expectPunct(";");
        let update = null;
        if (!isPunct(")")) update = parseExpression();
        expectPunct(")");
        const body = parseStatement();
        return { kind: "for", init, test, update, body, line };
      }

      if (isIdent("delete")) {
        const line = next().line;
        if (isPunct("[")) {
          next();
          if (isPunct("]")) next();
        }
        const expr = parseExpression();
        expectPunct(";");
        return { kind: "delete", expr, line };
      }

      if (looksLikeTypeStart()) {
        // Disambiguate cast or expression? At statement start, known types declare vars.
        return parseVarDecl(true);
      }

      const line = t.line;
      const expr = parseExpression();
      expectPunct(";");
      return { kind: "expr", expr, line };
    }

    function parseVarDecl(consumeSemi) {
      const line = peek().line;
      const baseType = parseType();
      const decls = [];
      while (peek()) {
        let extraPtr = 0;
        while (isPunct("*")) {
          extraPtr++;
          next();
        }
        const name = expectIdent();
        let init = null;
        if (isPunct("=")) {
          next();
          init = parseExpression();
        }
        decls.push({
          name,
          type: {
            base: baseType.base,
            isStruct: baseType.isStruct,
            ptrDepth: baseType.ptrDepth + extraPtr
          },
          init
        });
        if (isPunct(",")) {
          next();
          continue;
        }
        break;
      }
      if (consumeSemi) expectPunct(";");
      return { kind: "decl", decls, line };
    }

    function parseExpression() {
      return parseAssign();
    }

    function parseAssign() {
      const left = parseLogicalOr();
      const t = peek();
      if (t && t.type === "punct" && ["=", "+=", "-=", "*=", "/="].includes(t.value)) {
        const op = next().value;
        const right = parseAssign();
        return { kind: "assign", op, left, right, line: t.line };
      }
      return left;
    }

    function parseLogicalOr() {
      let left = parseLogicalAnd();
      while (isPunct("||")) {
        const op = next().value;
        left = { kind: "binary", op, left, right: parseLogicalAnd() };
      }
      return left;
    }

    function parseLogicalAnd() {
      let left = parseEquality();
      while (isPunct("&&")) {
        const op = next().value;
        left = { kind: "binary", op, left, right: parseEquality() };
      }
      return left;
    }

    function parseEquality() {
      let left = parseRelational();
      while (isPunct("==") || isPunct("!=")) {
        const op = next().value;
        left = { kind: "binary", op, left, right: parseRelational() };
      }
      return left;
    }

    function parseRelational() {
      let left = parseAdditive();
      while (isPunct("<") || isPunct("<=") || isPunct(">") || isPunct(">=")) {
        const op = next().value;
        left = { kind: "binary", op, left, right: parseAdditive() };
      }
      return left;
    }

    function parseAdditive() {
      let left = parseMultiplicative();
      while (isPunct("+") || isPunct("-")) {
        const op = next().value;
        left = { kind: "binary", op, left, right: parseMultiplicative() };
      }
      return left;
    }

    function parseMultiplicative() {
      let left = parseUnary();
      while (isPunct("*") || isPunct("/") || isPunct("%")) {
        const op = next().value;
        left = { kind: "binary", op, left, right: parseUnary() };
      }
      return left;
    }

    function looksLikeCast() {
      if (!isPunct("(")) return false;
      let i = 1;
      const t = peek(i);
      if (!t || t.type !== "ident" || !isKnownTypeName(t.value)) return false;
      while (peek(i) && ((peek(i).type === "ident" && isKnownTypeName(peek(i).value)) || isPunct("*", i))) {
        i++;
      }
      return isPunct(")", i);
    }

    function parseUnary() {
      const t = peek();
      if (!t) throw { line: 1, col: 1, message: "Unexpected end of expression" };

      if (looksLikeCast()) {
        next(); // (
        parseType();
        expectPunct(")");
        return parseUnary();
      }

      if (isIdent("sizeof")) {
        next();
        if (isPunct("(")) {
          next();
          if (looksLikeTypeStart()) {
            const ty = parseType();
            expectPunct(")");
            return { kind: "sizeof", type: ty };
          }
          const inner = parseExpression();
          expectPunct(")");
          return { kind: "sizeof", expr: inner };
        }
        return { kind: "sizeof", expr: parseUnary() };
      }

      if (isIdent("new")) {
        const line = next().line;
        const type = parseType();
        let args = [];
        if (isPunct("(")) {
          next();
          while (peek() && !isPunct(")")) {
            args.push(parseExpression());
            if (isPunct(",")) next();
            else break;
          }
          expectPunct(")");
        } else if (isPunct("{")) {
          next();
          while (peek() && !isPunct("}")) {
            args.push(parseExpression());
            if (isPunct(",")) next();
            else break;
          }
          expectPunct("}");
        }
        return { kind: "new", type, args, line };
      }

      if (t.type === "punct" && ["&", "*", "-", "!", "++", "--"].includes(t.value)) {
        const op = next().value;
        return { kind: "unary", op, arg: parseUnary(), line: t.line };
      }

      return parsePostfix();
    }

    function parsePostfix() {
      let expr = parsePrimary();
      while (peek()) {
        if (isPunct("(")) {
          next();
          const args = [];
          while (peek() && !isPunct(")")) {
            args.push(parseExpression());
            if (isPunct(",")) next();
            else break;
          }
          expectPunct(")");
          expr = { kind: "call", callee: expr, args, line: expr.line || (peek() ? peek().line : 1) };
        } else if (isPunct("->")) {
          const line = next().line;
          const field = expectIdent();
          expr = { kind: "member", object: expr, field, viaPtr: true, line };
        } else if (isPunct(".")) {
          const line = next().line;
          const field = expectIdent();
          expr = { kind: "member", object: expr, field, viaPtr: false, line };
        } else if (isPunct("++") || isPunct("--")) {
          const op = next().value;
          expr = { kind: "postfix", op, arg: expr, line: expr.line || 1 };
        } else {
          break;
        }
      }
      return expr;
    }

    function parsePrimary() {
      const t = peek();
      if (!t) throw { line: 1, col: 1, message: "Unexpected end of input" };

      if (t.type === "number" || t.type === "char") {
        next();
        return { kind: "literal", value: t.value, line: t.line };
      }
      if (t.type === "string") {
        next();
        return { kind: "string", value: t.value, line: t.line };
      }
      if (t.type === "ident") {
        if (t.value === "NULL" || t.value === "nullptr") {
          next();
          return { kind: "null", line: t.line };
        }
        if (t.value === "true") {
          next();
          return { kind: "literal", value: 1, line: t.line };
        }
        if (t.value === "false") {
          next();
          return { kind: "literal", value: 0, line: t.line };
        }
        next();
        return { kind: "ident", name: t.value, line: t.line };
      }
      if (isPunct("(")) {
        next();
        const inner = parseExpression();
        expectPunct(")");
        return inner;
      }
      throw { line: t.line, col: t.col, message: `Unexpected token '${t.value}'` };
    }

    // Parse top-level declarations
    while (peek()) {
      if (isPunct(";")) {
        next();
        continue;
      }
      if (isIdent("using")) {
        while (peek() && !isPunct(";")) next();
        if (isPunct(";")) next();
        continue;
      }
      if (isIdent("typedef")) {
        next();
        if (isIdent("struct") || isIdent("class")) {
          parseStructDef(true);
        } else {
          while (peek() && !isPunct(";")) next();
          if (isPunct(";")) next();
        }
        continue;
      }
      if ((isIdent("struct") || isIdent("class")) && (isPunct("{", 1) || isPunct("{", 2))) {
        parseStructDef(false);
        continue;
      }
      if (looksLikeTypeStart()) {
        const retType = parseType();
        if (!isIdent()) continue;
        const name = next().value;
        if (isPunct("(")) {
          const params = parseParamList();
          if (isPunct(";")) {
            next(); // forward prototype
            continue;
          }
          const body = parseBlock();
          functions.set(name, { name, retType, params, body });
          continue;
        }
        // Skip global variable decl
        while (peek() && !isPunct(";")) next();
        if (isPunct(";")) next();
        continue;
      }
      next();
    }

    return { structInfo, functions };
  }

  /* --------------------------------------------------------------------------
   * 3. Interpreter & Step Snapshot Builder
   * -------------------------------------------------------------------------- */
  function toHexAddr(num) {
    return "0x" + num.toString(16);
  }

  function getCellColor(name, idx) {
    const n = name.toLowerCase();
    if (n.includes("headref") || n.includes("ref") || n.includes("pptr")) return ["ptr-color-headref", "ptr-headref"];
    if (n.includes("head") || n === "root" || n === "primero" || n === "top") return ["ptr-color-head", "ptr-head"];
    if (n.includes("tail") || n.includes("last") || n === "ultimo") return ["ptr-color-tail", "ptr-tail"];
    if (n.includes("newnode") || n.includes("nuevo") || n === "node" || n === "curr" || n === "temp" || n === "first" || n === "second") {
      return ["ptr-color-newnode", "ptr-newnode"];
    }
    if (n.includes("prev") || n.includes("anterior")) return ["ptr-color-prev", "ptr-prev"];
    if (n.includes("next") || n.includes("siguiente")) return ["ptr-color-next", "ptr-next"];
    const palette = [
      ["ptr-color-head", "ptr-head"],
      ["ptr-color-newnode", "ptr-newnode"],
      ["ptr-color-headref", "ptr-headref"],
      ["ptr-color-next", "ptr-next"],
      ["ptr-color-prev", "ptr-prev"]
    ];
    return palette[idx % palette.length];
  }

  function interpret(ast, lang) {
    const { structInfo, functions } = ast;
    const mainFn = functions.get("main");
    if (!mainFn) {
      return {
        success: false,
        errorType: "compiler",
        lang,
        message: "Missing main() entry point.",
        diagnostics: [{ line: 1, column: 1, severity: "error", text: "Undefined reference to main()" }],
        raw: "error: undefined reference to 'main'"
      };
    }

    let nextStackAddr = 0x7fff00001000;
    let nextHeapAddr = 0x55a000;
    const segStackMap = new Map();
    const segHeapMap = new Map();
    let segStackOffset = 0x100;
    let segHeapOffset = 0x100;
    const addrMap = {};

    function registerStackAddr(hex) {
      if (!segStackMap.has(hex)) {
        const seg = "S" + segStackOffset.toString(16).toUpperCase();
        segStackOffset += 8;
        segStackMap.set(hex, seg);
        addrMap[hex] = { segmented: seg };
      }
    }

    function registerHeapAddr(hex, size) {
      if (!segHeapMap.has(hex)) {
        const seg = "H" + segHeapOffset.toString(16).toUpperCase();
        segHeapOffset += Math.max(0x10, size || 16);
        segHeapMap.set(hex, seg);
        addrMap[hex] = { segmented: seg };
      }
    }

    const callStack = []; // [{ frame, vars: Map<name, cell>, callSite, isExiting }]
    const heapBlocks = new Map(); // hex -> { addr, size, members: Map<name, { value, isPtr, isInitialized, offset }> }
    const heapOrder = [];
    const steps = [];

    function allocStackCell(name, type, rawVal) {
      const isPtr = type.ptrDepth > 0;
      const addrNum = nextStackAddr;
      nextStackAddr += 8;
      const hex = toHexAddr(addrNum);
      registerStackAddr(hex);
      const val = rawVal !== undefined ? rawVal : (isPtr ? "0x0" : 0);
      return {
        name,
        addr: hex,
        bytes: isPtr ? 8 : (type.base === "double" ? 8 : (type.base === "char" || type.base === "bool" ? 1 : 4)),
        isPtr,
        ptrDepth: type.ptrDepth,
        baseType: type.base,
        value: val
      };
    }

    function allocHeapNode(zeroInit, initArgs) {
      const addrNum = nextHeapAddr;
      nextHeapAddr += 0x10;
      const hex = toHexAddr(addrNum);
      const fields = structInfo.fields.length ? structInfo.fields : [
        { name: "data", type: "int", isPtr: false, ptrDepth: 0, bytes: 4, offset: 0 },
        { name: "next", type: "Node", isPtr: true, ptrDepth: 1, bytes: 8, offset: 8 }
      ];
      const size = structInfo.size || 16;
      registerHeapAddr(hex, size);

      const members = new Map();
      fields.forEach((f, idx) => {
        let value = f.isPtr ? "0x0" : 0;
        let isInitialized = zeroInit;
        if (initArgs && initArgs.length > 0 && idx < initArgs.length) {
          value = initArgs[idx];
          isInitialized = true;
        }
        members.set(f.name, {
          name: f.name,
          offset: f.offset,
          isPtr: f.isPtr,
          isInitialized,
          value
        });
      });

      const block = { addr: hex, size, fields, members };
      heapBlocks.set(hex, block);
      heapOrder.push(hex);
      return hex;
    }

    function lookupCell(name) {
      if (!callStack.length) return null;
      const top = callStack[callStack.length - 1];
      return top.vars.get(name) || null;
    }

    function findSlotByAddr(addrHex) {
      for (const frame of callStack) {
        for (const cell of frame.vars.values()) {
          if (cell.addr === addrHex) return { kind: "stack", cell };
        }
      }
      if (heapBlocks.has(addrHex)) {
        return { kind: "heap", block: heapBlocks.get(addrHex) };
      }
      return null;
    }

    function resolveLValue(expr) {
      if (expr.kind === "ident") {
        const cell = lookupCell(expr.name);
        if (!cell) throw { line: expr.line, col: 1, message: `Undeclared identifier '${expr.name}'` };
        return {
          addr: cell.addr,
          isPtr: cell.isPtr,
          get: () => cell.value,
          set: (v) => { cell.value = v; }
        };
      }
      if (expr.kind === "unary" && expr.op === "*") {
        const targetAddr = evalExpr(expr.arg);
        const slot = findSlotByAddr(targetAddr);
        if (!slot || slot.kind !== "stack") {
          throw { line: expr.line, col: 1, message: "Invalid pointer dereference" };
        }
        return {
          addr: slot.cell.addr,
          isPtr: slot.cell.isPtr,
          get: () => slot.cell.value,
          set: (v) => { slot.cell.value = v; }
        };
      }
      if (expr.kind === "member") {
        const objVal = evalExpr(expr.object);
        const block = heapBlocks.get(objVal);
        if (!block) {
          throw { line: expr.line, col: 1, message: `Null or invalid member access '->${expr.field}'` };
        }
        const member = block.members.get(expr.field);
        if (!member) {
          throw { line: expr.line, col: 1, message: `Struct has no member '${expr.field}'` };
        }
        return {
          isPtr: member.isPtr,
          get: () => member.value,
          set: (v) => { member.value = v; member.isInitialized = true; }
        };
      }
      throw { line: expr.line || 1, col: 1, message: "Expression is not assignable" };
    }

    function isTruthy(val) {
      if (val === "0x0" || val === "0" || val === null || val === undefined || val === false) return false;
      if (typeof val === "number") return val !== 0;
      return Boolean(val);
    }

    function normalizeNumeric(val) {
      if (typeof val === "number") return val;
      if (val === "0x0" || val === "NULL" || val === "nullptr") return 0;
      return Number(val) || 0;
    }

    function evalExpr(expr) {
      if (!expr) return 0;
      if (expr.kind === "literal") return expr.value;
      if (expr.kind === "null") return "0x0";
      if (expr.kind === "string") return expr.value;

      if (expr.kind === "sizeof") {
        if (expr.type && expr.type.ptrDepth > 0) return 8;
        return structInfo.size || 16;
      }

      if (expr.kind === "ident") {
        const cell = lookupCell(expr.name);
        if (!cell) throw { line: expr.line, col: 1, message: `Undeclared identifier '${expr.name}'` };
        return cell.value;
      }

      if (expr.kind === "unary") {
        if (expr.op === "&") {
          const lv = resolveLValue(expr.arg);
          return lv.addr;
        }
        if (expr.op === "*") {
          const targetAddr = evalExpr(expr.arg);
          const slot = findSlotByAddr(targetAddr);
          if (!slot || slot.kind !== "stack") {
            throw { line: expr.line, col: 1, message: "Null or invalid pointer dereference" };
          }
          return slot.cell.value;
        }
        if (expr.op === "-") return -normalizeNumeric(evalExpr(expr.arg));
        if (expr.op === "!") return isTruthy(evalExpr(expr.arg)) ? 0 : 1;
        if (expr.op === "++" || expr.op === "--") {
          const lv = resolveLValue(expr.arg);
          const next = normalizeNumeric(lv.get()) + (expr.op === "++" ? 1 : -1);
          lv.set(next);
          return next;
        }
      }

      if (expr.kind === "postfix") {
        const lv = resolveLValue(expr.arg);
        const cur = normalizeNumeric(lv.get());
        lv.set(cur + (expr.op === "++" ? 1 : -1));
        return cur;
      }

      if (expr.kind === "member") {
        const objVal = evalExpr(expr.object);
        const block = heapBlocks.get(objVal);
        if (!block) {
          throw { line: expr.line, col: 1, message: `Null or invalid pointer dereference on '${expr.field}'` };
        }
        const member = block.members.get(expr.field);
        if (!member) throw { line: expr.line, col: 1, message: `Struct has no member '${expr.field}'` };
        return member.value;
      }

      if (expr.kind === "binary") {
        if (expr.op === "&&") return isTruthy(evalExpr(expr.left)) && isTruthy(evalExpr(expr.right)) ? 1 : 0;
        if (expr.op === "||") return isTruthy(evalExpr(expr.left)) || isTruthy(evalExpr(expr.right)) ? 1 : 0;
        const lv = evalExpr(expr.left);
        const rv = evalExpr(expr.right);
        if (expr.op === "==") return (lv === rv || (String(lv) === String(rv)) || (lv === "0x0" && rv === 0) || (lv === 0 && rv === "0x0")) ? 1 : 0;
        if (expr.op === "!=") return (lv !== rv && String(lv) !== String(rv) && !(lv === "0x0" && rv === 0) && !(lv === 0 && rv === "0x0")) ? 1 : 0;
        const ln = normalizeNumeric(lv);
        const rn = normalizeNumeric(rv);
        switch (expr.op) {
          case "+": return ln + rn;
          case "-": return ln - rn;
          case "*": return ln * rn;
          case "/": return rn === 0 ? 0 : Math.trunc(ln / rn);
          case "%": return rn === 0 ? 0 : ln % rn;
          case "<": return ln < rn ? 1 : 0;
          case "<=": return ln <= rn ? 1 : 0;
          case ">": return ln > rn ? 1 : 0;
          case ">=": return ln >= rn ? 1 : 0;
        }
      }

      if (expr.kind === "assign") {
        const lv = resolveLValue(expr.left);
        let rv = evalExpr(expr.right);
        if (lv.isPtr && (rv === 0 || rv === "0")) rv = "0x0";
        if (expr.op === "=") {
          lv.set(rv);
          return rv;
        }
        const cur = normalizeNumeric(lv.get());
        const rhs = normalizeNumeric(rv);
        const out = expr.op === "+=" ? cur + rhs : expr.op === "-=" ? cur - rhs : expr.op === "*=" ? cur * rhs : (rhs === 0 ? 0 : Math.trunc(cur / rhs));
        lv.set(out);
        return out;
      }

      if (expr.kind === "new") {
        const args = expr.args.map((a) => evalExpr(a));
        return allocHeapNode(expr.args.length === 0, args);
      }

      if (expr.kind === "call") {
        const name = expr.callee.kind === "ident" ? expr.callee.name : "";
        if (name === "malloc") {
          return allocHeapNode(false, []);
        }
        if (name === "calloc") {
          return allocHeapNode(true, []);
        }
        if (name === "free") {
          const ptr = expr.args.length ? evalExpr(expr.args[0]) : "0x0";
          if (ptr && ptr !== "0x0" && heapBlocks.has(ptr)) {
            heapBlocks.delete(ptr);
            const idx = heapOrder.indexOf(ptr);
            if (idx !== -1) heapOrder.splice(idx, 1);
          }
          return 0;
        }
        if (name === "printf" || name === "puts" || name === "putchar") {
          return 0;
        }
        const fn = functions.get(name);
        if (!fn) {
          throw { line: expr.line, col: 1, message: `Unsupported or undeclared function '${name}'` };
        }
        if (callStack.length >= MAX_CALL_DEPTH) {
          throw { line: expr.line, col: 1, message: "Maximum call stack depth exceeded" };
        }
        const argVals = expr.args.map((a) => evalExpr(a));
        return invokeFunction(fn, argVals, expr.line);
      }

      return 0;
    }

    function captureSnapshot(line, opts = {}) {
      if (steps.length >= MAX_STEPS) {
        throw { line, col: 1, message: `Trace step limit (${MAX_STEPS}) reached.` };
      }

      // 1. Build stack frames & cells
      const processedStack = [];
      const stackCellsByAddr = new Map();
      const allStackCells = [];

      for (let fi = 0; fi < callStack.length; fi++) {
        const frame = callStack[fi];
        const pCells = [];
        let ci = 0;
        for (const cell of frame.vars.values()) {
          const cId = `c-${frame.frame.toLowerCase()}-${cell.name.toLowerCase().replace(/_/g, "")}`;
          const valStr = cell.isPtr ? String(cell.value) : String(cell.value);
          const isNull = cell.isPtr && (valStr === "0x0" || valStr === "0" || valStr === "NULL");
          const [ptrClass, arrowClass] = getCellColor(cell.name, ci);
          const pCell = {
            id: cId,
            name: cell.name,
            addr: cell.addr,
            val: valStr,
            bytes: cell.bytes,
            aliases: [cell.name],
            isPtr: cell.isPtr,
            isNull,
            ptrClass: cell.isPtr ? ptrClass : null,
            arrowClass: cell.isPtr ? arrowClass : null
          };
          pCells.push(pCell);
          allStackCells.push(pCell);
          stackCellsByAddr.set(cell.addr, pCell);
          ci++;
        }
        processedStack.push({
          frame: frame.frame,
          isExiting: Boolean(frame.isExiting),
          cells: pCells
        });
      }

      // Stack-to-stack alias propagation (e.g. headRef -> &head)
      for (const cell of allStackCells) {
        if (cell.isPtr && !cell.isNull && stackCellsByAddr.has(cell.val)) {
          const target = stackCellsByAddr.get(cell.val);
          const alias = `*${cell.name}`;
          if (!target.aliases.includes(alias)) target.aliases.push(alias);
        }
      }

      // 2. Build heap blocks
      const processedHeap = [];
      const heapByAddr = new Map();

      for (const hex of heapOrder) {
        const b = heapBlocks.get(hex);
        if (!b) continue;
        const cleanAddr = hex.toLowerCase().replace("0x", "");
        const bId = `h-${cleanAddr}`;
        let hasPrev = false;
        let hasNext = false;
        const members = [];

        for (const f of b.fields) {
          const m = b.members.get(f.name);
          const mVal = m.isInitialized ? String(m.value) : "?";
          const mIsNull = m.isPtr && m.isInitialized && (mVal === "0x0" || mVal === "0" || mVal === "NULL");
          let ptrCls = null;
          if (m.isPtr) {
            const lower = m.name.toLowerCase();
            if (lower === "next" || lower === "siguiente") {
              ptrCls = "ptr-color-next";
              hasNext = true;
            } else if (lower === "prev" || lower === "previous" || lower === "anterior") {
              ptrCls = "ptr-color-prev";
              hasPrev = true;
            } else {
              ptrCls = "ptr-color-next";
            }
          }
          members.push({
            name: m.name,
            offset: m.offset,
            value: mVal,
            isPtr: m.isPtr,
            isNull: mIsNull,
            isInitialized: m.isInitialized,
            ptrClass: ptrCls,
            aliases: []
          });
        }

        const pBlock = {
          id: bId,
          addr: hex,
          size: `${b.size} B`,
          isDoubly: hasPrev && hasNext,
          isLeak: false,
          aliases: [],
          members
        };
        processedHeap.push(pBlock);
        heapByAddr.set(hex, pBlock);
      }

      // 3. BFS reachability from active stack frames
      const queue = [];
      for (const cell of allStackCells) {
        if (cell.isPtr && !cell.isNull && heapByAddr.has(cell.val)) {
          queue.push({ addr: cell.val, path: cell.name, depth: 0 });
        }
      }
      const pathsByBlock = new Map();
      const visited = new Set();

      while (queue.length > 0) {
        const curr = queue.shift();
        const key = `${curr.path}:${curr.addr}`;
        if (visited.has(key)) continue;
        visited.add(key);

        if (!pathsByBlock.has(curr.addr)) pathsByBlock.set(curr.addr, []);
        pathsByBlock.get(curr.addr).push(curr.path);

        if (curr.depth < 2) {
          const blk = heapByAddr.get(curr.addr);
          if (blk) {
            for (const m of blk.members) {
              if (m.isPtr && !m.isNull && heapByAddr.has(m.value)) {
                if (curr.path.endsWith("->prev") && m.name === "next") continue;
                if (curr.path.endsWith("->next") && m.name === "prev") continue;
                queue.push({ addr: m.value, path: `${curr.path}->${m.name}`, depth: curr.depth + 1 });
              }
            }
          }
        }
      }

      // 4. Aliases & leak detection
      let stepHasLeak = false;
      for (const blk of processedHeap) {
        const rawPaths = Array.from(new Set(pathsByBlock.get(blk.addr) || []));
        if (!rawPaths.length) {
          blk.isLeak = true;
          blk.aliases = ["LEAK_REF"];
          stepHasLeak = true;
        } else {
          rawPaths.sort((a, b) => {
            const ah = a.split("->").length - 1;
            const bh = b.split("->").length - 1;
            if (ah !== bh) return ah - bh;
            const ap = a.split("->").slice(1).filter((p) => ["prev", "previous", "anterior"].includes(p)).length;
            const bp = b.split("->").slice(1).filter((p) => ["prev", "previous", "anterior"].includes(p)).length;
            if (ap !== bp) return ap - bp;
            return a.length - b.length || a.localeCompare(b);
          });
          blk.aliases = rawPaths.slice(0, 2).map((p) => (p.includes("->") ? `*(${p})` : `*${p}`));
          for (const m of blk.members) {
            const exprs = [];
            for (const p of rawPaths) {
              const e = `${p}->${m.name}`;
              if ((e.match(/->/g) || []).length <= 2) exprs.push(e);
            }
            const unique = Array.from(new Set(exprs)).sort((a, b) => {
              const ah = (a.match(/->/g) || []).length;
              const bh = (b.match(/->/g) || []).length;
              return ah - bh || a.length - b.length || a.localeCompare(b);
            });
            m.aliases = unique.slice(0, 2);
          }
        }
      }

      // 5. Arrows (stack->stack, stack->heap, heap->heap)
      const arrows = [];
      for (const cell of allStackCells) {
        if (cell.isPtr && !cell.isNull && stackCellsByAddr.has(cell.val)) {
          const target = stackCellsByAddr.get(cell.val);
          arrows.push({
            from: cell.id,
            fromDock: "left",
            to: target.id,
            toDock: "right",
            type: "bezier-left",
            colorClass: cell.arrowClass
          });
        }
      }

      const dockAlloc = new Map();
      for (const cell of allStackCells) {
        if (cell.isPtr && !cell.isNull && heapByAddr.has(cell.val)) {
          const target = heapByAddr.get(cell.val);
          let toDock = "top-left";
          if (cell.id.endsWith("head")) toDock = "top-left";
          else if (cell.id.endsWith("tail")) toDock = "top";
          else {
            const used = dockAlloc.get(target.id) || [];
            if (!used.includes("top-left")) toDock = "top-left";
            else if (!used.includes("top")) toDock = "top";
            else toDock = "top-right";
          }
          if (!dockAlloc.has(target.id)) dockAlloc.set(target.id, []);
          dockAlloc.get(target.id).push(toDock);
          arrows.push({
            from: cell.id,
            fromDock: "bottom",
            to: target.id,
            toDock,
            type: "bezier-down",
            colorClass: cell.arrowClass
          });
        }
      }

      for (const blk of processedHeap) {
        for (const m of blk.members) {
          if (m.isPtr && !m.isNull && heapByAddr.has(m.value)) {
            const target = heapByAddr.get(m.value);
            const norm = m.name.toLowerCase().replace(/_/g, "");
            if (["left", "leftchild", "izquierda", "izquierdo"].includes(norm)) {
              arrows.push({
                from: `${blk.id}-${m.name}`,
                fromDock: "bottom",
                to: target.id,
                toDock: "top",
                type: "tree-child",
                colorClass: "ptr-next"
              });
            } else if (["right", "rightchild", "derecha", "derecho"].includes(norm)) {
              arrows.push({
                from: `${blk.id}-${m.name}`,
                fromDock: "bottom",
                to: target.id,
                toDock: "top",
                type: "tree-child",
                colorClass: "ptr-prev"
              });
            } else if (norm === "prev" || norm === "previous" || norm === "anterior") {
              arrows.push({
                from: `${blk.id}-${m.name}`,
                fromDock: "left",
                to: target.id,
                toDock: "right",
                type: "bezier-horizontal",
                colorClass: "ptr-prev"
              });
            } else {
              arrows.push({
                from: `${blk.id}-${m.name}`,
                fromDock: "right",
                to: target.id,
                toDock: "left",
                type: "bezier-horizontal",
                colorClass: "ptr-next"
              });
            }
          }
        }
      }

      steps.push({
        line,
        callSite: opts.callSite || (callStack.length > 1 ? callStack[callStack.length - 1].callSite : undefined),
        isCallEntry: Boolean(opts.isCallEntry),
        isExiting: Boolean(opts.isExiting),
        isLeak: stepHasLeak,
        stack: processedStack,
        heap: processedHeap,
        arrows
      });
    }

    function execStmt(stmt) {
      if (!stmt || stmt.kind === "empty") return { returned: false };

      if (stmt.kind === "block") {
        for (const s of stmt.stmts) {
          const res = execStmt(s);
          if (res.returned) return res;
        }
        return { returned: false };
      }

      if (stmt.kind === "decl") {
        const top = callStack[callStack.length - 1];
        for (const d of stmt.decls) {
          let val = d.type.ptrDepth > 0 ? "0x0" : 0;
          if (d.init) {
            val = evalExpr(d.init);
            if (d.type.ptrDepth > 0 && (val === 0 || val === "0")) val = "0x0";
          }
          top.vars.set(d.name, allocStackCell(d.name, d.type, val));
        }
        captureSnapshot(stmt.line);
        return { returned: false };
      }

      if (stmt.kind === "expr") {
        evalExpr(stmt.expr);
        captureSnapshot(stmt.line);
        return { returned: false };
      }

      if (stmt.kind === "delete") {
        const ptr = evalExpr(stmt.expr);
        if (ptr && ptr !== "0x0" && heapBlocks.has(ptr)) {
          heapBlocks.delete(ptr);
          const idx = heapOrder.indexOf(ptr);
          if (idx !== -1) heapOrder.splice(idx, 1);
        }
        captureSnapshot(stmt.line);
        return { returned: false };
      }

      if (stmt.kind === "if") {
        if (isTruthy(evalExpr(stmt.test))) return execStmt(stmt.consequent);
        if (stmt.alternate) return execStmt(stmt.alternate);
        return { returned: false };
      }

      if (stmt.kind === "while") {
        while (isTruthy(evalExpr(stmt.test))) {
          const res = execStmt(stmt.body);
          if (res.returned) return res;
        }
        return { returned: false };
      }

      if (stmt.kind === "for") {
        if (stmt.init) execStmt(stmt.init);
        while (!stmt.test || isTruthy(evalExpr(stmt.test))) {
          const res = execStmt(stmt.body);
          if (res.returned) return res;
          if (stmt.update) evalExpr(stmt.update);
        }
        return { returned: false };
      }

      if (stmt.kind === "return") {
        const val = stmt.expr ? evalExpr(stmt.expr) : 0;
        const top = callStack[callStack.length - 1];
        top.isExiting = true;
        captureSnapshot(stmt.line, { isExiting: true });
        return { returned: true, value: val };
      }

      return { returned: false };
    }

    function invokeFunction(fn, argVals, callSite) {
      const frame = {
        frame: `${fn.name}()`,
        vars: new Map(),
        callSite,
        isExiting: false
      };
      fn.params.forEach((p, idx) => {
        let v = argVals[idx];
        if (p.type.ptrDepth > 0 && (v === 0 || v === "0" || v === undefined)) v = "0x0";
        frame.vars.set(p.name, allocStackCell(p.name, p.type, v));
      });
      callStack.push(frame);
      if (fn.name !== "main") {
        const entryLine = fn.body.stmts.length ? fn.body.stmts[0].line : callSite;
        captureSnapshot(entryLine, { callSite, isCallEntry: true });
      }
      const res = execStmt(fn.body);
      if (!res.returned) {
        frame.isExiting = true;
        const endLine = fn.body.stmts.length ? fn.body.stmts[fn.body.stmts.length - 1].line : callSite;
        captureSnapshot(endLine, { isExiting: true });
      }
      callStack.pop();
      return res.value;
    }

    try {
      invokeFunction(mainFn, [], undefined);
      if (!steps.length) {
        steps.push({ line: 1, stack: [], heap: [], arrows: [] });
      }
      return {
        success: true,
        engine: "browser",
        lang,
        steps,
        addrMap,
        compilerOutput: ""
      };
    } catch (err) {
      return {
        success: false,
        engine: "browser",
        errorType: "runtime",
        lang,
        message: err.message || String(err),
        diagnostics: [{ line: err.line || 1, column: err.col || 1, severity: "error", text: err.message || String(err) }],
        raw: err.message || String(err)
      };
    }
  }

  function detectLang(code, requested) {
    if (requested === "c" || requested === "cpp") return requested;
    if (/\b(new|delete|nullptr|cout|cin|iostream|std::)\b/.test(code)) return "cpp";
    return "c";
  }

  function trace(code, lang = "auto") {
    const resolvedLang = detectLang(code || "", lang);
    try {
      const tokens = tokenize(code || "");
      const ast = createParser(tokens);
      return interpret(ast, resolvedLang);
    } catch (err) {
      return {
        success: false,
        engine: "browser",
        errorType: "compiler",
        lang: resolvedLang,
        message: err.message || String(err),
        diagnostics: [{ line: err.line || 1, column: err.col || 1, severity: "error", text: err.message || String(err) }],
        raw: err.message || String(err)
      };
    }
  }

  const api = { trace, tokenize, detectLang };
  if (typeof module !== "undefined" && module.exports) {
    module.exports = api;
  }
  root.PtrScopeBrowserTracer = api;
})(typeof window !== "undefined" ? window : globalThis);
