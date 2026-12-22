import assert from "node:assert/strict";
import { createRequire } from "node:module";

const require = createRequire(import.meta.url);
const guardrails = require("../js/guardrails.js");
const presets = require("../js/presets.js");
const tracer = require("../js/browser_tracer.js");

assert.equal(presets.PRESETS.length, 3, "Expected 3 focused presets");

// 0. Simple starter preset must allocate 2 linked heap nodes with 0 leaks
const simple = tracer.trace(presets.getById("simple-list").code, "c");
assert.equal(simple.success, true, `Simple preset failed: ${simple.message}`);
const lastSimple = simple.steps[simple.steps.length - 1];
assert.equal(lastSimple.heap.length, 2, "Expected 2 heap nodes in simple-list");
assert.equal(lastSimple.isLeak, false, "Expected 0 leaks in simple-list");
assert.equal(lastSimple.arrows.filter((a) => a.colorClass === "ptr-next").length, 1, "Expected 1 next arrow in simple-list");

for (const preset of presets.PRESETS) {
  const g = guardrails.validateGuardrails(preset.code);
  assert.equal(g.valid, true, `Preset '${preset.id}' failed guardrail check: ${g.error}`);

  const res = tracer.trace(preset.code, preset.lang);
  assert.equal(res.success, true, `Preset '${preset.id}' failed to trace: ${res.message}`);
  assert.equal(res.engine, "browser");
  assert.ok(res.steps.length >= 4, `Preset '${preset.id}' produced too few steps (${res.steps.length})`);
  assert.ok(Object.keys(res.addrMap).length > 0, `Preset '${preset.id}' has empty addrMap`);

  for (const s of res.steps) {
    assert.ok(Array.isArray(s.stack), "step.stack must be array");
    assert.ok(Array.isArray(s.heap), "step.heap must be array");
    assert.ok(Array.isArray(s.arrows), "step.arrows must be array");
    for (const h of s.heap) {
      assert.ok(res.addrMap[h.addr], `Heap addr ${h.addr} missing from addrMap`);
    }
  }
}

// 1. Singly linked list + leak must produce a leak on head = NULL and stack-to-stack headRef arrow
const singly = tracer.trace(presets.getById("singly-leak").code, "c");
assert.ok(singly.steps.some((s) => s.arrows.some((a) => a.type === "bezier-left")), "Expected stack-to-stack headRef -> head arrow");
assert.ok(singly.steps.some((s) => s.heap.length === 2), "Expected 2 heap blocks in singly-leak");
const lastSingly = singly.steps[singly.steps.length - 1];
assert.equal(lastSingly.isLeak, true, "Expected memory leak at end of singly-leak");
assert.ok(lastSingly.heap.every((h) => h.isLeak), "All orphaned heap blocks should be marked isLeak");

// 2. Doubly linked list must mark isDoubly and produce both next & prev arrows
const doubly = tracer.trace(presets.getById("doubly-list").code, "c");
assert.ok(doubly.steps.some((s) => s.heap.some((h) => h.isDoubly)), "Expected doubly-linked block flag");
assert.ok(doubly.steps.some((s) => s.arrows.some((a) => a.colorClass === "ptr-prev")), "Expected prev arrow");
assert.ok(doubly.steps.some((s) => s.arrows.some((a) => a.colorClass === "ptr-next")), "Expected next arrow");

// 3. Binary tree engine support (inline snippet)
const treeCode = `
#include <stdlib.h>
struct Node {
    int data;
    struct Node* left;
    struct Node* right;
};
struct Node* createNode(int val) {
    struct Node* node = (struct Node*)malloc(sizeof(struct Node));
    node->data = val;
    node->left = NULL;
    node->right = NULL;
    return node;
}
int main() {
    struct Node* root = createNode(42);
    root->left = createNode(17);
    root->right = createNode(68);
    return 0;
}`;
const tree = tracer.trace(treeCode, "c");
const lastTree = tree.steps[tree.steps.length - 1];
assert.equal(lastTree.heap.length, 3, "Expected 3 tree nodes");
assert.equal(lastTree.arrows.filter((a) => a.type === "tree-child").length, 2, "Expected 2 tree-child arrows");
assert.equal(lastTree.isLeak, false, "Binary tree should have no leaks");

// 4. C++ new/delete engine support (inline snippet)
const cppCode = `
struct Node {
    int data;
    Node* next;
};
int main() {
    Node* head = new Node();
    head->data = 5;
    head->next = new Node();
    head->next->data = 15;
    head->next->next = nullptr;
    Node* second = head->next;
    delete head;
    head = second;
    delete head;
    head = nullptr;
    return 0;
}`;
const cpp = tracer.trace(cppCode, "cpp");
assert.ok(cpp.steps.some((s) => s.heap.length === 2), "Expected 2 heap nodes allocated via new");
const lastCpp = cpp.steps[cpp.steps.length - 1];
assert.equal(lastCpp.heap.length, 0, "Expected 0 heap blocks after delete");
assert.equal(lastCpp.isLeak, false, "Expected 0 leaks in cpp-new-delete");

// 5. While/for loop support + typedef struct
const loopCode = `
typedef struct Node {
    int val;
    struct Node* next;
} Node;
int main() {
    Node* head = NULL;
    for (int i = 0; i < 3; i++) {
        Node* n = (Node*)malloc(sizeof(Node));
        n->val = i * 10;
        n->next = head;
        head = n;
    }
    return 0;
}`;
const loopRes = tracer.trace(loopCode, "c");
assert.equal(loopRes.success, true, `Loop code failed: ${loopRes.message}`);
assert.equal(loopRes.steps[loopRes.steps.length - 1].heap.length, 3, "Expected 3 nodes created in loop");

// 6. Missing main() reports structured error
const noMain = tracer.trace("int foo() { return 1; }", "c");
assert.equal(noMain.success, false);
assert.equal(noMain.errorType, "compiler");

console.log(`ALL BROWSER TRACER TESTS PASSED (singly=${singly.steps.length}, doubly=${doubly.steps.length}, tree=${tree.steps.length}, cpp=${cpp.steps.length}, loop=${loopRes.steps.length} steps)`);
