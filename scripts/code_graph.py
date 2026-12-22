#!/usr/bin/env python3
"""
scripts/code_graph.py - Automated Code Indexer & Dependency Graph for MemoryVisualizer

Generates CODE_INDEX.md and code_index.json with exact, up-to-date line ranges,
symbol definitions, step boundaries, DOM element maps, and call graphs.
Can run as a CLI query tool (--find, --step, --region, --graph) or as a live watcher (--watch).
"""

import sys
import os
import re
import json
import time
from pathlib import Path

TARGET_FILE = Path(__file__).resolve().parent.parent / "index.html"
DEMO_FILE = Path(__file__).resolve().parent.parent / "mockups" / "interactive-demo.html"
INDEX_MD = Path(__file__).resolve().parent.parent / "CODE_INDEX.md"
INDEX_JSON = Path(__file__).resolve().parent.parent / "code_index.json"

def analyze_file(filepath):
    if not os.path.exists(filepath):
        return None

    with open(filepath, "r", encoding="utf-8") as f:
        lines = f.readlines()

    total_lines = len(lines)
    
    # Track major regions
    css_start, css_end = None, None
    html_start, html_end = None, None
    js_start, js_end = None, None

    for i, line in enumerate(lines, 1):
        if "<style>" in line and css_start is None:
            css_start = i
        elif "</style>" in line and css_end is None:
            css_end = i
        elif "<body" in line and html_start is None:
            html_start = i
        elif "<script>" in line and js_start is None:
            js_start = i
        elif "</script>" in line and js_end is None:
            js_end = i

    functions = []
    steps = {}
    dom_elements = {}
    regions = []

    # Detect [REGION: ...] tags
    for i, line in enumerate(lines, 1):
        m_reg = re.search(r'\[REGION:\s*([A-Z0-9_]+)\]', line)
        if m_reg:
            reg_name = m_reg.group(1)
            regions.append({
                "tag": reg_name,
                "start": i,
                "end": i
            })

    # Set region end lines
    for idx, reg in enumerate(regions):
        if idx + 1 < len(regions):
            reg["end"] = regions[idx + 1]["start"] - 1
        else:
            reg["end"] = total_lines

    # Detect functions with exact end lines (brace counter)
    for i, line in enumerate(lines, 1):
        m_fn = re.search(r'function\s+([a-zA-Z0-9_]+)\s*\((.*?)\)', line)
        if m_fn:
            fn_name = m_fn.group(1)
            params = m_fn.group(2)
            brace_count = 0
            started = False
            end_line = i
            for j in range(i - 1, min(total_lines, i + 400)):
                l = lines[j]
                brace_count += l.count('{') - l.count('}')
                if '{' in l:
                    started = True
                if started and brace_count <= 0:
                    end_line = j + 1
                    break
            functions.append({
                "name": fn_name,
                "params": params,
                "start": i,
                "end": end_line,
                "length": end_line - i + 1
            })

        # Steps in EXECUTION_STEPS
        m_step = re.search(r'//\s*PASO\s*(\d+):?\s*(.*)', line)
        if m_step:
            step_num = int(m_step.group(1))
            step_desc = m_step.group(2).strip()
            steps[step_num] = {
                "step": step_num,
                "desc": step_desc,
                "start": i,
                "end": i
            }

        # DOM IDs in HTML
        m_id = re.search(r'id="([a-zA-Z0-9_-]+)"', line)
        if m_id:
            dom_id = m_id.group(1)
            if dom_id not in dom_elements:
                dom_elements[dom_id] = {"id": dom_id, "html_line": i, "js_lines": []}

        # DOM accesses in JS
        m_dom_get = re.findall(r'document\.getElementById\("([a-zA-Z0-9_-]+)"\)', line)
        for dom_id in m_dom_get:
            if dom_id in dom_elements:
                dom_elements[dom_id]["js_lines"].append(i)
            else:
                dom_elements[dom_id] = {"id": dom_id, "html_line": None, "js_lines": [i]}

    # Refine step end lines
    step_nums = sorted(steps.keys())
    for idx, num in enumerate(step_nums):
        if idx + 1 < len(step_nums):
            steps[num]["end"] = steps[step_nums[idx + 1]]["start"] - 1
        else:
            for k in range(steps[num]["start"], min(total_lines, steps[num]["start"] + 80)):
                if "ADDR_MAP" in lines[k] or "/* =" in lines[k]:
                    steps[num]["end"] = k
                    break

    # Call graph & interactions
    fn_names = [f["name"] for f in functions]
    call_graph = {fn: [] for fn in fn_names}
    for fn in functions:
        fn_code = "".join(lines[fn["start"]-1 : fn["end"]])
        for other_fn in fn_names:
            if other_fn != fn["name"] and re.search(r'\b' + other_fn + r'\b', fn_code):
                call_graph[fn["name"]].append(other_fn)

    data = {
        "file": str(filepath),
        "total_lines": total_lines,
        "macro_regions": {
            "css": {"start": css_start, "end": css_end, "lines": (css_end - css_start + 1) if (css_start and css_end) else 0},
            "html": {"start": html_start, "end": js_start - 1 if js_start else html_end, "lines": ((js_start - html_start) if (html_start and js_start) else 0)},
            "js": {"start": js_start, "end": js_end, "lines": (js_end - js_start + 1) if (js_start and js_end) else 0}
        },
        "regions": regions,
        "functions": functions,
        "steps": steps,
        "call_graph": call_graph,
        "dom_elements": dom_elements,
        "timestamp": time.strftime("%Y-%m-%d %H:%M:%S")
    }

    return data

