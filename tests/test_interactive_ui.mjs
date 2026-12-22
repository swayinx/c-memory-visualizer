import { spawn } from 'node:child_process';
import { writeFileSync, mkdirSync } from 'node:fs';
import { join } from 'node:path';

const ARTIFACT_DIR = '/home/chris/.gemini/antigravity/brain/7f4c92ae-85bb-4b78-989c-e2f578d26aea';
mkdirSync(ARTIFACT_DIR, { recursive: true });

function sleep(ms) {
  return new Promise(r => setTimeout(r, ms));
}

async function getWsUrl(port) {
  for (let i = 0; i < 30; i++) {
    try {
      const res = await fetch(`http://127.0.0.1:${port}/json/list`);
      if (res.ok) {
        const pages = await res.json();
        const page = pages.find(p => p.type === 'page');
        if (page && page.webSocketDebuggerUrl) {
          return page.webSocketDebuggerUrl;
        }
      }
    } catch (e) {}
    await sleep(200);
  }
  throw new Error("Could not connect to Chromium page target");
}

class CDPClient {
  constructor(wsUrl) {
    this.ws = new WebSocket(wsUrl);
    this.id = 1;
    this.callbacks = new Map();
  }

  async connect() {
    return new Promise((resolve, reject) => {
      this.ws.onopen = resolve;
      this.ws.onerror = reject;
      this.ws.onmessage = (event) => {
        const msg = JSON.parse(event.data);
        if (msg.id && this.callbacks.has(msg.id)) {
          const { resolve, reject } = this.callbacks.get(msg.id);
          this.callbacks.delete(msg.id);
          if (msg.error) reject(msg.error);
          else resolve(msg.result);
        }
      };
    });
  }

  async send(method, params = {}) {
    const id = this.id++;
    return new Promise((resolve, reject) => {
      this.callbacks.set(id, { resolve, reject });
      this.ws.send(JSON.stringify({ id, method, params }));
    });
  }

  async eval(expression) {
    const res = await this.send("Runtime.evaluate", {
      expression,
      returnByValue: true,
      awaitPromise: true
    });
    if (res.exceptionDetails) {
      throw new Error(`Eval exception: ${JSON.stringify(res.exceptionDetails)}`);
    }
    return res.result ? res.result.value : undefined;
  }

  async screenshot(filename) {
    const res = await this.send("Page.captureScreenshot", { format: "png" });
    const buffer = Buffer.from(res.data, 'base64');
    const outPath = join(ARTIFACT_DIR, filename);
    writeFileSync(outPath, buffer);
    console.log(`Saved screenshot: ${outPath}`);
    return outPath;
  }
}

