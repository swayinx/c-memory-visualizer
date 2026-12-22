# Grafo e Índice Automatizado del Código (`MemoryVisualizer`)
> Última sincronización: `2026-10-18 22:08:41` · Total líneas: `4221`

Este índice se auto-actualiza en tiempo real mediante un daemon en segundo plano (`scripts/code_graph.py --watch`).
Permite localizar cualquier componente, función, estilo o paso de simulación en menos de 1 segundo sin búsquedas a ciegas.

## 1. Macro Regiones
| Región | Líneas (Inicio - Fin) | Extensión | Descripción |
| :--- | :--- | :--- | :--- |
| **CSS (Estilos y Temas)** | `L32 - L1701` | 1670 líneas | Tokens de color, 3 temas, layout, celdas de 3 zonas, SVG |
| **HTML (Estructura DOM)** | `L1703 - L8` | -1694 líneas | Toolbar, layout 2 columnas, contenedor SVG, status bar |
| **JS (Simulador y Render)** | `L9 - L22` | 14 líneas | Pasos C11 x86_64, direccionamiento, Bézier, eventos |

## 2. Mapa Detallado de Regiones (`[REGION: ...]`)
| Etiqueta de Región | Rango de Líneas | Extensión | Área del Sistema |
| :--- | :---: | :---: | :--- |
| `[REGION: CSS_THEMES]` | `L34 - L446` | 413 lin | `CSS_THEMES` |
| `[REGION: CSS_WORKSPACE]` | `L447 - L455` | 9 lin | `CSS_WORKSPACE` |
| `[REGION: CSS_EDITOR]` | `L456 - L996` | 541 lin | `CSS_EDITOR` |
| `[REGION: CSS_MEMORY_COLUMN]` | `L997 - L1036` | 40 lin | `CSS_MEMORY_COLUMN` |
| `[REGION: CSS_SVG_ARROWS]` | `L1037 - L1153` | 117 lin | `CSS_SVG_ARROWS` |
| `[REGION: CSS_STACK]` | `L1154 - L1165` | 12 lin | `CSS_STACK` |
| `[REGION: CSS_HEAP]` | `L1166 - L1368` | 203 lin | `CSS_HEAP` |
| `[REGION: CSS_CELL_REGISTERS]` | `L1369 - L1494` | 126 lin | `CSS_CELL_REGISTERS` |
| `[REGION: CSS_HEAP_NODES]` | `L1495 - L1792` | 298 lin | `CSS_HEAP_NODES` |
| `[REGION: HTML_WORKSPACE]` | `L1793 - L1914` | 122 lin | `HTML_WORKSPACE` |
| `[REGION: JS_CODE_LINES]` | `L1915 - L1943` | 29 lin | `JS_CODE_LINES` |
| `[REGION: JS_I18N]` | `L1944 - L2047` | 104 lin | `JS_I18N` |
| `[REGION: JS_EXECUTION_STEPS]` | `L2048 - L2671` | 624 lin | `JS_EXECUTION_STEPS` |
| `[REGION: JS_ADDR_MAP]` | `L2672 - L2702` | 31 lin | `JS_ADDR_MAP` |
| `[REGION: JS_FORMAT_ADDR]` | `L2703 - L2750` | 48 lin | `JS_FORMAT_ADDR` |
| `[REGION: JS_RENDER_CODE]` | `L2751 - L3045` | 295 lin | `JS_RENDER_CODE` |
| `[REGION: JS_RENDER_STEP]` | `L3046 - L3154` | 109 lin | `JS_RENDER_STEP` |
| `[REGION: JS_RENDER_ARROWS]` | `L3155 - L3475` | 321 lin | `JS_RENDER_ARROWS` |
| `[REGION: JS_HOVER_INTERACTIONS]` | `L3476 - L3525` | 50 lin | `JS_HOVER_INTERACTIONS` |
| `[REGION: JS_EVENT_LISTENERS]` | `L3526 - L4202` | 677 lin | `JS_EVENT_LISTENERS` |
| `[REGION: JS_INIT]` | `L4203 - L4221` | 19 lin | `JS_INIT` |