def generate_markdown(data):
    md = []
    md.append("# Grafo e Índice Automatizado del Código (`MemoryVisualizer`)")
    md.append(f"> Última sincronización: `{data['timestamp']}` · Total líneas: `{data['total_lines']}`\n")
    md.append("Este índice se auto-actualiza en tiempo real mediante un daemon en segundo plano (`scripts/code_graph.py --watch`).")
    md.append("Permite localizar cualquier componente, función, estilo o paso de simulación en menos de 1 segundo sin búsquedas a ciegas.\n")

    # 1. Macro Regiones
    md.append("## 1. Macro Regiones")
    md.append("| Región | Líneas (Inicio - Fin) | Extensión | Descripción |")
    md.append("| :--- | :--- | :--- | :--- |")
    r = data["macro_regions"]
    md.append(f"| **CSS (Estilos y Temas)** | `L{r['css']['start']} - L{r['css']['end']}` | {r['css']['lines']} líneas | Tokens de color, 3 temas, layout, celdas de 3 zonas, SVG |")
    md.append(f"| **HTML (Estructura DOM)** | `L{r['html']['start']} - L{r['html']['end']}` | {r['html']['lines']} líneas | Toolbar, layout 2 columnas, contenedor SVG, status bar |")
    md.append(f"| **JS (Simulador y Render)** | `L{r['js']['start']} - L{r['js']['end']}` | {r['js']['lines']} líneas | Pasos C11 x86_64, direccionamiento, Bézier, eventos |")
    md.append("")

    # 2. Regiones Específicas
    md.append("## 2. Mapa Detallado de Regiones (`[REGION: ...]`)")
    md.append("| Etiqueta de Región | Rango de Líneas | Extensión | Área del Sistema |")
    md.append("| :--- | :---: | :---: | :--- |")
    for reg in data["regions"]:
        ext = reg["end"] - reg["start"] + 1
        md.append(f"| `[REGION: {reg['tag']}]` | `L{reg['start']} - L{reg['end']}` | {ext} lin | `{reg['tag']}` |")
    md.append("")

    # 3. Funciones JavaScript y Grafo
    md.append("## 3. Grafo de Funciones JavaScript y Llamadas")
    md.append("| Función | Rango de Líneas | Longitud | Funciones que Invoca (Dependencias) |")
    md.append("| :--- | :---: | :---: | :--- |")
    for f in data["functions"]:
        calls = data["call_graph"].get(f["name"], [])
        calls_str = ", ".join([f"`{c}()`" for c in calls]) if calls else "*Hoja (sin dependencias directas)*"
        md.append(f"| `function {f['name']}({f['params']})` | `L{f['start']} - L{f['end']}` | {f['length']} lin | {calls_str} |")
    md.append("")

    # 4. Pasos de Simulación
    md.append("## 4. Índice de Pasos de Simulación C (`EXECUTION_STEPS`)")
    md.append("| Paso | Rango de Líneas | Acción en Memoria |")
    md.append("| :---: | :---: | :--- |")
    for step_num in sorted(data["steps"].keys()):
        st = data["steps"][step_num]
        md.append(f"| **Paso {st['step']:02d}** | `L{st['start']} - L{st['end']}` | {st['desc']} |")
    md.append("")

    # 5. DOM Elements
    md.append("## 5. Elementos DOM Clave (ID Map)")
    md.append("| ID Elemento | Línea HTML | Accesos en JS |")
    md.append("| :--- | :---: | :--- |")
    for dom_id, info in sorted(data["dom_elements"].items()):
        if info["html_line"] or len(info["js_lines"]) > 0:
            js_lines_str = ", ".join([f"L{l}" for l in info["js_lines"][:4]])
            if len(info["js_lines"]) > 4:
                js_lines_str += f" (+{len(info['js_lines'])-4} más)"
            html_str = f"L{info['html_line']}" if info['html_line'] else "*Dinámico*"
            md.append(f"| `#{dom_id}` | `{html_str}` | `{js_lines_str or 'Sin listeners'}` |")
    md.append("")

    # 6. Comandos de Consulta Rápida
    md.append("## 6. Comandos CLI para Búsqueda Ultrarrápida")
    md.append("```bash")
    md.append("# Buscar cualquier término (región, función, paso, DOM):")
    md.append("python3 scripts/code_graph.py --find renderStep")
    md.append("python3 scripts/code_graph.py --find CSS_HEAP")
    md.append("python3 scripts/code_graph.py --find ADDR_MAP")
    md.append("")
    md.append("# Ver rango exacto de una región:")
    md.append("python3 scripts/code_graph.py --region JS_EXECUTION_STEPS")
    md.append("")
    md.append("# Ver rango exacto de un paso de simulación:")
    md.append("python3 scripts/code_graph.py --step 11")
    md.append("")
    md.append("# Ver grafo de dependencias de funciones:")
    md.append("python3 scripts/code_graph.py --graph")
    md.append("```")

    return "\n".join(md)