async function run() {
  const port = 9333;
  console.log("Launching headless chromium...");
  const chromeProc = spawn('/usr/bin/chromium', [
    '--headless=new',
    '--disable-gpu',
    '--no-sandbox',
    '--remote-debugging-port=' + port,
    '--window-size=1440,900',
    'about:blank'
  ]);

  try {
    const wsUrl = await getWsUrl(port);
    const client = new CDPClient(wsUrl);
    await client.connect();

    await client.send("Page.enable");
    await client.send("Runtime.enable");

    console.log("Navigating to http://127.0.0.1:3000/ ...");
    await client.send("Page.navigate", { url: "http://127.0.0.1:3000/" });
    await sleep(1500);

    // 1. Verify Header and Editor Controls
    const initialCheck = await client.eval(`({
      hasLangSelect: Boolean(document.getElementById('code-lang-select')),
      hasToggleEdit: Boolean(document.getElementById('btn-toggle-edit')),
      hasRunBtn: Boolean(document.getElementById('btn-run-code')),
      hasTerminal: Boolean(document.getElementById('terminal-drawer')),
      isCollapsed: document.getElementById('terminal-drawer').classList.contains('collapsed'),
      editLabel: document.getElementById('toggle-edit-label').textContent.trim()
    })`);
    console.log("Initial check:", initialCheck);
    if (!initialCheck.hasLangSelect || !initialCheck.hasRunBtn || !initialCheck.hasTerminal) {
      throw new Error("Missing required M3 controls in DOM!");
    }

    // 2. Toggle Edit Mode
    console.log("Clicking 'Editar' button...");
    await client.eval(`document.getElementById('btn-toggle-edit').click();`);
    await sleep(400);

    const editModeCheck = await client.eval(`({
      editWrapperDisplay: document.getElementById('code-editor-wrapper').style.display,
      codeContainerDisplay: document.getElementById('code-container').style.display,
      editLabel: document.getElementById('toggle-edit-label').textContent.trim()
    })`);
    console.log("Edit mode state:", editModeCheck);
    if (editModeCheck.editWrapperDisplay === 'none' || editModeCheck.codeContainerDisplay !== 'none') {
      throw new Error("Failed switching to edit mode!");
    }

    // 3. Test Guardrail Rejection (Nested structs)
    console.log("Testing Guardrail: Composite/Nested Structs...");
    const nestedStructCode = `
struct Inner { int x; };
struct Node { int data; struct Inner in; struct Node* next; };
int main() {
    return 0;
}
    `.trim();

    await client.eval(`
      document.getElementById('code-editor-input').value = ${JSON.stringify(nestedStructCode)};
      document.getElementById('btn-run-code').click();
    `);
    await sleep(600);

    const guardrailCheck = await client.eval(`({
      isCollapsed: document.getElementById('terminal-drawer').classList.contains('collapsed'),
      badgeText: document.getElementById('terminal-status-badge').textContent.trim(),
      terminalText: document.getElementById('terminal-output').innerText
    })`);
    console.log("Guardrail result:", guardrailCheck.badgeText);
    console.log("Terminal output summary:", guardrailCheck.terminalText.slice(0, 180));

    if (guardrailCheck.isCollapsed) {
      throw new Error("Terminal drawer should open on guardrail error!");
    }
    if (!guardrailCheck.terminalText.includes("El visualizador está optimizado para estructuras autorreferenciales")) {
      throw new Error("Missing required exact Spanish guardrail error message!");
    }
    await client.screenshot("verify_m3_guardrail_rejection.png");

    // 4. Test Compiler Error Reporting
    console.log("Testing Compiler Error reporting...");
    const syntaxErrorCode = `
struct Node { int data; struct Node* next; };
int main() {
    int x = ; // syntax error
    return 0;
}
    `.trim();

    await client.eval(`
      document.getElementById('code-editor-input').value = ${JSON.stringify(syntaxErrorCode)};
      document.getElementById('btn-run-code').click();
    `);
    await sleep(1500);

    const compilerErrCheck = await client.eval(`({
      isCollapsed: document.getElementById('terminal-drawer').classList.contains('collapsed'),
      badgeText: document.getElementById('terminal-status-badge').textContent.trim(),
      hasDiagItem: Boolean(document.querySelector('.terminal-diag-item')),
      terminalText: document.getElementById('terminal-output').innerText
    })`);
    console.log("Compiler error badge:", compilerErrCheck.badgeText);
    console.log("Compiler error details:", compilerErrCheck.terminalText.slice(0, 200));

    if (!compilerErrCheck.hasDiagItem) {
      throw new Error("Compiler error should show structured line:column diagnostic items!");
    }
    await client.screenshot("verify_m3_compiler_error.png");

    // 5. Test Live C Execution
    console.log("Testing Valid C Program Execution...");
    const validCCode = `
#include <stdlib.h>
struct Node { int data; struct Node* next; };
int main() {
    struct Node* head = NULL;
    struct Node* first = (struct Node*)malloc(sizeof(struct Node));
    first->data = 10;
    first->next = NULL;
    head = first;
    struct Node* second = (struct Node*)malloc(sizeof(struct Node));
    second->data = 20;
    second->next = NULL;
    first->next = second;
    return 0;
}
    `.trim();

    await client.eval(`
      document.getElementById('code-editor-input').value = ${JSON.stringify(validCCode)};
      document.getElementById('code-lang-select').value = 'c';
      document.getElementById('btn-run-code').click();
    `);
    await sleep(2500);

    const execSuccessCheck = await client.eval(`({
      badgeText: document.getElementById('terminal-status-badge').textContent.trim(),
      editMode: document.getElementById('toggle-edit-label').textContent.trim(),
      stepsCount: EXECUTION_STEPS.length,
      currentStep: currentStep,
      brandFile: document.getElementById('brand-file').textContent.trim(),
      scenarioValue: document.getElementById('scenario-select').value
    })`);
    console.log("C Execution result:", execSuccessCheck);

    if (execSuccessCheck.stepsCount < 3) {
      throw new Error("Execution should have generated trace steps!");
    }

    // Step forward to inspect stack and heap
    await client.eval(`
      stepTo(EXECUTION_STEPS.length - 1);
    `);
    await sleep(500);

    const memoryStateCheck = await client.eval(`({
      stackFrames: document.querySelectorAll('.frame-box').length,
      heapBlocks: document.querySelectorAll('.node-chunk').length,
      arrows: document.querySelectorAll('#arrows-group path').length
    })`);
    console.log("Final step memory graph:", memoryStateCheck);

    if (memoryStateCheck.heapBlocks !== 2) {
      throw new Error(`Expected 2 heap blocks for first and second, got ${memoryStateCheck.heapBlocks}`);
    }
    if (memoryStateCheck.arrows < 2) {
      throw new Error(`Expected SVG arrows connecting stack pointers and next pointers, got ${memoryStateCheck.arrows}`);
    }
    await client.screenshot("verify_m3_c_execution.png");

    // 6. Test Live C++ Execution (with new and nullptr)
    console.log("Testing Valid C++ Program Execution...");
    const validCppCode = `
struct Node { int data; Node* next; };
int main() {
    Node* head = new Node{100, nullptr};
    Node* second = new Node{200, nullptr};
    head->next = second;
    return 0;
}
    `.trim();

    await client.eval(`
      document.getElementById('btn-toggle-edit').click();
    `);
    await sleep(300);

    await client.eval(`
      document.getElementById('code-editor-input').value = ${JSON.stringify(validCppCode)};
      document.getElementById('code-lang-select').value = 'cpp';
      document.getElementById('btn-run-code').click();
    `);
    await sleep(2500);

    const cppSuccessCheck = await client.eval(`({
      badgeText: document.getElementById('terminal-status-badge').textContent.trim(),
      stepsCount: EXECUTION_STEPS.length,
      brandFile: document.getElementById('brand-file').textContent.trim()
    })`);
    console.log("C++ Execution result:", cppSuccessCheck);

    await client.eval(`
      stepTo(EXECUTION_STEPS.length - 1);
    `);
    await sleep(500);

    const cppMemoryState = await client.eval(`({
      stackFrames: document.querySelectorAll('.frame-box').length,
      heapBlocks: document.querySelectorAll('.node-chunk').length,
      arrows: document.querySelectorAll('#arrows-group path').length
    })`);
    console.log("C++ memory graph:", cppMemoryState);

    if (cppMemoryState.heapBlocks !== 2) {
      throw new Error(`Expected 2 heap blocks in C++, got ${cppMemoryState.heapBlocks}`);
    }
    await client.screenshot("verify_m3_cpp_execution.png");

    console.log("\nALL VERIFICATION TESTS PASSED SUCCESSFULLY! (6/6)");
  } finally {
    chromeProc.kill('SIGKILL');
  }
}

run().catch(err => {
  console.error("Test failed with error:", err);
  process.exit(1);
});