## 3. Grafo de Funciones JavaScript y Llamadas
| Función | Rango de Líneas | Longitud | Funciones que Invoca (Dependencias) |
| :--- | :---: | :---: | :--- |
| `function doublyNode(id, addr, prev, data, next, aliases)` | `L2551 - L2560` | 10 lin | *Hoja (sin dependencias directas)* |
| `function doublyStack(head, tail, node)` | `L2562 - L2568` | 7 lin | *Hoja (sin dependencias directas)* |
| `function doublyArrows(blocks, stack)` | `L2570 - L2585` | 16 lin | *Hoja (sin dependencias directas)* |
| `function doublyAliases(address)` | `L2589 - L2634` | 46 lin | *Hoja (sin dependencias directas)* |
| `function captureDoublyStep(line)` | `L2635 - L2641` | 7 lin | `doublyNode()`, `doublyStack()`, `doublyArrows()`, `doublyAliases()` |
| `function allocateDoublyNode(addr)` | `L2642 - L2648` | 7 lin | *Hoja (sin dependencias directas)* |
| `function formatAddr(rawAddr)` | `L2704 - L2710` | 7 lin | *Hoja (sin dependencias directas)* |
| `function formatMemberAddr(nodeAddr, offset)` | `L2712 - L2715` | 4 lin | `formatAddr()` |
| `function memberAccessAliases(aliases, member, compact = false)` | `L2717 - L2742` | 26 lin | *Hoja (sin dependencias directas)* |
| `function renderCode(activeLine, callSiteLine, scrollActive = true)` | `L2752 - L2827` | 76 lin | `toggleFunctionFold()`, `jumpToLine()` |
| `function toggleFunctionFold(name)` | `L2829 - L2840` | 12 lin | `renderCode()`, `getActiveCodeLine()` |
| `function jumpToLine(lineNo)` | `L2843 - L2867` | 25 lin | *Hoja (sin dependencias directas)* |
| `function getActiveCodeLine(step)` | `L2869 - L2872` | 4 lin | *Hoja (sin dependencias directas)* |
| `function updateMemoryGuide(guideId, blockSelector, zoneSelectors)` | `L2874 - L2891` | 18 lin | *Hoja (sin dependencias directas)* |
| `function updateMemoryGuides()` | `L2893 - L2914` | 22 lin | `updateMemoryGuide()` |
| `function orderHeapByConnections(heapBlocks, stackFrames)` | `L2916 - L2938` | 23 lin | *Hoja (sin dependencias directas)* |
| `function renderHeapBlocks(grid, blocks, animateOrder)` | `L2940 - L3041` | 102 lin | `formatAddr()`, `formatMemberAddr()`, `memberAccessAliases()`, `updateMemoryGuides()`, `renderArrows()` |
| `function renderStep(idx)` | `L3047 - L3150` | 104 lin | `formatAddr()`, `renderCode()`, `jumpToLine()`, `getActiveCodeLine()`, `updateMemoryGuides()`, `orderHeapByConnections()`, `renderHeapBlocks()`, `renderArrows()`, `setupHoverInteractions()`, `getNavigableStepIndices()` |
| `function renderArrows(arrowsList)` | `L3156 - L3471` | 316 lin | `getDock()`, `routeHeapArrow()` |
| `function getDock(id, dock)` | `L3162 - L3187` | 26 lin | *Hoja (sin dependencias directas)* |
| `function routeHeapArrow(a, arrowLength)` | `L3189 - L3351` | 163 lin | `getDock()` |
| `function setupHoverInteractions()` | `L3477 - L3521` | 45 lin | *Hoja (sin dependencias directas)* |
| `function stepTo(newStep)` | `L3527 - L3533` | 7 lin | `renderStep()`, `getNavigableStepIndices()` |
| `function setScenario(scenario)` | `L3535 - L3556` | 22 lin | `renderStep()`, `applyStaticTranslations()` |
| `function getNavigableStepIndices()` | `L3558 - L3569` | 12 lin | *Hoja (sin dependencias directas)* |
| `function stepForward()` | `L3571 - L3577` | 7 lin | `stepTo()`, `getNavigableStepIndices()` |
| `function stepBackward()` | `L3579 - L3583` | 5 lin | `stepTo()`, `getNavigableStepIndices()` |
| `function applyStaticTranslations()` | `L3641 - L3731` | 91 lin | *Hoja (sin dependencias directas)* |
| `function getStoredLang()` | `L3733 - L3739` | 7 lin | *Hoja (sin dependencias directas)* |
| `function setLang(lang)` | `L3741 - L3753` | 13 lin | `renderStep()`, `applyStaticTranslations()` |
| `function closeLangMenu()` | `L3759 - L3762` | 4 lin | *Hoja (sin dependencias directas)* |
| `function getStoredTheme()` | `L3785 - L3791` | 7 lin | *Hoja (sin dependencias directas)* |
| `function setTheme(theme)` | `L3793 - L3817` | 25 lin | `renderArrows()`, `closeThemeMenu()` |
| `function closeThemeMenu()` | `L3823 - L3826` | 4 lin | *Hoja (sin dependencias directas)* |
| `function getStoredAddrMode()` | `L3859 - L3865` | 7 lin | *Hoja (sin dependencias directas)* |
| `function setAddrMode(mode)` | `L3867 - L3879` | 13 lin | `renderStep()` |
| `function escapeHtml(text)` | `L3890 - L3898` | 9 lin | *Hoja (sin dependencias directas)* |
| `function setEditorMode(mode)` | `L3902 - L3929` | 28 lin | `renderCode()`, `getActiveCodeLine()` |
| `function openTerminal()` | `L3931 - L3934` | 4 lin | *Hoja (sin dependencias directas)* |
| `function closeTerminal()` | `L3936 - L3939` | 4 lin | *Hoja (sin dependencias directas)* |
| `function toggleTerminal()` | `L3941 - L3944` | 4 lin | *Hoja (sin dependencias directas)* |
| `function clearTerminal()` | `L3946 - L3952` | 7 lin | `setStatusBadge()` |
| `function setStatusBadge(statusClass, label)` | `L3954 - L3959` | 6 lin | *Hoja (sin dependencias directas)* |
| `function executeCode()` | `L3961 - L4134` | 174 lin | `jumpToLine()`, `renderStep()`, `applyStaticTranslations()`, `escapeHtml()`, `setEditorMode()`, `openTerminal()`, `setStatusBadge()` |

