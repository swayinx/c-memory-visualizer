# Fuentes de diseño e inspiración

Registro de referencias externas consultadas para decisiones de interfaz de MemoryVisualizer. Añadir aquí cada fuente nueva que influya en un cambio, con fecha, enlace y el criterio aplicado.

## 2026-10-18 — Control de modo Vim

- [Carbon Design System: Toggle guidelines](https://www.carbondesignsystem.com/building-blocks/core/components/toggle/guidelines) — mantener estable el nombre del control mientras cambia su estado; mostrar el estado con un indicador separado.
- [Carbon Design System: Toggle specifications](https://www.carbondesignsystem.com/building-blocks/core/components/toggle/specifications) — referencia de tamaño compacto de 24 px y tratamiento visual diferenciado para estados activo, inactivo y foco.
- [Carbon Design System: Toggle accessibility](https://www.carbondesignsystem.com/building-blocks/core/components/toggle/accessibility) — el estado debe poder percibirse además del color y el control debe conservar interacción por teclado.
- [Material UI: Switch](https://mui.com/material-ui/react-switch/) — etiqueta accesible y variantes de tamaño para controles binarios.
- [Repositorio de Material UI: Switch](https://github.com/mui/material-ui/tree/master/packages/mui-material/src/Switch) — implementación y estructura de estados del componente; se consultó como referencia, sin incorporar la dependencia.
- [GitHub Primer: ToggleSwitch accessibility](https://primer.style/product/components/toggle-switch/accessibility/) — referencia para semántica de botón con estado presionado y uso con teclado.
- [Vim: Logos oficiales](https://www.vim.org/logos.php) y [SVG oficial](https://www.vim.org/images/vimlogo.svg) — fuente del logotipo usado en `assets/vim-logo.svg`; la página oficial identifica el rombo verde con “Vim” como el logotipo oficial.

Aplicación: el botón conserva la etiqueta “Vim”, mide 24 px de alto como los controles vecinos, aparece atenuado y en escala de grises al estar apagado, y recupera color al activarse. El indicador NORMAL/INSERTAR/etc. comunica el modo activo sin depender solo del color; el estado accesible se expone mediante `aria-pressed` y el nombre/tooltip localizado.

## 2026-10-18 — Posición del indicador de modo

- [VS Code: User interface](https://code.visualstudio.com/docs/editing/getting-started/userinterface) — separa la barra de estado inferior del área de editor y del panel inferior (terminal, errores y salida).
- [VS Code: Status Bar UX guidelines](https://code.visualstudio.com/api/ux-guidelines/status-bar) — ubica el estado abajo, recomienda etiquetas breves y reserva el lado derecho para información contextual.
- [CodeMirror 5: demo Vim](https://github.com/codemirror/codemirror5/blob/master/demo/vim.html) — referencia del evento `vim-mode-change` que ya usa la app para actualizar el modo actual.
- [Replit: codemirror-vim](https://github.com/replit/codemirror-vim) — repositorio del soporte Vim en CodeMirror y referencia de su integración con el editor.

Aplicación: el modo NORMAL/INSERTAR/VISUAL/REEMPLAZAR ahora aparece en una barra de estado compacta al pie del editor, encima del panel Terminal y diagnósticos. Solo ocupa espacio mientras Vim está activado.


## 2026-10-18 — Alcance de variables por línea y marco

- [GDB: Frames in Python](https://sourceware.org/gdb/current/onlinedocs/gdb.html/Frames-In-Python.html) — `Frame.find_sal()` entrega la ubicación del marco actual y `Frame.older()` recorre al llamador.
- [GDB: Symbols in Python](https://sourceware.org/gdb/current/onlinedocs/gdb.html/Symbols-In-Python.html) — `Symbol.line` indica la línea donde se declaró una variable y `Symbol.is_argument` distingue parámetros.

Aplicación: filtrar locales independientemente para cada marco activo/suspendido y alinear el estado visible con la línea que ya se ejecutó; conservar argumentos al entrar en una función.
