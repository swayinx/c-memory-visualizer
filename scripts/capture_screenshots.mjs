import { spawn } from "node:child_process";
import { writeFileSync, mkdirSync } from "node:fs";
import { join, resolve } from "node:path";

const ROOT = resolve(import.meta.dirname, "..");
const OUT_DIR = join(ROOT, "docs", "screenshots");
mkdirSync(OUT_DIR, { recursive: true });

const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

async function getWsUrl(port) {
  for (let i = 0; i < 30; i++) {
    try {
      const res = await fetch(`http://127.0.0.1:${port}/json/list`);
      if (res.ok) {
        const pages = await res.json();
        const page = pages.find((p) => p.type === "page");
        if (page?.webSocketDebuggerUrl) return page.webSocketDebuggerUrl;
      }
    } catch {}
    await sleep(200);
  }
  throw new Error("Could not connect to Chromium CDP endpoint");
}

class CDPClient {
  constructor(wsUrl) {
    this.ws = new WebSocket(wsUrl);
    this.id = 1;
    this.callbacks = new Map();
  }
  connect() {
    return new Promise((res, rej) => {
      this.ws.onopen = res;
      this.ws.onerror = rej;
      this.ws.onmessage = (ev) => {
        const msg = JSON.parse(ev.data);
        if (msg.id && this.callbacks.has(msg.id)) {
          const { resolve, reject } = this.callbacks.get(msg.id);
          this.callbacks.delete(msg.id);
          if (msg.error) reject(msg.error);
          else resolve(msg.result);
        }
      };
    });
  }
  send(method, params = {}) {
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
      throw new Error(`Eval error: ${JSON.stringify(res.exceptionDetails)}`);
    }
    return res.result?.value;
  }
  async screenshot(filename, width, height) {
    await this.send("Emulation.setDeviceMetricsOverride", {
      width,
      height,
      deviceScaleFactor: 2,
      mobile: false
    });
    await sleep(300);
    // Force arrow redraw at new viewport size
    await this.eval(`window.dispatchEvent(new Event("resize"));`);
    await sleep(250);
    const res = await this.send("Page.captureScreenshot", { format: "png" });
    const outPath = join(OUT_DIR, filename);
    writeFileSync(outPath, Buffer.from(res.data, "base64"));
    console.log(`Captured ${outPath} (${width}x${height}@2x)`);
  }
  close() {
    this.ws.close();
  }
}

async function main() {
  const httpPort = 8765;
  const cdpPort = 9337;

  const server = spawn("python3", ["-m", "http.server", String(httpPort), "--bind", "127.0.0.1"], {
    cwd: ROOT,
    stdio: "ignore"
  });

  const chrome = spawn("/usr/bin/chromium", [
    "--headless=new",
    "--disable-gpu",
    "--no-sandbox",
    `--remote-debugging-port=${cdpPort}`,
    "--window-size=1440,900",
    "about:blank"
  ], { stdio: "ignore" });

  let client;
  try {
    await sleep(800);
    const wsUrl = await getWsUrl(cdpPort);
    client = new CDPClient(wsUrl);
    await client.connect();
    await client.send("Page.enable");
    await client.send("Runtime.enable");

    const consoleErrors = [];
    client.ws.addEventListener("message", (ev) => {
      const msg = JSON.parse(ev.data);
      if (msg.method === "Runtime.exceptionThrown") {
        consoleErrors.push(msg.params.exceptionDetails.text);
      }
    });

    await client.send("Page.navigate", { url: `http://127.0.0.1:${httpPort}/` });
    await sleep(1600);

    const sanity = await client.eval(`({
      title: document.title,
      steps: EXECUTION_STEPS.length,
      preset: typeof currentPresetId !== "undefined" ? currentPresetId : null,
      hasCodeMirror: Boolean(codeMirrorEditor),
      lang: currentLang,
      theme: document.documentElement.getAttribute("data-theme")
    })`);
    console.log("Sanity:", sanity);
    if (sanity.steps < 5 || !sanity.hasCodeMirror) {
      throw new Error(`Unexpected app state: ${JSON.stringify(sanity)}`);
    }

    // 1. Hero screenshot — Tokyo Night, Singly Linked List mid-execution (two nodes + headRef arrow)
    await client.eval(`(() => {
      try { localStorage.setItem("ptrscope_seen_guide", "1"); } catch (e) {}
      const ob = document.getElementById("onboarding-bar");
      if (ob) ob.hidden = true;
      setLang("en");
      setTheme("tokyo-night");
      loadPreset("singly-leak", true);
      const target = EXECUTION_STEPS.findIndex(s => s.heap.length === 2 && s.arrows.some(a => a.type === "bezier-left") && s.stack.length === 2);
      stepTo(target !== -1 ? target : 10);
    })()`);
    await sleep(500);
    await client.screenshot("hero-tokyo-night.png", 1440, 860);

    // 2. Social/OG preview (1200x630)
    await client.screenshot("og-preview.png", 1200, 630);

    // 3. Memory leak detection — Dark Pro theme
    await client.eval(`(() => {
      setTheme("dark-pro");
      const leakIdx = EXECUTION_STEPS.findIndex(s => s.isLeak);
      stepTo(leakIdx !== -1 ? leakIdx : EXECUTION_STEPS.length - 1);
    })()`);
    await sleep(500);
    await client.screenshot("memory-leak-dark.png", 1440, 860);

    // 4. Clean Light — Doubly Linked List with prev/next arrows
    await client.eval(`(() => {
      setTheme("clean-light");
      loadPreset("doubly-list", true);
      stepTo(EXECUTION_STEPS.length - 1);
    })()`);
    await sleep(500);
    await client.screenshot("clean-light-doubly.png", 1440, 860);

    // 5. Binary tree — Tokyo Night
    await client.eval(`(() => {
      setTheme("tokyo-night");
      loadPreset("binary-tree", true);
      stepTo(EXECUTION_STEPS.length - 1);
    })()`);
    await sleep(500);
    await client.screenshot("binary-tree-tokyo.png", 1440, 860);

    if (consoleErrors.length) {
      throw new Error(`Console exceptions during screenshot capture: ${consoleErrors.join(" | ")}`);
    }
    console.log("All screenshots captured with 0 console exceptions.");
  } finally {
    client?.close();
    chrome.kill("SIGTERM");
    server.kill("SIGTERM");
  }
}

main().catch((err) => {
  console.error(err);
  process.exit(1);
});