## 4. Índice de Pasos de Simulación C (`EXECUTION_STEPS`)
| Paso | Rango de Líneas | Acción en Memoria |
| :---: | :---: | :--- |
| **Paso 00** | `L2050 - L3977` | Línea 10 (Entrada a main) |
| **Paso 01** | `L3978 - L4009` | Validación cliente de restricciones pedagógicas (Guardrails) |
| **Paso 02** | `L4010 - L4069` | Envío al Servidor Runner Sandbox (g++/gcc + gdb) |
| **Paso 03** | `L4070 - L2129` | Éxito — Integrar pasos y re-renderizar en el visualizador |
| **Paso 04** | `L2130 - L2159` | Línea 5 (newNode->data = val) |
| **Paso 05** | `L2160 - L2189` | Línea 6 (newNode->next = *headRef) |
| **Paso 06** | `L2190 - L2219` | Línea 7 (*headRef = newNode) |
| **Paso 07** | `L2220 - L2267` | Línea 8 (Retorno de Push) |
| **Paso 08** | `L2268 - L2268` | Línea 13 después de volver a main() desde Push(&head, 10). |
| **Paso 09** | `L2269 - L2298` | Entrada a Push desde la llamada de la línea 13. |
| **Paso 10** | `L2299 - L2333` | Línea 4 (malloc segundo nodo 0x55a010) |
| **Paso 11** | `L2334 - L2365` | Línea 5 (newNode->data = 20) |
| **Paso 12** | `L2366 - L2397` | Línea 6 (newNode->next = *headRef -> 0x55a000) |
| **Paso 13** | `L2398 - L2429` | Línea 7 (*headRef = newNode -> head vale 0x55a010) |
| **Paso 14** | `L2430 - L2481` | Línea 8 (Retorno del segundo Push) |
| **Paso 15** | `L2482 - L2482` | Línea 14 después de volver a main() desde Push(&head, 20). |
| **Paso 16** | `L2483 - L2502` | Línea 14 (head = NULL; Fuga de memoria!) |
| **Paso 17** | `L2503 - L2503` | Línea 15 (return 0) |