def main():
    target = TARGET_FILE if os.path.exists(TARGET_FILE) else DEMO_FILE
    
    if "--watch" in sys.argv:
        print(f"[*] Modo Watcher activo monitoreando {target.name}...")
        last_mtime = 0
        while True:
            try:
                mtime = os.path.getmtime(target)
                if mtime != last_mtime:
                    last_mtime = mtime
                    data = analyze_file(target)
                    with open(INDEX_MD, "w", encoding="utf-8") as f:
                        f.write(generate_markdown(data))
                    with open(INDEX_JSON, "w", encoding="utf-8") as f:
                        json.dump(data, f, indent=2)
                    print(f"[{time.strftime('%H:%M:%S')}] Indice actualizado ({data['total_lines']} lineas)")
                time.sleep(1)
            except KeyboardInterrupt:
                break
        return

    data = analyze_file(target)
    if not data:
        print(f"[!] Error: No se encontro el archivo objetivo {target}")
        sys.exit(1)

    # Save outputs
    with open(INDEX_MD, "w", encoding="utf-8") as f:
        f.write(generate_markdown(data))
    with open(INDEX_JSON, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2)

    # CLI Flags
    if len(sys.argv) > 1:
        flag = sys.argv[1]
        if flag == "--find" and len(sys.argv) > 2:
            query = sys.argv[2].lower()
            print(f"\nResultados para '{query}':")
            for r in data["regions"]:
                if query in r["tag"].lower():
                    print(f"  [Region] [REGION: {r['tag']}] -> Lineas L{r['start']} - L{r['end']} ({r['end'] - r['start'] + 1} lin)")
            for f in data["functions"]:
                if query in f["name"].lower():
                    print(f"  [Funcion] {f['name']}() -> Lineas L{f['start']} - L{f['end']} ({f['length']} lin)")
            for num, st in data["steps"].items():
                if query in str(num) or query in st["desc"].lower():
                    print(f"  [Paso {num:02d}] {st['desc']} -> Lineas L{st['start']} - L{st['end']}")
            for dom_id, info in data["dom_elements"].items():
                if query in dom_id.lower():
                    print(f"  [DOM #{dom_id}] HTML: L{info['html_line']} | JS: {info['js_lines']}")
            return

        elif flag == "--region" and len(sys.argv) > 2:
            reg_query = sys.argv[2].upper().replace("[REGION:", "").replace("]", "").strip()
            for r in data["regions"]:
                if reg_query in r["tag"]:
                    print(f"\n[REGION: {r['tag']}]")
                    print(f"Rango de lineas: L{r['start']} - L{r['end']} ({r['end'] - r['start'] + 1} lineas)")
                    return
            print(f"[!] Region '{reg_query}' no encontrada.")
            return

        elif flag == "--step" and len(sys.argv) > 2:
            try:
                s_num = int(sys.argv[2])
                if s_num in data["steps"]:
                    st = data["steps"][s_num]
                    print(f"\nPaso {s_num:02d}: {st['desc']}")
                    print(f"Rango de lineas: L{st['start']} - L{st['end']} ({st['end'] - st['start'] + 1} lineas)")
                else:
                    print(f"[!] Paso {s_num} no encontrado (0 a 14)")
            except ValueError:
                print("[!] Numero de paso invalido")
            return

        elif flag == "--graph":
            print("\nGrafo de Dependencias de Funciones:")
            for fn, calls in data["call_graph"].items():
                if calls:
                    print(f"  {fn}() ──► " + ", ".join([f"{c}()" for c in calls]))
                else:
                    print(f"  {fn}() (hoja)")
            return

    print(f"[+] Indice generado con exito:")
    print(f"    - Markdown: {INDEX_MD}")
    print(f"    - JSON:     {INDEX_JSON}")
    print(f"    - Total lineas: {data['total_lines']}")
    print(f"    - Regiones indexadas: {len(data['regions'])}")
    print(f"    - Funciones indexadas: {len(data['functions'])}")
    print(f"    - Pasos indexados: {len(data['steps'])}")

if __name__ == "__main__":
    main()
