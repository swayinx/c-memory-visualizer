/**
 * PtrScope Presets — Curated pedagogical C & C++ linked-structure examples
 * Loaded instantaneously using the in-browser tracer or the GCC/GDB backend.
 */
(function (root) {
  "use strict";

  const PRESETS = [
    {
      id: "singly-leak",
      lang: "c",
      badge: "C11",
      title: {
        es: "Lista enlazada + fuga",
        en: "Singly Linked List + Leak"
      },
      code: `#include <stdlib.h>

struct Node {
    int data;
    struct Node* next;
};

void Push(struct Node** headRef, int val) {
    struct Node* newNode = (struct Node*)malloc(sizeof(struct Node));
    newNode->data = val;
    newNode->next = *headRef;
    *headRef = newNode;
}

int main() {
    struct Node* head = NULL;
    Push(&head, 10);
    Push(&head, 20);
    head = NULL;
    return 0;
}`
    },
    {
      id: "doubly-list",
      lang: "c",
      badge: "C11",
      title: {
        es: "Lista doblemente enlazada",
        en: "Doubly Linked List"
      },
      code: `#include <stdlib.h>

struct Node {
    struct Node* prev;
    int data;
    struct Node* next;
};

int main() {
    struct Node* head = NULL;
    struct Node* tail = NULL;

    struct Node* first = (struct Node*)malloc(sizeof(struct Node));
    first->prev = NULL;
    first->data = 10;
    first->next = NULL;
    head = first;
    tail = first;

    struct Node* second = (struct Node*)malloc(sizeof(struct Node));
    second->prev = tail;
    second->data = 20;
    second->next = NULL;
    tail->next = second;
    tail = second;

    return 0;
}`
    },
    {
      id: "binary-tree",
      lang: "c",
      badge: "C11",
      title: {
        es: "Árbol binario",
        en: "Binary Tree"
      },
      code: `#include <stdlib.h>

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
}`
    },
    {
      id: "cpp-new-delete",
      lang: "cpp",
      badge: "C++17",
      title: {
        es: "C++ new / delete limpio",
        en: "C++ new / delete (No Leak)"
      },
      code: `struct Node {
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
}`
    }
  ];

  const api = {
    PRESETS,
    getById(id) {
      return PRESETS.find((p) => p.id === id) || null;
    }
  };

  if (typeof module !== "undefined" && module.exports) {
    module.exports = api;
  }
  root.PtrScopePresets = api;
})(typeof window !== "undefined" ? window : globalThis);