## 5. Elementos DOM Clave (ID Map)
| ID Elemento | Línea HTML | Accesos en JS |
| :--- | :---: | :--- |
| `#addr-mode-select` | `L1765` | `L3683, L3870, L3881` |
| `#arrows-group` | `L1872` | `L3159` |
| `#brand-file` | `L1710` | `L3547, L3702, L4094` |
| `#btn-easy-mode` | `L1746` | `L3620, L3663` |
| `#btn-first` | `L1716` | `L3616, L3645` |
| `#btn-next` | `L1733` | `L3059, L3590, L3651` |
| `#btn-prev` | `L1724` | `L3058, L3586, L3648` |
| `#btn-run-code` | `L1818` | `L3966, L4140` |
| `#btn-skip-functions` | `L1739` | `L3594, L3654, L3705` |
| `#btn-terminal-clear` | `L1847` | `L4160` |
| `#btn-terminal-toggle` | `L1854` | `L4152` |
| `#btn-toggle-edit` | `L1811` | `L3907, L4136` |
| `#call-chain` | `L1801` | `L3062` |
| `#code-container` | `L1828` | `L2754, L3904` |
| `#code-editor-input` | `L1832` | `L2846, L3542, L3908, L3962 (+1 más)` |
| `#code-editor-wrapper` | `L1831` | `L2845, L3905` |
| `#code-lang-select` | `L1806` | `L3964` |
| `#editor-file` | `L1800` | `L3549, L3703, L4096` |
| `#heap-grid` | `L1902` | `L3138` |
| `#heap-heading` | `L1894` | `L3727` |
| `#heap-memory-guide` | `L1897` | `Sin listeners` |
| `#heap-summary` | `L1895` | `L3143` |
| `#lang-menu` | `L1760` | `L3757` |
| `#lang-picker` | `L1753` | `L3755` |
| `#lang-select` | `L1754` | `L3674, L3756` |
| `#line-indicator` | `L1824` | `L3056` |
| `#memory-column` | `L1868` | `L3157` |
| `#scenario-select` | `L1769` | `L3692, L4099, L4184` |
| `#skip-functions-label` | `L1740` | `L3659` |
| `#stack-grid` | `L1886` | `L3081` |
| `#stack-heading` | `L1878` | `L3724` |
| `#stack-memory-guide` | `L1881` | `Sin listeners` |
| `#stack-summary` | `L1879` | `L3135` |
| `#step-cur` | `L1731` | `L3054` |
| `#step-lbl` | `L1730` | `L3671` |
| `#step-tot` | `*Dinámico*` | `L3055` |
| `#svg-arrows` | `L1871` | `L3478, L3623` |
| `#terminal-drawer` | `L1836` | `L3932, L3937, L3942` |
| `#terminal-header` | `L1837` | `L4144` |
| `#terminal-output` | `L1861` | `L3947, L3967` |
| `#terminal-status-badge` | `L1844` | `L3955` |
| `#terminal-title-text` | `L1843` | `Sin listeners` |
| `#terminal-toggle-icon` | `L1855` | `Sin listeners` |
| `#theme-menu` | `L1783` | `L3821` |
| `#theme-picker` | `L1773` | `L3819` |
| `#theme-select` | `L1774` | `L3707, L3802, L3820` |
| `#toggle-edit-label` | `L1816` | `L3906` |

## 6. Comandos CLI para Búsqueda Ultrarrápida
```bash
# Buscar cualquier término (región, función, paso, DOM):
python3 scripts/code_graph.py --find renderStep
python3 scripts/code_graph.py --find CSS_HEAP
python3 scripts/code_graph.py --find ADDR_MAP

# Ver rango exacto de una región:
python3 scripts/code_graph.py --region JS_EXECUTION_STEPS

# Ver rango exacto de un paso de simulación:
python3 scripts/code_graph.py --step 11

# Ver grafo de dependencias de funciones:
python3 scripts/code_graph.py --graph
```