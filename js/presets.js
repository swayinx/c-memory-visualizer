/**
 * PtrScope Presets — Curated pedagogical C & C++ linked-structure examples
 * Loaded instantaneously using the in-browser tracer or the GCC/GDB backend.
 */
(function (root) {
  "use strict";

  const PRESETS = [
    {
      id: "simple-list",
      lang: "c",
      badge: "C11",
      title: {
        es: "Lista simple (Empieza aquí)",
        en: "Simple Linked List (Start Here)"
      },
      description: {
        es: "Dos nodos enlazados en el Heap con head->next. ¡Edita valores o añade un tercer nodo y pulsa Ejecutar!",
        en: "Two heap nodes linked by head->next. Edit values or add a third node and press Run!"
      },
      code: `// Example: Simple C Linked List
// Edit any line below and click "Run" (or press Ctrl+Enter) to visualize!
#include <stdlib.h>

struct Node {
    int data;
    struct Node* next;
};

int main() {
    struct Node* head = (struct Node*)malloc(sizeof(struct Node));
    head->data = 10;
    head->next = (struct Node*)malloc(sizeof(struct Node));
    head->next->data = 20;
    head->next->next = NULL;

    return 0;
}`
    },
    {
      id: "singly-leak",
      lang: "c",
      badge: "C11",
      title: {
        es: "Lista enlazada + fuga",
        en: "Singly Linked List + Leak"
      },
      description: {
        es: "Mira cómo Push(&head, val) usa un puntero doble **headRef y por qué head = NULL provoca una fuga.",
        en: "Watch Push(&head, val) use a double pointer **headRef and see why head = NULL leaks two heap blocks."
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
      description: {
        es: "Explora punteros bidireccionales prev y next entre nodos del Heap con head y tail.",
        en: "Explore bidirectional prev and next pointers between heap nodes with head and tail."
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
      description: {
        es: "Observa cómo las llamadas auxiliares construyen un árbol binario en el Heap con disposición automática.",
        en: "See how helper calls build a binary tree on the heap with automatic left / right layout."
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
      description: {
        es: "Reserva nodos con new y libera cada bloque con delete para terminar con 0 fugas.",
        en: "Allocate nodes with new and reclaim every block cleanly with delete (zero leaks)."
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

  const BLANK_TEMPLATE = `#include <stdlib.h>

struct Node {
    int data;
    struct Node* next;
};

int main() {
    struct Node* head = (struct Node*)malloc(sizeof(struct Node));
    head->data = 42;
    head->next = NULL;

    // Free memory before exiting to avoid leaks:
    // free(head);
    // head = NULL;
    return 0;
}`;

  const api = {
    PRESETS,
    BLANK_TEMPLATE,
    getById(id) {
      return PRESETS.find((p) => p.id === id) || null;
    }
  };

  if (typeof module !== "undefined" && module.exports) {
    module.exports = api;
  }
  root.PtrScopePresets = api;
})(typeof window !== "undefined" ? window : globalThis);
