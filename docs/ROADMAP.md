# Roadmap: de Asset Validator a suite para artistas de videojuegos

Documento para retomar el trabajo desde cualquier chat o dispositivo. Al empezar una sesión nueva, pide que se lea este fichero entero y el `README.md`. Al cerrar una tarea, actualiza la tabla **Estado** y marca sus casillas.

## Cómo retomar

1. Mira en **Estado** la fase en curso y su rama: `git switch <rama>`. Nada está fusionado en `main` (que no tiene ni la fase 0): cada rama sale de la anterior, `feature/phase-0-foundations` → `bugfix/hard-surface-normals-and-lods` → `feature/phase-1-uvs` → `feature/phase-2-hard-surface`. La siguiente fase sale de la última.
2. Tests: `.\tests\run.ps1` (PowerShell; encuentra Blender en PATH, en la Store o en `Program Files\Blender Foundation`). Ejecuta cada `tests/check_*.py` dentro de Blender, sin interfaz, y deja la salida en `tests/_out/`. `.\tests\run.ps1 check_lods` ejecuta solo uno. Todos tienen que pasar antes de un commit. Antes, la primera vez: `python tools/fetch_wheels.py`, que baja las wheels de CoACD (no se commitean). Sin ellas, `check_decompose` sale con SKIP y la extensión no se construye.
3. Velocidad: `tests/bench.py` mide cada check con mallas de 16k, 260k y 1M de triángulos. `run.ps1` no lo ejecuta; el comando está en su cabecera. Se compara con la **Línea base**.
4. Lee **Convenciones** antes de tocar código.

## Decisiones tomadas (2026-10-27)

- **Motor de destino**: se elige en el addon (Unreal, Unity, Godot o Custom). Si algo no da para los tres, la prioridad es Unity y Unreal.
- **Tipos de asset**: la meta es cubrirlos todos. Van primero hard surface/props y entornos/modulares; personajes/skinned y orgánico/foliage después.
- **Distribución**: de momento es un addon interno; más adelante, comercial (Superhive). Por eso, las dependencias tienen que ser MIT o BSD, y los binarios externos (V-HACD, QuadWild…) siempre opcionales.
- **Blender mínimo**: 4.2 LTS, con el formato de extensión (`blender_manifest.toml`). Lo que solo existe desde 4.3 (unwrap Minimum Stretch) se comprueba antes de usarlo y tiene alternativa (CONFORMAL).
- Desarrollo y tests en Blender 5.2.3 (Microsoft Store). Unreal y Unity no están instalados, así que lo que dependa de ellos va a **Pendiente de verificar en motor**.

## Convenciones

- Una rama por tarea (`feature/…`, `bugfix/…`). Al empezar, preguntar si hay ticket `GEN-`; la fase 0 no lo tiene.
- Commit y push solo cuando lo pida el usuario. Antes del commit: `/ponytail-review` y `/code-review`.
- Los mensajes de commit terminan con `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>`.
- Nunca se commitean `.vscode/settings.json`, el cambio local de `.gitignore` ni `blender_asset_validator.zip`.
- Estilo ponytail: el mínimo código que funciona, sin abstracciones especulativas, y una prueba ejecutable por cada lógica no trivial. Los atajos con un límite conocido llevan un comentario `# ponytail: <límite>, <cómo ampliarlo>`.
- Comentarios: una línea, salvo los que explican un porqué que no es obvio (2–3 líneas). Sin cabeceras decorativas ni código comentado.
- Este documento es el tracker de las skills de Matt Pocock (opción «Other»): no se crean `.scratch/`, `GLOSSARY.md` ni `docs/adr/` sin pedirlo.
- Reglas aprendidas, no romperlas:
  - **Un fix vuelve a buscar lo que corrige en el momento de aplicarse.** Fix All aplica todos los fixes y solo revalida al final, así que los índices guardados al validar ya no sirven después de un fix anterior. Ver `triangulate_warped`.
  - Un check es una función `@register_check` dentro de `checks/`. Devuelve `CheckResult`, con `fix` (aplica la corrección) y `select` (abre Edit Mode con lo problemático seleccionado) opcionales. Los pasos del modo guiado agrupan checks por nombre de función (`core/steps.py`).
  - En Edit Mode `mesh.polygons` está desactualizado y `bmesh.to_mesh` falla, por eso los operadores que modifican mallas heredan `ObjectModeOnly`.
  - Con el Blender de la Microsoft Store hay que lanzar con `Start-Process -Wait`, porque el launcher devuelve el control antes de que Blender termine.
  - **Después de `mode_set` hay que volver a pedir `mesh.uv_layers[i]`** (y cualquier dato de la malla): la referencia de antes apunta a datos viejos, sin dar error. Ver `set_texel_density`.
  - Nada que reempaquete o desenvuelva UVs va en un **Fix**: Fix All lo aplicaría a assets ya texturizados y rompería sus texturas. Esas operaciones son herramientas aparte.
  - QuadriFlow falla con geometría non-manifold y borra las piezas finas. `operations/topology.py` lo resuelve remallando pieza a pieza y reparando antes (`_repair_for_quadriflow`, `_patch_lost_surface`).

## Dónde está cada cosa

| Ruta | Qué hay |
|---|---|
| `blender_asset_validator/checks/` | Un fichero por área (geometry, integrity, topology, shading, uvs, materials, naming, transforms) |
| `blender_asset_validator/operations/` | Lógica que modifica mallas: cleanup, topology (Clean/Retopo), lod, decimate, heatmap, uvs (islas, métricas y herramientas UV), hard_surface, bake (distancias medidas y normal map) |
| `blender_asset_validator/operators/` | Botones (`bpy.types.Operator`) que llaman a operations y engine |
| `blender_asset_validator/core/` | `engine` (carga de config y validación), `roles`, `registry`, `result`, `state`, `steps`, `mesh_utils` |
| `blender_asset_validator/config/` | `default.json` ← `engines/<motor>.json` ← `presets/<preset>.json` ← `asset_validator.json` junto al .blend |
| `blender_asset_validator/report/` | Informe de consola, JSON y HTML |
| `blender_asset_validator/cli.py` | Validación por lotes sin interfaz (CI) |
| `tests/` | `check_*.py` (tests), `run.ps1` (runner), `bench.py` (velocidad) |
| `demo/` | `build_showroom.py` (genera `Showroom.blend`), `record_demo.py` (graba el vídeo de demo en `demo/video/`, ignorado por git) |

## Estado

| Fase | Rama | Estado |
|---|---|---|
| 0 Cimientos | `feature/phase-0-foundations` | hecha, revisada, testeada (234 tests) y commiteada. Falta: que el usuario pruebe el último zip en su escena y verificar en motor. Arreglos de las pruebas con el Makarov en `bugfix/hard-surface-normals-and-lods` (252 tests) |
| 1 UVs y texel density | `feature/phase-1-uvs` (desde `bugfix/hard-surface-normals-and-lods`, sin ticket) | hecha, revisada (`/ponytail-review`, `/code-review`), testeada (319 tests) y commiteada. Falta: probarla con interfaz en tu escena y revisar el panel (ver "Siguiente paso" en la fase 1) |
| 2 Hard surface | `feature/phase-2-hard-surface` (desde `feature/phase-1-uvs`, sin ticket) | primera parte (Hard Surface Prep, Bevel, check de mid-poly) commiteada en `f82c897`. Segunda parte, el bake helper (rol `high`, Bake Normals, Export Bake Pairs), y `--jobs` en el CLI: testeados (368 tests; `check_scene` falla con la escena actual, ver notas) y commiteados el 2026-10-29 sin revisar, a petición del usuario. El 2026-11-03 se revisaron (10 hallazgos, 7 arreglados) y se arregló el solape de UVs con islas lejanas: 379 tests, revisado y commiteado el 2026-11-04 (`7c31cc2`). El mismo día: Auto Unwrap y Prep modales con Esc, y los tres bugs conocidos de Prep arreglados (385 tests), revisados y commiteados (`ffbf5d9`). Después, en `feature/showroom` (desde esa rama, sin ticket): pruebas con BlenderSuitTest_01, el arreglo del crash por mallas corruptas, los LODs sin caras duplicadas y el showroom (ver "Pruebas con BlenderSuitTest_01 y showroom"): 395 tests, revisado y commiteado en esa rama. En el repo solo va el script del showroom: el `.blend` y la normal map se regeneran. Lo siguiente está en "Siguiente paso" de la segunda parte. El 2026-11-05, en `feature/phase-2-subd-high` (desde `feature/showroom`, sin ticket): Make SubD High y el arreglo de Bake Normals con materiales con normal map (ver "Tercera parte"), testeados (435 tests; `check_scene` sale con SKIP porque en este equipo no está `Addon_Test.blend`) y revisados. Zip reconstruido e instalado en un perfil aislado; commiteado el mismo día. Después, en `bugfix/run2-findings` (sin ticket), los arreglos 1-3 del run 2, comprobados con el run 3 (444 tests). Luego, el stress test (`tests/stress/`) y el arreglo de sus cuelgues, fusionados en esta rama desde `bugfix/stress-hangs` (456 tests; ver "Cuelgues del stress test arreglados"). Después, `uv_layout` deja de juzgar densidad y stretch en las islas de materiales tiling/trim (límites conocidos: una isla con una sola cara trim cuenta entera como tiling, y `tiling_materials` es de subcadena, así que `Trimmed_Armor` coincide con `trim`). El 2026-12-22, los dos falsos positivos o huecos que quedaban del stress (CrateGolden y BooleanUnapplied): 463 tests, revisados y commiteados. Después, en `bugfix/stress-tools` (sin ticket), las herramientas que rompen con los casos sintéticos (ver "Herramientas que rompen en el stress test"): 477 tests, revisados y commiteados. Después, en `bugfix/stress-noise` (desde `bugfix/stress-tools`, sin ticket), tres de los cuatro ruidos del stress (ver "Ruido del stress test"): 493 tests, revisados y commiteados. Después, en `bugfix/stress-gaps` (desde `bugfix/stress-noise`, sin ticket), el hueco de la malla que se exporta y los cortadores de Boolean (ver "Huecos del stress test: la malla que se exporta"): 506 tests, revisados y commiteados. Después, en `bugfix/stress-small-gaps` (desde `bugfix/stress-gaps`, sin ticket), cinco huecos pequeños del stress (ver "Huecos pequeños del stress test"): 520 tests, revisados y commiteados. Después, en `bugfix/stress-last-gaps` (desde `bugfix/stress-small-gaps`, sin ticket), los cuatro últimos huecos con regla clara (ver "Últimos huecos del stress test"): 530 tests, revisados y commiteados. Después, en `bugfix/transform-fix` (desde `bugfix/stress-last-gaps`, sin ticket), el Fix de rotación y escala (ver "Fix de transforms"): 541 tests, revisados y commiteados. Después, en `bugfix/lod-deform-warnings` (desde `bugfix/transform-fix`, sin ticket), los avisos de LODs que no siguen al Armature ni a las shape keys de su asset (ver "LODs estáticos de assets que se deforman"): 544 tests, revisados y commiteados. Toda la cadena está subida en `origin/bugfix/lod-deform-warnings` con el texto del PR a `main` listo; el PR lo abre el usuario (en este equipo no hay `gh`). Después, en `feature/phase-2-trim-sheets` (sin ticket), las trim sheets (ver "Trim sheets, criterios"): 555 tests, revisados y commiteados. Quedan las herramientas que rompen con modelos reales (faltan en este equipo) y la autointersección y el z-fighting (fase 4) |
| 3 Entornos, colisiones, texturas | `feature/phase-3-textures` (desde `feature/phase-2-trim-sheets`, sin ticket) | checks de texturas (ver "Texturas, criterios"): 565 tests, revisados y commiteados (`77dc3f7`). Después, en `feature/phase-3-collisions` (desde `feature/phase-3-textures`, sin ticket), Generate Collision (ver "Generar colisiones, criterios"): 581 tests, revisados y commiteados (`12e2e23`). Después, en `feature/phase-3-prefixes` (desde `feature/phase-3-collisions`, sin ticket), presupuesto de materiales y prefijos (ver "Prefijos y presupuesto de materiales, criterios"): 593 tests, revisados y commiteados. Después, en `feature/phase-3-modular` (desde `feature/phase-3-prefixes`, sin ticket), el check de piezas modulares y Set Pivot (ver "Modulares y pivote, criterios"): 617 tests, revisados y commiteados (`9b5e2bf`). Después, en `feature/phase-3-mesh-analysis` (desde `feature/phase-3-modular`, sin ticket), el botón de Mesh Analysis (ver "Botón de Mesh Analysis"): 624 tests, revisados y commiteados (`4a0592b`). Después, en `feature/phase-3-decomposition` (desde `feature/phase-3-mesh-analysis`, sin ticket), la descomposición convexa con CoACD (ver "Descomposición convexa, criterios"): 641 tests, revisados y commiteados (`505a663`). Con ella la fase 3 queda completa, salvo lo pendiente de verificar en motor |
| 4 Topología y LOD avanzados | `feature/phase-4-geometry-checks` (desde `feature/phase-3-decomposition`, sin ticket) | `check_surface`: z-fighting, autointersección, T-junctions y piezas diminutas (ver "Checks de geometría, criterios"): 671 tests sin contar `check_scene`, revisados y commiteados (`0a4dfaf`). Después, en `feature/phase-4-lod-error` (desde `feature/phase-4-geometry-checks`, sin ticket), `check_lod_error` y el heatmap LOD Error (ver "Error de los LODs y screen size, criterios"): 696 tests sin contar `check_scene`, revisados y commiteados (`a157090`). Después, en `feature/phase-4-micro-triangles` (desde `feature/phase-4-lod-error`, sin ticket), `check_micro_triangles` y el límite de vértices GPU de móvil (ver "Micro-triángulos y límite de vértices GPU, criterios"): 718 tests sin contar `check_scene` (uno de tiempo falla también sin los cambios), revisados y commiteados (`f18f428`). Después, en `feature/phase-4-quad-lods` (desde `feature/phase-4-micro-triangles`, sin ticket), LODs en quads: el collapse y luego unir sus triángulos en quads planos, `lod.quads` (quitar loops, descartado tras un prototipo; ver "LODs en quads, criterios"): 738 tests sin contar `check_scene` (su última pasada, con el código anterior a esta tarea, dio 4 fallos de tiempo y un 6,5 % de islas colapsadas en Auto Unwrap, pendiente de mirar), revisados y commiteados (`34bf32b`). Después, en `feature/phase-4-set-flow` (desde `feature/phase-4-quad-lods`, sin ticket), Set Flow: los loops seleccionados en Edit Mode vuelven a la curva que sigue la superficie a su través (ver "Set Flow, criterios"): 760 tests sin contar `check_scene`, revisados y commiteados (`c3f9587`). Después, en `bugfix/auto-unwrap-collapsed-islands` (desde `feature/phase-4-set-flow`, sin ticket), el 6,5 % de islas colapsadas de Auto Unwrap: antes del pack, cada isla se escala hasta la densidad de la más densa (ver "Islas colapsadas de Auto Unwrap, arreglado"): `check_scene` pasa ese criterio con un 0,1 %, 762 tests sin contar `check_scene`, revisados y commiteados (`32dad8b`). Después, en `feature/demo-video` (desde `bugfix/auto-unwrap-collapsed-islands`, sin ticket), el vídeo de demo y la estación de Set Flow del showroom, sin cambios en el addon (ver "Vídeo de demo"): showroom OK, commiteado (`0ffa98a`). Después, en `feature/phase-4-external-remeshers` (desde `feature/demo-video`, sin ticket), Instant Meshes como Remesher de Retopologize (ver "Instant Meshes en Retopologize, criterios"): 780 de 781 tests sin contar `check_scene`, con Blender 5.3.1. El que falla, el de Auto Unwrap de las islas a escalas 1.000 veces distintas (salen 5 islas, no 6), falla igual en `cc9428c`, sin estos cambios; era el fixture, arreglado en `bugfix/auto-unwrap-island-count` (desde esta rama, sin ticket; ver "Islas colapsadas de Auto Unwrap, arreglado"). El zip se instaló en un perfil limpio y Retopologize con Instant Meshes funciona desde Preferences. Revisado (`/ponytail-review`, `/code-review`; ver los criterios) y commiteado (`f4f6584`) |
| 5 Personajes y orgánico | `feature/phase-5-skin-weights` (desde `feature/phase-4-external-remeshers`, sin ticket) | `check_skin_weights`: influencias de más con Fix, vértices sin peso y grupos que no deforman con Fix (ver "Pesos de skinning, criterios"): 801 tests sin contar `check_scene`, revisados (`/ponytail-review`, `/code-review`: 3 hallazgos confirmados y arreglados) y commiteados (`cf78db4`). Después, en `feature/phase-5-skinned-lods` (desde `feature/phase-5-skin-weights`, sin ticket), LODs que mantienen el Armature (ver "LODs que mantienen el Armature, criterios"): 819 tests sin contar `check_scene`, revisados (`/ponytail-review`, `/code-review`: 2 hallazgos confirmados y arreglados, 1 refutado) y commiteados (`15ab84c`). Después, en `feature/phase-5-sculpt-retopo` (desde `feature/phase-5-skinned-lods`, sin ticket), de escultura a retopo (ver "De escultura a retopo, criterios"): 832 tests sin contar `check_scene`, revisados (`/ponytail-review`, `/code-review`: 1 hallazgo confirmado y arreglado, 1 refutado en parte) y commiteados (`18c561e`). Con esto la fase 5 queda completa, salvo lo pendiente de verificar en motor |
| 6 Comercial | `feature/phase-6-ui-polish` (desde `feature/phase-6-licenses-docs`, sin ticket) | el vídeo de demo, en `feature/demo-video` (ver la fila 4). Los heatmaps como overlay GPU (ver "Heatmaps como overlay GPU, criterios"): 850 tests sin contar `check_scene`, comprobados con interfaz, revisados (`/ponytail-review`, `/code-review`: 3 hallazgos confirmados y arreglados) y commiteados (`6121096`). Las licencias (GPL-3.0-or-later) y la guía para artistas (ver "Licencias y documentación, criterios"): 5 tests en `check_license.py` (855 en la suite sin contar `check_scene`), revisados (`/ponytail-review`: nada que quitar; `/code-review`: 2 consejos de la guía corregidos, y el probe de que el build no valida la licencia) y commiteados (`613b99d`). Los textos del panel que se parten (ver "Textos del panel que se parten, criterios"): 7 tests en `check_ui_wrap.py` (862 en la suite sin contar `check_scene`), comprobado con interfaz, revisado y commiteado (`8581dd2`). Después, en `feature/showroom-coverage` (desde esta rama, sin ticket), el showroom con todas las funciones y dos filas exigentes (ver "Showroom con todas las funciones"): showroom OK, sin cambios en el addon, revisado y commiteado (`7787124`). Después, en `feature/stress-coverage` (desde esa rama, sin ticket), el stress test con todas las funciones (ver "Stress test con todas las funciones"): sin cambios en el addon, run completo: 81 de 84 como se esperaba; los 3 que no, por fallos del addon con plan de arreglo; revisado y commiteado (`a359cf2`). Queda publicar |

## Fase 0: cimientos

Todo lo demás depende de esto: el motor fija las reglas y los roles dicen qué es cada objeto.

- [x] **B1 Selector de motor y config por proyecto.** Desplegable *Engine* (Custom, Unreal, Unity, Godot) junto a *Preset*. La config se combina en este orden: `default` ← `engines/<motor>.json` ← `presets/<preset>.json` ← `asset_validator.json` junto al .blend. El motor fija el formato de export, cómo se exportan los LODs y qué nombres se reconocen como colisión o socket. Código: `core/engine.py` (`ENGINE_ITEMS`, `load_config`) y `config/engines/`.
- [x] **B2 Roles de objeto**: asset, LOD, colisión y socket (`core/roles.py`).
  - Se deducen del nombre con las expresiones regulares del motor (`roles.collision`, con el grupo `(?P<owner>…)`, y `roles.socket`) y de la marca que llevan los LODs generados.
  - Cada check declara a qué roles se aplica con `@register_check(roles=…)`; por defecto, asset y LOD. Las colisiones solo pasan `check_transforms` y `check_collisions` (colisión que apunta a un mesh que no existe).
  - Un `UCX_` sin material ya no bloquea el export.
- [x] **Export por motor** (`operators/export.py`, `_engine_layout`):
  - **Unity**: un FBX por asset con `Name_LOD0…n` (el base se renombra a `_LOD0` durante el export).
  - **Unreal**: un Empty `LodGroup` (`fbx_type`) sobre `Name_LOD0…n`, `UCX_Name_LOD0_NN` (renombrado durante el export) y `SOCKET_`. La estructura del FBX está comprobada con `parse_fbx` en `tests/check_engines.py`.
  - **Godot**: un .glb con `-colonly`, sin LODs.
  - Nombres, padres y transforms se restauran después del export. El operador se llama ahora `asset_validator.export` (antes `export_fbx`).
- [x] **B3 Velocidad**: numpy en `shading_stats`, en el solape de UVs (rejilla con cada par probado una sola vez, en la celda donde empiezan a solaparse sus cajas, y SAT vectorizado) y en `quad_warps`. Da los mismos resultados que la versión anterior en 16 mallas y 300 sopas de triángulos aleatorias. Números en **Línea base**.
- [x] **B4 Informe JSON/HTML y CLI** (`cli.py`, `report/generator.py`): `blender -b --factory-startup --python blender_asset_validator/cli.py -- [--engine unreal] [--preset mobile] [--report out.json|out.html] [--jobs N] a.blend b.blend …`.
  - Sin `--engine`, usa el motor guardado en cada .blend.
  - Código de salida 1 si hay errores, comprobado con el Blender de la Store.
  - `--jobs` (2026-10-29, a petición del usuario): cada fichero se valida en su propio Blender en segundo plano (`bpy.app.binary_path`, el propio `cli.py` con ese fichero solo y `--jobs 1`). Por defecto usa la mitad de los núcleos lógicos. Los threads de `ThreadPoolExecutor` solo esperan a los procesos, sin tocar `bpy`. Un Blender que muere sin escribir su informe (un .blend corrupto) da un error en ese fichero; `--python-exit-code 2` distingue un fallo de Python del exit 1 de "hay errores". Si el binario no se puede lanzar, valida uno detrás de otro. Medido con 8 .blend de una esfera de 260k triángulos cada uno, en 16 núcleos lógicos: de 30,3 s con `--jobs 1` a 10,1 s con `--jobs 8`, con informes idénticos. Lo que no baja es el arranque de cada Blender (unos segundos), así que la ganancia se acerca a N cuanto más pesa cada fichero.
  - Revisión (2026-11-03): con un Blender por fichero, 16 props pequeños tardaban 10,1 s con `--jobs 8` y 6,1 s con `--jobs 1`, porque cada arranque cuesta 3,1 s. Ahora hay un Blender por job y los ficheros se reparten entre ellos (`files[i::jobs]`): los mismos 16 tardan unos 6-7 s, lo mismo que en secuencial. En props pequeños no se gana nada, pero ya no se pierde. Si un hijo muere sin escribir el informe, sus ficheros se repiten de uno en uno, y el corrupto sigue fallando solo. Probado con el Blender de la Store, que lanza los hijos sin problema. Ese launcher no reenvía el stdout del proceso, así que el test captura la consola desde `cli.main`.
- [x] **B5 Excepciones y aprobaciones por objeto** (`core/waivers.py`, `core/steps.py`).
  - La casilla junto a un aviso pide un motivo y lo guarda en el objeto, en `asset_validator_waivers`. La clave es un hash del mensaje con los números y el nombre del objeto en blanco, así que la aceptación sobrevive a que cambie el recuento.
  - Los errores no se pueden aceptar.
  - Las aprobaciones se guardan en `obj["asset_validator_approved"]`. No se invalidan si se edita la malla a mano después de aprobar (el export revalida igualmente).
- [x] **B6 Heatmaps** (`operations/heatmap.py`, `operators/heatmap.py`):
  - Un atributo de color temporal `AV_heat` que se ve en Solid > Attribute. El export lo borra.
  - Métricas: Quad Warp y Triangle Quality. Se añaden en `METRICS` como una función que devuelve un valor 0..1 por cara (NaN = no aplica).
- [x] **B7 Extensión 4.2**: `blender_manifest.toml` (id `blender_asset_validator`), validado e instalado con `extensions.package_install_files` en un perfil de usuario aislado (`BLENDER_USER_RESOURCES`). Se quitaron `bl_info` y las ramas para Blender anterior a 4.1.

### Notas de la fase 0, útiles para retomar

- **Los exportadores ignoran los objetos ocultos de la selección**: el FBX usa `context.selected_objects` y el glTF `select_get()`. Las colisiones y la colección `LODs` suelen estar ocultas y se perdían. Ahora se exporta desde una colección temporal con el parámetro `collection=` de los exportadores (existe desde 4.2), sin tocar la selección.
- `Region.active_panel_category` es de solo lectura. Para capturar el panel en una prueba con interfaz, se registra el panel con `bl_category = "Item"` y `preferences.view.show_splash = False`.
- `tests/run.ps1 check_x` no funcionaba: el primer argumento posicional iba a parar a `-Blender`. Se arregló con `[CmdletBinding(PositionalBinding = $false)]`.
- **Probar siempre con la escena real del usuario**, no solo con mallas sintéticas: `C:\Users\hugom\Documents\Assets\BlenderSuitTest_01.blend`, en este equipo. Ábrela en segundo plano y nunca la guardes. Es un coche de unos 190k triángulos por malla, con **11.579 piezas sueltas**.
  - Desde la fase 1 (2026-10-28, en otro equipo): `Addon_Test.blend` en la raíz del repo (sin commitear; preset Cinematic guardado; el usuario la va cambiando: el 2026-10-29 tenía 5 mallas del Audi R8, 410k caras, con LODs del capó). Lo usa `tests/check_scene.py`, que la abre sin guardarla y sale con SKIP si no está. Suele estar abierta en el Blender del usuario: nunca se guarda. En `test_assets/` hay más: Audi R8 (FBX), una roca escaneada (FBX) y un T-Rex (OBJ).
- **Retopologize "colgado" en el coche** (2026-10-27): no era un bucle, eran 145 ejecuciones de QuadriFlow seguidas, más una copia del bmesh entero por cada pieza, sin ninguna señal. Más de un minuto con Blender congelado, multiplicado por cada coche seleccionado. Arreglo:
  - `retopologize_steps` es un generador.
  - El operador es modal: avanza una pieza por tick, muestra el progreso en la barra de estado y se cancela con Esc.
  - Resultado con la interfaz: 57 s y como mucho 7,7 s congelado (antes, todo el tiempo). Sin interfaz: de 62 s a 39 s.
- **Retopologize colgado de nuevo** (2026-10-27, después del commit `1631bee`). El usuario hizo Merge by Distance a 0,0001 en el coche, lo que fusiona capas del cristal, y Blender se quedó sin responder. Con `py-spy dump --pid` se vio que estaba en una sola llamada a QuadriFlow, la pieza 3 de 119, desde hacía más de 10 minutos.
  - Causa: `_shape_mesh`, que había metido por velocidad, cambiaba el orden de los vértices de la entrada. Con "preserve sharp" y "preserve boundary", QuadriFlow no termina nunca con ese orden; con el orden original de la malla tarda 2 s. Aun en el orden original, otras dos piezas de esa malla tampoco terminan.
  - Arreglo: QuadriFlow corre en un Blender en segundo plano (`operations/remesh_worker.py`, `_Remesher` en `topology.py`). La pieza va en el orden de la malla y se envía en un `.npz`. Si pasa de `_time_limit` (15 s, más 1 s por cada 300 quads y por cada 20k triángulos de entrada, y 10 s más si el worker acaba de arrancar), se mata el proceso y la pieza conserva sus caras. Esc lo para en cualquier momento. Si el worker muere 3 veces seguidas, el error lo dice, en vez de contarlo como fallos de QuadriFlow.
  - Con la interfaz y los pasos del usuario: unos 110 s, 2 piezas cortadas por tiempo y como mucho 6,7 s congelado (al reconstruir UVs y normales). Mientras corre se puede mover la vista (sin Ctrl ni Alt: Alt+rueda cambia de frame).
  - Lo que queda: el panel de redo (cambiar el ratio después) ejecuta `execute`, que bloquea la interfaz durante todo el proceso, aunque ya no puede colgarse para siempre. Y si se mata el Blender del artista en mitad de una pieza colgada, el worker sobrevive (`ponytail:` en `_Remesher._kill`).
  - Fix All decima el coche de 191k a 50k triángulos: es el fix del check de polycount, que decima al presupuesto (`max_triangles`). Es lo previsto, pero sorprende; quizá debería pedir confirmación.
- **Fix All rompía el coche** (2026-10-27). El arreglo de caras degeneradas hacía merge by distance (0,1 mm) en **toda** la malla y fusionaba piezas separadas muy juntas (las capas del cristal): para quitar 30 caras borraba 615 y dejaba 840 aristas con 3 o más caras y unas 20k caras invertidas. Ahora solo toca las caras que reporta el check, cada una soldada consigo misma. Tiene un test de regresión en `check_regressions.py` con dos capas a 0,05 mm.
  - Regla: **un fix toca solo lo que su check reporta, nunca la malla entera.**
- Medido en la escena del coche (3 mallas seleccionadas, sin interfaz):

  | Operación | Tiempo | Nota |
  |---|---|---|
  | Validar | 8 s | |
  | Fix All | 25 s | |
  | Generate LODs | 30 s | 21 s son `bake_mesh` del decimate |
  | Clean Topology | 31 s | |
  | Heatmap | 0,4 s | |

  Fix All, LODs y Clean Topology bloquean la interfaz sin dar ninguna señal. Si molesta, el mismo patrón modal que Retopologize, o al menos `wm.progress_update` por objeto.
- Pendiente menor: `triangulate_warped` puede generar una cara degenerada nueva (30 → 31 en `.001`), y entonces Fix All necesita una segunda pasada.
- **Revisión antes del commit** (2026-10-27, `/ponytail-review` y `/code-review`). Arreglado, cada punto con su test:
  - Colisión de un mesh cuyo nombre acaba en `_NN` (`UCX_Pipe_90`): el índice es opcional, así que gana el mesh con el nombre completo (`collision_owner`).
  - El .blend guarda el número del item de un enum, no su nombre. Era la posición en la lista, y añadir un perfil desplazaba a los demás. Ahora es un crc32 del nombre (`_profiles`). Un perfil que falta se lee como `""` y cae a Custom o Default. Por eso, los .blend guardados antes con un preset elegido vuelven a Default.
  - El export Unity/Unreal renombra también los LODs a `Name_LOD1…n`; antes conservaban el nombre con el que se generaron.
  - Una regex de roles inválida o sin `(?P<owner>…)` en `asset_validator.json` sale como error de config en el panel, no como traceback. Un `lod.export_target` desconocido también da error.
  - Aceptar un aviso relee el objeto: el redo tras un undo veía la caché y retiraba la aceptación. Además, ya no revalida el paso entero.
  - Un UV NaN volvía O(T²) el solape de UVs: 7 s con 80k triángulos, unos 20 min con 1M.
  - Una excepción dentro del modal de Retopologize dejaba vivo el timer.
  - Los LODs heredaban las aprobaciones del asset por `obj.copy()`.
  - El heatmap Triangle Quality usa el `min_triangle_quality` del check: la mitad de la rampa es el límite, como en Quad Warp.
  - Descartados tras medirlos: `foreach_get` con int64 no es más lento que con int32 (0,14 s frente a 0,17 s en 2M loops), y `load_config` en cada redibujado del panel cuesta 0,15 ms.
- **Pruebas con el Makarov** (2026-10-28): `C:\Users\hugom\Documents\Assets\makarov-pm\source\Makarov.blend`, una pistola casi final: 8 piezas emparentadas a `Makarov_base` (escala 0,034 y rotación de un import FBX), 13,7k triángulos en total, todo triángulos, normales custom y texturas horneadas empaquetadas. Se prueba con una copia en el scratchpad. Todo tarda menos de 1 s, salvo Retopologize (28 s) y el export glTF (12 s). Hallazgos:
  - **`transfer_normals` estropea las aristas duras**: con `POLYINTERP_NEAREST`, copiar las normales a una malla *idéntica* deja el 5 % de las esquinas a más de 45° (cogen la normal de la cara vecina). Con `NEAREST_POLYNOR` el error es 0, y en Clean Topology el p95 baja de 49° a 7°. Afecta a `fix_normals`, Clean Topology, LODs y Retopologize: el arreglo es una línea en la función compartida.
  - **Los LODs generados bloquean el export** a Unreal/Unity (`Makarov_mag_LOD3`: 2 caras al revés) y traen vértices/aristas sueltos y non-manifold que el original no tiene.
  - **Falsos positivos de "closed part facing inward"** en LODs pequeños: la bala LOD2 (88 caras) sale entera "hacia dentro", pero su volumen con signo es positivo, como el original. `recalc_face_normals` falla en cascos de pocas caras; el volumen con signo es fiable. Sí hay una pieza invertida de verdad (`Makarov_base_LOD3`, volumen negativo).
  - **Transforms**: 15 errores bloquean el export del arma tal como está. El de la raíz (escala 0,034) es correcto; los de los hijos son pivotes de piezas móviles (corredera, martillo, gatillo, cargador), y aplicarlos los pierde. Además, `individual_files` parte el arma en 8 ficheros sin jerarquía.
  - **Godot**: cada .glb incrusta las texturas 4K: 8 ficheros, 245 MB (38 MB solo la bala).
  - **Clean Topology y Retopologize en un asset ya horneado**: Clean Topology conserva forma y UVs (la textura se lee igual), pero quadea una malla que el baker trianguló, y salen 40-54 quads alabeados por pieza. Retopologize duplica las costuras UV. Son herramientas de antes del bake. El aviso de slivers (1.012, el 7 % de los triángulos) recomienda justo esas dos herramientas.
  - Lo que va bien: Fix All no toca nada del arma (no hay nada arreglable) y el FBX y el glTF vuelven idénticos al reimportarlos (geometría, normales custom y UVs). El CLI devuelve 1 y escribe el HTML.
  - Menores: en el Floor (54 aristas con 3+ caras), Fix All pasa de 8 a 12 caras al revés. Los nombres de mesh `.001` no tienen fix. El heatmap Quad Warp sale todo gris en mallas trianguladas.
- **Arreglado en `bugfix/hard-surface-normals-and-lods`** (2026-10-28, rama desde la fase 0, sin ticket). Cada punto tiene un test en `check_regressions.py`, y se ha comprobado que falla con el código anterior.
  - `transfer_normals` muestrea en una copia con cada cara separada y encogida un 1 % hacia su centro (`POLYINTERP_NEAREST`). Así una esquina en una arista dura lee su propia cara. Se probó `NEAREST_POLYNOR`: arregla la copia idéntica, pero escalona las normales de los LODs, porque no interpola. Medido en el Makarov: Clean Topology pasa de p95 49° a 3°, y la corredera LOD1, del 36 % al 8 % de esquinas desviadas más de 10°. El coste a 1M triángulos pasa de 5,3 s a 6,5 s: `normals_split_custom_set` con `.tolist()` es 6 veces más rápido que con un array numpy.
  - `fix_normals` ya no transfiere. Guarda las normales antes de dar la vuelta a las caras y las vuelve a escribir: al girar unas caras se rehacen los abanicos de suavizado y se estropean las normales guardadas de las vecinas. Las de una cara girada se orientan hacia su cara.
  - `wrong_way_faces`: en cada pieza, las caras malas son las de la minoría (antes, en una pieza abierta, marcaba las 13 de la mayoría en vez de las 3 sueltas). Una pieza cerrada mira hacia dentro si su volumen con signo es negativo, y eso es un aviso aparte. La primera versión decidía también las caras malas por el volumen: en una habitación con una cara suelta, marcaba las otras 95, y el Fix automático de los LODs la habría girado hacia fuera sin avisar. Coste: `check_normals` pasa de 4,0 s a 4,8 s con 1M triángulos.
  - LODs: después del colapso se borran los vértices y aristas sueltos y se giran las caras al revés. Las aristas duras ya no se protegen ni se usan como borde en el decimado: con las aristas duras que la transferencia nueva marca en el LOD1 (169 en el cargador), el colapso del LOD2 hacía 20 aristas con 3+ caras. En un asset de juego están casi siempre sobre costuras UV, que siguen protegidas. El Makarov ya exporta con LODs a Unreal y Unity, y el FBX vuelve idéntico al reimportarlo (32 mallas). Coste a 1M triángulos: la limpieza añade unos 4 s a un Generate LODs de 34-37 s, casi todo en `wrong_way_faces`; saltarse la escritura cuando no hay nada que girar no ahorraba nada medible.
  - Las normales custom se borran antes del decimado con `mesh.customdata_custom_splitnormals_clear`, no quitando el atributo `custom_normal`, que solo existe en las versiones recientes (en 4.2 no se ha podido probar).
  - Aviso en `check_transforms` cuando el export pierde el vínculo con el padre: con `individual_files`, cuando el padre no se exporta, o cuando un LOD Group de Unreal ocupa su sitio. No sale en LODs ni colisiones. El export no cambia.
  - `tests/bench.py` llevaba roto desde que se añadieron los roles: llamaba a `check_collisions` con objetos que no son colisión.
  - Queda: LOD3 sigue degradando normales y texturas (es lo esperable al 10 %), y `Makarov_base_LOD3` tiene una pieza plegada de verdad (volumen negativo), que sale como aviso "inward". Los .glb con texturas duplicadas siguen igual. Aceptado en la revisión: el LOD1 tampoco protege las aristas duras que no están sobre una costura UV (`check_shading` ya las avisa), y en una pieza cerrada plana (una tarjeta de doble cara soldada) el aviso "inward" sale al azar, porque su volumen es ~0 (`ponytail:` en `wrong_way_faces`).
- **Siguiente paso** (hecho): la fase 1. Los puntos lentos que quedan (ver Línea base) solo valen la pena si un asset real lo pide.

## Fase 1: UVs y texel density

Código: `operations/uvs.py` (islas, métricas, herramientas), `checks/uvs.py` (`check_uvs`, movido desde `geometry.py`; `check_uv_layout`; `check_lightmap_uv`), `operators/uvs.py`, sección `uv` de `config/default.json`. Tests: `tests/check_uvs.py`.

- [x] Check de texel density por isla contra el objetivo del perfil (`uv.texel_density` px/m a `uv.texture_size`, ±`texel_tolerance`). La línea INFO de cada objeto da su densidad (mediana ponderada por área 3D): eso es "medirla". **Set Texel Density** la fija: escala cada isla en numpy alrededor de su centro y empaqueta sin reescalar (`pack_islands(scale=False)`); si no cabe en 0–1, lo dice. *Copy from Active* la copia entre objetos. No se usa `uv.average_islands_scale`: da lo mismo con un paso menos.
- [x] Check de estiramiento por isla: área (cuánto se aparta la escala UV de cada cara de la de su isla, `max_area_stretch`) y ángulo (error medio de los ángulos de las esquinas, `max_angle_stretch` en grados).
- [x] Separación entre islas en píxeles (`min_island_gap_px` a `texture_size`). Se mide en la rejilla de píxeles de la textura: los bordes de cada isla se dibujan en píxeles, se engordan medio margen, y las islas que comparten un píxel están demasiado cerca. Cuenta islas, no pares.
- [x] Islas fuera de 0–1, salvo en materiales tiling (regex `uv.tiling_materials` sobre el nombre) o UDIM (imagen `TILED`: la isla solo tiene que caber en una baldosa).
- [x] Canal de lightmap UV1 sin solapes y dentro de 0–1. Si falta, solo es error con `uv.require_lightmap`. El Fix lo rehace con `uv.lightmap_pack` y no toca UV0. xatlas no hizo falta.
- [x] Heatmaps *Texel Density* (lejos del objetivo, por exceso o por defecto; sin objetivo, de la mediana del objeto) y *UV Stretch*.
- [x] **Auto seams para hard surface** (**Auto Unwrap**):
  1. Seams en las aristas marcadas sharp (si no hay ninguna, en las que doblan más de `topology.feature_angle`), en los bordes de material y en los bordes abiertos.
  2. Unwrap: MINIMUM_STRETCH si existe, si no CONFORMAL.
  3. Si una isla estira demasiado, se corta por el camino de aristas más dobladas (desde la más doblada, en las dos direcciones, hasta llegar a un seam o un borde) y se repite, hasta 4 rondas.
  4. Las aristas cóncavas puntúan 1,5 veces más. Las "ocultas" no se tienen en cuenta.
- [x] Pesos de importancia en el unwrap: `use_weights` con el grupo `uv_importance`, si el operador tiene ese parámetro (4.3+) y el objeto tiene el grupo.
- [x] Enderezar islas de quads: opción *Straighten Quad Islands* de Auto Unwrap (Follow Active Quads en las islas hechas solo de quads).

### Notas de la fase 1, útiles para retomar

- **Las escenas de prueba del roadmap no están en este equipo** (`C:\Users\hugom\Documents\Assets\...`). Se probó con lo que hay en `test_assets/` (sin commitear): el Audi R8 (FBX, 144 mallas, 178k caras), la roca (FBX, escaneo de 35k caras), el T-Rex (OBJ, 250k caras) y `Addon_Test.blend` (abierto en segundo plano, nunca guardado).
- **UV0 es `uv_layers[0]`**, no la capa activa: es la que muestrea el material en el motor. `check_uvs` usaba la activa; con una sola capa da lo mismo.
- **Islas**: caras unidas por una arista con las mismas UVs en sus dos extremos, como las ve Pack Islands. Coinciden exactamente con `bpy_extras.mesh_utils.mesh_linked_uv_islands` (test). Union-find en numpy (`_components`).
- **Ninguno de los checks de layout tiene Fix**: Set Texel Density y Auto Unwrap reescriben UV0, y Fix All los aplicaría a assets ya horneados (el Makarov).
- **El check de huecos se rehízo dos veces con los assets reales**:
  1. Por pares de aristas (rejilla y distancia entre segmentos) se colgaba con el Audi: una malla con todas sus UVs en un parche de 15×20 px (paleta de colores) daba 43 millones de pares.
  2. En píxeles seguía atascado con la fibra de carbono, que tiene UVs de −154 a 217 (22 millones de píxeles de borde por malla). Ahora hay un presupuesto de 5 M de filas: si se pasa, solo se recortan las aristas más largas. Además, se saltan las islas que están fuera de 0–1, que ya tienen su propio aviso.
- **Islas de color sólido** (la isla entera cabe en un texel; mapeo de paleta): no tienen textura que medir, así que quedan fuera de densidad, estiramiento y huecos. Se cuentan en la línea INFO y no cuentan para la mediana.
- Resultados con los assets reales (densidad objetivo 512 px/m por defecto): casi todo sale con aviso de densidad, porque ninguno está hecho a 512. Es lo esperado: el perfil del proyecto fija su objetivo, y `texel_density: 0` lo desactiva. Tiempos de `check_uv_layout`: Audi 11 s (144 mallas), T-Rex 3,2 s, roca 0,6 s, `Addon_Test` 1,9 s.
- **Minimum Stretch (SLIM) de Blender 5.2 colapsa islas** de mallas reales: con los seams por ángulo, el 72 % de los triángulos de la roca salía con área UV 0, y el T-Rex quedaba en una tira de 0,005 de ancho. Angle Based y Conformal no lo hacen. `_unwrap` detecta las islas con más del 5 % de su área colapsada, las rehace con Conformal y las deja en Conformal en las rondas siguientes; si no, SLIM las volvía a colapsar cada ronda, con minutos por ronda. Angle Based arregla lo mismo, pero tardaba minutos en las islas grandes y cerradas del esqueleto.
- Auto Unwrap, medido: lexan de `Addon_Test.blend` 11,6 s (178k caras), T-Rex 34 s (250k caras; antes de los arreglos, 256 s), roca 11 s, neumático del Audi 3 s. En orgánico (roca, T-Rex) salen miles de islas por los seams por ángulo: es una herramienta de hard surface, y lo orgánico es la fase 5. Sobre mallas reales siguen saliendo solapes tras el empaquetado. No se investigó más a fondo: la sospecha son triángulos casi degenerados de Conformal (unos 860 en la roca).
- **Set Texel Density centra cada isla en (0,5; 0,5) antes de escalarla**. Islas con UVs en torno a 500 (basura o tiling) perdían hasta un 10 % de área por la precisión float32, y Pack Islands (closest UDIM) empaqueta en la baldosa donde están las islas. Hay test.
- El margen de empaquetado es `ADD`, que es exacto con `scale=False` (Set Texel Density). Con `scale=True` (Auto Unwrap), el margen encoge con el layout, así que en layouts densos queda por debajo del configurado: en el lexan, el 65 % de las islas quedaron demasiado cerca, y `check_uv_layout` lo avisa. `FRACTION` sería exacto, pero `pack_islands` se quedó más de 20 s girando con un cubo. Pendiente: probar a empaquetar dos veces (escalar primero y después empaquetar sin escalar con el margen).
- **Siguiente paso**:
  1. Probar la fase 1 con interfaz en tu escena: el paso "Shading & UVs", las dos herramientas, los heatmaps y la línea INFO de densidad.
  2. ~~Decidir si la densidad objetivo por defecto (512 px/m) se queda o pasa a 0.~~ Decidido el 2026-10-29: se queda en 512. Es el estándar indie/PC; el aviso se acepta, o el perfil del proyecto fija otro objetivo. Además, así Hard Surface Prep tiene una densidad que aplicar.
  3. ~~Medir con `tests/bench.py`.~~ Hecho el 2026-10-29: ver **Línea base**. En `Addon_Test.blend` (410k caras), `check_uv_layout` es lo más lento de la validación: 15,5 s de 21 s.
  4. ~~La fase 2 (hard surface).~~ Empezada: Hard Surface Prep encadena Auto Unwrap y Set Texel Density.
- ~~Pendiente menor: el panel no se ha revisado con interfaz.~~ Revisado el 2026-10-29 con capturas (ver las notas de la fase 2).

## Fase 2: hard surface

### Primera parte: criterios (2026-10-29, antes del código)

Alcance: Hard Surface Prep, support loops con bevel y check de mid-poly. Quedan para después el bake helper, el crease para SubD (hace el `_high`, así que va con el bake helper) y las trim sheets. Cada criterio es un test en `tests/check_hard_surface.py`.

**Hard Surface Prep** (`asset_validator.hard_surface_prep`). Trabaja sobre las mallas seleccionadas: lo de la malla, una vez por malla compartida; los modificadores, en cada objeto.

- FR-1: sombreado smooth y sharp en las aristas que doblan más de *Sharp Angle* (por defecto, `topology.feature_angle`). Las sharp que ya estaban se conservan (`object.shade_smooth_by_angle` con `keep_sharp_edges`).
- FR-2: Auto Unwrap. Seams en las sharp, en los bordes de material y en los bordes abiertos, cortes por estiramiento y pack.
- FR-3: si `uv.texel_density` > 0, Set Texel Density con ese valor. Con 0 se queda el pack de Auto Unwrap.
- FR-4: un modificador Weighted Normal (Face Area, Keep Sharp, fijado al final con `use_pin_to_last`), si el objeto no tiene ya uno activo.
- FR-5: opción *Bevel Sharp Edges* (support loops para mid-poly). Las sharp pasan a bevel weight 1 y dejan de ser sharp. Se añade un Bevel limitado por weight, con *Segments* (2) y un ancho del 0,5 % de la dimensión mayor del objeto, delante del Weighted Normal. Medido antes en 5.2 con un cubo: si las aristas siguen sharp, el Bevel copia la marca a los bordes del bisel (24 aristas duras); sin Weighted Normal, las caras grandes se curvan 29°; con los dos, 0,6°.
- FR-6: una línea por objeto con las sharp, las islas, la densidad y los modificadores añadidos.
- FR-7: **check de mid-poly** (`check_weighted_normal`, solo assets: los LODs llevan las normales horneadas, sin modificadores). Con `hard_surface.require_weighted_normal: true`, un asset sin Weighted Normal activo en el viewport es un error, con un Fix que añade uno y no toca nada más. Con `false` (por defecto) no dice nada.
- FR-8: el check va en el paso "Shading & UVs". Hard Surface Prep va en las herramientas de ese paso y en el modo normal.
- NFR-1: Prep tarda lo que Auto Unwrap más Set Texel Density. En la malla más grande de la escena real del usuario, menos de 60 s.

| AC | Requisito | Dado / cuando / entonces |
|---|---|---|
| 1 | FR-1, 2 | Un cilindro de 32 lados sin marcas, con `texel_density` 0: tras Prep tiene 64 sharp (los bordes de las tapas), 3 islas y ningún aviso de `check_uv_layout` ni de `check_uvs` |
| 2 | FR-1 | Una arista del tubo marcada sharp a mano sigue sharp y es seam |
| 3 | FR-3 | Con objetivo 512: cada isla a 512 ±1 % y todas dentro de 0–1 |
| 4 | FR-4 | Hay un Weighted Normal con Keep Sharp, y repetir Prep no añade otro |
| 5 | FR-4 | `check_shading` no avisa de aristas duras fuera de seams |
| 6 | FR-5 | En un cubo con Bevel: la pila es Bevel → Weighted Normal, el mesh evaluado no tiene sharp, y las esquinas de las caras grandes se apartan menos de 2° de su normal |
| 7 | FR-7 | Con el perfil que lo pide: error sin Weighted Normal; Fix lo añade y el error desaparece. Un LOD no da error. Sin el perfil, ningún resultado |
| 8 | FR-8 | El check está en un paso (`check_steps`) y el operador se registra y se ejecuta desde `bpy.ops` |
| 9 | NFR-1 | `check_scene.py`: Prep en la malla más grande de la escena real, en menos de 60 s |

Casos límite: una malla sin caras se salta, sin error. Duplicados enlazados: la malla se prepara una vez, y cada objeto recibe sus modificadores. Un Weighted Normal desactivado no cuenta para el check. Si la densidad no cabe en 0–1, la línea lo dice (es el mensaje de Set Texel Density).

Fuera de alcance: `harden_normals` en el Bevel (el Weighted Normal ya aplana las caras grandes, y como va detrás, lo sobrescribiría), un modo modal con progreso (Prep bloquea lo mismo que Auto Unwrap) y ajustar un Bevel que ya exista (si hay uno activo limitado por weight, no se añade otro; tras la revisión).

### Notas de la primera parte, útiles para retomar

Código: `operations/hard_surface.py`, `operators/hard_surface.py`, `check_weighted_normal` en `checks/shading.py` y la sección `hard_surface` de `config/default.json`. Tests: `tests/check_hard_surface.py`, 25 tests. Los cinco puntos delicados se comprobaron mutando el código: el test falla sin `keep_sharp_edges`, sin borrar las sharp al pasarlas a bevel weight, sin `use_pin_to_last`, sin `roles=("asset",)` y sin mirar `show_viewport`. El de `use_pin_to_last` no fallaba al principio, porque el operador añade el Bevel antes que el Weighted Normal. Hubo que añadir el caso real: un objeto que ya tiene Weighted Normal (por el Fix o por un Prep anterior) y al que después se le pone Bevel.

- **API de 5.2, comprobada**: `object.shade_smooth_by_angle(angle, keep_sharp_edges)` conserva las sharp marcadas y las normales custom, y no añade modificadores. Con normales custom, mide el ángulo entre ellas y no entre las caras, así que Prep ya no lo usa (ver "Bugs conocidos de Prep"). Necesita `temp_override` con el objeto como seleccionado y activo. No existen `Mesh.set_sharp_from_angle` ni `ObjectModifiers.move`; para el orden se usa `use_pin_to_last` en el Weighted Normal. En 4.2 no se ha podido probar (`use_pin_to_last` debería existir desde 4.2).
- **Escenas reales en este equipo** (`$env:AV_SCENE`, ver Tests en el README):
  - `C:\Users\hugom\Documents\Assets\makarov-pm\source\Makarov.blend`: Prep con Bevel en 1,4 s en el cargador (4,5k caras): 1.030 sharp, 374 islas, 512 px/m dentro de 0–1. Bevel + Weighted Normal se evalúan en 0,05 s (de 4,5k a 8k caras). Quedan solapes de UV tras el empaquetado y 19 islas estiradas: es lo que la fase 1 ya anotó de Auto Unwrap en mallas reales.
  - `C:\Users\hugom\Documents\Assets\BlenderSuitTest_01.blend` ya no es solo el coche: el 2026-10-29 tenía 20 mallas y 2,6M de caras (copias de la carrocería del Audi, sus Retopo y LODs, el Gipsy Danger y `geo_dead_LOD2`, el escaneo del coche destrozado). La validación completa tarda 105 s, lineal con el tamaño. `check_scene.py` escala ahora el límite: 30 s por cada 400k caras.
  - **Carrocería del Audi** (`aud_r8_08_lod0_body_black_glass_`, 190k caras, 11.579 piezas): Prep en 16,8 s, sin área colapsada. Cumple NFR-1. Que 512 px/m no quepan en una textura de 2048 es lo esperable en un coche entero.
  - **El escaneo** (`geo_dead_LOD2`, 564k caras) es la malla más grande de la escena, así que es la que coge `check_scene.py`: Prep (y Auto Unwrap, que es lo mismo) tarda de 385 a 557 s, con Blender bloqueado y sin poder cancelar. Marca 286k sharp y deja 77k islas, con un 8-16 % del área colapsada. Medido por fases: el 88 % es `bpy.ops.uv.unwrap` nativo (4 llamadas de unos 2 min), luego `uv_stats` (56 s en 9 llamadas) y `face_islands` (47 s en 10). En nuestro código no hay nada que acelerar; solo se podría cancelar entre llamadas o sacar el unwrap a un proceso aparte, como QuadriFlow. Es un escaneo orgánico, fuera del alcance de hard surface (fase 5), pero es fácil lanzarlo sin querer seleccionando todo. **Sin decidir**: proteger o hacer modal Auto Unwrap/Prep, o solo documentarlo. Por eso NFR-1 falla en `check_scene.py` con esta escena.
- **Interfaz** (capturas con Blender abierto y el panel en la pestaña Item): Prep va en su propia fila, en el modo normal y en el paso 4. En el N-panel no caben tres botones con texto en una fila, así que `_STEP_TOOLS` es ahora una lista de filas. Desde la interfaz (invoke, que toma el ángulo de `topology.feature_angle`) con Bevel, la pila queda Bevel → Weighted Normal. La descripción del paso 4 ya salía cortada antes de este cambio.
- `check_scene.py`: Set Texel Density usa ahora la densidad mediana de la propia malla. Con 64 px/m fijos, todas las islas del Makarov quedaban por debajo de 4×4 px y no había nada que medir.
- **`/code-review`** (2026-10-29): 15 hallazgos. Arreglados, cada uno con su test (los seis se comprobaron mutando el código):
  - Un Weighted Normal añadido a mano sin fijar quedaba delante del Bevel. Ahora Prep fija al final todos los Weighted Normal.
  - Las sharp pasaban a bevel weight aunque no se añadiera ningún Bevel que las biselara (había otro Bevel, por ángulo o desactivado). Ahora solo se omite el Bevel si ya hay uno activo limitado por weight.
  - Prep, Auto Unwrap y Set Texel Density reescribían las UVs de los LODs y de las colisiones seleccionadas. Ahora solo tocan assets (`asset_meshes` en `operators/uvs.py`).
  - Un modificador *Smooth by Angle* (de Shade Auto Smooth, fijado al final) volvía a marcar sharp los bordes del bisel: 48 aristas duras en un cubo, medido. Prep lo quita, porque las sharp marcadas hacen su trabajo.
  - `invoke` pisaba el ángulo pasado con `INVOKE_DEFAULT`. **Sin interfaz, `INVOKE_DEFAULT` no llama a `invoke`**: ejecuta `execute`. Por eso el test headless no podía detectarlo, y se comprobó con Blender abierto (con el arreglo, 16 y 24 sharp; mutado, 24 y 24).
  - Si ninguna arista llegaba al ángulo de Prep, Auto Unwrap ponía los seams con `topology.feature_angle`. Ahora usa el mismo ángulo que Prep.
  - El test de "nada seleccionado" daba por bueno cualquier `RuntimeError`, también un crash; ahora mira el mensaje.
  - Descartados, con la razón:
    - "el FBX aplica los modificadores según render": `export_fbx_bin.py` de 5.2 usa `context.evaluated_depsgraph_get()`, el del viewport, y su `use_mesh_modifiers_render` está desactivado desde 2.8.
    - Asserts que revientan antes de imprimir FAIL: el runner ya marca el fichero como "did not finish".
    - Las UVs del bisel evaluado: medidas, sin solapes y dentro de 0–1. El chaflán sale comprimido un 30-37 % de área; queda documentado en el README.
    - El doble empaquetado (Auto Unwrap y luego Set Texel Density): medido en la carrocería del Audi, `_pack` son 3,3 s en 2 llamadas de un Prep de 16,8 s. Ahorraría ~10 % a cambio de una opción más en `auto_unwrap`.
    - `.vscode/settings.json` y el zip: las convenciones ya los dejan fuera del commit.
    - El test lee las sharp con su propia función, a propósito, para no depender de la que prueba.
  - Pendiente de decisión: el escaneo de 564k caras (ver arriba).

### Segunda parte: bake helper, criterios (2026-10-29, antes del código)

Alcance: emparejar low y high, hornear la normal map en Blender y exportar los pares para Substance Painter y Marmoset. Quedan para después el crease para SubD (crear el `_high`) y las trim sheets. Cada criterio es un test en `tests/check_bake.py`.

- FR-1: **emparejado por nombre**, con la regla de "Match by Mesh Name" de Substance Painter, que distingue mayúsculas ([Adobe](https://experienceleague.adobe.com/en/docs/substance-3d/bakers/features/matching-by-name)). El low es un asset `Name` o `Name_low`. Sus high son `Name_high`, `Name_high_<lo que sea>` y `Name_high.NNN` (lo que da duplicar en Blender). Los sufijos están en `bake.low_suffix` y `bake.high_suffix`.
- FR-2: **rol `high`**. Un high no pasa ningún check y no se exporta al motor. Prep, Auto Unwrap, Set Texel Density y Generate LODs se lo saltan. Retopologize y Clean Topology no, porque retopologizar un high es justo cómo se hace un low. La única excepción es `check_bake_pairs` (paso 1): un high sin low da un aviso que dice que no se va a exportar. Es una errata, o un asset que por casualidad acaba en `_high` (`Tower_high`) y que, si no, desaparecería del export sin decir nada. Añadido al revisar el código, antes de los tests finales.
- FR-3: **distancias medidas, no adivinadas**. Con un BVH del low evaluado, se mide la distancia con signo de los vértices del high evaluado a la superficie del low (hasta 100k vértices; si hay más, una muestra). La extrusión del cage es lo que más sale el high por fuera, y la distancia de rayo, la extrusión más lo que más se mete por dentro. Las dos llevan un 10 % de margen más 1 mm por metro de diagonal del low. Si la mitad de los vértices del high quedan a más del 10 % de la diagonal, el par no está superpuesto y no se hornea (añadido tras la prueba con la escena real, ver notas).
- FR-4: **Bake Normals** (`asset_validator.bake_normals`). Normal map en espacio tangente sobre UV0 (`uv_layer`, no la capa activa), con Cycles a 16 muestras. El canal verde sale de `bake.normal_g` (`NEG_Y` en Unreal y `POS_Y` en el resto), el margen es la mitad de `uv.min_island_gap_px` (el relleno de las islas se junta en el centro del hueco) y el tamaño, `uv.texture_size`. La imagen se llama `Name_N`, es Non-Color y se guarda como PNG en `bake.path`. Volver a hornear reutiliza la imagen. Los materiales, el motor de render y las muestras quedan como estaban.
- FR-5: **Triangulate** (con `keep_custom_normals`) antes del bake y del export de pares, si el low no tiene uno activo. Así el bake, Painter y el motor ven los mismos triángulos: si cada uno triangula los quads no planos a su manera, el espacio tangente cambia.
- FR-6: **Export Bake Pairs** (`asset_validator.export_bake_pairs`). Escribe `<Name>_low.fbx` con los assets seleccionados, renombrados `X_low`, y `<Name>_high.fbx` con sus high. En los nombres, `.` pasa a `_`, porque Painter solo empareja si tras el sufijo viene `_`. Usa los ejes y la escala del perfil, y después restaura los nombres.
- FR-7: los dos botones van en el paso "Shading & UVs" y en el modo normal.
- NFR-1: medir las distancias con un high de 1M de vértices cuesta menos de 1 s.

| AC | Requisito | Dado / cuando / entonces |
|---|---|---|
| 1 | FR-1 | `Box` se empareja con `Box_high`, `Box_high_bolts` y `Box_high.001`, pero no con `Box_highlight` ni con `Box_HIGH`. `Crate_low` se empareja con `Crate_high` |
| 2 | FR-2 | Un high con ngons y sin material no da ningún resultado al validar. Export escribe el asset sin el high. Prep y Generate LODs no lo tocan |
| 3 | FR-3 | Un high biselado y subdividido, 3 cm más arriba que el low: la extrusión cubre los 3 cm sin pasar de 5, y el rayo llega a la parte de abajo, que queda por dentro |
| 4 | FR-4 | Un low cubo plano con un high cubo plano 2 cm por fuera: la normal map es plana (0,5; 0,5; 1) en cada píxel de isla. Con el high biselado, los píxeles del borde se inclinan, y el verde de Unreal es 1 − el de Unity. El PNG está en disco con el tamaño del perfil. Los materiales no tienen nodos de más, y el motor y las muestras vuelven a ser los de antes |
| 5 | FR-5 | Tras hornear, la pila acaba en Triangulate → Weighted Normal, y hornear otra vez no añade otro Triangulate |
| 6 | FR-6 | Dos FBX. Al reimportarlos, los nombres son `Box_low`, `Box_high`, `Box_high_bolts` y `Box_high_001`, y los de la escena siguen como estaban |
| 7 | FR-7 | Los operadores se registran y se ejecutan desde `bpy.ops` |
| 8 | NFR-1 | `ray_distances` con un high de 1M de vértices tarda menos de 1 s |

Casos límite: un asset sin high se salta y la línea lo dice. Si al low le faltan UVs o tiene un slot sin material, la línea lo dice y no se hornea nada. Sin nada seleccionado, se cancela. Con el .blend sin guardar y `bake.path` relativo, se cancela (como el export).

Fuera de alcance: AO, curvatura e ID (Painter y Marmoset los hornean con los pares exportados), conectar la normal map al material, un cage editable (`cage_extrusion` infla el low por dentro de Blender, sin crear ningún objeto) y una textura por material (es una imagen por low, para todos sus materiales).

### Notas de la segunda parte, útiles para retomar

Código: `operations/bake.py` (`ray_distances`, `bake_normals`, `add_triangulate`), `operators/bake.py` (Bake Normals), `ASSET_VALIDATOR_OT_export_bake_pairs` y `_renamed` en `operators/export.py`, `high_owner`/`bake_base`/`highs_of` en `core/roles.py`, `check_bake_pairs` en `checks/naming.py` y la sección `bake` de `config/default.json` (y `normal_g` en `engines/unreal.json`). Tests: `tests/check_bake.py`, 32 tests (39 tras la revisión del 2026-11-03). Se comprobó mutando el código que fallan sin `uv_layer` (con la capa de lightmap activa, se horneaba en UV1) y sin el cambio de `.` a `_` en los nombres.

- **API de 5.2, comprobada antes del código**:
  - `object.bake` funciona sin interfaz, con `temp_override` (`selected_objects` y `active_object`), aunque el high esté oculto con `hide_set`.
  - `uv_layer` elige la capa de UV en la que se hornea.
  - `cage_extrusion` no deja costuras en las aristas duras: un cubo plano horneado desde un cubo plano 2 cm más grande sale plano en cada píxel.
  - Un Triangulate añadido con `modifiers.new` queda delante de un Weighted Normal fijado con `use_pin_to_last`.
  - Con un low smooth y un high plano, la normal map sale con degradados, y es correcto: compensa el sombreado suave del low.
- **Escena real** (`Addon_Test.blend`, el capó del Audi, 106k caras, con sus LOD1 de 64k y LOD3 de 18k como lows; sin guardar):
  - El primer intento horneó basura con un cage de 8,3 m en un coche de 5,45 m. La medición era correcta: el usuario tiene los LODs en fila, a −2,8, −5,3 y −7,7 m en X, así que el high no estaba encima de ningún low (mediana de 0,8 a 1,5 m). De ahí la comprobación de FR-3: ahora el par se rechaza con la distancia y el porcentaje.
  - Con el LOD encima del original: cage de 5 cm (LOD1) y 11 cm (LOD3), y rayo de 10 y 23 cm. Cada bake tarda unos 5 s a 2048 px. `ray_distances` tarda 0,14 s con 154k vértices de high.
  - La normal map llena la textura, pero mezclada, porque las UVs del coche son de tiling y se solapan (`check_uvs` ya lo avisa). Con este asset no se puede juzgar la calidad del bake. Falta probarlo con un par high/low de verdad, hecho para hornear.
- **`check_scene.py` falla con la escena actual, y no por el bake helper**. El 2026-10-29 a las 21:14 el usuario metió en `Addon_Test.blend` la Rank-3 Police Unit (`test_assets/rank-3-police-unit`): 53 mallas y 3,4M de caras. La malla más grande es `suit_zipper` (1,46M de caras, de 34k a 92k islas UV). Fallan:
  - Auto Unwrap (172 s), Prep (232 s) y las islas colapsadas (6,4 %): es lo ya anotado del escaneo de 564k caras, sin decidir.
  - Set Texel Density: 2110 px/m no caben en 4096.
  - La validación completa tardó 1.790 s en `check_scene`, pero repetida sola, con todas las mallas en una llamada, tarda **309 s** (289 s sumando los checks uno a uno). Aquella vuelta compitió por la CPU, seguramente con el Blender del usuario, que estaba abierto con la escena. Aun así, 309 s se pasan del límite lineal de 258 s, y es el primer asset real que pide acelerar la validación (ver **Línea base**).
  - Medido check a check y malla a malla, la suma es de unos 292 s. El 80 % se va en los checks de UV: `check_uvs` tarda 138 s, de los que **131 s son una sola malla** (`suit_zipper_suit_zipper_Cube.001`, 1,46M de caras y 34k islas; en `tests/bench.py`, 1M de triángulos tardan 5,4 s), y `check_uv_layout` tarda 114 s (48 s en esa misma malla). Les siguen `check_normals` (16 s) y `check_shading` (14 s), y el resto suma menos de 11 s. El siguiente paso es perfilar el solape de UVs (`check_uvs`) en esa malla: algo crece más que lineal con las islas o con el tamaño de su rejilla.
  - Sospecha, sin perfilar: `_any_triangles_overlap` (`operations/uvs.py`) da una pasada sobre todo el array por cada vuelta del bucle `for gap`, y da tantas vueltas como triángulos tenga la celda más llena. La rejilla cubre los límites de todas las UVs, y esa malla tiene 619 islas fuera de 0–1, así que casi todos los triángulos caerían en pocas celdas: el coste sería (triángulos de la celda más llena × total). Si es eso, la rejilla debería ajustarse a donde están los triángulos (percentiles o una rejilla por isla), no a los extremos.
  - `--jobs` en el CLI no lo arregla: esa malla está en un solo fichero.
- **Solape de UVs con islas lejanas, arreglado** (2026-11-03, en un equipo sin `Addon_Test.blend`, así que se reprodujo la sospecha con una malla sintética). Una rejilla de 180k triángulos limpia en 0–1 tarda 0,64 s. Con solo 10 de sus quads movidos a u, v = 200, pasó de 4 min y hubo que matarlo. La sospecha era correcta: la rejilla se extiende hasta la isla lejana y casi todo cae en una celda, que se prueba por pares.
  - Arreglo en `_any_triangles_overlap`. Si la celda más llena pasa de `_CROWDED` (64; una rejilla uniforme no llega a 32), se dan `_CROWDED_ROUNDS` (8) vueltas por si hay un solape a mano y luego se parte el conjunto por la mitad de su lado más largo, cada mitad con su rejilla. Un triángulo que cruza la mitad va a las dos. No se parte si más de un cuarto cruzan (triángulos grandes), y entonces sigue la rejilla. Además, el bucle de huecos ya no recorre el array entero en cada vuelta, solo las entradas que siguen en la misma celda.
  - Se probaron otros dos criterios, y empeoraban algo medible. Partir por pares por triángulo (> 16) partía también la esfera del bench, que es uniforme: 114 cortes, y de 5,0 a 9,2 s. Partir de entrada, sin las 8 vueltas, hacía el doble de lentas las carrocerías del Audi, que tienen solapes de tiling (0,6 → 1,2 s). Esperar 64 vueltas antes de partir dejaba el caso de 980k con islas lejanas en 10,9 s, frente a 6,1 s con 8.
  - Resultado (mismo equipo): rejilla de 980k con 10 o 1.000 quads lejos, de colgarse a 6,1 s; limpia, 4,1 s, igual que antes; esfera de 1M, igual (4,8 s). En `BlenderSuitTest_01.blend` (25 mallas, 2,6M caras), los veredictos son idénticos malla a malla, y el total pasa de 28,7 a 28,2 s. En el Makarov, idénticos también.
  - Tests en `check_regressions.py`: la rejilla de 12,8k triángulos con 10 quads lejos (unos 8 s sin cortes, 0,09 s con ellos), y 27 sopas de triángulos comparadas con la respuesta por fuerza bruta (todos los pares), forzando los cortes. Los dos fallan con su mutación (sin cortes; cortes que pierden los triángulos que cruzan). Fuera de los tests, 360 sopas con 56k cortes dieron la misma respuesta que la fuerza bruta.
  - **Falta medirlo en `suit_zipper`**, en el equipo que tiene `Addon_Test.blend`: los 131 s de `check_uvs` deberían bajar a unos pocos segundos. `check_uv_layout` (48 s en esa malla) no se ha tocado.

- **Revisión** (2026-11-03, `/ponytail-review` y `/code-review` de `f82c897..fe81718`). Cada hallazgo se comprobó en Blender antes de tocar nada. Los arreglados tienen su test, y se comprobó con 10 mutaciones que cada test falla si se quita su arreglo:
  - **Los ajustes del panel Bake de la escena se colaban** en `object.bake`. Lo que no se le pasa, lo coge de `scene.render.bake`. Medido: con `normal_r = NEG_X` en la escena, el mapa salía distinto (0,88), y con un cage activado, el bake fallaba. Ahora se pasan `use_cage=False`, `normal_r`, `normal_b` y `margin_type` (`ADJACENT_FACES`, el de fábrica).
  - **Un `RuntimeError` del bake cortaba el bucle** de Bake Normals con un traceback. Pasa, por ejemplo, con un low que tiene desactivado el render. Ahora sale como `ValueError` en la línea de ese low, los demás siguen, y se quita el Triangulate que se acababa de añadir: un operador cancelado no deja paso de undo. La dependencia circular que proponía la revisión (la normal map conectada al material) no falla en 5.2.
  - `check_bake_pairs` buscaba el low con otra regla que `highs_of`: con `Pair_low_high`, daba por bueno `Pair_low`, pero el bake no los emparejaba. Además, avisa cuando un high tiene dos lows (`Twin` y `Twin_low`), y Bake Normals solo hornea uno de los dos: antes, el segundo pisaba `Twin_N.png` y decía que había horneado los dos. Export Bake Pairs ya fallaba con un mensaje claro ("that name is taken").
  - Con el Triangulate del bake, `check_shading` perdía el botón *Select* de las aristas duras fuera de costura: la malla evaluada tiene más aristas. Como Triangulate no cambia los vértices, ahora las aristas se emparejan por sus dos vértices (`_original_edges`). Lo otro que decía la revisión, que el Triangulate crea diagonales duras nuevas, se midió y no pasa (`keep_custom_normals`).
  - `--jobs`: un Blender por job, no por fichero (ver B4).
  - Muestreo de 100k vértices en `ray_distances`: una punta de pocos vértices en un high de millones puede quedarse fuera, y el cage saldría corto. Se queda así por NFR-1, con un `ponytail:`.
  - Descartados, porque es lo que pedían los criterios: `Fence_high_02` junto a `Fence` es un high, porque así empareja Painter (FR-1), y Clean Topology/Retopologize trabajan con highs (FR-2). Del `/ponytail-review` no se aplicó nada: juntar `_world_bvh` y `_world_vertices` obligaba a triangular cada high (más lento en highs de millones de caras), la guarda de "guarda el .blend" compartida ocupaba más líneas que las tres copias, y las filas del panel se repiten desde antes de este cambio (tocarlas pide revisar la interfaz).

### Auto Unwrap y Prep modales (2026-11-04)

- `auto_unwrap_steps` y `prep_mesh_steps` son generadores: ceden el control antes de cada paso caro (marcar seams, cada ronda de `uv.unwrap`, enderezar, pack, texel density). `auto_unwrap()` y `prep_mesh()` los recorren enteros con `finish`.
- El bucle modal de Retopologize pasó a un mixin, `Steps` (`operators/__init__.py`), que usan los tres operadores: `invoke` es modal con estado en la barra y Esc, y `execute` (scripts, panel de redo) lo hace todo seguido. `Steps._each` recorre los objetos y junta las líneas.
- **Esc no deja mallas a medias**. `restorable` copia la malla antes de empezar (`mesh.copy()` comparte los datos hasta que se escriben: 0,00 s con 564k caras). Si se para a mitad, con Esc o con una excepción, vuelve a poner la copia con `user_remap`, así que los duplicados enlazados siguen compartiéndola, y le devuelve el nombre. Test en `check_hard_surface.py` (cerrar los pasos a mitad de Prep). Falla si se quita la restauración.
- Probado con interfaz (`--enable-event-simulate`, con Esc simulado) en `BlenderSuitTest_01.blend`, sin guardarla. Auto Unwrap en la carrocería del Audi (190k caras) se para y la malla vuelve idéntica (nombre, UV0, seams, sharp, usuarios). Prep llega al final en modal con el ángulo de `invoke` (30°), y Retopologize sigue funcionando con el mixin. El escaneo `geo_dead_LOD2` es un LOD por el nombre, así que las herramientas UV se lo saltan.
- Esc se lee entre pasos. Una sola llamada a `uv.unwrap` del escaneo de 564k caras sigue bloqueando unos 2 minutos.
- **`uv.pack_islands` con CONCAVE tarda segundos en mallas pequeñas**: 2,8 s en un cilindro de 8 lados, con o sin interfaz (CONVEX, 5,9 s; AABB, 0,00 s). Se midió AABB en el Makarov y en la carrocería del Audi tras un Auto Unwrap: es instantáneo, pero llena mucho peor (Makarov_base, de 0,65 a 0,37 del espacio UV; Floor, de 0,20 a 0,13), y CONCAVE cuesta de 0,1 a 3 s por llamada. Se queda CONCAVE. Con `temp_override(window=None)`, `pack_islands` se bloquea en 5.2.

### Bugs conocidos de Prep (2026-11-04)

Medidos en el Makarov (todas las piezas traen normales custom del FBX), en memoria y sin guardar. Los tres se confirmaron. Los scripts de medida no se guardaron: el ancho real del bisel es el área de sus caras (con `bevel.material` en un slot nuevo) entre la longitud biselada, y los cruces son pares de triángulos de la malla evaluada que se solapan sin compartir vértice (`BVHTree.overlap`).

- **`shade_smooth_by_angle` mide las normales custom, no la geometría.** A 30° marcaba 108 sharp en el silenciador, frente a 400 sin normales custom, y 25 frente a 307 en el martillo. Además marcaba aristas planas: 279 de las 940 sharp de la base tenían menos de 1°. Eso era también el segundo bug (se biselaban aristas sharp en zonas planas). Ahora Prep marca con `_bent_edges` (numpy, el ángulo entre las dos caras de cada arista; una arista con 3 o más caras es sharp, como en Blender) y `Mesh.shade_smooth()`. Sin normales custom, da exactamente lo mismo que el operador en las 11 mallas de la escena, a 30° y a 60°. Las sharp planas biseladas bajan de 279 a 1 en la base y de 222 a 0 en el cargador. Las normales custom se conservan, como antes.
- **El *Clamp Overlap* del Bevel es global**: recorta toda la malla al ancho que cabe en su arista más corta. El bisel del cargador se quedaba en el 0 % del ancho pedido, el de la corredera en el 12 % y el de Floor en el 7 %. Sin el clamp, el bisel sale entero, pero se cruza consigo mismo: de 268 cruces a 6.944 en el cargador. Ahora el clamp va por arista. Su bevel weight (que escala el ancho) es como mucho `_EDGE_CLAMP` (0,25) por la arista más corta de sus dos vértices, contando la propia, entre el ancho, y el clamp global va desactivado. Con 0,25 quedan los mismos cruces que con el clamp global (cargador 448 frente a 589, corredera 365 frente a 385, base 524 frente a 576), con biseles de 2 a 40 veces más anchos. Con 0,5 los cruces se doblaban. Con los weights y el clamp global activado, el cargador volvía al 4 %, así que el clamp global tiene que ir apagado. Una versión que excluía la propia arista daba lo mismo con más código.
- Tests en `check_hard_surface.py`: un cubo triangulado con normales custom suaves (12 sharp, ninguna diagonal plana), un cubo grande con otro de 1 cm en la misma malla (el bisel del grande no encoge y el del pequeño no se sale de su caja) y el clamp global apagado. Este último comprueba el ajuste, no el efecto: no se encontró ninguna geometría sintética en la que el clamp global recorte con los weights puestos (se probaron triángulos agudos, caras con poke y un cubo triangulado con ruido). Cada test falla al quitar su arreglo.
- Queda: el ancho por defecto (0,5 % de la dimensión mayor) y el clamp por arista se calculan una vez. Si se ensancha el Bevel después, los biseles de las aristas cortas crecen en proporción y pueden cruzarse. Floor (no es hard surface) sigue con biseles del 10 %, porque sus triángulos son diminutos.

### Pruebas con BlenderSuitTest_01 y showroom (2026-11-04, rama `feature/showroom`)

Cada herramienta, con variaciones, sobre copias de cinco modelos de `C:\Users\hugom\Documents\Assets\BlenderSuitTest_01.blend`, nunca guardada: la carrocería del Audi (190k caras), el Gipsy Danger (16,6k caras, 924 piezas), `LP_stiffener.001` (7,7k), `LP_stiffener.002` (178) y el escaneo `geo_dead_LOD2` (564k). Las variantes: Fix All, Clean Topology, Retopologize con dos ratios, Generate LODs, Auto Unwrap con y sin enderezar, Set Texel Density 256/1024, Prep, Prep + Bevel 2, Prep 60° + Bevel 3, Prep 15° y Bake Normals (el high es el original y el low el Retopologize más bajo, preparado). Cada variante se valida por separado, sin `check_location`. Hay renders con interfaz de cada una: sólido con malla, primer plano, checker sobre UV0, heatmaps y layout de UV0. Informe con las láminas (privado): https://claude.ai/artifact/WP3tTJDpno2HW9JGnsdCfx. Los scripts (`process.py`, `render.py`, `make_sheets.py`, `make_report.py`) quedaron en el scratchpad de la sesión, no en el repo.

- **Arreglado: validar `LP_stiffener.001` cerraba Blender** (access violation en `bmesh.from_mesh`, y también en Clean Topology). El informe de `Mesh.validate(verbose=True)`, capturado redirigiendo el descriptor 1 a un fichero con `os.dup2`, decía: "Selection element (1, 228688) has invalid index". Es el historial de selección de Edit Mode guardado en la malla, que apunta fuera de una malla de 7.729 caras. Desde Python no se ve, porque atributos, offsets y geometría coinciden con la copia validada. El crash no es determinista: a veces aparece a la primera lectura y a veces tras varias.
  - `run_validation` pasa primero `validate()` por una copia de cada malla (`_invalid_mesh`). Si encuentra algo que reparar, la malla sale como ERROR `mesh_data`, con un Fix que valida el original, y los demás checks se la saltan hasta que se repare. Coste: 0,47 s para las 25 mallas de la escena (2,6M caras).
  - Las herramientas (Prep, Auto Unwrap, Set Texel Density, Clean Topology, Retopologize, Generate LODs y el Select de los resultados) reparan antes de leer, con `repair_invalid` en `core/mesh_utils.py`, y lo avisan con `report`.
  - Tests en `check_validation.py`: una malla con caras duplicadas hace de corrupta, porque la API no puede escribir un historial de selección roto. Y un espía comprueba que las seis herramientas reparan, porque bmesh ya descarta las caras duplicadas por sí solo y la malla no lo distingue. Cada test falla al quitar su arreglo.
- **Arreglado: Generate LODs dejaba caras duplicadas** (1.182 en los LODs del Gipsy y 29 en los del Audi; también estaba en el `_LOD3` de la escena). Ahora `validate()` va tras el colapso. Test en `check_lods.py` con un origen que ya trae duplicados (falla sin el arreglo).
- **Arreglado: Retopologize decía "QuadriFlow failed on a clean manifold mesh"** cuando todas las piezas tienen menos de 200 caras y QuadriFlow ni se ejecuta. Test en `check_topology.py`.
- **Revisión** (`/ponytail-review` sin recortes, `/code-review` con 10 hallazgos, 8 arreglados):
  - Show reparaba la selección antes de seleccionar el objeto del resultado, así que no reparaba ese objeto.
  - Fix All necesitaba un segundo clic tras reparar una malla. Ahora da una segunda pasada solo a los fixes de los objetos reparados.
  - Una malla instanciada se validaba una vez por objeto en lugar de una vez por malla.
  - Retopologize sin caras decía "All 0 loose parts".
  - El espía del test no se restauraba.
  - El test de LODs dejaba copias huérfanas.
  - Dos fallos del showroom: el umbral de Clean Topology no podía fallar, y la etiqueta decía 164k triángulos cuando son 82k.
  - Cada test nuevo falla sin su arreglo.
  - **No arreglados, a propósito:**
    - Mientras una malla espera su reparación, sus vecinos pueden recibir avisos falsos. Por ejemplo, un hijo avisa de que su padre "no se exporta con él". Desaparecen al reparar.
    - El error `mesh_data` sale en todos los pasos guiados, aunque el paso no lo incluya. Es a propósito: si un paso se aprueba sobre un objeto que nadie ha comprobado, la aprobación no vale nada.
- **Abiertos, sin decidir** (detalle e imágenes en el informe):
  1. Retopologize apenas reduce los modelos de muchas piezas: conserva las de menos de 200 caras, y el ratio se aplica al resto. Gipsy: 16.663 → 16.374 (ratio 0,5) y 16.307 (0,25). Audi: 0,5 da el 69 %. Escaneo: 0,1 da el 99,8 %.
     - **Decidido (2026-11-04): avisar, no reducir las piezas pequeñas**, porque saldrían en triángulos, no en quads. Si se conservó alguna pieza y el resultado queda por encima de 1,5 veces el ratio pedido, la nota lo dice: Gipsy al 25 %, "only down to 98% of the triangles, not the 25% asked". Test en `check_topology.py`: una esfera con 60 cubos pequeños avisa, una esfera sola no; falla sin el arreglo.
  2. ~~Retopologize deja caras degeneradas (ERROR `geometry_cleanup`, bloquea el export) en el Gipsy al 25 % y en el stiffener.~~ **Arreglado** (sin commitear):
     - Una prueba por etapas encontró de dónde salen: 7 de la salida de QuadriFlow y 1 del remuestreo en el stiffener, y 2 caras en el umbral al ensamblar el Gipsy.
     - Ahora `fix_degenerate_faces` pasa por el resultado antes de transferir las normales. Usa la distancia de fusión en unidades locales del objeto, las costuras se marcan después de la reparación y la nota del operador cuenta las caras quitadas. Stiffener al 50 % y al 25 % y Gipsy al 25 %: 0 caras degeneradas (se quitaron 8, 7 y 2).
     - En la revisión quedó aceptado, sin arreglar, que el umbral de área sea el de por defecto: `retopologize` no recibe la configuración. Si se sube `degenerate_face_area_epsilon`, el check puede seguir marcando caras.
     - El test aplasta una cara de la salida real de QuadriFlow y falla sin el arreglo.
     - Sigue abierto: Retopologize arruga una pieza de detalle del stiffener. Es calidad de QuadriFlow, no un error del check.
  3. El bake del Audi sale a parches, con zonas invertidas en la normal map. Probablemente es la geometría interior del coche; falta un par high/low hecho para hornear.
  4. ~~Los LODs del Gipsy conservan 4 caras al revés (ERROR `normals`).~~ **Arreglado** (sin commitear). El fallo no estaba en los LODs, sino en `wrong_way_faces`, así que afectaba a cualquier asset:
     - Las 4 o 5 caras son triángulos colgados de una arista de 3 caras, con sus otras dos aristas en el borde.
     - `recalc_face_normals` los voltea tanto si están de un lado como del otro. Por eso salían como erróneos en ambas orientaciones, y Fix los volteaba en cada pasada sin dejarlos nunca bien.
     - Con un cubo y una solapa no se reproduce; con una pieza real de 5 caras extraída del LOD, sí.
     - Ahora la clasificación se repite sobre una copia con esas caras volteadas, hasta que las caras que voltea Fix sean exactamente las probadas. Las que siguen saliendo erróneas no tienen un lado bueno: su arista de 3 caras pasa al WARNING de aristas "que no se pueden orientar" del mismo `check_normals`, así que se siguen viendo aunque `check_manifold` esté desactivado.
     - Es lo mismo que el 1→3 de Fix All en el escaneo, cuya única cara "al revés" era una de estas solapas.
     - Coste: de 4 a 8 s en el escaneo de 564k caras, solo cuando hay caras al revés; sin ellas no cambia (1,07 s frente a 1,08 s en una esfera de 130k). Marcado con `ponytail:`.
     - Test en `check_regressions.py` con esa pieza, en las dos orientaciones; falla sin el arreglo.
  5. El LOD3 arruga las formas cilíndricas: un barril de 48 lados (unos 800 triángulos) en el showroom. No hay mínimo de triángulos por nivel. Encaja con "LOD quitando loops" de la fase 4.
     - **Decidido (2026-11-04): avisar de la desviación.** El arreglo de fondo sigue siendo el de la fase 4. Generate LODs mide cuánto se aleja cada LOD del original: el percentil 99 de las distancias en los dos sentidos, en espacio de mundo (cuenta la escala del objeto) y en % de la diagonal. Por encima de `lod.max_deviation` (1 % por defecto), la línea del LOD lo dice, el LOD se marca con `asset_validator_lod_stray` y el operador da un WARNING con sus nombres.
     - Calibración del umbral: los LODs que se ven bien (estatua, stiffener, Audi, LOD1 del Gipsy) quedan en ≤ 0,45 %. Arrugados o rotos: el LOD3 del barril, 1,3 %; el LOD2 y el LOD3 del Gipsy, 1,2 % y 4,4 %; los cilindros de 16 y 32 lados, de 1,4 % a 27 %; un cubo que el LOD1 dejaba en 6 caras, 31 %.
     - Coste, dentro del ruido: Audi 11-12 s con y sin la medición; Gipsy +0,1 a 0,2 s sobre 1,5 s. Se muestrean como máximo 20k vértices por malla.
     - Límites que quedan: con el percentil 99, un detalle que pierda menos del 1 % de los vértices (los retrovisores de un coche) no cuenta; y la diagonal deja mucho margen a una pieza larga y fina.
     - Tests en `check_lods.py`: una malla contra sí misma da 0, y un cilindro de 16 lados avisa mientras una esfera densa no; fallan sin el arreglo.
  6. ~~Auto Unwrap con *Straighten Quad Islands* tarda 78,5 s frente a 2,9 s en el Gipsy.~~ **Arreglado:** cada isla deseleccionaba la malla entera y llamaba dos veces a `update_edit_mesh`, que es O(n) por isla. Ahora se selecciona una isla cada vez sin tocar el resto, y se saltan las de una sola cara (4.974 de las 5.609 del Gipsy), que son su propia referencia.
     - Gipsy: 85 s → 4,4 s. Stiffener: 2,45 s → 0,85 s. UV idénticas a las de antes en los dos.
     - Test de tiempo en `check_uvs.py` (1.600 islas junto a una pieza de 20k caras): 0,4 s con el arreglo, 5,6 s sin él.
  7. Menores:
     - ~~Prep + Bevel pasa el presupuesto de triángulos sin avisar.~~ **Arreglado:** la nota de Prep lo dice cuando es el Bevel el que lo cruza (de cuántos a cuántos), y no cuando la malla ya venía pasada, porque ahí menos segmentos no lo arreglan.
     - ~~Copias de LODs.~~ **Arreglado, y era peor de lo que parecía:** regenerar los LODs borraba también las copias que hubiera hecho el usuario. Ahora el origen guarda un puntero a cada LOD que generó (`asset_validator_lod_object_<n>`); al copiar, Blender no lo reasigna a la copia. `roles.is_lod` lo comprueba, y lo usan el rol, `lods_of`, el export, el Fix de polycount y Clean Topology. Una copia pasa a ser un asset normal. Un LOD renombrado sigue siendo LOD, como ya esperaba el test del export. Los LODs de antes de este cambio, sin puntero, siguen contando como LODs.
     - ~~Fix All en el escaneo deja 3 caras al revés donde había 1~~ (arreglado con el 4; queda comprobar el Floor del Makarov, que puede ser lo mismo).
- **Showroom** (`demo/build_showroom.py`, ver README): genera `demo/Showroom.blend` por código, en unos 20 s. Tiene 17 estaciones de checks (incluida la nueva `mesh_data`) y 7 de herramientas (Set Flow, la última, en `feature/demo-video`), y se comprueba sola al final. Escribe junto al .blend un `asset_validator.json` que desactiva `check_location`. En el escaneo se ve que, en `-b`, `matrix_world` no sigue a `location` hasta un `view_layer.update()`; la cámara se apunta después de llamarlo.

### Tercera parte: el `_high` con SubD, criterios (2026-11-05, rama `feature/phase-2-subd-high`, sin ticket)

Alcance: un botón que crea el high de cada low con crease y Subdivision, listo para Bake Normals. Quedan para después las trim sheets. Cada criterio es un test en `tests/check_subd_high.py`.

Medido antes en 5.2 (un cubo de 2 m horneado desde su copia con crease en las 12 aristas y Subdivision, `probe_crease*.py` en el scratchpad de la sesión):
- Con crease 1.0 y las aristas sin marcar sharp, el sombreado suave cruza las aristas y el 64 % de los píxeles salen inclinados. Marcadas sharp, el mapa es plano. Con crease 1.0 hay que conservar las sharp.
- Un crease de 0,6 a 0,95 da el mismo resultado (OpenSubdiv lo trata como afilado durante los primeros niveles y redondea en la superficie límite). Lo que fija el ancho del redondeo es el tamaño de las caras junto a la arista: en el cubo de una cara por lado se curva la cara entera (69 % de píxeles inclinados), con 3 cortes por arista queda en el borde (1,2 % a nivel 3, 14 % a nivel 2). Por debajo de 0,3 el cubo empieza a encoger.
- El Bevel copia el crease a los dos bordes del chaflán (24 aristas con crease de 108).
- `crease_edge` no existe en una malla nueva: hay que crearlo (FLOAT, EDGE).

**Make SubD High** (`asset_validator.make_high`), sobre los assets seleccionados:
- FR-1: crea `<base>_high` (`bake_base` y `bake.high_suffix`): una copia del objeto con su propia copia de la malla, con la misma transformación, padre y colecciones. Si ya existe un objeto con ese nombre, no lo toca y la línea lo dice.
- FR-2: copia los modificadores del low menos Triangulate y Weighted Normal (son para el sombreado del low), y añade al final un Subdivision con *Levels* (2) en viewport y en render: el bake lee el render y `ray_distances` el viewport.
- FR-3: el crease (*Crease*, 0,9) va en las aristas sharp del low y en las que tienen bevel weight (Prep con Bevel convierte las sharp en weight). Si no hay ninguna, en las que doblan más de `topology.feature_angle`, como Auto Unwrap. Todas las caras pasan a smooth. Con crease menor que 1 se quitan las sharp (el redondeo sería duro); con 1 se conservan.
- FR-4: el high queda oculto y el low sigue seleccionado y activo, para hornear en el clic siguiente.
- FR-5: una línea por low: las aristas con crease, los niveles, los triángulos del high, cuánto se aparta del low (el `_stray` de los LODs, en % de su tamaño) y, si las hay, cuántas caras no son quads (SubD las pellizca).
- FR-6: el botón va en el paso "Shading & UVs", junto a Bake Normals, y en el modo normal.

| AC | Requisito | Dado / cuando / entonces |
|---|---|---|
| 1 | FR-1, 4 | Un cubo `Box` con 12 sharp: tras Make SubD High existe `Box_high`, con rol `high`, `highs_of(Box)` es él, la misma matriz y las mismas colecciones, oculto, y `Box` sigue seleccionado y activo. `Crate_low` da `Crate_high` |
| 2 | FR-3 | Las 12 aristas con crease 0,9, sin sharp y todas las caras smooth. Con crease 1, las 12 siguen sharp |
| 3 | FR-2 | Un low con Bevel, Triangulate y Weighted Normal: el high tiene Bevel → Subdivision (nivel 2 en viewport y render), y el low conserva sus tres modificadores |
| 4 | FR-3 | Un low tras Prep con Bevel (sin sharp, con bevel weight): el high pone crease en esas aristas. Un cubo sin marcas: en las 12 por ángulo |
| 5 | FR-1 | Con un `Box_high` que ya existe, no se toca y la línea lo dice. Un LOD, una colisión o un high seleccionados se saltan |
| 6 | FR-3 | Bake Normals desde el high de un cubo con 3 cortes: con crease 1 el mapa es plano; con 0,9 se inclinan los píxeles de los bordes |
| 7 | FR-5 | La línea dice 12 aristas, nivel 2, los triángulos y la desviación; en un low triangulado, cuántas caras no son quads |
| 8 | FR-6 | El operador se registra, se ejecuta desde `bpy.ops` y está en las herramientas del paso |

Casos límite: un asset sin caras se salta. Sin nada que crear, se cancela con un error. Dos objetos que comparten malla con nombres distintos dan dos highs.

Fuera de alcance: regenerar un high que ya existe (se borra a mano; con el redo del operador se ajustan Crease y Levels), editar el crease arista a arista (Shift+E de Blender), aplicar el Subdivision y añadir detalle esculpido.

### Notas de la tercera parte, útiles para retomar

Código: `make_high` en `operations/bake.py` (reutiliza `_sharp_edges` y `_bent_edges` de Prep, y `_shape`/`_stray` de los LODs), `ASSET_VALIDATOR_OT_make_high` en `operators/bake.py`, una fila propia en el panel (en los dos modos). Tests: `tests/check_subd_high.py`, 24 tests (28 tras la revisión), uno por AC, escritos antes del código, de uno en uno. Se comprobó con 10 mutaciones que cada arreglo tiene un test que falla sin él. Dos no fallaban a la primera, y se cambió el fixture: el crease desde bevel weight (en un cubo, el respaldo por ángulo marca las mismas 12 aristas; ahora el weight va en 3) y `render_levels` (un Subdivision nuevo ya renderiza a nivel 2; ahora se pide el 3).

- **Arreglado de paso: Bake Normals horneaba el material del high.** Cycles hornea la normal del shader, no la de la geometría, así que un nodo Normal Map en el material del high acababa en el mapa. Lo destapó la prueba real: hornear `LP_stiffener.002` desde una copia exacta de sí mismo daba un mapa magenta (72 % de los píxeles, 48° de mediana), igual con o sin normales custom y con sombreado plano. Sus materiales llevan una Normal Map conectada, y Make SubD High los copia. Ahora `bake_normals` pone un material liso en `view_layer.material_override` durante el bake (los nodos de imagen del low siguen recibiendo el bake) y después devuelve el override que hubiera. Es lo que hacen Painter y Marmoset, que hornean solo la geometría. Test en `check_bake.py` (un high con una Normal Map inclinada hornea plano, y el override del artista vuelve); falla sin el arreglo y sin la restauración.
- Prueba en `BlenderSuitTest_01.blend` (sin guardar), con Prep primero y textura de 1024:
  - `LP_stiffener.002` (178 caras): Make SubD High en 0,05 s, bake en 4 s. Con crease 1, el 0,2 % de la textura sale inclinada; con 0,9, el 1,7 % (el redondeo de los bordes).
  - `LP_stiffener.001` (7,7k caras): 1,4-1,6 s y 5 s de bake, 253k triángulos en el high. 178 caras no son quads, y la línea lo dice.
  - Gipsy (16,6k caras, 924 piezas): 2,4-2,8 s y 7 s de bake, 475k triángulos. El mapa tiene parches de color incluso con crease 1: hay piezas que se atraviesan y el cage sale de 11 cm, así que los rayos cogen la pieza vecina. Es el mismo problema que el punto 3 de BlenderSuitTest_01 (el Audi a parches): un modelo de muchas piezas necesita hornear las piezas separadas (*explode*). No es de Make SubD High.
- Con interfaz (capturas en la pestaña Item): el botón va en su propia fila, entre Auto Unwrap y Bake Normals, en el modo normal y en el paso 4, y desde la interfaz crea el high.
- Menor, sin arreglar: un vértice suelto del high (sin caras) cuenta en `ray_distances` como "dentro" del low. En el stiffener, una copia exacta da un rayo de 2,8 cm en una pieza de 1,6 cm de grosor.
- **Revisión** (`/ponytail-review` sin recortes; `/code-review` con 9 hallazgos, 5 arreglados, cada uno con un test que falla sin su arreglo):
  - Con crease 1, las aristas que venían de bevel weight o del ángulo no se marcaban sharp, y el sombreado se doblaba sobre ellas (lo que se midió antes del código). Ahora, con crease 1, todas las aristas con crease son sharp.
  - El modificador *Smooth by Angle* del low (Shade Auto Smooth, fijado al final) pasaba al high y volvía a marcar sharp los bordes redondeados después del Subdivision. Se quita, con la misma función que Prep (`auto_smooth_modifiers`).
  - Un `Box_high` en otra escena impedía crear el de esta. Ahora solo cuenta la escena actual; el nuevo sale `Box_high.001`, que sigue siendo su high.
  - Con un nombre de más de 63 bytes, Blender cortaba el sufijo y la copia quedaba como asset. Ahora no se crea, y la línea lo dice.
  - Si no se crea ningún high, el operador da ERROR y cancela, sin dejar un paso de undo vacío.
  - Descartados, con la razón:
    - Que los punteros a los LODs del low se copien al high. Medido en el código: `lods_of` busca por el puntero del LOD a su origen, e `is_lod` lee los punteros del origen. Los del high no los lee nadie.
    - El coste de medir la desviación. En el Gipsy, 1,05 s de 3,2 s a nivel 2, y 2,4 s de 4,7 s a nivel 3. Es lo que pide FR-5, y el resto de la operación ya cuesta el doble.
    - Que el material liso del bake ignore el alpha de los highs. Es a propósito: Painter y Marmoset tampoco lo leen al hornear normales. Está en el README.
    - Con un Bevel en la pila del low (Prep con Bevel), el Bevel copia el crease a los dos bordes del chaflán. Queda un chaflán con bordes redondeados, que es un acabado válido. Si se quiere el chaflán fundido en una curva, se baja *Crease* en el redo.
    - Un Subdivision que ya tuviera el low se suma al nuevo. Un low de juego no lo lleva.

### Pruebas con BlenderSuitTest_01, run 2 (2026-11-05, rama `feature/phase-2-subd-high`)

Los mismos cinco modelos del run 1, más la pistola de Senna (`uv04_button20`, 67k caras, nueva en la escena), con dos pasos nuevos: Make SubD High sobre la copia de Prep seguido de su bake, y la desviación de cada LOD. También se validó la escena entera. La escena no se ha guardado. Informe con las láminas, comparado paso a paso con el run 1 (privado): https://claude.ai/artifact/KGSoJNDgUe3aGdMgrRkaNo. Los scripts (`process.py`, `render.py`, `validate_scene.py`, `make_sheets.py`, `make_report.py`, `findings.py` y las sondas `probe*.py`) están en el scratchpad de la sesión, no en el repo.

- **Confirmado arreglado sobre los mismos modelos:**
  - `LP_stiffener.001` ya no cierra Blender.
  - Retopologize ya no deja caras degeneradas en el stiffener ni en el Gipsy.
  - Los LODs del Gipsy ya no tienen caras al revés.
  - *Straighten* en el Gipsy: de 86,6 s a 8,0 s.
  - La desviación de los LODs avisa en el LOD2 y el LOD3 del Gipsy (1,2 % y 4,4 %) y en el LOD3 de `LP_stiffener.002` (11,1 %).
  - Retopologize dice cuándo no llega al ratio.
- **Validación de la escena entera:** 31 mallas y 3,2M de caras en 98 s. La medida anterior era de 105 s con 2,6M. Ningún objeto se dispara salvo el LOD1 de la copia de la Senna: 17 s, todos en `check_uvs`. El resto del tiempo se va en las 13 copias del Audi, de 6 a 12 s cada una.
- **Abiertos** (cada causa comprobada con una sonda en Blender). Del 1 al 3, arreglados el 2026-11-05 en `bugfix/run2-findings` (desde `feature/phase-2-subd-high`, sin ticket); el 4 queda como límite conocido:
  1. ~~**Clean Topology rompe las UV de las piezas finas.**~~ Arreglado. En la Senna dejaba 904 caras con UV de más de media textura, y el original no tiene ninguna.
     - Por etapas: unir triángulos y disolver loops no lo causan; lo causa `_relax`.
     - Medido en Blender: en el relajado, el punto al que va cada vértice queda dentro de la pieza, y el más cercano de la superficie original está en la cara de enfrente (272 vértices acababan en una cara que mira al lado contrario) o en otra pieza que mira igual (otros 84). La posición salta con la UV.
     - Ahora `Surface.nearest_on` solo acepta un triángulo de la isla UV0 de la que sale el vértice, que mire como él (dentro de `topology.feature_angle`) y que quede encima o debajo del punto, no al lado. Si el más cercano no vale, busca uno que sí valga dentro de lo que se ha movido; si no lo hay, el vértice no se mueve. La UV sale del triángulo donde cae, y un vértice que no se mueve conserva la suya. Hacen falta los dos filtros: con una sola isla que da la vuelta al borde de una pieza fina (proyección plana), solo la orientación distingue las caras.
     - Senna: de 904 caras a 0, y Clean Topology tarda lo mismo (18,5-22,2 s antes, 18,8-21,6 s después). LODs con `lod.clean_topology` de la Senna: el LOD1 pasa de 1.346 triángulos UV anchos a 75, y su `check_uvs` de 9,4 s a 0,5 s. Construir `Surface` cuesta más porque calcula las islas: de 5 a 8,7 s en el escaneo (564k caras), casi todo en `face_islands`. Lo paga también Retopologize, que no las usa; al lado de QuadriFlow es poco. Al limpiar un LOD, la superficie es su original: en el escaneo (LOD de `geo_dead`, 2,5M caras), Clean Topology pasa de 23 a 40 s. Marcado con `ponytail:` en `Surface`.
     - El run 3 destapó que, sin el «encima o debajo», el filtro de isla creaba caras degeneradas: un vértice de una tira estrecha cuyo destino caía en la isla vecina se quedaba en el borde de la suya, sobre la costura, y el quad se aplanaba (4 en la Senna). Medido: esos desplazamientos van de lado (0,1-0,5 de coseno con la normal) y los buenos, a lo largo de ella (0,98-0,999).
     - Tests en `check_topology.py`: una esfera de pared fina con la cara interior en otra isla, una pieza dentro de otra mirando igual, la pared fina con una sola isla y una tira UV estrecha entre dos costuras. Sin cada filtro, saltan 341, 341 y 161 vértices, y la tira acaba con una cara de área 0.
  2. ~~**Fix All vuelve a corromper la malla del escaneo.**~~ Arreglado. `triangulate_warped` (28.978 quads) creaba 3 caras duplicadas, y la malla quedaba inválida (`mesh_data`).
     - Medido: 2 eran un triángulo nuevo igual a uno que ya había (el quad se solapaba con él en tres esquinas), y 1 salía de dos quads alabeados con tres vértices comunes, que daban el mismo triángulo. Cambiar de diagonal no arregla el segundo caso.
     - Ahora quita cada triángulo nuevo que repite una cara y deja una de cada; la línea lo dice. El escaneo queda válido (1,7 s). Las aristas con 3+ caras pasan de 2 a 5, por el solape que ya traía la malla; el check de manifold las avisa.
     - Tests en `check_steps.py` para los dos casos. Si se quitan todas las copias, también la última, queda un agujero, y el test lo comprueba.
  3. ~~**Una cara degenerada que su Fix no quita.**~~ Arreglado. Era un quad doblado, con el 2.º y el 4.º vértice en el mismo punto (Retopologize de la Senna al 25 %).
     - Medido: `polygon.area` da exactamente 0 y bmesh `calc_area` 1,8e-9, por encima del umbral de 1e-10 (el redondeo de cada suma). El Fix no lo elegía.
     - Ahora el Fix elige también las caras que da el check, con su misma medida, y fusiona sus vértices. Al cerrarse el quad, sus bordes sin vecino quedaban como una arista suelta; el Fix la borra, como ya hacía al borrar una cara.
     - Test en `check_regressions.py` con las coordenadas reales, porque el redondeo es el suyo. Comprobado sobre `Senna_retopo_25`: se va a la primera.
  4. **`uv_overlap` es lento con triángulos UV grandes:** 12 s en `uv04_button20.001_LOD1`, con 1.630 de sus 66k triángulos de más de un cuarto de textura (su original no tiene ninguno); con UV sanas, menos de 1 s.
     - Solo pasa con UV rotas, que el check ya marca. Ese LOD lo hizo una versión anterior del addon: regenerado con la actual (decimado, el modo por defecto), tiene 11 triángulos anchos y su `check_uvs` tarda 0,4 s.
     - No se optimiza. Si hiciera falta: probar aparte los triángulos que cubren muchas celdas de la rejilla.
     - Visto de paso, sin arreglar: el decimado deja algunos triángulos UV anchos, porque el colapso cruza costuras pese al grupo de protección. En la Senna: 11, 19 y 72 en los LOD1-3; con Clean Topology, 75, 98 y 115.
  5. **Menores:**
     - Make SubD High a nivel 2 da 2,15M triángulos en la Senna y no avisa del tamaño.
     - Fix All no aplica rotación ni escala, porque esos resultados no traen Fix. Afecta a la Senna, con escala 0,1 heredada del FBX.
     - El bake del Audi sigue a parches (el punto 3 del run 1).
- **Bake, medido en las normal maps** (parte del mapa inclinada más de 80°):
  - En la Senna, retopo al 25 % + bake da un 8,9 %, porque el low sale deformado. Prep + Make SubD High + bake da un 1,75 %.
  - Stiffener: 0,24 % con SubD. Gipsy: 4,5 %, por las piezas que se atraviesan.

### Pruebas con BlenderSuitTest_01, run 3 (2026-11-05, rama `bugfix/run2-findings`)

El run 2 repetido con sus arreglos: los mismos seis modelos, pasos y cámaras, y la escena entera. La escena no se ha guardado. Informe comparado paso a paso con el run 2 (privado): https://claude.ai/artifact/CGPQMoCmP9CTNkZfuUYr5o. Lo ejecutó un agente Sonnet; los scripts están en el scratchpad de la sesión, en `run3/`.

- **Confirmado:**
  - Senna, Clean Topology: ningún triángulo UV roto, y la validación de la variante baja de 54 s a 3,3 s.
  - Gipsy, Clean Topology: las islas estiradas bajan de 140 a 125, y las que se salían del texel density, de 15 a 0.
  - El escaneo tras Fix All ya no sale `mesh_data` y se valida entero por primera vez. Salen sus problemas reales: rotación sin aplicar, 625k triángulos, una textura que falta, 5 aristas con 3+ caras.
  - El ERROR `geometry_cleanup` desaparece de las retopos y los bakes de la Senna y del Audi.
  - En Fix All del Audi desaparece el aviso de vértices y aristas sueltas.
- **Destapado y arreglado en el mismo run:** la primera versión del arreglo 1 dejaba 4 caras degeneradas en Clean Topology de la Senna (ver el punto 1 del run 2). Con el arreglo, la Senna se repitió: 0.
- **Escena entera:** 31 mallas y 3,2M de caras en 97-108 s, igual que en el run 2; ningún objeto cambia de resultado. `uv04_button20.001_LOD1` sigue tardando lo mismo: es tu LOD hecho con una versión anterior del addon, y se arregla regenerándolo.
- **Abierto:** Clean Topology sobre el escaneo, de 30 a 53 s en el run (de 23 a 40 s medido aislado): es el coste de las islas del original de 2,5M caras.

### Stress test (2026-11-07, rama `bugfix/run2-findings`, sin ticket)

`tests/stress/build_stress_scene.py` genera `StressTest.blend` (51 s, 481 MB, sin commitear): 63 casos sintéticos pensados para romper el addon (de 80 a 5,2M triángulos, modificadores sin aplicar, foliage, UDIM, nombres raros, NaN, pares de bake, colisiones) y 15 modelos reales importados. Los nuevos son de Poly Haven (CC0) y el dragón de Stanford, descargados en `test_assets/polyhaven_*` y `test_assets/stanford_dragon`. Cada caso dice qué debería saltar (`expect`), qué no (`forbid`), qué es intencionado (`artist_ok`) y qué falta (`gap`). `tests/stress/run_stress.py` pasa cada caso por todas las herramientas, en un Blender por caso con límite de tiempo y `faulthandler`, y deja JSON, log y `.blend` de trabajo en `tests/stress/_out/`. `run.ps1` no lo ejecuta (1 h 44 min con 3 en paralelo). Informe (privado): https://claude.ai/artifact/MwxgHs1fywCsHx5yCwnNdw.

- **Cuelgues** (cada uno localizado con la pila):
  1. `uv_overlap` con UVs apiladas (hierba, hojas): cada triángulo cubre toda la rejilla, T² entradas. Cuelga Validate en `PH_Tree`, `GrassCards` y la escena entera. Es la raíz del abierto 4 del run 2.
  2. `fix_degenerate_faces`: un `remove_doubles` por cara, O(caras × vértices). El dragón (12k caras degeneradas) no termina Fix All.
  3. Make SubD High con un ngon de 1.000 lados. El Subdivision de Blender es superlineal: 400 lados, 24 s.
  4. Generate LODs es O(n²) en assets de muchas piezas: `bake_mesh` cuesta en proporción a los objetos de la escena (0,2 ms con 7, 61 ms con 2.000). Gipsy y Police pasan de 25 min.
- **Herramientas que rompen:** Clean Topology crea caras degeneradas en `PH_Barrel`. Retopologize deja caras al revés en el barco. Fix All borra la cara trasera de una hoja de doble cara. El Fix de polycount se queda en 52.428 con un presupuesto de 50.000. Los LODs cuadruplican los errores al exportar, se generan de mallas vacías y pierden las shape keys sin avisar.
- **Ruido:** nombres de importación sin Fix (939 errores en el Gipsy), texel density que avisa en el 100 % de los assets reales, UVs apiladas a propósito, rotación de importación sin Fix y polos de 6 en las esquinas de la salida del propio Prep.
- **Huecos:** los checks leen `obj.data` y el export escribe la malla evaluada (Mirror, Boolean, Solidify, Array y Displace pasan sin aviso, y el cortador del Boolean se exporta como asset). Además: tamaño absurdo, slots sin caras, UCX cóncavo, socket sin padre y LODs hechos a mano.
- Propuestas en orden: cuelgues → herramientas → ruido → huecos (detalle en el informe).

### Falsos positivos de `uv_layout` en el stress test (2026-12-21)

WallTrim: el check ya eximía del 0-1 y de los huecos a las islas de materiales tiling/trim, pero no de densidad ni stretch; ahora también (el INFO dice cuántas dejó sin juzgar). PropUDIM no era del addon: el fixture aplastaba las UVs y dejaba dos islas pegadas; se rehízo con un layout UDIM limpio.

2026-12-22, los dos que quedaban (463 tests; cada test nuevo falla sin su arreglo):
- **CrateGolden (`topology`)**: los 8 polos de 6 aristas no salían de Prep, sino del propio fixture: son las esquinas de un cubo con inset, donde se juntan 3 marcos (medido antes y después de Prep: 8 en los dos casos). `topology_stats` ya eximía de las esquinas duras (alguna arista dobla más de `feature_angle`) a los polos de 3 y 5 aristas; ahora exime también a los de 6 o más. Test en `check_topology.py`. Límite: una esfera muy low-poly (aristas de más de 30°) ya no avisa de sus polos.
- **BooleanUnapplied (`ngons`)**: `check_ngons` cuenta sobre la malla evaluada (`to_mesh()`), la que se exporta, como ya hacía `check_polycount`. Un Boolean sin aplicar avisa de sus ngons de 32 lados, y un ngon bajo un Triangulate deja de avisar. Test en `check_validation.py`.
  - En la revisión salió que el Bevel del propio Prep deja ngons planos donde una arista biselada acaba en otra sin biselar: las 6 caras interiores de CrateGolden pasaban de 4 a 12 lados, y el check avisaba de lo que el addon acaba de hacer (un cubo normal no los tiene). **Decidido: la malla evaluada sin los Bevel.** `_exported_ngons` apaga los Bevel activos, evalúa y los vuelve a encender. Los ngons de un Boolean siguen avisando aunque haya un Bevel al lado. La pista del aviso dice que, si Edit Mode no los muestra, los hace un modificador. `ngons` pasa al `forbid` de CrateGolden.
  - Coste, medido contra HEAD (2 vueltas, ruido < 10 %): 400 cubos con Bevel, de 0,001 a 0,70 s; una esfera de 260k con Bevel en todas las aristas, de 0,04 a 0,8 s (una reevaluación extra con Bevel por objeto y validación). Sin modificadores va más rápido que antes por numpy: de 0,04 a 0,007 s en la esfera. El resto del hueco sigue abierto: los demás checks leen `obj.data`, y el cortador se valida y se exporta como asset.
- Repetidos en el stress, todos como se esperaba: CrateGolden, BooleanUnapplied, BooleanPanel, SculptPoles, Ngon1000Concave, MirrorOpenSeam, SolidifyZero y ArrayOverlap.
- La Store ha actualizado Blender a **5.3.1**. Su `blender.exe` dentro de `WindowsApps` da "Acceso denegado" al lanzarlo desde Python, así que `run_stress.py` necesita `$env:BLENDER = "$env:LOCALAPPDATA\Microsoft\WindowsApps\blender-launcher.exe"`, que con `subprocess.run` sí espera a que Blender acabe.

### Herramientas que rompen en el stress test (2026-12-22, rama `bugfix/stress-tools` desde `bugfix/run2-findings`, sin ticket)

En este equipo no está `test_assets/`, así que los casos con modelos reales (Clean Topology en PH_Barrel, Retopologize en PH_Ship) no se han podido repetir; siguen abiertos. Con los casos sintéticos, cada arreglo tiene un test que falla sin él (comprobado). 477 tests:

- **Fix de polycount**: el ratio del Decimate tenía un suelo de 0,01, así que Rock5M (5,2M triángulos) se quedaba en 52.428 con un presupuesto de 50.000, y un segundo Fix no bajaba más. El suelo es ahora 1e-6. En el stress, Rock5M sale de Fix All sin error de polycount.
- **Hoja de doble cara** (LeavesTwoSided): la cara trasera guarda los mismos vértices en orden inverso, y el `validate()` de Blender la toma por un duplicado y la borra. `repair_mesh` (`core/mesh_utils.py`), que comparten el Fix de `mesh_data` y `repair_invalid` de las herramientas, da antes a cada cara trasera sus propios vértices (es lo que necesita un motor para sus normales) y luego valida. Un duplicado con el mismo orden se sigue borrando. Solo corre en mallas inválidas (la comprobación sobre una copia es la de siempre, ahora `invalid_mesh` en `mesh_utils`). Atajo marcado: los vértices nuevos no copian grupos de vértices ni atributos. Los fixtures de `mesh_data` de `check_validation.py` eran justo pares de doble cara; ahora son duplicados con el mismo orden.
- **LODs**:
  - Hornean la malla evaluada, y un Solidify de grosor 0 (o una cara degenerada del original) daba LODs con caras degeneradas, que bloquean el export. Ahora pasan por `fix_degenerate_faces` antes de limpiar los sueltos.
  - Una malla sin caras ya no genera LODs vacíos: la línea dice que se salta.
  - Con shape keys, la línea dice que los LODs se hornean en la forma actual, sin ellas. El operador junta esas notas en su WARNING, y cuenta los LODs que existen, no las líneas.
  - Un NaN en un vértice o en la transformación hacía caer Generate LODs en la desviación (`find_nearest` devuelve `None`), y ya pasaba antes de esta rama. Ahora se miden solo los puntos finitos.
- **Retopologize** dice en su nota que el objeto nuevo no tiene shape keys. Clean Topology las conserva (medido en el stress).
- **Fix de caras degeneradas**: al borrar un quad de vértices alineados (CollinearQuad), `dissolve_degenerate` dejaba sus vértices y aristas sueltos, que salían como un aviso nuevo. Ahora se borran los sueltos que quedan en las posiciones de las caras degeneradas, sin tocar los que ya tenía la malla: `dissolve_degenerate` recrea los vértices y aristas que toca, así que seguirlos por identidad no servía.
- **Auto Unwrap** con una malla sin caras en la selección daba un traceback en el pack (EmptyMesh, EdgesOnly, PointsOnly). `_meshes` (`operators/uvs.py`) se salta ahora las mallas sin caras, como ya hacían Prep y Bake.
- **Stress**: `place()` usaba `max(dims.x, 0.2)`, y con el NaN de NaNVertex daba NaN, así que todos los casos colocados después en su fila (DuplicateFaces, entre otros) tenían la X en NaN. Corregido y escena regenerada. Tras los arreglos, el stress completo (64 casos, 2.375 s) sale todo como se esperaba y sin tracebacks.
- **No son fallos de herramienta**:
  - DuplicateFaces no tiene UVs: el fixture usa `clear_geometry()`, que borra el UV map, y el error sale al reparar.
  - Los LODs de GrassScatter llevan un slot de material vacío porque la malla evaluada de Geometry Nodes lo trae: es el hueco de que los checks lean `obj.data`.
  - Prep + Bevel sobre SubDUnapplied pasa el presupuesto, y la nota de Prep ya lo dice.
- **Revisión** (`/ponytail-review` sin recortes; `/code-review` con 3 hallazgos, arreglados):
  - `fix_degenerate_faces` hacía siempre un viaje de ida y vuelta a bmesh, y ahora corre en cada nivel de LOD. Sale antes si ninguna cara está por debajo del umbral, que es la medida del check. Medido contra HEAD, 2 vueltas: una esfera de 260k, 7,1-7,6 s en los dos; 200 piezas, 3,2-3,3 s en los dos (ruido ~5 %).
  - La desviación de un LOD descarta también las distancias NaN, que salen cuando el árbol tiene triángulos NaN; si no, nunca avisaba.
  - El WARNING de Generate LODs ya no deja un espacio doble.
- Visto, sin arreglar: los LODs de CollinearQuad salen con 0 triángulos (el original solo tiene la cara degenerada) y avisan como desviados; la hoja de doble cara reparada avisa de UVs solapadas, porque sus dos caras comparten UV a propósito.

### Stress test con todas las funciones (2026-12-29, rama `feature/stress-coverage` desde `feature/showroom-coverage`, sin ticket)

Como en el showroom: el stress pasaba 10 herramientas y no tenía casos para `modular`, `skin_weights`, `lod_deform`, `micro_triangles`, `weighted_normal`, las texturas ni otros motores o presets. Sin cambios en el addon.
- **Casos nuevos (78 en total):** FlowSunken (fila 04, con su anillo seleccionado para Set Flow); fila 09 con 3 piezas de kit (`modular.pattern` `^Kit`), dos brazos con skin mal pesado (vértices sin peso y un grupo sin hueso; 10 influencias), MorphRock con un LOD hecho a mano sin shape keys, PebbleMicro y TexturesBad (1000×600, 8192 px, normal map en sRGB sin `T_` ni `_N`); fila 11 de perfiles: `require_weighted_normal` con y sin Prep, presets mobile y cinematic, Godot (`-colonly`) y Unity. Cada caso puede llevar `engine`, `preset` y `config` (se mezcla en el `asset_validator.json` de su carpeta). La escena lleva además `modular.pattern` y una trim sheet.
- **Herramientas nuevas en el runner:** heatmaps (los 5, LOD Error sobre los LODs), Set Texel Density, Map to Trim y Set Flow (en Edit Mode, sobre lo que el caso trae seleccionado o todo), Set Pivot, Generate Collision ×4, Decompose (CoACD desplegado del wheel una vez por run), Show, Mesh Analysis, aceptar cada aviso con motivo, los pasos guiados (checks de cada paso y Approve hasta donde bloquee; avisa si un check sale solo en la comprobación final) y Export Bake Pairs. Las que reescriben la malla van sobre copias y dicen qué checks introducen, cuáles desaparecen (`gone`) y cuánto movieron los vértices (`moved_m`). Además, la escena entera con Unreal, Unity, Godot, mobile y cinematic, y el CLI con informe HTML.
- **Arreglos del runner:** el delta buscaba los problemas de origen por nombre y Fix All renombra (`SM_`), así que todo salía como introducido; ahora va por objeto. Un caso cortado o con timeout salía "as expected"; ahora dice `CUT` y `TIMEOUT`. Con el launcher de la Store, un timeout mataba el launcher y dejaba Blender corriendo y frenando al resto: ahora se mata el Blender del caso (control negativo: sin el arreglo queda 1 vivo, con él 0). Un resultado viejo ya no se lee como del run nuevo. `build_stress_scene.py` escribe su veredicto en `StressTest_check.txt`, porque el Blender de la Store no pasa stdout.

Run completo (2026-12-29 de 14:12 a 15:30, cortado a petición del usuario; el resto el 2026-12-30 de 07:08 a 08:46, con 3.000 s por caso): **81 de 84 como se esperaba**, sin excepciones de Python en ningún paso. Las filas 09 y 11 salen como se esperaba. Los 4 timeouts del primer día no eran cuelgues: la escena con cinematic acaba en 2.261 s y Bolts3000 en 2.054 s (Decompose, 1.678 s); GrassScatter acaba en 762 s solo, pero con otros 3 Blenders pesados se quedó sin memoria en `subd_high` (`bad_alloc` en OpenSubdiv, 0,6 GB libres). Hubo que repetir también 5 casos cortados a medias por la parada (GrassCards, RockGame, ScanDirty, SingleTriangle, TreeJoined). Resúmenes en `tests/stress/_out/summary_run1.json` a `summary_run3.json`.
- **Crash de Blender:** Generate Collision > Hull con BudgetExact y BudgetOver (rejillas planas de 25k vértices), 0xC0000005, se repite siempre. `bmesh.ops.convex_hull` con los mismos puntos no rompe, y la rejilla de 126×126 tampoco: la causa está en el resto de `generate_collision` con un hull plano (sospecha: `_thickened` dobla la rejilla en dos capas coplanarias de 25k puntos). **Arreglado** en `bugfix/flat-hull-crash` (ver el punto 1 del plan).
- **Rock5M:** Fix All no acaba en 32 min (5 M tris; Validate solo ya tarda 1.089 s). Se corta en el mismo paso las dos veces. **No estaba colgado**; su revalidación es ~40 % más rápida en `bugfix/big-mesh-fix-all` (ver el punto 4 del plan).
- **Memoria:** ScanDirty (327k tris) se queda en ~26 GB desde `subd_high` hasta el final (pico 32,9 GB): el high de nivel 2 tiene 7,86 M tris. Medido después por paso (`memory_gb` en el JSON del caso); Prep solo suma 0,3 GB. `subd_high` no miraba cuánto iba a ocupar antes de subdividir (GrassScatter, arriba).
- **Export de assets con skin:** el FBX sale sin Armature ni grupos de vértices (sonda: importado, solo mallas). `_export_objects` mete en la colección temporal solo los objetos del asset, nunca la Armature de su modificador (la del caso sí está en la escena: `add_rigged` la enlaza). Unreal recibiría mallas estáticas con prefijo `SK_`. **Arreglado** en `bugfix/skinned-export-armature` (ver el punto 2 del plan).
- **CoACD:** muy lento en mallas finas, plegadas o con muchas piezas (Bolts3000 1.678 s, DisplaceUnapplied 1.041 s, ScanDirty 614 s, RockHero 263 s). Con SolidifyZero (dos capas sin grosor) falla con un `OSError` de Windows en crudo (0xE06D7363, excepción de C++). Si se mata Blender, su worker sigue vivo y bloquea el `lib_coacd.dll` del siguiente run. **Arreglados** el error y el worker huérfano en `bugfix/coacd-worker` (ver el punto 3 del plan); la lentitud sigue **abierta**.
- **Herramientas que dejan avisos del propio addon:** Set Texel Density a 512 px/m deja islas fuera de 0-1 en 26 casos (no caben y empaqueta sin reescalar), y en WallTrim saca las islas de su tira de la trim sheet. El Fix de polycount (Decimate) deja polos y slivers que salen como `modifiers` (6 casos). Prep + Bevel da `micro_triangles` en 38 casos. Ya conocidos: los LODs (`uv_layout`, `uvs`, `topology`, `shading`) y Retopologize.
- **Sin hallazgos:** heatmaps, Mesh Analysis, Show, aceptar avisos (todos quedan aceptados y ningún error se deja aceptar), pasos guiados (ningún check queda fuera de un paso), Set Flow (FlowSunken vuelve 0,10 m a la curva), Set Pivot y Map to Trim (rechaza los materiales sin tiras).
- **Revisión** (`reviewer`: `/ponytail-review` y `/code-review`; 4 hallazgos, aplicados salvo uno): Generate Collision y Decompose pasan al final, porque el crash del hull cortaba Fix All y lo demás; un `lib_coacd.dll` bloqueado ya no tumba el runner al empezar; el timeout del CLI también mata su Blender; Validate ya no valida dos veces. Además, la carpeta de trabajo de cada caso se vacía al empezar, porque los ficheros de un run anterior salían como exportados. No aplicado: escapar `[` y `]` en los nombres de caso para `-like` (ningún caso los lleva).

#### Plan de arreglos (por orden: primero lo que tira Blender o exporta mal)

Cada arreglo lleva su test en la suite y su control negativo (el test falla con el arreglo quitado), y se comprueba con el caso del stress que lo destapó. Los que limitan lo que hace una herramienta se comprueban además con el stress entero antes y después (diff de todos los hallazgos, no solo del que se arregla).
1. **Crash del hull plano** (`operations/collision.py`): reproducir en una sonda cuál de `_thickened`, `_hull` o `_capped_hull` rompe con la rejilla de BudgetExact. Arreglo previsto: con una nube plana, hacer primero el contorno 2D (casco convexo de los puntos proyectados, unas decenas de vértices) y engordar solo ese contorno. Caso: BudgetExact y BudgetOver. **Hecho** (rama `bugfix/flat-hull-crash` desde `feature/stress-coverage`, sin ticket): la sonda confirmó que `bmesh.ops.convex_hull` rompe con las dos capas y no con la rejilla sola. `_thickened` deja ahora solo el contorno 2D de una nube plana (`_outline`, cadena monótona de Andrew), puesto en su plano medio y doblado a ±0,5 cm; sirve a Hull, Box, Capsule, Sphere y a los hulls de Decompose. Test en `check_collisions.py` (rejilla de 125×200: 8 vértices, 2,5×4×0,01 m); control negativo: sin el arreglo Blender cae en ese test. Suite: 844 pasan, 0 fallan. Stress: BudgetExact y BudgetOver hacen sus 22 pasos. Revisión (`reviewer`): sin bugs; su hipótesis de que una rejilla girada deja puntos casi colineales que vuelvan a tumbar el hull, refutada con 8 rejillas giradas (la mitad con 3 mm de ruido): las 4 formas salen, el hull con 16-25 vértices. Sin aplicar: `_outline` en Python puro tarda 0,2 s con 25k puntos planos y 3,9 s con 491k.
2. **Export con Armature** (`operators/export.py`, `_export_objects`): meter en la colección temporal la Armature de cada modificador Armature de los objetos exportados; en el stress, enlazar la Armature a la escena como haría un artista. Test: el FBX importado trae la Armature y los grupos de vértices. Caso: SkinnedBadWeights y SkinnedTenInfluences (se quita su `gap`). **Hecho** (rama `bugfix/skinned-export-armature` desde `bugfix/flat-hull-crash`, sin ticket): `_export_objects` enlaza también la Armature de cada modificador Armature de lo que escribe, en orden estable y una sola vez aunque la compartan varios; vale para FBX, GLB, el export combinado y Export Bake Pairs. El stress no necesitaba enlazarla: ya lo hacía. 3 checks en `check_engines.py` (GLB de Godot y FBX de Unreal con la Armature oculta y su hueso; con LODs, el LOD Group con los 4 LODs dentro y la Armature al lado), leídos del fichero y no de una copia importada: el importador FBX de Blender mueve las mallas con skin bajo su Armature y hacía parecer vacío el LOD Group (un intento de quitar el LOD Group a los assets con skin por esa lectura se deshizo). Control negativo: sin el arreglo fallan los 3. Suite: 847 pasan, 0 fallan. Stress: los dos brazos como se esperaba, su FBX importado trae la Armature y los grupos. Revisión (`reviewer`): orden de las Armatures por un `set`, aplicado (`dict.fromkeys`); refutadas con sonda una Armature con `hide_viewport` (se exporta en FBX y GLB) y una malla como objeto del modificador (Blender la rechaza en silencio). Sin verificar: si Substance Painter o Marmoset se quejan de la Armature que ahora lleva el `_low.fbx` de Export Bake Pairs, y cómo importa Unreal un skeletal mesh con LOD Group (sin Unreal a mano).
3. **CoACD** (`operations/collision.py`, `decompose_worker.py`): traducir la excepción de C++ a un mensaje legible (la malla no tiene volumen); que el worker se cierre solo si muere su Blender (comprobar el pid padre en el bucle, o un Job object en Windows). Medir antes si un tope de triángulos o de tiempo para CoACD merece la pena en Bolts3000 y DisplaceUnapplied. Caso: SolidifyZero; control: matar Blender a mitad de Decompose y comprobar que no queda worker. **Hecho**, salvo el tope (rama `bugfix/coacd-worker` desde `bugfix/skinned-export-armature`, sin ticket). Sondas: el worker seguía vivo 20 s (y más de 10 min en otra) después de morir su padre; la malla de SolidifyZero da `OSError: [WinError -529697949] Windows Error 0xe06d7363` (dos capas de rejilla sin el borde no lo reproducen). Arreglo: `decompose_steps` le pasa un pipe en stdin y lo cierra al acabar; el worker lee ese stdin en un hilo y se sale con fin de fichero, que es lo que ve cuando muere Blender (sin pid ni Job object, igual en los tres sistemas). La primera versión leía `sys.stdin.buffer` y cada salida normal abortaba (`_enter_buffered_busy` al cerrar Python): lee del descriptor con `os.read` hasta fin de fichero. El `OSError` de `run_coacd` sale como «a mesh with no volume, such as a Solidify of thickness 0, does that: use Generate Collision > Hull». 3 checks en `check_decompose.py` (el worker recibe un pipe; muerto su padre, se para antes de escribir resultado en un trabajo de más de 20 s, 1,5 s; el mensaje legible); controles negativos: sin el arreglo del worker fallan el huérfano y el mensaje, sin el pipe falla el del pipe. Suite: 850 pasan, 0 fallan. Stress: DisplaceUnapplied cortado por timeout a mitad de Decompose no deja worker; SolidifyZero da el mensaje nuevo. Revisión (`reviewer`): aplicados que el check del huérfano exija que no haya resultado (si no, un worker que acaba en menos de 15 s en otra máquina lo pasaba) y leer hasta fin de fichero (un byte suelto en stdin lo mataba). Sin verificar: en Linux y macOS la excepción de C++ puede llegar como `RuntimeError` o como señal, sin la pista del volumen (el mensaje genérico sigue saliendo). Pendiente: medir si un tope de tiempo o de triángulos para CoACD compensa.
4. **Memoria y tiempo con mallas grandes:** medir qué paso de Fix All se lleva los 32 min de Rock5M y qué parte de Prep sube a 28 GB en ScanDirty (perfil por fixer y por paso). `subd_high` estima las caras resultantes (caras × 4^niveles) y se niega con un mensaje por encima de un tope, como ya hace con las ngons de más de 64 lados. Casos: Rock5M, ScanDirty y GrassScatter con 4 en paralelo. **Rock5M hecho** (rama `bugfix/big-mesh-fix-all` desde `bugfix/coacd-worker`, sin ticket). Perfil en un Blender solo: Validate 183 s, los dos fixes (renombrar, añadir el Decimate) 0 s, evaluar el Decimate de 5,2 M a 50k 40 s, y la revalidación ~316 s, de los que `check_modifiers` se llevaba 139 s. Las trazas del stress (que ahora van a `_out/logs/<caso>.stacks.txt`: el launcher de la Store tira stderr) muestran Fix All recorriendo checks, no colgado: el paso `fix_all` del runner valida dos veces (la de Fix All y la del delta), 3-6 min cada una con 5 M tris, y con 4 Blenders y la memoria llena pasaba de 32 min. Arreglo: `check_modifiers` repetía los 9 checks de malla sobre `obj.data` que la misma validación acababa de pasar; ahora el motor guarda lo que encuentra cada check en cada objeto durante la validación (`registry.found`, vaciado al empezar y en un `finally`) y `check_modifiers` lo reutiliza para `obj.data` (la pasada sobre lo exportado no). Test en `check_validation.py`: con un modificador, `check_degenerate_faces` corre 2 veces por validación y no 3, con los mismos mensajes; control negativo: sin reutilizar, 3. Suite: 851 pasan, 0 fallan. A/B (misma máquina, seguidos y en los dos órdenes): esfera de 260k sin modificadores 5,5 s en las dos (en el primer orden la base salió 9 s por correr en frío), con Solidify 18 s frente a 25-35 s, Rock5M con su Decimate 215 s frente a 367 s (una pasada). Los 12 objetos con modificadores de la escena del stress dan los mismos 81 hallazgos con las dos versiones. Revisión (`reviewer`): sin bugs; aplicado restaurar el check original en un `finally` del test. Límite: el paso guiado «Mesh integrity» lleva 3 de los 9 checks de malla, así que en ese paso los otros 6 se siguen recalculando sobre `obj.data`. **ScanDirty y GrassScatter hechos** (rama `bugfix/prep-memory` desde `bugfix/big-mesh-fix-all`, sin ticket). La memoria no era de Prep: el runner apunta ahora la memoria privada y el pico de cada paso (`memory_gb` en el JSON del caso), y ScanDirty pasaba de 1,1 GB a 25 GB (pico 32,9 GB) en `subd_high`, al hacer un high de nivel 2 de 7,86 M tris; Prep solo sumaba 0,3 GB. RockHero_high (1,97 M tris) pica en 8,7 GB: unos 4 GB por millón. Arreglo: Make SubD High cuenta los triángulos que va a salir (2 × loops × 4^(niveles−1), exacto) sobre la copia con los modificadores del low ya aplicados y antes de añadir el Subdivision, y no hace el high por encima de `bake.max_high_triangles` (4 M por defecto, en `default.json`), con un mensaje que dice cuántos saldrían. Contarlo sobre la malla del low solo, como el check de ngons, no basta: la revisión lo vio con un Array, y GrassScatter lo confirmó en el stress (800 tris propios y ~480k de Geometry Nodes, high de 11,5 M, pico 47,9 GB). Tests en `check_subd_high.py`: tope 191 no lo hace, 192 sí, y un cubo con Array ×4 no lo hace (control negativo: contando solo el low, se hace). Suite: 854 pasan, 0 fallan. Stress: ScanDirty pico 3,6 GB en vez de 32,9 GB; GrassScatter pico 2,7 GB en vez de 47,9 GB y 393 s en vez de 875 s; los dos como se esperaba. Siguen dentro del tope RockHero (1,97 M), Bolts3000 (1,92 M) y Pipe100m (1,02 M). Abiertos: Auto Unwrap tarda 397 s en ScanDirty (327k caras), y el tope se mira por low, no sobre toda la selección.
5. **Avisos que dejan las herramientas:** Set Texel Density reescala para que las islas quepan en 0-1 (o avisa de que la densidad pedida no cabe) y respeta la tira de la trim sheet; revisar el ancho del Bevel de Prep frente a `micro_triangles` y los polos del Decimate de polycount. Medir con el stress entero antes y después, porque cambian la malla que miran otros checks. **Hecho** (rama `bugfix/stress-fixers` desde `bugfix/prep-memory`, sin ticket). Set Texel Density: las islas en un material tiling o de trim sheet (las que `check_uv_layout` ya no juzga, `island_kinds`, movido de los checks a `operations/uvs.py`) no se escalan ni se mueven (sus caras se ocultan al empaquetar); si la densidad pedida no cabe en 0-1, baja todas las demás por igual y vuelve a empaquetar, hasta 4 veces, y dice a cuánto la bajó (elección del usuario frente a dejarlas fuera). Polos: los de la malla exportada de un objeto con un Decimate Collapse que reduce (ratio < 1, como el del Fix de polycount) no se avisan, como ya pasaba con los LODs generados; los slivers sí. `micro_triangles`: el Bevel de Prep no era el problema: los 48 triángulos de las esquinas del chaflán de un cubo son el 44 % de sus 108, no llegan a 4 px² ni a pantalla completa y los LODs no los quitan (el LOD0 sigue con el Bevel); ensancharlo rompería el mid-poly. Nuevo `geometry.min_micro_triangles` (1.000): avisa solo con la proporción y además ese número (elección del usuario). Tests: `check_uvs` (no cabe → bajada uniforme dentro de 0-1; trim y tiling sin tocar, control negativo sin ocultar: falla), `check_topology` (rejilla tipo BudgetOver: 70 polos sin el arreglo, 0 con él), `check_micro_triangles`. Suite: 857 pasan, 0 fallan. Stress entero, base (`6116d4b`) y rama a la vez, 3 procesos cada uno, sobre la misma escena: 84 de 84 como se esperaba en los dos (7.693 s y 8.533 s, compitiendo). Hallazgos caso por caso: ninguno nuevo; desaparecen 191 `micro_triangles`, 36 `uv_layout` (27 tras Set Texel Density, 9 tras Prep, que lo llama) y 2 `modifiers` (BudgetOver y Pipe100m); 22 casos idénticos. Tras Set Texel Density ningún caso queda fuera de 0-1 ni fuera de su tira, y en 31 baja la densidad. Revisión (`reviewer`): aplicados el tope del factor de bajada (nunca sube, ni con todas las islas colapsadas) y el `ratio < 1`. Límite: las islas libres se empaquetan en todo 0-1 y pueden caer sobre el sitio de una de trim o tiling, que van con su propia textura.
6. **Stress:** repetir las cuatro escenas enteras (unreal, unity, godot, mobile) sin Blenders huérfanos para medir su tiempo real (1.390-1.470 s con ellos).

### Showroom con todas las funciones (2026-12-29, rama `feature/showroom-coverage` desde `feature/phase-6-ui-polish`, sin ticket)

El showroom enseñaba 16 de las 27 checks y 7 herramientas. Ahora tiene 34 estaciones de checks y 21 de herramientas en 13 filas (ver README), y se construye en unos 90 s (antes, 20 s) con un .blend de 11,5 MB. Sin cambios en el addon.
- **Fila 01:** `surface`, `modifiers` (Mirror sin Merge), `size`, `pivot`, `lightmap_uv`, `materials` (5 materiales con presupuesto 4; textura que falta), `micro_triangles` y `sockets`. El objeto del pivote deja la geometría en su sitio y el origen 2 m por debajo: si flotara 2 m, se metería en la línea de arriba.
- **Filas nuevas:** 08 UVs (Set Texel Density, Map to Trim con una trim sheet empaquetada), 09 Collisions (los cuatro Generate Collision, y Decompose con CoACD desde el wheel, como los tests), 10 Fix and Accept, 11 Modular Kit, 12 Rigged Character y 13 Sculpt to Game Asset. Las dos últimas son las exigentes, con nivel "moderado" según decidió el usuario: un tentáculo de 19k triángulos con 6 huesos y una shape key (LODs con skin, aviso de `lod_deform`) y un sculpt de 499k triángulos que pasa por Retopologize, Auto Unwrap y Bake Normals. En las filas existentes, Make SubD High (02), un LOD hecho a mano desplazado (04), Set Pivot (06) y el heatmap de Texel Density (07). Las filas 01-07 mantienen el nombre porque `record_demo.py` vuela a ellas.
- **Heatmaps:** son un overlay de GPU y no se guardan en el .blend, así que cada rótulo dice cómo volver a pintarlo (decisión del usuario: rótulo, sin tocar el addon). El autochequeo los comprueba nada más pintarlos: la primera actualización del depsgraph de un objeto recién creado cuenta como edición y borra su heatmap.
- **Autochequeo:** una estación puede pedir una severidad (`lod_error:WARNING`), porque `lod_error` da siempre un INFO en un asset con LODs. Controles negativos, cada uno visto fallando: quitar Set Pivot, Set Texel Density, Map to Trim, el Fix de Fix All, el waiver y Make SubD High; Merge activado en el Mirror; 4 materiales en vez de 5; y el LOD hecho a mano encima de su asset. Dos estaciones pasaban sin poder fallar, y se arreglaron. Con Unreal, el material de la fila no lleva `M_` y ya da un aviso `materials`: el cubo de 5 materiales los lleva todos con `M_`. El LOD hecho a mano, una icosfera de nivel 2, se desviaba más del 1 % aunque estuviera encima: ahora es el mismo blob a un nivel menos.
- **Runtime:** renders Workbench de cada fila. Los títulos largos se montaban sobre la primera estación, y ahora se alinean a la derecha antes de ella. El tentáculo, que se enroscaba hacia la cámara, se curva hacia atrás y mide 2,4 m. Los muros del kit bajan a 2 m.

Revisión (`/ponytail-review`, `/code-review`; sin bugs que bloqueen, los 5 hallazgos aplicados): el wheel de CoACD se elige según la plataforma y se extrae en una carpeta nueva en cada build, en vez de reutilizar una que podía estar a medio extraer; `decompose` usa `uvs.finish`; las estaciones se buscan por nombre y no por índice; `sink` queda en línea; y en `record_demo.py` el socket entra en el Validate grabado, y el rótulo no cuenta la referencia limpia. Showroom OK después. El cambio de `record_demo.py` no se ha grabado: necesita la interfaz.

Fuera de alcance: Instant Meshes (es un ejecutable externo), el export real a disco y Export Bake Pairs (no se ven en el .blend), `weighted_normal` (está apagada por defecto; encenderla en el `asset_validator.json` la haría saltar en toda la fila 01) y los pasos guiados del panel (son de la interfaz, no de la escena).

### Textos del panel que se parten, criterios (2026-12-29, rama `feature/phase-6-ui-polish` desde `feature/phase-6-licenses-docs`, sin ticket)

En un N-panel de 280 px, Blender recorta por el medio cada etiqueta que no cabe ("'crate' violat…", "'Barrel' has una…n (3.0, 0.0, 0.0)"), y no la parte en líneas. Pasa con cada mensaje, cada pista y la descripción del paso guiado, así que los avisos no se leen. Elegido por el usuario: solo partir los textos. Los subpaneles para las herramientas, las cabeceras con recuento y los botones cortados quedan fuera.

Decidido:
- Se parte por palabras, midiendo con `blf` a la fuerza y la escala de la interfaz: cada línea cabe en el ancho de la región. Una palabra que no cabe sola (una ruta) va en su propia línea, y esa sí se recorta.
- Primera línea de un aviso: icono, texto y botones (Show, Fix, aceptar) con un ancho fijo a la derecha, para que el texto no se quede a la mitad. Las siguientes van sangradas bajo el icono. La pista (→) se parte igual, a ancho completo.
- Se vuelve a partir en cada redibujado: al ensanchar el panel, el texto ocupa menos líneas.

Criterios (1 a 3 en `tests/check_ui_wrap.py`; el 4, con interfaz):

| # | Criterio |
|---|---|
| 1 | Ninguna línea partida pasa del ancho, salvo una palabra sola más ancha que él, y unir las líneas da el texto original. |
| 2 | Un texto que cabe se queda en una línea, y uno vacío no da líneas en blanco. |
| 3 | Con `blf`, a más ancho menos líneas, y la medida crece con la escala de la interfaz. |
| 4 | Captura con interfaz a 280 px y escala 1: ningún mensaje, pista ni descripción del paso acaba en "…", en los dos modos. |

Resultado: 7 tests en `check_ui_wrap.py`, con tres controles negativos atrapados (la primera línea sin su ancho propio, la medida sin fijar el tamaño de `blf` y un texto vacío que da una línea en blanco). El test encontró un fallo real: la medida usaba el tamaño de `blf` que hubiera dejado la última llamada, así que la de escala 1 medía a escala 2. Ahora cada llamada fija el suyo. Con interfaz (criterio 4), seis capturas desplazando el panel en los dos modos: ningún texto acaba en "…".

Salió al implementarlo:
- Los márgenes se ajustaron con capturas: 4 unidades para las pestañas, el panel y una caja, una más por cada caja anidada (los resultados del modo guiado van en dos), y una más para el icono de los avisos y las pistas.
- "Show" ya salía cortado ("Sh…") antes de esta rama. En una fila con una etiqueta, Blender encoge los botones de ancho fijo, y un `ui_units_x` compartido se reparte a partes iguales. Ahora la primera línea es un `split` con la proporción calculada, y los botones van alineados a la derecha, cada uno con su ancho.
- Siguen cortados los botones de herramientas ("Generate Co…", "Set Texel Dens…"), fuera de alcance.

Revisión (`/ponytail-review`: el ancho de los botones se calculaba dos veces, ahora en una variable; `/code-review`: dos hipótesis, probadas):
- Medir palabra a palabra en cada redibujado: 3,4 ms con 100 avisos y 30 ms con 1.000 (probe en 5.3.1). Sin caché: queda un comentario `ponytail:` con el techo y cómo cachear por (texto, ancho).
- `text.split()` junta los saltos de línea: ningún mensaje ni pista los lleva (grep), refutada.
- La captura con interfaz, repetida tras el cambio: igual.

### Licencias y documentación, criterios (2026-12-29, rama `feature/phase-6-licenses-docs` desde `feature/phase-6-gpu-heatmaps`, sin ticket)

Elegido por el usuario: licencias y documentación; pulir la UI queda para otra rama. extensions.blender.org solo acepta add-ons GPL-3.0-or-later (página de licencias del manual de extensiones, PR #237 del extensions-website, issue #104850 y PR #104898 del manual), y el add-on era MIT. El usuario eligió pasarlo a GPL-3.0-or-later. CoACD (MIT) es compatible, y su wheel va tal cual sale de PyPI. Instant Meshes (BSD-3) no se distribuye: se ejecuta el binario que baja el usuario. La documentación va en una guía aparte para artistas; el README sigue siendo la referencia técnica.

Criterios (1 a 3 en `tests/check_license.py`):

| # | Criterio |
|---|---|
| 1 | El manifiesto declara `SPDX:GPL-3.0-or-later` y una línea de copyright. |
| 2 | `LICENSE` es el texto de la GPL v3 (copiado del que trae Blender en `license/spdx`), y la extensión lleva una copia idéntica: la GPL pide entregarla con el programa. |
| 3 | Cada wheel del manifiesto aparece en `THIRD_PARTY_NOTICES.md` con su versión, y el texto de la licencia que lleva dentro está copiado palabra por palabra. |
| 4 | `blender --command extension build` crea el zip, que lleva `LICENSE` y `THIRD_PARTY_NOTICES.md`. |
| 5 | `docs/USER_GUIDE.md`: instalación, los nombres que lee el add-on, los dos modos, los seis pasos con qué hacer en cada aviso, y las herramientas de cada paso. Cada Fix o Show que nombra existe en el código. |
| 6 | El README enlaza la guía y dice la licencia. |

Fuera de alcance: cabeceras SPDX en cada fichero (la plataforma no las pide), capturas en la guía y pulir la UI.

Resultado: 5 tests en `check_license.py`, con cuatro controles negativos atrapados (licencia MIT en el manifiesto, la copia de `LICENSE` cambiada, el copyright de CoACD cambiado en los avisos y su versión cambiada). El build de 5.3.1 genera el zip con los 64 ficheros, `LICENSE` y los avisos incluidos. El build no valida la licencia: con `SPDX:NOPE-1.0` también genera el zip (probado en 5.3.1), así que la que la vigila es `check_license.py`. Revisión: la guía aconsejaba bajar el ratio del siguiente LOD contra los micro-triángulos (lo empeora: un LOD más pobre se aparta más y entra más tarde) y decía que todo se deshace con Ctrl+Z (Export y Bake escriben ficheros): corregidos. `check_quad_lods` falló por tiempo en la suite completa (0,36 → 0,43 s) y pasó 2 de 2 solo. La descripción del paso 5 decía que los LODs de un asset con rig salían estáticos, y ya no es así desde los LODs con Armature: corregida.
### Heatmaps como overlay GPU, criterios (2026-12-29, rama `feature/phase-6-gpu-heatmaps` desde `feature/phase-5-sculpt-retopo`, sin ticket)

Hoy un heatmap escribe el color attribute `AV_heat` en la malla y pasa el sombreado a Solid > Attribute. Eso ensucia el `.blend` (se guarda con él), cambia el color activo y el sombreado del usuario, y el export tiene que quitarlo. Ahora se dibuja encima, con `gpu` y un `draw_handler_add` (POST_VIEW), sin tocar la malla.

Decidido:
- **Qué se dibuja:** los triángulos de la malla (`loop_triangles`), cada uno con el color de su cara (la misma rampa y el mismo gris), al 80 % de opacidad sobre el sombreado que haya, con test de profundidad y un desplazamiento mínimo por la normal para no pelear con la superficie. Se dibujan con `matrix_world` en cada frame: sigue al objeto si se mueve.
- **Con modificadores:** si la malla evaluada tiene las mismas caras y vértices que la original (Armature, Displace, Shrinkwrap...), se dibuja sobre la evaluada. Si no (Subdivision, Mirror...), sobre la original, la jaula, y la línea del informe lo dice.
- **Cuándo se va:** con Clear Heatmap; al editar la geometría del objeto (`is_updated_geometry` en `depsgraph_update_post`), porque los colores ya no valen; al cargar otro archivo; y no se dibuja si el objeto está oculto. ~~Se guarda por nombre de objeto~~ (por `session_uid` desde la revisión, abajo).
- **En headless** el módulo `gpu` no crea shaders ni batches (comprobado en 5.3.1): el batch se crea en la primera llamada de dibujo. Los tests miran los datos que se dibujan, y el dibujo se comprueba con interfaz y una captura de pantalla.
- **Export:** ya no quita nada. Un `AV_heat` que quede de antes en un archivo se borra con Clear Heatmap y al exportar, como hasta ahora.

Criterios (cada uno es un test en `tests/check_gpu_heatmaps.py`, salvo el 7):

| # | Criterio |
|---|---|
| 1 | Show Heatmap no añade ningún color attribute ni cambia el color activo ni el sombreado del viewport. (El archivo sí queda como modificado: el operador lleva UNDO para el panel F9.) |
| 2 | Lo que se dibuja: 3 vértices por triángulo de la malla, y cada triángulo con el color de su cara: el quad torcido rojo, el plano azul, el triángulo gris (lo mismo que comprobaba `check_engines` con el atributo). |
| 3 | Un objeto con Armature posado: se dibuja en la pose. Con un Subdivision: sobre la jaula, y la línea lo dice. |
| 4 | Mover el objeto no lo quita; editar un vértice sí. |
| 5 | Clear Heatmap lo quita todo, y borra un `AV_heat` que venga de antes. El export también lo borra. |
| 6 | Los tests que leían `AV_heat` (`check_engines`, `check_lod_error`) leen ahora los colores del overlay, con los mismos valores. |
| 7 | Con interfaz: la captura del viewport muestra los colores sobre la malla, y Clear los quita. |

Fuera de alcance: recalcular el heatmap solo tras editar (se quita y se vuelve a pedir), y una leyenda de la rampa en el viewport.

Resultado: 17 tests en `check_gpu_heatmaps.py` (13 antes de la revisión), y `check_engines`, `check_lod_error` y `check_uvs` leen los colores del overlay. Diez controles negativos atrapados (escribir el atributo, colores cruzados entre triángulos, sin desplazamiento, sin la malla evaluada, sin la nota del Subdivision, sin quitarlo al editar, quitarlo también al mover, Clear sin el overlay o sin el atributo viejo, y el export sin quitar el atributo viejo). Con interfaz (criterio 7), dos capturas: la rejilla ondulada con la rampa de azul a naranja, cara a cara, y el sombreado visible debajo, sin parpadeo; tras Clear, la malla gris de siempre.

Revisión (`/ponytail-review`: nada que quitar; `/code-review`: 3 hallazgos, los 3 confirmados con un probe en 5.3.1):
- Guardado por nombre: tras renombrar, el heatmap seguía con el nombre viejo, y otro objeto que lo tomara se dibujaba con los triángulos ajenos; Clear no lo encontraba. Ahora se guarda por `session_uid`, que sobrevive al renombrado y al undo (257 antes y después), y se busca por nombre con el uid de comprobación. Clear vacía todo, también lo de otras escenas.
- Texel Density y LOD Error leen el transform: tras escalar el objeto ×2, Texel Density seguía con sus colores. Ahora mover o escalar quita esos dos, y editar o mover el asset de un LOD quita su LOD Error.
- Entrar en Edit Mode, sin editar, ya quita el heatmap (la entrada marca geometría), así que el `obj.mode == "EDIT"` de `_draw` era código muerto: quitado, y dicho en el README. Test: ida y vuelta a Edit Mode.
- Cuatro controles negativos más atrapados (sin buscar por uid, sin las métricas del transform, sin el asset del LOD, Clear sin vaciar). La captura con interfaz, repetida tras cambiar `_draw`: igual. `check_quad_lods` falló una vez por tiempo en la suite completa (0,31 → 0,38 s) y pasó 20 de 20 solo: esta rama no toca los LODs.

Salió al implementarlo:
- Cambiar la pose de un Armature también quita el heatmap de su malla (es un cambio de geometría). Test añadido.
- Quitar un `AV_heat` viejo es editar la malla, así que el export de un archivo antiguo también quita el overlay. Un export normal lo mantiene (test en `check_engines`).
- El showroom (`demo/build_showroom.py`) guardaba sus heatmaps en el `.blend`. Ahora no quedan guardados: hay que pedirlos con el panel al abrirlo. Sin tocar, porque la demo está aparcada.

### De escultura a retopo, criterios (2026-12-29, rama `feature/phase-5-sculpt-retopo` desde `feature/phase-5-skinned-lods`, sin ticket)

Elegido por el usuario: solo el par de bake. Ni Voxel Remesh previo, ni un botón que lo encadene todo, ni Multires.

Hoy, Retopologize sobre una escultura `Chair_high` crea `Chair_high_Retopo`. El patrón de `bake.high_suffix` lo toma por otro high de `Chair`, que no se valida ni se exporta. Además, el ratio no llega a un low de juego: su mínimo, 0,01, deja 20.000 triángulos de una escultura de 2 M.

Decidido:
- **Nombre:** el retopo de un high (`high_owner`) se llama como su low (`Chair`, objeto y malla) y queda emparejado con el high, que se oculta como ya pasaba. Si ya hay un `Chair` o un `Chair_low`, se llama `Chair_Retopo` y la línea lo dice (dos lows del mismo high compartirían el mapa). El de un objeto que no es high sigue siendo `<name>_Retopo`.
- **Objetivo:** *Target Triangles* en el panel de rehacer. Con 0 (por defecto) se usa *Triangle Ratio*, pero sin pasar de `geometry.max_triangles` (al 95 % desde la revisión), y la línea dice si lo recortó. Con un número, se usa ese número, también si pasa del presupuesto.
- La resta (Auto Unwrap, Bake Normals) sigue igual: el par ya es el que buscan.

Criterios (cada uno es un test en `tests/check_sculpt_retopo.py`, con el operador, que en headless corre `execute`):

| # | Criterio |
|---|---|
| 1 | Retopologize sobre `Sculpt_high` crea `Sculpt` (objeto y malla), con rol asset. `highs_of` le encuentra `Sculpt_high`, que queda oculto, y el check de bake pairs no avisa. |
| 2 | Con un `Sculpt` que ya existe, o un `Sculpt_low`, crea `Sculpt_Retopo` con rol asset, y la línea dice por qué. |
| 3 | Un objeto que no es high sigue dando `<name>_Retopo`. |
| 4 | *Target Triangles* 2.000 sobre una esfera de unos 80.000 triángulos da entre 1.000 y 3.000 (antes, entre 1.200 y 2.800: en la suite completa salió 1.192). |
| 5 | Con *Target Triangles* a 0, ratio 0,5 y presupuesto 5.000, sale como mucho 5.000 (no 40.000; antes de la revisión se aceptaban 7.000), y la línea dice que se recortó. Con *Target Triangles* 8.000 se respeta aunque pase del presupuesto. |

Fuera de alcance: lo que no eligió el usuario (arriba), y renombrar como high una escultura que no lo es (se nombra `X_high` antes, como dice el README).

Revisión (`/ponytail-review`: nada que quitar; `/code-review`: 2 hallazgos, probados):
- Confirmado y arreglado: recortado justo al presupuesto, QuadriFlow se pasa un poco. Con 5.000, Suzanne subdividida dio 5.092 y un cono 5.074, iguales en 3 pasadas, y `check_polycount` habría dado ERROR tras una línea que dice "capped". Ahora apunta al 95 % del presupuesto, y si el resultado sigue pasándose (las partes pequeñas conservan sus caras), la línea dice "still over the polycount budget". Tests: Suzanne recortada, 4.368 (5.092 sin el margen), y una esfera con 500 cubitos, 8.354 con el aviso (sin el aviso, falla).
- Refutado en parte: que un Armature llamado `Hero` en la escena, o un objeto en otra escena, no debería impedir el nombre `Hero`. Los nombres de objeto son únicos en todo el archivo, sea cual sea su tipo: el low no puede llamarse `Hero` (Blender lo dejaría en `Hero.001`), así que `Hero_Retopo` es lo correcto. Sí era falso el motivo de la línea ("would share the bake"). Ahora dice "the name 'Hero' is taken". Test: un Armature `Hero` y `Hero_high`.

Resultado: 13 tests en `check_sculpt_retopo.py`. Sobre la esfera de 79.600 triángulos, *Target Triangles* 2.000 dio 1.566, 2.050 y 1.192 en tres pasadas (QuadriFlow no repite el resultado aunque tenga `seed=0`: sola, una misma llamada repetía, y dentro de la suite completa varió); el ratio 0,5 con presupuesto 5.000, entre 3.546 y 4.506; *Target Triangles* 8.000, entre 6.358 y 7.036. Ocho controles negativos atrapados, los dos de la revisión y estos seis: sin nombrar como low, sin el nombre de reserva (salía `Taken.001`), sin mirar `<base>_low`, sin *Target Triangles* (39.834), sin el recorte del presupuesto (39.732) y recortando también *Target Triangles* (3.368). `check_topology` y `check_regressions` pasan. `check_instant_meshes` falló una vez en el test de simetría, porque una parte no terminó a tiempo al correr junto a los otros dos, y pasó 19 de 19 dos veces sola; esa ruta no cambia (`triangles` y `budget` a 0).

### LODs que mantienen el Armature, criterios (2026-12-29, rama `feature/phase-5-skinned-lods` desde `feature/phase-5-skin-weights`, sin ticket)

Hasta ahora Generate LODs horneaba los LODs de un asset con Armature estáticos, en la pose del momento, y `check_lod_deform` lo avisaba. Elegido por el usuario: mantener solo el Armature. Las shape keys se siguen horneando en la forma actual, con el aviso de siempre.

Decidido:
- **De dónde sale el LOD:** de la malla evaluada con los Armatures apagados, en reposo. Se apagan los de todas las fuentes antes de la única evaluación, para no volver a evaluar la escena por cada fuente, y se encienden al acabar, también si hay error. Decimate, triangulate y la unión en quads interpolan los pesos (a comprobar en el test).
- **El LOD:** la copia del objeto (`obj.copy()`) conserva sus modificadores; ahora se quitan todos menos los Armatures con objeto. Mismo padre, mismos grupos.
- **Normales:** ~~se transfieren desde la malla base~~. Cambiado al implementarlo: los Armatures de las fuentes siguen apagados durante toda la generación, así que el objeto del que se transfieren ya está en reposo y no hace falta un objeto auxiliar. Los LODs copian el estado de cada modificador de la fuente al acabar.
- **Articulaciones** (salió en el test del brazo): en reposo, los loops del codo de un brazo recto son planos. El planar dissolve se los comía (60 de 1.052 triángulos; doblado se desviaba un 33 %), y el collapse también, porque no le cuestan nada. En una malla con Armature ya no hay planar dissolve, y los vértices con peso en 2 huesos o más entran en el grupo protegido del collapse (más de 0,2 en cada uno desde la revisión; las cifras de esta frase son de antes, con más de 0). Con el brazo de 1.052 triángulos, el LOD1 doblado se desvía un 0,25 % (0,85 sin protegerlos), y el LOD2, con el 25 %, un 1,55 %: le quedan unos 8 anillos y el codo ya tiene 9.
- **Influencias:** el collapse funde vértices y suma sus pesos, así que el LOD puede pasar de `skinning.max_influences`. Se recortan al crearlo con la misma función que el Fix de `check_skin_weights`, y la línea del log lo dice.

Criterios (cada uno es un test en `tests/check_skinned_lods.py`):

| # | Criterio |
|---|---|
| 1 | Un brazo de dos huesos con el codo doblado 80°: cada LOD tiene un Armature con el mismo objeto, todos sus vértices tienen peso, y posado se desvía de la fuente posada menos que `lod.max_deviation` (con `lod_strays`, sobre lo que se exporta). |
| 2 | Una tira cuyas columnas pesan cada una en 4 huesos distintos de 8: ningún vértice de los LODs pasa de 4 influencias, y el log lo dice. Sin el recorte, sí pasaría (comprobado con el control negativo). |
| 3 | El LOD solo tiene el Armature: un Subdivision de la fuente después del Armature queda horneado en el LOD. |
| 4 | Tras generar, los Armatures de la fuente siguen encendidos y la pose del rig no cambia. |
| 5 | `check_lod_deform` no avisa de los LODs generados de un asset con Armature (sí de los de uno con shape keys), y el log ya no dice "without it". |
| 6 | Los LODs de un asset estático no cambian: pasan `check_lods`, `check_quad_lods` y `check_lod_error`. |

Fuera de alcance: las shape keys en los LODs, un Armature que deforma por `parent_type='ARMATURE'` sin modificador, y los modificadores que van detrás del Armature (se hornean en reposo).

Revisión (`/ponytail-review`: nada que quitar; `/code-review`: 3 hallazgos, probados):
- Refutado: que apagar el Armature de una fuente enlazada de una librería lanzara un error fuera del `try`. En 5.3.1 se escribe sin error.
- Confirmado y arreglado: con pesos automáticos, el 62 % de un brazo tiene peso en 2 huesos o más, y protegerlo todo es no proteger nada (ni la silueta). Ahora cuenta como articulación solo un vértice con 2 pesos o más por encima de 0,2 (`_JOINT_WEIGHT`), un 18 % de ese brazo. Test: brazo con pesos automáticos, 8 % protegido (29 % con el umbral en 0).
- Confirmado y arreglado: un Armature por envelopes (sin `use_vertex_groups`) o con solo huesos que no deforman se quedaba en el LOD, pero con planar dissolve. Ahora lo decide el mismo criterio que lo mantiene, un Armature con objeto. Test: brazo por envelopes doblado, LOD1 0,51 % (33,8 % con el planar dissolve).

Resultado: 18 tests en `check_skinned_lods.py`, con un brazo de 2.076 triángulos (doblado: LOD1 0,24 %, LOD2 0,88 %; enderezado: 0 %) y la tira (376 y 86 vértices recortados a 4 influencias). Diez controles negativos atrapados, los dos de la revisión y estos ocho: sin apagar los Armatures (enderezado, 39 %), sin quitar los otros modificadores, sin el recorte (hasta 8 influencias), sin copiar al LOD el estado de los modificadores (44 %), con el planar dissolve (33 %), sin proteger las articulaciones (LOD1 0,32 %) y sin volver a encender la fuente. `check_validation` cambia: el LOD3 de su asset con Armature se deja estático a mano para que siga avisando. `check_lod_deform` mantiene su aviso para LODs hechos a mano o generados antes.

### Pesos de skinning, criterios (2026-12-29, rama `feature/phase-5-skin-weights` desde `feature/phase-4-external-remeshers`, sin ticket)

Un check nuevo, `check_skin_weights` (`checks/skinning.py`, paso "Mesh integrity"), sobre cada malla con un modificador Armature con objeto y `use_vertex_groups`. Los huesos que cuentan son los que se exportan: todos, salvo con `export.use_armature_deform_only` y FBX, que solo exporta los de `use_deform` (cambiado en la revisión). Elegido por el usuario: tres avisos, dos con Fix.

Medido antes (Blender 5.3.1, sondas en el scratchpad):
- **El Armature normaliza solo:** un vértice a 0,5 en un único hueso se mueve igual que uno a 1,0. Unreal, Unity y el exportador glTF también normalizan, así que "los pesos no suman 1" no cambia nada en ningún sitio. Descartado como check, a propuesta propia y elegido por el usuario. El Fix de influencias sí normaliza lo que deja.
- **Un grupo sin hueso:** su vértice se queda quieto, como si no tuviera pesos.
- **Velocidad:** leer `v.groups` de 100k vértices tarda 0,16 s, así que no hace falta numpy.
- **Límite por motor:** Unreal 8 (4 u 8 según plataforma; hasta 12 con Unlimited Bone Influences). Unity 4 (su ajuste *Skin Weights* por defecto, visto en un foro, sin verificar). Godot 4, porque el .glb sale con el `export_influence_nb` por defecto del exportador, que corta a 4 sin avisar. `skinning.max_influences`: 4 en `default.json` y 8 en `unreal.json`; `mobile` lo deja en 4 aunque el motor sea Unreal.

Decidido:
- **Influencias de más** (WARNING): vértices con más pesos > 0 de huesos que deforman que `skinning.max_influences`. El motor descarta los menores y la deformación cambia. Fix: cada uno de esos vértices se queda con sus N mayores, normalizados a 1. Los demás vértices no se tocan. Show los selecciona.
- **Vértices sin peso** (WARNING): ningún peso > 0 de un hueso que deforma. No siguen al esqueleto. Sin Fix: hay que pintarlos. Show los selecciona.
- **Grupos que no deforman** (WARNING): un grupo con pesos cuyo nombre no es un hueso que deforma (¿un hueso mal escrito?) o un grupo de hueso vacío. Fix: los borra. No cuentan los grupos que usa un modificador, una shape key o un sistema de partículas (cualquier propiedad `vertex_group*`), ni `uv_importance` (Auto Unwrap).

Criterios (cada uno es un test en `tests/check_skin_weights.py`):

| # | Criterio |
|---|---|
| 1 | Una malla con 6 huesos y un vértice con 5 pesos, con el perfil por defecto (4): aviso de 1 vértice con hasta 5. Fix: ese vértice se queda con sus 4 mayores, que suman 1 (± 1e-6), y los pesos de los demás vértices no cambian. Con Unreal (8), sin aviso; con Unreal + `mobile`, con aviso. |
| 2 | Vértices sin peso, o con peso solo en un grupo sin hueso: aviso con su número, y Show selecciona justo esos. Un vértice solo en un hueso con `use_deform` apagado cuenta como sin peso solo con `use_armature_deform_only`. |
| 3 | Grupos `spine.001` (con pesos, sin hueso) y `Bone2` (hueso que deforma, vacío), más `uv_importance` y el grupo de un Solidify: el aviso nombra solo los dos primeros, más `B4`, que el Fix del criterio 1 dejó sin pesos; Fix borra esos tres y deja los otros. El test compara el conjunto exacto. |
| 4 | Sin aviso: una malla sin Armature, un Armature sin objeto, uno con `use_vertex_groups` apagado, y un LOD horneado estático. |
| 5 | 100k vértices con 3 pesos cada uno: el check, en menos de 1 s. |
| 6 | El check está en el paso "Mesh integrity". |

Revisión (2026-12-29, `/ponytail-review`: nada que quitar; `/code-review`: 3 hallazgos, los tres confirmados con una sonda antes de tocar el código):
- **Pesos que pone un modificador:** una prenda cuyos grupos llena un Data Transfer encima del Armature tiene la malla base vacía. El check la daba por sin pesos y el Fix borraba sus grupos. Ahora, si hay encima del Armature un modificador que escribe pesos (Data Transfer, Mirror, Vertex Weight Edit/Mix/Proximity, Geometry Nodes), los pesos se leen en la malla evaluada hasta el Armature. El aviso de influencias sale sin Fix ni Show (sus vértices pueden no ser los de la malla, y tocar los de la malla no cambiaría lo que llega), y el Fix de grupos borra por nombre con esos mismos pesos. Un Solidify o un Subdivision solo arrastran los pesos de la malla: siguen por el camino normal. Si no, el Fix de influencias del test desaparece, que es lo que atrapa ese control.
- **Cloth y Soft Body** guardan sus grupos en `settings` y `collision_settings`, no en el modificador: el pin de una falda salía como grupo sin hueso y el Fix lo borraba. Ahora también se leen ahí.
- **Huesos que no deforman:** con `use_armature_deform_only` apagado (el defecto), el FBX lleva también sus pesos (comprobado exportando y reimportando: 8 vértices en `NoDeform`). Ahora cuentan los huesos que se exportan: todos, salvo con `use_armature_deform_only` y FBX. Un vértice solo en un hueso que no deforma ya no sale como sin peso, porque en el motor sí se mueve. Con deform-only, sí.
- Cada arreglo tiene su test y su control negativo (4, todos atrapados).

Resultado: 20 tests en `check_skin_weights.py`, todos pasan. 6 controles negativos, cada uno con una línea quitada o cambiada, y todos atrapados: la normalización del Fix, los grupos que lee otro sitio, el filtro de huesos que deforman, los nombres de huesos que no deforman, `use_vertex_groups` y el 8 de Unreal. Stress: ShapeKeys y SkinnedArm, como se esperaba.

Fuera de alcance: los pesos de la malla evaluada (un Subdivision delante del Armature interpola pesos), LODs que mantengan el Armature (siguiente casilla), el número total de huesos por malla y un Fix para los vértices sin peso.

### Instant Meshes en Retopologize, criterios (2026-12-29, rama `feature/phase-4-external-remeshers` desde `feature/demo-video`, sin ticket)

Retopologize gana una opción **Remesher** en el panel de redo: QuadriFlow (por defecto, como hasta ahora) o Instant Meshes. Instant Meshes (BSD-3) no va dentro de la extensión: el usuario descarga el ejecutable de [wjakob/instant-meshes](https://github.com/wjakob/instant-meshes) y pone su ruta en Preferences > Add-ons > Asset Validator. QuadWild Bi-MDF queda fuera: es GPL-3 (decidido el 2026-12-29).

Medido con el binario oficial de Windows (sondas en el scratchpad):
- En modo de quads puros, `-f N` devuelve unas 4N caras (subdivide su malla de quads dominantes): se le pide la cuarta parte del objetivo. Una esfera de 2.048 caras con `-f 1000` dio 4.026 quads, en 0,3 s.
- Su salida es un OBJ solo con quads, sin UVs ni normales: el resto del pipeline (partes sueltas, parche de superficie perdida, resample de materiales, UVs y normales, costuras) sirve igual.
- `-c <grados>` alinea los quads con los pliegues. En un cubo subdividido, con `-c 30` las esquinas quedan a 6 mm (sin él, a 41 mm) y 116 vértices caen sobre las aristas (77 sin él). Se le pasa `topology.feature_angle`.
- `-b` alinea con los bordes de una pieza abierta; `-d` lo hace determinista. Sin `-b`, la rejilla abierta del criterio 3 no terminó dentro del límite de tiempo (visto en el control negativo): se le pasa siempre que la parte tiene un borde.

Decidido:
- **Cómo corre:** un proceso por parte, con el mismo límite de tiempo que QuadriFlow (sin los 10 s de arranque del Blender de fondo), y Esc lo mata. Mismo interfaz que `_Remesher`, así que las partes pequeñas, el colapso, el parche y las notas son los mismos, con el nombre del remesher en los mensajes.
- **Symmetry:** Instant Meshes no la tiene. Con él se ignora y la nota lo dice.
- **Sin ruta, o una ruta que no es un fichero:** error que dice dónde ponerla y de dónde bajarlo; no se crea nada.

Criterios (cada uno es un test en `tests/check_instant_meshes.py`; sin el binario en `$env:INSTANT_MESHES`, SKIP):

| # | Criterio |
|---|---|
| 1 | Esfera UV de 64 × 32 con 2 materiales, ratio 0,5: todo quads, triángulos a ±30 % del objetivo, sobre la superficie original (< 1e-3), materiales remuestreados (> 97 %), UVs, costuras, normales custom, nombre `<obj>_Retopo` en su colección. |
| 2 | Cubo subdividido, ratio 1: las 8 esquinas a menos de 1 cm de un vértice del resultado (con `-c`, 6 mm; sin él, 40 mm). A ratio 0,3 los quads son demasiado grandes y quedan a 43-53 mm con y sin `-c`, así que el test no podría distinguirlos. |
| 3 | Rejilla abierta: el borde se mantiene (las dimensiones, a menos del 1 %), con `-b`. |
| 4 | Dos esferas y un cubito: progreso (0, 2), (1, 2), (2, 2); cancelar a media parte mata el proceso y no deja datos ni la carpeta temporal. |
| 5 | Una parte que pasa del límite de tiempo se abandona y el error dice "Instant Meshes didn't finish in time". |
| 6 | Un ejecutable que no existe: error "Couldn't start Instant Meshes". Uno que sale sin escribir el OBJ: la parte falla y el error nombra a Instant Meshes, no a QuadriFlow. |
| 7 | Con Symmetry e Instant Meshes, la malla se remallea por partes y la nota dice que Symmetry se ignoró. |
| 8 | Operador con Remesher = Instant Meshes y sin ruta en Preferences: CANCELLED, el mensaje nombra Preferences y no se crea nada. Con la ruta: FINISHED y `<obj>_Retopo` activo. |

Revisión (2026-12-29, `/ponytail-review`: nada que quitar; `/code-review`: 4 hallazgos, comprobados con sondas antes de tocar el código):
- **OBJ de un tercero sin validar** (confirmado): `from_pydata` acepta, sin error, una cara con un índice fuera de rango o un vértice repetido. Ahora se llama a `mesh.validate()` antes de usar la parte. Test con un `.bat` que escribe un OBJ malo; quitando el `validate()`, falla.
- **Un ejecutable roto se probaba en cada parte** y acababa en "try another Triangle Ratio" (confirmado con `where.exe`). Ahora, si fallan las 3 primeras partes sin que ninguna haya salido bien, se para y dice que se revise el ejecutable. No se reutiliza el "3 seguidos" de QuadriFlow: ahí significa que el Blender de fondo murió, y aquí 3 partes difíciles seguidas pueden fallar sin que el ejecutable esté mal. Con control negativo.
- **El OBJ retenido por un antivirus** tumbaba el objeto entero: el mismo reintento que la lectura de QuadriFlow. Sin test: no se reproduce sin antivirus.
- **Ruta relativa al .blend en Preferences:** refutado en 5.3.1. Existe `PATH_SUPPORTS_BLEND_RELATIVE`, así que el explorador de archivos solo guarda una ruta relativa si se pide. En 4.2 (sin probar, no está instalado) sí la guardaba, así que la preferencia se pasa a absoluta al cambiar.

Fuera de alcance: QuadWild Bi-MDF (GPL-3), descargar o empaquetar el binario, las opciones de Instant Meshes que no se usan (`-D`, `-S`, `-r`/`-p` 6), y la fase 5 (escultura a retopo) que lo usará.

### Vídeo de demo (2026-12-28, rama `feature/demo-video` desde `bugfix/auto-unwrap-collapsed-islands`, sin ticket)

`demo/record_demo.py` graba el addon manejándose solo sobre el showroom, para el portfolio. Dos pasos:
- `blender --factory-startup demo/Showroom.blend --python demo/record_demo.py`: con la interfaz abierta, maximiza el viewport, vuela fila a fila y lanza en directo Validate, Fix All, los heatmaps, Hard Surface Prep, Auto Unwrap, Clean Topology, Set Flow, Generate LODs y Bake Normals. Pone un rótulo por paso (un `draw_handler` POST_PIXEL) y guarda un fotograma por tick en `demo/video/frames`. No hay que tocar la ventana mientras graba.
- `blender -b --factory-startup --python demo/record_demo.py`: monta los fotogramas con el VSE en `demo/video/asset_validator_demo.mp4`, a 12 fps y 1920 × 1008 (h264 pide tamaños pares). Ahora dura unos 99 s.

Decisiones:
- Las capturas salen de `screen.screenshot` sobre la propia ventana (60-100 ms cada una), no de grabar la pantalla: no hace falta ffmpeg aparte y solo sale Blender. Cada captura es un fotograma, así que lo que tarda una herramienta no se ve como una pausa en el vídeo.
- Los LODs regenerados se devuelven en la demo a su sitio del showroom. El addon no se toca: un LOD fuera de su asset es justo lo que avisa `lod_error` (salta en el motor al cambiar).
- Bake: sin y con normal map, el bake en directo y un primer plano de los biseles alternando el normal map. El Turret recibe una copia de su material, porque lo comparte con la vista previa del high-poly.
- `Region.active_panel_category` es de solo lectura hasta que la barra lateral se ha dibujado una vez, y Toggle Maximize Area la vuelve a poner en Item: se asigna en cada tick.
- Una excepción en el guion se escribe en `demo/video/error.txt` y cierra Blender, para que no se quede abierto sin grabar.

Fuera de alcance: el cursor y los clics (las herramientas se lanzan solas mientras se ven el panel y la barra de estado), Retopologize en directo (sale ya hecho en el showroom) y el export, que solo se muestra.

### Islas colapsadas de Auto Unwrap, arreglado (2026-12-28, rama `bugfix/auto-unwrap-collapsed-islands` desde `feature/phase-4-set-flow`, sin ticket)

`check_scene` fallaba desde el 2026-10-29: tras Auto Unwrap en la malla más grande de `Addon_Test.blend` (`suit_zipper_suit_zipper_Cube.001`, 1,46M de caras), entre el 6,2 y el 6,5 % del área quedaba sin área UV (el límite es el 1 %). Se había anotado como "lo del escaneo, sin decidir", sin buscar la causa. Medido con sondas de solo lectura sobre una copia (la escena nunca se guarda):

- **No es el unwrap.** Antes del pack, el área colapsada es del 0,35-0,39 %: el reunwrap con Conformal ya recoge lo que Minimum Stretch aplasta. Después del pack, del 6,2-6,5 %. El pack mueve y escala las islas sin deformarlas, así que lo que hace es encogerlas.
- **Lo que encoge:** antes del pack, las islas tienen densidades UV que van de 0,06 a 6·10⁸ veces la mediana (percentiles 1 y 99 por área). Hay 1.268 islas, con el 57 % del área 3D, que salen del unwrap a menos de 10⁻⁶ de la densidad de las demás. No están deformadas: su estiramiento de ángulo es de 4,5° y el de área de 0,13, como el resto (4,9°). Solo son diminutas. Al encajar todo en 0–1 (`pack_islands(scale=True)`), esas caras bajan de la resolución de float32 y se quedan sin área: la mediana esperada es de 3·10⁻¹⁵, cuando un texel a 4096 px mide 6·10⁻⁸.
- **Por qué salen así:** sin confirmar. Lo más probable es que una llamada del unwrap tuviera alguna isla enorme y Blender encogiera todas las demás de esa llamada para que cupieran. Con mallas pequeñas no se reprodujo: placas diminutas, astillas y piezas cerradas salieron a escala pareja.
- **Arreglo:** antes del pack que escala (solo lo usa Auto Unwrap), cada isla se escala hacia arriba, hasta la densidad de la isla más densa (`_even_density` en `operations/uvs.py`). Hacia arriba y no a la mediana: el pack reescala después, así que el objetivo solo decide cuánta precisión sobrevive a la escritura en float32 intermedia. Con la mediana, cuando las islas diminutas son mayoría (el caso del zipper), eran las normales las que encogían hasta 10⁴ veces. El escalado y el recentrado en (0,5; 0,5) son los de Set Texel Density (`_scale_islands`, compartido). En numpy y no con `uv.average_islands_scale`, que en 4 s dejaba el colapso en el 0,10 % pero tomaba por una sola isla dos que el unwrap deja tocándose en una esquina compartida: el cubo de 1 m salía con 5 islas en vez de 6.
- **Test:** en `tests/check_uvs.py`, tras el unwrap de verdad de un cubo, se encogen 5 de sus 6 islas 1.000 veces (cada una sobre su centro), como en la cremallera. Auto Unwrap las deja a una sola densidad (±0,02 %) y con las 6 islas. Un segundo test llama a `_even_density` sobre ese cubo y comprueba que ninguna isla pierde área UV. Quitando el arreglo, el primero las deja a 10⁻⁶; volviendo a la mediana, el segundo ve la isla normal encogida a 10⁻⁶ de su área.
- **Revisión del test (2026-12-29, Blender 5.3.1):** salían 5 islas en vez de 6 sin que el arreglo tuviera la culpa. El unwrap de margen 0 coloca los 6 cuadrados en rejilla, y tras los checks anteriores del fichero pone dos caras del cubo pegadas por su propia arista de seam (v1-v5), con las mismas UVs a los dos lados: son una isla para `face_islands` y para Pack Islands. El cubo solo, en un Blender limpio, da 6. Medido por etapas: 5 tras el unwrap, 5 tras `_even_density` y 5 tras el pack. El test compara ahora con las islas que deja el último unwrap de verdad (y al menos 5), no con un 6 fijo. Control: quitando `_even_density`, falla (densidades a 10⁻⁶). Volver a `uv.average_islands_scale` ya no lo hace fallar: en 5.3 no junta islas en este cubo y también iguala la densidad, así que la parte de "no se pierden islas" no tiene ahora una mutación que la pruebe.
- **Prep:** no cambia nada cuando `uv.texel_density` > 0, porque Set Texel Density ya fija la densidad de cada isla después.
- **Resultado:** `check_scene` pasa el criterio: 0,1 % del área colapsada. Quedan sus 4 fallos ya conocidos, que no cambian: los tiempos de la validación, Auto Unwrap (141–148 s; antes, 136 s) y Prep, y los 2110 px/m que no caben en 4096. Que la cremallera salga con UVs solapadas tras Auto Unwrap pasa igual sin el arreglo (comprobado): tiene 194.742 caras apiladas. Con el escalado hacia arriba de la revisión, el colapso sigue en el 0,1 %. 762 tests sin contar `check_scene`, todos pasan (el límite de 3 s del test de solapes con astillas falló una vez a 4,3 s con la máquina cargada; solo, 2,3 s).

### Set Flow, criterios (2026-12-28, rama `feature/phase-4-set-flow` desde `feature/phase-4-quad-lods`, sin ticket)

En Edit Mode, con uno o varios edge loops seleccionados, Set Flow mueve cada vértice del loop a la curva que siguen sus vecinos a lo largo del anillo que lo cruza. Sirve para el loop que quedó hundido o plano tras un bisel, un corte o un collapse, y para el loop de apoyo que ensucia el sombreado. Es la idea de EdgeFlow, que es GPL: se reimplementa con una regla propia, sin mirar su código.

**La regla (probada antes con un prototipo numérico):**
- **De dónde sale la curva:** para un vértice v del loop, a y b son sus vecinos en el anillo que lo cruza, y a′ y b′ los siguientes hacia fuera. La curva es un Bézier cúbico de a a b.
- **Las tangentes:** la de a sale del círculo que pasa por a′, a y b; la de b, del que pasa por a, b y b′. Si los tres puntos están en línea, la tangente es la cuerda.
- **Las asas:** miden lo que mide el arco de círculo entre esas dos tangentes (4/3 · tan(φ/4) · radio).
- **La tensión:** escala cuánto se separa la curva de la cuerda, no las asas. Con 1 sigue el círculo; con 0, la recta. Escalar las asas también movía el punto a lo largo de la cuerda: un vértice al 0,3 caía al 0,216 con tensión 0 (un 8 % del paso).
- **Dónde cae v:** en el punto de la curva que guarda su sitio a lo largo del anillo: t es la proyección de v sobre la cuerda a–b. Así no desliza el loop, solo lo pone sobre la curva.

**Medido en el prototipo (radio del vértice recolocado en un círculo de radio 1, hundido al 90 %):**

| Lados del anillo | Regla de 4 puntos (9(a+b) − (a′+b′)) / 16 | Bézier con tangente de cuerda | Bézier con tangente de círculo |
|---|---|---|---|
| 8 | 0,796 | 0,848 | 1,000 |
| 16 | 0,951 | 0,962 | 1,000 |
| 32 | 0,988 | 0,990 | 1,000 |

Con espaciado desigual (vecinos a −1 y +2 pasos) también da radio 1,000. En un plano el loop queda en el plano, y en una S pasa por la inflexión.

Decidido:
- **Qué se mueve:** solo los vértices de las aristas seleccionadas. Se calculan todos desde las posiciones de antes y se mueven a la vez. Con `Iterations` se repite, para cuando hay loops vecinos seleccionados juntos.
- **Qué se salta, y se cuenta en el informe:**
  - Un vértice sin cuatro aristas (un polo) o en un borde abierto.
  - Uno donde se cruzan dos loops seleccionados.
  - Uno cuyo anillo es demasiado corto: no sigue dos pasos más (le falta a′ o b′), o tiene solo 3 vértices (un prisma triangular; ahí a′ es b, no hay curva, y v caía sobre la cuerda y aplastaba sus caras).
  - Uno sobre una arista marcada sharp: Set Flow redondearía ese pliegue. Hard Surface Prep las marca por ángulo. El ángulo solo no cuenta: un loop hundido también es un pliegue, y el paralelo hundido del criterio 1 se dobla más de 30°, así que con `topology.feature_angle` se saltaba justo el caso para el que existe la herramienta.
- **Opciones del operador (panel de redo):** `Tension` (1 por defecto: círculo) e `Iterations` (1).
- **Dónde:** en el paso Topology, junto a Clean Topology y Retopologize. Solo en Edit Mode, y con varios objetos en Edit Mode a la vez, una vez por malla (`objects_in_mode_unique_data`: dos duplicados enlazados comparten la malla; en 5.2 Blender ya solo mete uno en Edit Mode). Se puede deshacer.

Criterios (cada uno es un test en `tests/check_set_flow.py`):

| # | Criterio |
|---|---|
| 1 | Una esfera UV de 32 × 16 con un paralelo hundido al 90 %: Set Flow lo devuelve al radio (error menor del 0,1 %). La regla de 4 puntos se queda un 1,2 % corta en este caso. También con un meridiano de 8 segmentos (pasos de 45°): ahí el asa circular es un 7 % más larga que cuerda / 3, y con cuerda / 3 el error sube al 0,29 %. |
| 2 | Paralelos con espaciado desigual: el radio vuelve igual, y cada vértice se queda en su sitio a lo largo del meridiano (se desliza menos del 1 % del paso; medido 0,96 %). Para eso, la posición en la curva sale de proyectar v sobre la cuerda a–b: con la proporción de distancias, el hundimiento lo arrastraba hacia el centro (3 % del paso). |
| 3 | Una rejilla plana: un loop ondulado vuelve al plano, y un loop recto no se mueve. |
| 4 | Con `Tension` 0, el vértice cae en la recta de a a b. Con 0, 0,5 o 2 no se desliza a lo largo del anillo (menos del 1,5 % del paso; medido 0,88 / 0,92 / 1,05 %). |
| 5 | Dos paralelos vecinos hundidos y seleccionados juntos: con varias iteraciones vuelven los dos al radio (error menor del 0,5 %). |
| 6 | Se salta los polos, los bordes, los cruces de loops, los anillos demasiado cortos (también el de 3 vértices de un prisma triangular) y las aristas marcadas sharp, y no mueve esos vértices. Un pliegue de 45° sin marcar sí se mueve. El informe dice cuántos movió y cuántos saltó por cada motivo. |
| 7 | Sin aristas seleccionadas, o fuera de Edit Mode, no hace nada y lo dice. Con dos objetos en Edit Mode, arregla los dos. Un duplicado enlazado se procesa una vez. |
| 8 | 10.000 vértices seleccionados en menos de 2 s. |

Fuera de alcance:
- Set Linear (espaciar el loop por igual).
- Ajustar un loop a una curva elegida por el artista.

### LODs en quads, criterios (2026-12-27, rama `feature/phase-4-quad-lods` desde `feature/phase-4-micro-triangles`, sin ticket)

La tarea del roadmap era "LOD quitando loops enteros". Antes de escribir código se probó un prototipo, y el usuario eligió otro camino a la vista de los datos.

**Quitar loops (prototipo, descartado).** Quitar primero los loops más baratos (la distancia de sus vértices a la recta que queda, en % de la diagonal), sin cruzar seams ni aristas duras, hasta el objetivo. Comparado con el collapse de hoy al mismo número de triángulos (desvío como lo mide `check_lod_error`):

| Malla | Nivel | Quitando loops | Collapse |
|---|---|---|---|
| Tubo (sin polos) | 0,5 / 0,25 / 0,1 | 0,00 %, 100 % quads | 0,00 %, 89 / 64 / 22 % quads tras `join_triangles` |
| Caja biselada | 0,5 / 0,25 / 0,1 | 0,24 / 0,25 / 0,82 % | 0,01 / 0,01 / 0,40 % |
| Suzanne subdividida | 0,5 | 0,26 %, 9 s | 0,03 % |
| Suzanne subdividida | 0,25 / 0,1 | se atasca en 6.284 triángulos (160 / 400 % del objetivo): los polos cortan los loops; 15 s | 0,04 % |

- **Por qué se desvía más:** en una caja, cada loop da la vuelta entera y cruza los biseles, así que quitarlo siempre corta un bisel. El collapse quita vértices sueltos de las zonas planas.
- **Qué gana:** solo los quads.
- **Decidido por el usuario:** quedarse con el collapse (la mejor forma) y volver a unir sus triángulos en quads.

**Lo que hace Generate LODs ahora (medido sobre el pipeline real, LOD1 / LOD2 / LOD3):**
- **Triangulado (hoy):** 0 % quads. Desvío de la caja 0,02 / 0,23 / 0,48 %.
- **`join_triangles` tras el collapse:** caja 82 / 69 / 3 % quads, Suzanne 40 / 10 / 5 %, cilindro 28 %, con el mismo desvío. Pero con el límite de ángulo a 40° salen quads alabeados: 315 en el LOD1 de Suzanne, que `check_quad_planarity` avisa y que el motor puede partir por la otra diagonal.
- **Limitado a `topology.max_quad_warp` (10°):** ningún quad alabeado y casi los mismos quads (caja 82 / 69 / 1 %, Suzanne 35 / 7 / 3 %, cilindro 27 %).
- **El `lod.clean_topology` que ya existe:** más quads (caja 78 %, cilindro 88 %), pero se desvía hasta 35 veces más (caja LOD1 0,73 % frente a 0,02 %), porque su relax mueve los vértices. Queda anotado como hallazgo, fuera de esta tarea.

Decidido:
- **Cuándo:** `lod.quads`, por defecto `"auto"`: se unen los triángulos si el original es casi todo quads (90 % o más de sus caras: modelado en quads). Si no, se triangula como hoy. `"always"` y `"never"` lo fuerzan. Es el "automático en mallas de quads" que el usuario eligió para los loops.
- **Cómo:** se triangula como hoy (así no quedan ngons del planar dissolve) y luego `join_triangles` sin cruzar seams, aristas duras ni bordes de UV, de material o de color. El ángulo entre los dos triángulos está limitado a `topology.max_quad_warp`, para que no salgan quads alabeados, y la forma del quad a `topology.quad_angle`. No mueve ningún vértice. Va antes de transferir las normales.
- **Con `lod.clean_topology`:** no cambia nada, porque ya une los triángulos.
- **Progresivo:** cada nivel se construye desde el anterior, así que el LOD2 colapsa desde el LOD1 en quads.

Criterios (cada uno es un test en `tests/check_quad_lods.py`):

| # | Criterio |
|---|---|
| 1 | Una caja biselada modelada en quads: su LOD1 sale con al menos el 70 % de quads y el mismo desvío que triangulado (unir no mueve vértices). Todos los niveles quedan dentro de `lod.max_deviation`. En la Suzanne subdividida el desvío sube como mucho un 30 %: el motor parte cada quad por su diagonal, y el nivel siguiente colapsa desde quads (medido 0,037 / 0,089 / 0,205 % frente a 0,029 / 0,072 / 0,176 %). Es un coste real: el LOD1 de una esfera de 64 × 32 pasa de menos de 0,093 % a 0,10 % y entra desde el tamaño en pantalla 0,90 en vez de "a cualquier tamaño" (`check_lod_error`). Su test mide con `quads: "never"`, porque lo que prueba son las cuentas del tamaño en pantalla. |
| 2 | Ningún LOD tiene quads alabeados (`check_quad_planarity`) ni ngons (`check_ngons`). |
| 3 | No se une a través de un seam, un borde de UV, uno de material ni uno de color por esquina (una máscara pintada en duro: un quad tiene una esquina por vértice, así que unir pierde un lado del corte; `cmp_vcols`): las aristas de esos bordes en el LOD1 triangulado siguen todas en el unido. El fixture pone los bordes en diagonales de quads: en las aristas de los quads originales, unir solo rehace esos quads y nunca cruza, así que el test no probaría nada. Las aristas duras ya no existen a estas alturas (`_reduce` las quita antes del collapse), y una arista dura pasa el límite de alabeo. Blender 5.2 nunca une a través de un corte de UV, con o sin `cmp_uvs`; se deja por 4.2. |
| 4 | `"auto"` con un original de triángulos: los LODs salen triangulados, como hoy. `"never"` los deja triangulados y `"always"` une aunque el original no sea de quads. |
| 5 | La línea de Generate LODs dice el % de quads de cada nivel. |
| 6 | Unir cuesta poco: menos del 10 % del tiempo de Generate LODs en la Suzanne subdividida. |
| 7 | `check_topology` no da consejo de polos en un LOD generado: sus polos los pone el collapse, y Retopologize desharía el LOD. Los LODs en triángulos no llegaban al 50 % de quads que activa la cuenta; la caja en quads daba "56 polos en zonas curvas". El asset y los LODs hechos a mano se siguen contando. |

Fuera de alcance: quitar loops (ver la tabla) y el desvío de `lod.clean_topology`.

### Micro-triángulos y límite de vértices GPU, criterios (2026-12-25, rama `feature/phase-4-micro-triangles` desde `feature/phase-4-lod-error`, sin ticket)

La GPU sombrea en bloques de 2 × 2 píxeles: un triángulo que cubre 1 px cuesta lo mismo que uno de 4, y una malla llena de triángulos más pequeños que eso tira el sombreado. Pasa cuando una malla densa se ve pequeña, porque su LOD no entra lo bastante pronto o porque no tiene LODs. Además, en móvil (índices de 16 bits) una malla no puede pasar de 65.535 vértices GPU. Decidido:
- **Tamaño en píxeles:** a screen size `s`, un metro ocupa `s · H / d` píxeles (`d` es la diagonal del asset en el mundo, el diámetro de su esfera, y `H` es `lod.screen_height`). Un triángulo de área `A` cubre `A · (s · H / d)²` px². Se supone de frente, así que es la cota alta: inclinado cubre menos.
- **Dónde se mide cada malla:** en el screen size más pequeño al que se ve. El asset y cada LOD se miden donde entra el siguiente, con el screen size que sugiere `check_lod_error`. El último LOD, o un asset sin LODs, se mide en `lod.min_screen_size` (0,1 por defecto, unos 108 px de alto a 1080). Si el siguiente LOD está pasado de `lod.max_deviation` y no tiene screen size, se usa `lod.min_screen_size`.
- **Regla:** un triángulo de menos de `geometry.min_triangle_px` (4 px², un bloque de 2 × 2) es micro. Se avisa cuando son más de `geometry.max_micro_triangles` (el 10 %) de los triángulos de la malla. Se mide lo que se exporta. Seleccionar marca sus caras, solo sin modificadores (como `check_surface`).
- **Vértices GPU:** `geometry.max_gpu_vertices`, 0 (sin límite) por defecto y 65.535 en el preset `mobile`. Pasarse es un error, en `check_shading`, que ya cuenta los vértices GPU.

Criterios (cada uno es un test en `tests/check_micro_triangles.py`):

| # | Criterio |
|---|---|
| 1 | Una rejilla de 1 × 1 m de 100 × 100 quads, sin LODs, a `min_screen_size` 0,1: avisa (sus triángulos cubren 0,3 px²) con el % y el screen size. Una de 10 × 10 quads (29 px² cada uno) no avisa. |
| 2 | El asset se mide donde entra su LOD1: con un LOD1 que se desvía un 0,35 %, a 0,26, y el mensaje lo dice. Con un LOD1 exacto (vale a cualquier tamaño), a 1. |
| 3 | El último LOD se mide en `lod.min_screen_size`, y cambiarlo cambia el resultado: una malla que pasa a 0,5 avisa a 0,05. |
| 4 | Por debajo de `geometry.max_micro_triangles`, nada. Seleccionar marca las caras micro; con un modificador no hay selección. |
| 5 | `geometry.max_gpu_vertices` 0: nada. Con el preset `mobile`, una malla de más de 65.535 vértices GPU da error y una de menos no. |
| 6 | El check está en "Budget & LODs" (`check_steps`). Un asset de 1M de triángulos sin LODs tarda menos de 1 s (`tests/bench.py`). |

Fuera de alcance: un Fix (más LODs o un ratio más bajo es cosa de Generate LODs), y la forma de los triángulos (uno largo y fino también sombrea mal; eso ya lo mira `check_topology`).

Hecho, con los 6 criterios en `tests/check_micro_triangles.py` (22 tests tras la revisión; 18 controles negativos atrapados). 718 tests sin contar `check_scene`: pasan todos menos uno de tiempo en `check_regressions` (el solape de UVs con 1.500 astillas, 4,1-4,4 s con límite de 3 s). Falla igual sin estos cambios: la máquina iba más lenta ese rato (el bench también salió ~1,8 veces más lento), y por la mañana había pasado:
- **Código:** `check_micro_triangles`, `_measurable` y `_triangle_areas` en `checks/geometry.py`; `screen_size` y `shown_down_to` en `operations/lod.py`, compartidos con `check_lod_error`; el límite de vértices GPU en `check_shading`; `geometry.min_triangle_px`, `geometry.max_micro_triangles`, `geometry.max_gpu_vertices` y `lod.min_screen_size` en `config/default.json`, y `max_gpu_vertices: 65535` en `presets/mobile.json`.
- **Añadido al escribir los tests:** si el siguiente LOD está pasado de `lod.max_deviation`, la malla se mide en `lod.min_screen_size`, y el mensaje lo dice en vez de "where X takes over".
- **Lo que enseñaron los tests y los controles:**
  - Una rejilla plana sin UVs tiene un vértice GPU por vértice (todas sus caras comparten normal), no cuatro por quad: el fixture del límite móvil es de 260 × 260 quads.
  - "Se mide con la diagonal del asset, no la del LOD" no lo veía ningún fixture, porque todos los LODs medían lo mismo que su asset. Ahora hay uno con un vértice suelto a 10 m (el percentil 99 lo ignora) que hace la esfera del asset de 10 m.
- **Velocidad (`tests/bench.py`, la esfera con un `_LOD1` tan denso como ella):** antes de la revisión, 0,05 s con 16k triángulos, 0,64 s con 260k y 2,7 s con 1M, de los que ~1,7 s eran volver a medir el desvío de los LODs. Tras la revisión, el desvío solo se mide si alguna malla falla en `lod.min_screen_size` (ver abajo). Las áreas cuestan ~0,5 s por malla de 1M.
- **Arreglado y mejorado tras la revisión (`/ponytail-review` y `/code-review`):**
  1. Con `lod.export_target: "none"` (Godot, sin Engine) el export no escribe los LODs, así que el asset se ve solo y a cualquier tamaño. Ahora se mide en `lod.min_screen_size` y los LODs no se miden; el mensaje lo dice.
  2. Apagar `geometry.check_shading` apagaba también el límite de vértices GPU, que es duro. Ahora el límite sigue; solo se van el aviso de aristas y el INFO.
  3. El desvío de los LODs se medía otra vez en cada validación (~1,7 s por LOD de 1M). Como lo micro solo crece al encoger y nada se ve por debajo de `lod.min_screen_size`, ahora se miran primero las áreas allí, y el desvío solo se mide si alguna malla falla. Desaparece el atajo.
  4. Un LOD que entraba por debajo de `lod.min_screen_size` hacía medir la malla anterior más pequeña de lo que nunca se ve. Ahora se recorta a `min_screen_size`.
  5. Con LODs desordenados (LOD2 se desvía menos que LOD1), LOD2 entra antes y LOD1 no se ve nunca. `shown_down_to` lo sabe: cada malla se mide donde entra la primera de las siguientes, y una que no se ve no se mide. Igual con un LOD pasado del límite, que no entra nunca.
  6. Un asset sin vértices medía su LOD con la diagonal del LOD. Ahora siempre se usa la del asset.
  7. `_triangle_areas` y `_shape` comparten `world_diagonal` (antes una daba 0 y otra 1 sin vértices).
- **Sin medir:** cuántos assets reales avisan a 0,1 (`check_scene` y el stress). Si son demasiados, habrá que repensar el `min_screen_size` por defecto.

### Error de los LODs y screen size, criterios (2026-12-25, rama `feature/phase-4-lod-error` desde `feature/phase-4-geometry-checks`, sin ticket)

Hoy el error de un LOD solo se mide al generarlo (`_stray` en `operations/lod.py`), y solo para avisar si pasa de `lod.max_deviation`. Los LODs hechos a mano (`<asset>_LOD1`) no se miden nunca, y no hay forma de ver dónde se desvía un LOD ni desde qué tamaño en pantalla se puede usar. Decidido:
- **Medida:** la misma de Generate LODs. Es el percentil 99 de las distancias en los dos sentidos (vértices del original al LOD, para las abolladuras y lo que se pierde, y del LOD al original, para los picos), en % de la diagonal del original. Se mide sobre las mallas que se exportan, en metros del mundo. Hausdorff puro (el máximo) lo dispara un solo vértice; el percentil 99 no.
- **Screen size:** el de Unreal, el diámetro proyectado de la esfera que envuelve el objeto entre la altura de la pantalla (1 = la llena). Un error de `e` metros ocupa `e · s · H / d` píxeles, con `d` la diagonal y `H` la altura de la pantalla en píxeles. Así que el LOD se ve igual que el original (menos de 1 px de error) desde `s = d / (e · H)`, es decir, `100 / (% · H)`. `H` es `lod.screen_height`, 1080 por defecto. En Unity, el "screen relative transition height" usa la altura de la caja y no la esfera, así que el número es orientativo.
- **Dónde sale:** un check nuevo, `check_lod_error`, en el paso "Budget & LODs", sobre cada asset con LODs (generados o a mano). Da un INFO con el error y el screen size sugerido de cada LOD, y un aviso por LOD que pase de `lod.max_deviation`. Otro aviso si un LOD se desvía más que el siguiente: gasta más triángulos para verse peor.
- **Un LOD colocado al lado de su asset (decidido por el usuario):** se mide como se exporta, en el mundo, porque el export mantiene esa posición y en el motor el LOD saltaría allí al cambiar. El aviso dice a qué distancia está y que lo mueva encima. Se mira el origen y no la caja: un LOD al que le falta una parte también mueve su caja. El caso sale del stress (`RockManual_LOD1`, a 2,4 m).
- **Heatmap "LOD Error":** sobre un LOD, cada cara según lo lejos que está del original (desde su centro) o lo lejos que quedan los vértices del original que caen en ella (lo que se perdió). La mitad de la rampa es `lod.max_deviation`. En lo que no es un LOD, todo gris.

Criterios (cada uno es un test en `tests/check_lod_error.py`):

| # | Criterio |
|---|---|
| 1 | Una esfera con LODs generados: un INFO con el error de cada LOD en % y en mm y su screen size, que es `100 / (% · lod.screen_height)`. Con `screen_height` a 2160, el screen size se reduce a la mitad. |
| 2 | Un LOD hecho a mano (`Bump_LOD1`) al que le falta un bulto del original da aviso (abolladura, del original al LOD). Uno con un pico que no tiene el original también (del LOD al original). Uno bueno solo da el INFO. |
| 3 | Si LOD1 se desvía más que LOD2, aviso de orden. Igual o menos, nada. |
| 4 | Se mide lo que se exporta y en el mundo: un original con un modificador que lo cambia cuenta con él, y la escala del objeto cuenta. Un LOD sin caras se desvía el 100 % y avisa. Un LOD a 2,4 m de su asset: el aviso dice "sits 2.40 m from it" y que lo mueva; uno que solo cambia de forma no lo dice. |
| 5 | Heatmap "LOD Error" sobre el LOD del bulto perdido: las caras donde estaba el bulto salen rojas y las de lejos azules. Sobre el original, todo gris. |
| 6 | El check está en "Budget & LODs" (`check_steps`). Un asset sin LODs no da nada. Medir un LOD de un original de 1M de triángulos tarda menos de 3 s (`tests/bench.py`). |

Fuera de alcance: escribir los screen sizes en el FBX (el exportador FBX de Blender no escribe los umbrales del LodGroup; se ponen en el motor) y elegir el ratio de cada nivel según el error (eso va con el LOD que quita loops).

Hecho, con los 6 criterios en `tests/check_lod_error.py` (25 tests tras la revisión; 16 controles negativos atrapados). 696 tests sin contar `check_scene`, todos pasan:
- **Código:** `lod_strays`, `lod_face_strays` y `_exported_shape` en `operations/lod.py`, que reutilizan `_shape` y `_stray` de Generate LODs; `check_lod_error` en `checks/geometry.py`; la métrica `LOD_ERROR` en `operations/heatmap.py`; `lod.screen_height` en `config/default.json`.
- **Lo que enseñaron los tests y los controles:**
  - La primera versión decía "más de 1 px aunque llene la pantalla" cuando el screen size pasaba de 1, y es al revés: pasar de 1 quiere decir que ni llenando la pantalla se nota, así que vale a cualquier tamaño.
  - Una esfera de 32 × 16 tiene un LOD3 de 51 triángulos que de verdad se desvía un 1,4 %. Generate LODs ya avisaba de eso; el test usa una de 64 × 32.
  - El heatmap sobre la rejilla del bulto lo veían las dos direcciones a la vez, así que quitar cualquiera no fallaba. Ahora hay un fixture por dirección: un LOD de un solo quad que perdió la cúpula (solo lo ven los vértices del original) y un LOD con un pico sobre una placa de un quad (solo lo ven los centros del LOD).
  - El redondeo del aviso de orden (se compara como se muestra, con un decimal) tiene su test: un LOD1 a 1 mm y un LOD2 exacto no avisan.
- **Velocidad (`tests/bench.py`, con un `_LOD1` tan denso como el asset, el peor caso):** 0,09 s con 16k triángulos, 0,44 s con 260k y 1,6 s con 1M.
- **Arreglado tras la revisión (`/ponytail-review` y `/code-review`):**
  1. Un LOD hecho a mano con la malla inválida convertía el check del asset en una excepción (`BVHTree.FromPolygons: index 9999`). Ahora se salta, y el INFO dice que no se puede medir.
  2. Un LOD pasado de `lod.max_deviation` daba "from screen size 0.00", que parece un valor de verdad. Ahora dice que no hay screen size.
  3. El aviso de orden se sumaba al de un LOD ya roto o movido, con el consejo equivocado ("regenera"). Ahora solo sale si el LOD anterior está dentro del límite.
  4. En el heatmap, un pico en un vértice se veía a un tercio desde los centros de sus triángulos. Ahora también se miden las esquinas.
  5. El heatmap usaba los vértices muestreados del original (uno de cada 3 en 40k), y un detalle perdido entre muestras salía azul. Ahora lee todos. Tarda 3 s con 131k caras y 8,4 s con 524k (1M de triángulos): es un botón, no la validación.
  - Sin arreglar, para más adelante: el heatmap mide `lod.data` y no lo que se exporta (un LOD con Mirror sale rojo en la costura); "está al lado" compara orígenes y no la geometría (un LOD con otro pivote que además se desvía); un original sin caras pinta su LOD de azul en vez de gris; `lod_face_strays` repite parte de `_shape`. Sin medir: el coste en un asset de cientos de piezas con 3 LODs cada una (`check_scene`).
- **Stress:** `RockManual_LOD1` pasa a esperar `lod_error`. La escena no se ha regenerado ni el stress se ha vuelto a pasar.

### Checks de geometría, criterios (2026-12-24, rama `feature/phase-4-geometry-checks` desde `feature/phase-3-decomposition`, sin ticket)

Un check nuevo, `check_surface`, en el paso "Mesh integrity". Busca cuatro fallos que hoy no ve nadie: caras que se pisan (z-fighting), autointersecciones, T-junctions y piezas diminutas. Decidido:
- **Malla:** se mide la malla que se exporta, con modificadores, porque los huecos del stress test salen de ellos (ArrayOverlap, DisplaceUnapplied). Las distancias van en metros del mundo (con la escala del objeto). Seleccionar y el Fix solo se ofrecen si el objeto no tiene modificadores, porque los índices son los de la malla evaluada.
- **Z-fighting:** dos caras que se pisan, mirando al mismo lado. Las que miran a lados opuestos no cuentan, porque con backface culling nunca se ven a la vez, y así se hacen las hojas de doble cara.
- **Autointersección:** solo dentro de una misma pieza conectada. Dos piezas sueltas que se atraviesan (un tornillo metido en un panel) son kitbash normal.
- **T-junctions (decidido por el usuario tras ver el stress test):** solo cuentan si la superficie del vértice sigue a la cara de la arista (normales a menos de ~25°), y salen como INFO, no como aviso. En los modelos reales del stress había 1.776; sin las piezas apoyadas en ángulo quedan 1.050 (Camera_01 217, el dragón escaneado 487), y los modelos reales dejan muchas sin que se vea grieta.
- **Medida:** `geometry.weld_distance` (0,1 mm) para el z-fighting y las T-junctions; `geometry.min_piece_size` (1 mm de diagonal) para las piezas diminutas.

Cada criterio es un test en `tests/check_surface.py`.

| # | Criterio |
|---|---|
| 1 | Una copia de la cara de arriba de un cubo, 0,05 mm por encima, avisa de 2 caras que se pisan. A 1 mm no avisa (una decal). La misma copia girada (doble cara) no avisa. Una rejilla de caras coplanarias vecinas no avisa. |
| 2 | Un plano doblado que se cruza consigo mismo avisa de autointersección. Dos cubos sueltos que se atraviesan, en el mismo objeto, no avisan. Un cubo o una esfera limpios no avisan. |
| 3 | Un vértice apoyado en una arista ajena (dos quads a un lado, uno al otro, sin coser) da 1 T-junction, como INFO, y seleccionarlo marca ese vértice. No sale con la misma rejilla cosida, con el vértice a 1 mm de la arista, con un vértice de costura a 0,05 mm de la esquina (eso es Merge by Distance) ni con los quads de la derecha de pie a 90° (una pieza apoyada en otra). |
| 4 | Un fragmento de 0,5 mm junto a un cubo avisa de 1 pieza diminuta, y su Fix la borra y deja el cubo entero. Un tornillo de 1 cm no avisa. Un objeto que es entero una pieza diminuta no avisa (eso es de `check_size`). Cuenta la escala: un fragmento de 2 mm en un objeto a escala 0,1 avisa. |
| 5 | Con un Array que solapa tablones, avisa del z-fighting de la malla exportada, sin seleccionar ni Fix. Sin modificadores, el aviso selecciona las caras (o los vértices). |
| 6 | `geometry.check_surface: false` lo apaga. Está en el paso "Mesh integrity" (`check_steps`). Con 1M de triángulos tarda menos de 5 s (`tests/bench.py`). |

- **Fuera de alcance:** un Fix para el z-fighting, la autointersección o las T-junctions (cuál de las dos caras sobra, o cómo coser, lo decide el artista); comparar entre objetos distintos (dos piezas modulares que se pisan); las capas coincidentes de un Solidify con grosor 0, que miran a lados opuestos.

Hecho, con los 6 criterios en `tests/check_surface.py` (30 tests tras la revisión; 17 controles negativos atrapados). 671 tests sin contar `check_scene`, todos pasan:
- **Código:** `surface_faults` en `operations/cleanup.py` y `check_surface` en `checks/integrity.py`. Un solo BVH de la malla exportada sirve para el z-fighting (`find_nearest_range` desde el centro de cada triángulo) y para la autointersección (`overlap` consigo mismo). Las piezas salen del `_components` de `operations/uvs.py`.
- **Lo que enseñaron los controles:**
  - "Dentro de la cara, no en su borde" solo se nota con caras de menos de 0,1 mm (un escaneo denso), así que hay una rejilla de 0,1 mm.
  - `overlap` sí devuelve vecinos que se tocan por una esquina en mallas densas: una esfera de 260k triángulos daba 6 caras y una de 1M, 281. Por eso se descartan los pares con una esquina común (por posición).
- **Velocidad (`tests/bench.py`):** 0,12 s con 16k triángulos, 1,0 s con 260k y 4,2 s con 1M (medido con la suite corriendo a la vez). En el stress, el árbol de 2M de triángulos y 1,4M de aristas abiertas tarda 16 s, y la roca de 5M, 18 s.
- **Stress:** ArrayOverlap pasa a esperar `surface`. Las capas de un Solidify a 0 miran a lados opuestos y no cuentan, y el Displace de DisplaceUnapplied va por la normal de una rejilla plana, así que no se cruza. Se cambió `build_stress_scene.py`, pero la escena no se ha regenerado ni el stress se ha vuelto a pasar.
- **`check_scene`:** los mismos 5 fallos conocidos de siempre (tiempos de Auto Unwrap, Prep y Texel Density en la malla más grande). La validación completa pasa de 373 s a 414 s: `check_surface` cuesta un 11 %.
- **Arreglado tras la revisión (`/ponytail-review` y `/code-review`):**
  1. El z-fighting no se veía lejos del origen: el BVH guarda float32, unas µm de error a 100 m, más que la µm que pide el test. Ahora los vértices se centran en el objeto antes de construir los árboles (atajo anotado: un objeto de más de ~40 m pierde precisión en sus extremos). Test: la copia de la cara a 1 km.
  2. Un personaje posado daba autointersecciones que la malla en reposo no tiene: `_exported` evalúa ahora sin el Armature, como `check_modifiers`. `modifiers_off` pasa de `checks/geometry.py` a `core/mesh_utils.py` (si no, el import sería circular). Test: un hueso que dobla la malla a través de sí misma.
  3. El Fix no hace nada si se añadió un modificador después del check (los índices ya no serían los de `obj.data`).
  4. El Fix no peta si la malla se quedó sin caras (el `reduceat` fallaba antes de comprobarlo).
  - Sin arreglar, para más adelante: un pliegue que pasa por un vértice compartido no se ve (lo descarta el filtro de esquina común); `own` también cuenta modificadores ocultos o que no cambian la topología; las piezas se unen por índice, no por posición (un glTF sin Merge Vertices); `_components` debería vivir en `core/mesh_utils.py`; la variable `m` repetida en `_t_junctions`.
- **En modelos reales (sin tocar):** z-fighting en las incrustaciones de `board`, en tornillos y tarjetas de hierba que caen en el mismo sitio y en el dragón escaneado; autointersección en paneles de tela y cristal que se cruzan a 40-65° dentro de una pieza (`glass` 2.424 caras, `suit_fabric` 420).

### Descomposición convexa, criterios (2026-12-24, rama `feature/phase-3-decomposition` desde `feature/phase-3-mesh-analysis`, sin ticket)

Alcance elegido por el usuario:
- **Librería:** CoACD 1.0.14 (MIT). Se comprobó en el Python de Blender 5.2 (3.13): parte una L en 2 piezas convexas en 1,5 s. Tiene wheels abi3 para Windows x64, Linux x64 y macOS arm64. No las hay para macOS Intel ni Windows ARM.
- **Distribución:** las wheels van en la extensión (`wheels` en `blender_manifest.toml`), y Blender las instala con el addon. No se instala nada con pip en tiempo de ejecución, como pide extensions.blender.org. No se commitean: las descarga `tools/fetch_wheels.py`.
- **Ejecución:** en un proceso aparte, el Python de Blender con `-I`, porque CoACD no necesita `bpy`. Esc lo mata. Un cuelgue o un crash de CoACD no tumban la sesión del artista.

Cada criterio es un test en `tests/check_decompose.py`.

| # | Criterio |
|---|---|
| 1 | Decompose sobre una L, con el perfil Unreal: crea varias `UCX_<asset>_NN` (2 o más), cada una convexa, con el transform del asset y con rol de colisión del asset. Juntas ocupan menos volumen que el casco convexo de toda la L (sigue la forma). |
| 2 | Cada pieza respeta `collision.max_hull_verts`, y no hay más de `collision.max_hulls` piezas (8 por defecto). `collision.decompose_threshold` (concavidad, 0,05 por defecto) llega a CoACD: con un umbral alto, la L sale en una sola pieza. |
| 3 | Las piezas siguen a las colisiones que ya había: con una `UCX_X_01` hecha antes, empiezan en `_02`. |
| 4 | Se rechaza, sin crear nada, con un perfil cuya plantilla de casco no tiene índice (Godot: `-convcolonly` es una sola pieza), sin motor elegido, sin assets seleccionados y con un LOD o una colisión seleccionados. |
| 5 | Sin CoACD instalado se rechaza con el motivo (falta la wheel), y el resto del addon sigue funcionando. |
| 6 | Si el proceso de CoACD falla o sale sin resultado, ese asset se salta con el motivo, sin crear nada. Los demás assets seleccionados siguen. |

- **Casos límite:** se usa la malla que se exporta, con modificadores. Una malla plana recibe el mismo grosor mínimo que en Generate Collision.
- **Fuera de alcance:**
  - Edit Mode, es decir, descomponer solo las caras seleccionadas.
  - Reemplazar las colisiones de antes, igual que con Generate Collision: para probar otro umbral, Ctrl+Z o se borran.
  - Un tope de tiempo: para eso está Esc.

Hecho, con los 6 criterios en `tests/check_decompose.py` (17 tests; 9 controles negativos atrapados). 641 tests sin contar `check_scene`:
- **Código:**
  - `decompose_steps` está en `operations/collision.py`. Lanza `decompose_worker.py` con `sys.executable -I` y le pasa la carpeta donde Blender instaló CoACD, que encuentra con `importlib.util.find_spec`: con `-I` no se lee `PYTHONPATH`.
  - Cada pieza pasa por el mismo `_thickened` → `_capped_hull` → `_hull` → `_place` que el casco de Generate Collision, así que el nombre, el tope de vértices y el transform salen igual.
  - El operador (`operators/collision.py`) usa el mixin `Steps`, pero con su propio bucle, porque un asset que falla no puede parar a los demás.
  - Lo que depende del perfil o de la instalación (motor, nombre con `{n`, CoACD) lo comprueba `decompose_site` una vez en `_begin`: con 5 assets en Godot, el motivo sale una vez y no cinco.
  - El worker corre con `-X utf8`: Blender lee en UTF-8 y el worker escribía en cp1252, así que un error con una ruta con acentos salía ilegible.
- **Wheels:** las tres están en `blender_manifest.toml`, encima de `[permissions]` (puestas debajo, el TOML las lee como un permiso). `extension validate` y `extension build` pasan, y el zip pesa 7,7 MB. No hizo falta declarar `platforms`.
- **De extremo a extremo:** el zip construido se instaló en un perfil aislado (`BLENDER_USER_RESOURCES`), y Blender instaló la wheel en `extensions/.local/lib/python3.13/site-packages`. Decompose la encontró allí y partió la L en 2 piezas.
- **Tests:** el test descomprime la wheel de Windows en `tests/_out/coacd_site`, y sin ella sale con SKIP. Para el control de Esc, un worker lento escribe su PID, y `tasklist` comprueba que ya no existe. Antes, el test comprueba que `tasklist` ve el proceso de Blender, así que un `tasklist` que no responde no pasa por "muerto".
- **Con interfaz:** el botón se dibuja junto a Generate Collision, en el paso 1 y en la vista de todo a la vez. Set Pivot pasa a su propia fila.
- **Cómo retomar:** antes de los tests o del build, `python tools/fetch_wheels.py`.
- **Revisión, sin arreglar:** `_work` copia `Steps._each` solo para atrapar errores; `_triangles` y `_points` leen dos veces la malla evaluada; las wheels se bajan sin comprobar su sha256; repetir Decompose añade un segundo juego de cascos en vez de reemplazar el primero.

### Botón de Mesh Analysis (2026-12-24, rama `feature/phase-3-mesh-analysis` desde `feature/phase-3-modular`, sin ticket)

Sin decisiones abiertas: un desplegable con los cinco análisis de Blender (Thickness, Intersect, Distortion, Sharp, Overhang) y Off. Como el overlay solo se dibuja en Edit Mode, el botón mete ahí las mallas seleccionadas. Se usan los umbrales de Blender, sin claves nuevas en el perfil.

| # | Criterio |
|---|---|
| 1 | En Object Mode, con mallas seleccionadas (aunque la activa sea un Empty), todas pasan a Edit Mode, con el análisis elegido y el overlay encendido en cada vista 3D. |
| 2 | En Edit Mode solo cambia el análisis. Off apaga el overlay y vuelve a Object Mode, donde funcionan Check Step y Approve. |
| 3 | Sin mallas seleccionadas se rechaza, y se sigue en Object Mode. |

Hecho:
- **Código:** `ASSET_VALIDATOR_OT_mesh_analysis` está en `operators/heatmap.py`, junto a los heatmaps, y reutiliza `_view3d_spaces`, que ahora devuelve una lista vacía cuando no hay pantalla (sin interfaz). En el panel sale en el paso 2 (Mesh integrity, que no tenía herramientas) y en la vista de todo a la vez, debajo de Heatmap.
- **Tests:** los criterios 1 a 3 están en `tests/check_mesh_analysis.py` (7 tests; 5 controles negativos atrapados). 624 tests sin contar `check_scene`.
- **Con interfaz:** el overlay se ve sin `-b`, con un script que se cierra solo y capturas de pantalla. Thickness enciende `show_statvis` y pinta de amarillo una losa de 2 cm, y Off lo apaga. El desplegable se dibuja en el paso 2 y en la vista de todo a la vez. La pestaña del sidebar no se puede cambiar desde Python (`active_panel_category` es de solo lectura), así que para la captura el script registró el panel en la pestaña Item.
- **Revisión:** ponytail y code-review. Se arreglaron 3 hallazgos, cada uno con su test y su control negativo atrapado:
  - Entraba en Edit Mode sin `repair_invalid`. Con una malla inválida, Blender se cuelga al entrar, y se pierde el trabajo sin guardar.
  - Off dejaba el paso 2 en Edit Mode, con Check Step y Approve desactivados. Ahora vuelve a Object Mode.
  - Una malla enlazada, o un Armature en Pose Mode, sacaban un traceback de Python. Ahora sale un error con el motivo.
- **Sin arreglar:**
  - Se enciende `show_overlays`, porque sin él no se ve el análisis.
  - Los highs y las colisiones seleccionados también entran en Edit Mode, igual que con los heatmaps.
  - El filtro de mallas seleccionadas está repetido en `heatmap.py` y `topology.py`.
- **`check_scene`:** los mismos 5 fallos de siempre. La validación tardó 430 s porque coincidió con la revisión; el cambio no toca la validación.

### Modulares y pivote, criterios (2026-12-24, rama `feature/phase-3-modular` desde `feature/phase-3-prefixes`, sin ticket)

Alcance elegido por el usuario: las piezas modulares se eligen con un regex sobre el nombre (`modular.pattern`, vacío = apagado, como `tiling_materials`). Sus lados tienen que ser múltiplos del grid (`modular.grid`, 1 m por defecto), salvo los finos (menos de medio paso). La herramienta de pivote es un desplegable: centro de la base o esquina mínima, y deja el asset en el origen del mundo. Cada criterio es un test en `tests/check_modular.py`.

| # | Criterio |
|---|---|
| 1 | Sin `modular.pattern`, o con un asset cuyo nombre no encaja, no hay avisos de grid. |
| 2 | Una pieza de 4 × 0,2 × 3 m con grid de 1 m no avisa: los 20 cm son un lado fino. Una de 3,98 × 0,2 × 3 avisa del eje X y de cuánto se pasa o le falta. Dentro de la tolerancia (`modular.tolerance`, 1 mm) no avisa. Se mide la malla que se exporta (con modificadores) y la escala del objeto. |
| 3 | Una arista abierta (con una sola cara) que no está sobre una cara de la caja, en un eje juzgado, avisa: por ahí la pieza no encaja con la vecina. Un plano de pared de una cara (abierto por su contorno) no avisa. Sin modificadores, el aviso abre Edit Mode con esas aristas seleccionadas. |
| 4 | Set Pivot > Base Center: el origen pasa al centro de la cara inferior de la caja y el asset queda en el origen del mundo. La geometría se mueve con él, sin deformarse. Corner: igual, con la esquina mínima (−X −Y −Z). |
| 5 | Sus colisiones, LODs y highs le siguen y siguen encajando con él: los que compartían su transform quedan también con location 0. Los hijos (sockets) siguen en el mismo sitio respecto a su geometría. |
| 6 | Se rechaza, sin tocar nada, una malla compartida por varios objetos, una enlazada (no editable) o un LOD o una colisión seleccionados. |

- **Casos límite:** una pieza en la que todos los lados son finos no se juzga. Un plano de pared con un hueco de puerta avisa, porque el hueco es una arista abierta dentro de la pieza.
- **Fuera de alcance:** redondear el pivote al grid, y los modificadores que dependen del origen (Mirror): moverlo mueve su plano, igual que con Set Origin de Blender.

Hecho, con los 6 criterios en `tests/check_modular.py` (24 tests; 18 controles negativos atrapados). 617 tests sin contar `check_scene`:
- **Código:**
  - `check_modular` va en `checks/geometry.py`, junto a `check_size`, y en el paso "Object setup". Lee la malla evaluada por la escala del objeto.
  - Una arista abierta "está sobre la caja" si sus dos vértices están en la misma cara de la caja de un eje juzgado. Así, el eje fino de un plano de pared (que mide 0) no cuenta como cara, y el hueco de una puerta sí avisa.
  - Set Pivot está en `operations/pivot.py` y `operators/pivot.py`, y en el panel sale como desplegable junto a Generate Collision, en el paso 1 y en la vista de todo a la vez.
  - Mueve los datos de la malla y no usa `bpy.ops`. Los hijos conservan su sitio porque se corrige su `matrix_parent_inverse`. Las colisiones, LODs y highs que compartían el transform del asset reciben el mismo cambio, así que también quedan con location 0. Los que tienen su propio origen se mueven con la geometría.
  - La pista de `check_pivot` manda ahora a Set Pivot.
- **Config:** `modular` en `default.json`, con `pattern` vacío (apagado), `grid` 1 m y `tolerance` 1 mm. Ningún motor lo cambia: el paso del kit es cosa del proyecto (`asset_validator.json`).
- **Controles:** el único mutante que no se notaba al principio era el de los seguidores con su propio origen, porque ningún fixture lo tenía. Ahora hay un `_high` con otro origen.
- **Stress y showroom:** no se ejecutaron. El perfil del stress no tiene `modular.pattern`, así que el check no se ejecuta, y Set Pivot no está entre sus herramientas.
- **`check_scene`:** sigue con los mismos 5 fallos de rendimiento y de UVs en mallas enormes, igual que el código de `feature/phase-3-prefixes` (comprobado en un worktree). Con ese código, la validación completa tarda 373 s, y con este, 361 s. En la vuelta con todos los tests, además, el heatmap UV_STRETCH pasó del límite (11,5 s): era ruido, y solo pasa.
- **Sin comprobar con interfaz:** el desplegable del panel.
- **Revisión:** ponytail y code-review. Se arreglaron 6 hallazgos, cada uno con su test y su control negativo atrapado:
  - Una pieza emparentada a otro asset (las piezas del Makarov) iba al origen del mundo y desmontaba el asset. Ahora solo va al origen una raíz; a un hijo solo se le mueve el origen. Además, con raíz e hijo seleccionados, el `matrix_world` del hijo quedaba sin actualizar después de la raíz, así que `set_pivot` actualiza primero el view layer.
  - Las shape keys no se movían con la malla (`Mesh.transform` sin `shape_keys=True`), y el asset saltaba lo mismo que el pivote. Se comprobó con una sonda: la malla evaluada sale de los key blocks, y Edit Mode devuelve las coordenadas viejas. El primer test no lo veía porque su fixture tenía la esquina en el origen local, así que el pivote no se movía nada.
  - Un asset animado volvía a su location antigua mientras la malla se quedaba desplazada. Ahora se rechaza con `_fixable` de `checks/transforms.py`, que sustituye las dos comprobaciones a mano (malla compartida y enlazada).
  - Las colisiones de un LOD (`UCX_X_LOD1_01`) no seguían a su LOD.
  - `check_modular` no tenía en cuenta la escala del padre: ahora usa `matrix_world.to_scale()`.
  - Un LOD generado en otra escena se movía con el asset: ahora solo cuentan los de la escena activa (`lods_of` busca en todo el fichero).
- **Sin arreglar:**
  - Un `modular.pattern` inválido da un error por asset en vez de uno al cargar la config. Pasa lo mismo con `tiling_materials` y `trim_sheets`: si se arregla, mejor los tres juntos.
  - Un seguidor se mueve dos veces si se seleccionan `Chair` y `Chair_low` a la vez y los dos cuentan como asset. Solo pasa con un nombre mal puesto.

### Prefijos y presupuesto de materiales, criterios (2026-12-23, rama `feature/phase-3-prefixes` desde `feature/phase-3-collisions`, sin ticket)

Alcance elegido por el usuario: el número de materiales por asset contra un presupuesto, y los prefijos de nombre por motor. Son `SM_`/`SK_` en el asset, `M_`/`MI_` en sus materiales y `T_` en sus texturas, con un sufijo que encaja con lo que alimenta cada imagen. Cada criterio es un test en `tests/check_prefixes.py`.

| # | Criterio |
|---|---|
| 1 | Con el perfil Unreal, un asset sin `SM_` avisa y su Fix lo renombra a `SM_<nombre>`. Sus colisiones, sus LODs hechos a mano y sus highs le siguen, igual que en el Fix de nombre. |
| 2 | Un asset que deforma un Armature (modificador, o padre con tipo ARMATURE) pide `SK_`; una malla solo emparentada al esqueleto, sin deformar, es `SM_`. Un `SK_` estático pasa a `SM_` con el Fix, sin acumular prefijos. Los LODs y las colisiones no se juzgan: llevan el nombre de su asset. |
| 3 | Un material sin `M_` ni `MI_` avisa, y su Fix le pone `M_`. Un material compartido por dos objetos se renombra una sola vez. |
| 4 | Una textura cuyo nombre de archivo (o de imagen, si no tiene archivo) no empieza por `T_` avisa. El sufijo tiene que encajar con lo que alimenta: `_N` si es un Normal Map, `_D`/`_BC`/`_E` si es color, `_ORM`/`_R`/`_M`/`_AO`/`_H`/`_O` si es otro dato. La marca UDIM (`.1001`, `.<UDIM>`) no cuenta. No hay Fix, porque el nombre está en el archivo. |
| 5 | Con los perfiles Unity, Godot y por defecto (sin `naming.prefixes`) no hay avisos de prefijo. |
| 6 | Un asset que usa más materiales distintos que `materials.max_materials` avisa: cada uno es un draw call. Dos slots con el mismo material cuentan uno, y un slot sin caras no cuenta. El perfil por defecto pone 4, `mobile` 2 y `cinematic` 8. |

- **Casos límite:**
  - Si la imagen llega a tipos distintos de entrada, o a un node group, el sufijo no se juzga, igual que el espacio de color.
  - Una imagen con el sufijo bien pero sin `T_` avisa solo del prefijo.
- **Fuera de alcance:** renombrar archivos de textura en disco. `MI_` en Blender solo se acepta, no se pide: las instancias de material se crean en Unreal.

Hecho, con los 6 criterios en `tests/check_prefixes.py` (12 tests; 14 controles negativos atrapados). 593 tests:
- **Código:**
  - El prefijo del asset va en `check_naming`, solo para el rol asset. Su Fix reutiliza `_rename_object`, así que colisiones, LODs hechos a mano y highs le siguen.
  - El presupuesto, `M_` y `T_` van en `check_materials`. `_image_use` distingue ahora `normal` (llega a un Normal Map) de los otros datos; para el espacio de color sigue contando como dato.
  - `SK_` sale de `obj.find_armature()`.
- **Perfiles:** los nombres están en el perfil Unreal, que sigue la guía de estilo de Epic. Unity y Godot no tienen convención oficial, así que no los piden.
- **Stress:** 64 de 64 casos como se esperaba.
  - El fixture UDIM se llama ahora `T_PropUDIM_D`: sin sufijo, el caso, que prohíbe `materials`, daba un falso positivo, y la regla tenía razón.
  - En la escena entera hay 524 avisos de prefijo (cada asset sin `SM_`, cientos de ellos instancias) y uno de presupuesto, en Materials64 (9 materiales).
  - Showroom: OK.
- **Controles:** el de "una vez por objeto" no se notaba, porque ningún objeto tenía el mismo material en dos slots, así que el fixture tiene ahora uno así. El de la marca UDIM solo se veía por casualidad en otro test, así que el test de "sin avisos" exige ahora exactamente los dos avisos esperados.
- **Revisión:** ponytail sin recortes. Code-review, sin bugs. Un riesgo se cubre con un test: en Fix All, el Fix de patrón calcula su nombre al validar, y si corriera después del de prefijo lo quitaría. El prefijo se lee al aplicar el Fix, y un test de Fix All sobre `crate box.001` acaba en `SM_Crate_box_001`; con el nombre leído al validar, el control acaba en `SM_crate box.001`. Un Fix de material que ya no hace nada devuelve None: un clic suelto informa "Fix applied", y Fix All no lo cuenta.
### Generar colisiones, criterios (2026-12-23, rama `feature/phase-3-collisions` desde `feature/phase-3-textures`, sin ticket)

Alcance elegido por el usuario: las cuatro formas (casco convexo, caja, cápsula, esfera). Se generan desde un asset en Object Mode o desde las caras seleccionadas en Edit Mode. El casco tiene un tope de vértices, `collision.max_hull_verts`, 32 por defecto. Cada criterio es un test en `tests/check_collisions.py`.

| # | Criterio |
|---|---|
| 1 | Object Mode, perfil Unreal, Hull sobre un asset: crea `UCX_<asset>_01`. Es convexo, contiene todos los vértices de la malla que se exporta (con modificadores), tiene la misma matrix_world que el asset y su rol es colisión del asset. |
| 2 | Un segundo clic crea `_02`. En Godot, cuya plantilla no lleva índice, se reemplaza la malla de la colisión que ya hay, sin crear otra. |
| 3 | Un casco con más vértices que `max_hull_verts` (una esfera de 2.000) se queda en el tope, sigue conteniendo todos los vértices y sigue siendo convexo. |
| 4 | Box: 8 vértices, alineada con los ejes locales del asset, ajustada a sus vértices. Se llama `UBX_` en Unreal, `UCX_` en Unity y `-convcolonly` en Godot. |
| 5 | Capsule y Sphere contienen todos los vértices. El eje de la cápsula es el eje local más largo. Un perfil sin plantilla para esa forma (Unity, Godot) la rechaza con el motivo y no crea nada. |
| 6 | Edit Mode: la colisión sale solo de los vértices de las caras seleccionadas, y se vuelve a Edit Mode con la misma selección. |
| 7 | Se rechaza, sin crear nada, sin motor elegido (el perfil no nombra colisiones), sin assets o sin caras seleccionadas. Un LOD o una colisión seleccionados no generan colisión. |
| 8 | En cada motor, el nombre que sale de cada plantilla se lee con su `roles.collision` y devuelve el asset como dueño. |

- **Plantillas:** cada motor las pone en `collision.names` (`{owner}`, `{n:02d}`); el perfil por defecto no tiene, porque no tiene `roles.collision`.
- **Formas:**
  - El casco sale de `bmesh.ops.convex_hull`. Si pasa del tope, se eligen los vértices más alejados entre sí (farthest point sampling) y su casco se escala desde el centro hasta contener todos los puntos. Así sigue siendo convexo y encierra la malla, aunque queda algo más holgado.
  - Caja y cápsula van alineadas con los ejes locales del asset. Según lo que se sabe del importador de Unreal (sin verificar en motor), lee la cápsula por la caja alineada a los ejes de sus vértices, así que una girada no se leería bien. Para una pieza en diagonal está el casco.
- **Casos límite:** una malla sin caras o un asset con transform sin aplicar no lo impide: la colisión copia la matrix_world y el check de transforms avisa del asset.
- **Fuera de alcance:** la descomposición convexa automática (CoACD, V-HACD) y la caja de volumen mínimo girada.

Hecho, con los 8 criterios en `tests/check_collisions.py` (16 tests; 15 controles negativos atrapados). 581 tests:
- **Código:** `operations/collision.py` hace que cada forma sea el casco convexo de una nube de puntos (las esquinas de la caja, los anillos de la esfera, los de la cápsula con sus dos ecuadores), así que hay un solo camino para crear la malla. El operador está en `operators/collision.py`, y en el panel sale como desplegable (`operator_menu_enum`) en el paso 1 y en la vista de todo a la vez.
- **Medido, el tope del casco:** con 32 vértices, empujar hacia fuera de forma uniforme dejaba el casco de un tablón de 4 × 0,5 × 0,2 en 1,70 veces el volumen del casco completo. Haciendo el muestreo y el empuje en el marco blanqueado (PCA) de la nube, queda en 1,19 veces (1,17 girado), y la esfera sigue igual (1,18). Una nube de ruido queda algo más holgada (de 1,64 a 1,89). Lo fija un test con un tronco fino (menos de 1,35).
- **Controles:**
  - El tramo más corto de la cápsula no se notaba en un cilindro, cuyos bordes planos necesitan el tramo entero. Lo distingue un elipsoide: sus tapas acaban justo en las puntas de la malla.
  - Quitar el segundo ecuador no cambia lo que lee el motor, porque las cotas ya las da el primero, pero la cápsula se ve torcida en el viewport. Lo atrapa un test de simetría.
- **Runtime:** con la interfaz abierta, capturas del panel en el paso 1 y en la vista de todo a la vez; el desplegable se dibuja en los dos. Showroom: OK.
- **Sin verificar en motor:** que Unreal lea UCP y USP por las cotas de sus vértices (ver "Pendiente de verificar en motor").
- **Revisión:** ponytail, `_points` lee los vértices de las caras con un set (una línea menos). En code-review se comprobaron tres casos con sondas:
  - Un asset plano (una baldosa) daba un casco y una caja sin volumen, que el motor no puede convertir en forma convexa. Ahora una nube plana recibe 1 cm de grosor.
  - Con varios assets seleccionados, uno sin vértices cancelaba el operador. Según el orden, dejaba la colisión del primero sin paso de undo. Ahora se salta y se avisa.
  - Refutado: con nombres largos no hay bucle infinito. El límite es de 255 caracteres, y solo un asset de más de 250 pierde el índice de su colisión.
### Texturas, criterios (2026-12-23, rama `feature/phase-3-textures` desde `feature/phase-2-trim-sheets`, sin ticket)

Alcance elegido por el usuario: potencia de 2, resolución máxima por perfil y espacio de color. Van dentro de `check_materials`, sobre las imágenes de sus nodos Image Texture. Cada criterio es un test en `tests/check_textures.py`.

| # | Criterio |
|---|---|
| 1 | Una imagen con un lado que no es potencia de 2 avisa con su nombre y su tamaño. Una de 2048×1024 no avisa. |
| 2 | Una imagen con un lado mayor que `materials.max_texture_size` avisa; una igual no. El perfil por defecto pone 4096, `mobile` 2048 y `cinematic` 8192. |
| 3 | Una imagen en sRGB cuyo Color llega a una entrada de datos avisa, y su Fix la pasa a Non-Color. Son entradas de datos el Color de un Normal Map, el Height de un Bump y una entrada de valor o vector de un shader, también a través de Separate Color o Math. |
| 4 | Una imagen Non-Color cuyo Color llega a una entrada de color de un shader (Base Color, Emission Color) avisa, y su Fix la pasa a sRGB. |
| 5 | Una imagen que llega a los dos tipos de entrada, o a un node group, no se juzga por su espacio de color. |
| 6 | Cada imagen avisa una vez por objeto, aunque la usen varios slots o nodos. |

- **Casos límite:**
  - Una imagen sin píxeles (archivo que falta, tamaño 0) no se mide: ya avisa el check de archivo.
  - La salida Alpha no cuenta, porque Blender siempre la lee lineal.
  - El tipo de entrada se decide por el tipo del socket (RGBA es color, VALUE y VECTOR son datos), sin listas de nombres.
- **Fuera de alcance:** los nombres `T_*_N/_D/_ORM` van con el punto de prefijos. Tampoco se redimensionan imágenes: no hay Fix de tamaño.

Hecho, con los 6 criterios en `tests/check_textures.py` (10 tests; 9 controles negativos atrapados). 565 tests:
- **Código:** `_image_use` en `checks/materials.py` recorre los enlaces desde la salida Color y devuelve los tipos de entrada a los que llega. Se juzga una vez por imagen y objeto, con la unión de todos sus nodos.
- **Controles que fallaron primero:** cuatro controles MISSED señalaban código de más, no tests flojos:
  - Una lista de nodos de datos (Normal Map) sobraba: el recorrido atraviesa el Normal Map y llega al socket Normal del BSDF, que es VECTOR.
  - Un color que entra en un socket de shader Blender lo lee como emisión, así que cuenta como color.
  - La regla de "los dos tipos" estaba escrita dos veces. El fixture del node group no llegaba a ninguna entrada de datos, así que no distinguía saltarse la imagen de juzgarla; ahora llega también a Metallic.
- **Stress:** no se pasó. Sus imágenes son de 64 px, potencia de 2, sRGB hacia Base Color, o archivos que faltan (tamaño 0, no se miden). Showroom: OK.
- **Revisión:** en ponytail, `kinds == {"data"}` sustituye la variable `kind`. En code-review, el mensaje decía "read as sRGB" para cualquier espacio que no fuera de datos (por ejemplo Linear); ahora nombra el espacio de color que tiene. Ninguna advertencia sale dos veces por el check de modificadores, porque el mensaje es igual en la malla evaluada y `seen` lo filtra. Queda sin tocar: un enlace silenciado (`is_muted`) cuenta como si llevara datos. 9 controles negativos atrapados de nuevo, 565 tests.
### Trim sheets, criterios (2026-12-23, rama `feature/phase-2-trim-sheets` desde `bugfix/lod-deform-warnings`, sin ticket)

Elegido por el usuario: las franjas en el JSON del perfil, una herramienta manual por selección y un aviso de islas sobre un borde. Una trim sheet es una textura partida en franjas horizontales que se repiten en U. Cada criterio es un test en `check_uvs.py`.

| # | Criterio |
|---|---|
| 1 | `uv.trim_sheets` en el perfil: regex sobre el nombre del material → lista de franjas `[v0, v1]` en 0-1. Por defecto `{}`. Gana la primera regex que encaja. |
| 2 | **Map to Trim** (Edit Mode, caras seleccionadas del objeto activo, franja N, contadas en el orden de la lista): desenvuelve la selección, endereza las islas de solo quads y deja cada isla con su lado largo en U. La escala es uniforme, de modo que el alto de la isla llena la franja, y la isla queda en `[v0, v1]` empezando en U = 0 (puede pasar de 1: se repite). |
| 3 | Las UVs de las caras sin seleccionar no cambian. Se vuelve a Edit Mode con la misma selección. |
| 4 | Sin tocar nada, CANCELLED con un mensaje si: no hay caras seleccionadas, las caras usan varios materiales o uno sin franjas, o la franja no existe. |
| 5 | Un material con franjas cuenta como tiling aunque su nombre no encaje en `tiling_materials`: no se juzgan densidad, stretch, 0-1 ni huecos. |
| 6 | `check_uv_layout`: WARNING con Show si una isla de un material con franjas no cabe en V dentro de una franja (se pasa a la de al lado o sale de todas). Tolerancia de medio píxel, y V se desplaza por baldosas enteras. |

- **Casos límite:** una isla más alta que ancha tras desenvolver se gira 90°. Una isla de una sola cara no se endereza. Una isla sin alto en V (colapsada) cabe en cualquier franja.
- **Corrección a la opción elegida:** decía "a lo largo de U mantiene la densidad del objeto". Con una escala distinta en U y en V la isla se estira en cuanto el alto de la franja no encaja, así que la escala es uniforme y U queda proporcional.
- **Fuera de alcance:** franjas verticales, el reparto automático por ancho, varios objetos en Edit Mode a la vez (solo el activo), margen interior en la franja y leer las franjas de la imagen.
Hecho, con los 6 criterios en `check_uvs.py` (11 tests; 10 controles negativos atrapados). 555 tests:
- **Map to Trim** (`operations/uvs.py`, `map_to_trim`), sobre lo que ya había:
  - `_unwrap` desenvuelve solo las caras elegidas, y `_straighten_quads` endereza ahora solo las islas que se le dicen (`only`).
  - La caja mínima de cada isla sale de `mathutils.geometry.box_fit_2d`, nativo. Un giro de un cuarto pone el lado largo en U, sin espejo.
- **Sonda:** con la cara activa tal como la deja el desenvuelto, un trapecio leve, Follow Active Quads la copia por toda la tira y los raíles se abren en abanico (0,6947–0,7 en una franja de 0,5–0,7). Antes de enderezar, la primera cara de cada isla se convierte en un rectángulo con las proporciones de sus aristas en 3D y su área en UV. Con las proporciones de su UV, la relación salía 8,064 en vez de 8.
- **Fixture:** las dos caras sin seleccionar tenían primero UVs afines, y Follow Active Quads deja así una rejilla afín. Quitar el filtro `only` no se notaba (control MISSED dos veces) hasta mover una esquina lejana.
- **Check:** va dentro de `check_uv_layout`, con su Show. Un material con franjas cuenta como tiling en `_island_kinds`. Las islas de un material con franjas se buscan con numpy, de modo que el bucle solo recorre islas, no caras.
- Stress: WallTrim, PropUDIM, GrassCards y CharacterMirroredUV, como se esperaba (`trim_sheets` vacío no cambia nada). Showroom: OK.
- **Revisión:** ponytail sin recortes. En code-review, una UV NaN en una isla de trim hacía que `math.floor` lanzara una excepción en `_off_strip` y paraba `check_uv_layout` (comprobado con un test, que falló sin el arreglo). Ahora cuenta como fuera de su franja. 555 tests.

### LODs estáticos de assets que se deforman (2026-12-23, rama `bugfix/lod-deform-warnings` desde `bugfix/transform-fix`, sin ticket)

Elegido por el usuario: avisar en los dos sitios; mantener el Armature en los LODs sigue en la fase 5. Cada punto tiene un test en `check_validation.py` que falla sin él (5 controles negativos atrapados). 544 tests:

- **Generate LODs** dice también cuándo pierde el Armature ("its LODs are baked in the current pose, without it"), como ya hacía con las shape keys.
- **`check_lod_deform`** (solo assets, paso "Budget & LODs"): WARNING en el asset si se deforma con un Armature (con objeto) o tiene shape keys (más que la Basis sola), y alguno de sus LODs no, con los nombres de esos LODs. Va en el asset porque los LODs solo se validan seleccionados o al exportar. Un LOD hecho a mano con su Armature no avisa. Se puede aceptar.
- Stress: ShapeKeys y SkinnedArm, como se esperaba, y el aviso sale en los dos después de generar los LODs (su `gap` dice ahora que se avisa). Showroom: OK.
- Revisión: ponytail sin recortes (compartir `_skinned`/`_morphs` con Generate LODs salía igual de largo). Code-review sin hallazgos nuevos. Visto sin arreglar: Generate LODs dice "has shape keys" también con la Basis sola, que el check sí ignora (ya pasaba antes), y no se detecta un Armature que deforma por `parent_type='ARMATURE'` sin modificador (lo antiguo; Blender crea el modificador desde 2.8).

### Fix de transforms (2026-12-23, rama `bugfix/transform-fix` desde `bugfix/stress-last-gaps`, sin ticket)

Decidido con el usuario: Fix solo en las raíces (sin padre), para rotación y escala a la vez; la location sigue sin Fix (el pivote ya la guía). Cada punto tiene un test en `check_validation.py` que falla sin él (9 controles negativos atrapados). 541 tests:

- Usa el Apply nativo (`transform_apply` con `temp_override`): deja los hijos en su sitio, gira las caras tras una escala negativa y escala las medidas de los modificadores. No hay Fix si el objeto está animado (la animación volvería a poner la transformación) o si comparte la malla (Apply la rechaza).
- **Hijos** (sonda): para quedarse en su sitio, Apply les pasa la rotación y la escala de la raíz. Decidido con el usuario: a un hijo sin rotación propia, que compartía los ejes de la raíz, se le aplica también la heredada; uno rotado la conserva (es el pivote de una pieza móvil, y sus ejes en el mundo no cambian; con una raíz espejada, el espejo horneado les da la vuelta) y solo se le aplica la escala. Su error de rotación sigue sin Fix, con una pista que lo explica.
- **LODs**: son copias de la transformación de su asset, y sin aplicar bloqueaban el export después del Fix (stress: NegativeScale y Pipe100m). El Fix los aplica con el asset.
- **Normales custom** (sonda): con escala negativa, Apply las reinterpreta en el espacio de las esquinas giradas (0 de 24 bien). Se guardan en el espacio del mundo y se vuelven a escribir por cara y vértice. `normals_split_custom_set` no normaliza: con la escala 0,034 de un FBX, un 0,6 volvía como 0,707.
- Stress: NegativeScale, Pipe100m, WeaponBody y Crate como se esperaba, y los tres primeros exportan después de Fix All. Showroom: OK.
- Revisión (cada punto confirmado con una sonda antes de tocar el código):
  - Ponytail, un shrink: el recorrido de los hijos usa `children_recursive`, que da cada padre antes que sus hijos (leído en su código y medido con nombres desordenados). Además, se calcula una vez en vez de llamar a `obj.children` en cada nodo, que cuesta O(objetos) por llamada. Test nuevo: un nieto sin rotación, que falla si el orden se invierte.
  - Code-review, 2 hallazgos arreglados: Apply lanza `RuntimeError` en un objeto enlazado de otra librería, y Fix All solo captura `ReferenceError`, así que un solo enlazado paraba Fix All entero. Ahora no hay Fix si el objeto o su malla no son editables. Un driver de rotación deja `action` vacío, así que el Fix se ofrecía y el driver volvía a girar la malla ya horneada. Ahora también cuentan los drivers y las pistas NLA. Visto sin problema: Apply funciona con objetos ocultos y en colecciones excluidas.
  - 12 controles negativos atrapados.

### Últimos huecos del stress test (2026-12-23, rama `bugfix/stress-last-gaps` desde `bugfix/stress-small-gaps`, sin ticket)

Alcance elegido por el usuario: los cuatro checks con regla clara. Decidido también: los LODs hechos a mano se tratan como LODs, y el pivote avisa cuando está más lejos de la caja que el lado mayor del objeto. Quedan fuera la autointersección y el z-fighting (fase 4), los avisos de shape keys y Armature en los LODs, y la rotación sin Fix (por decidir).

- **Mirror sin Merge** (`_open_mirrors` en `check_modifiers`): WARNING si un Mirror tiene Merge apagado y vértices en su plano (a `merge_threshold`), que son los que se duplican. Fix: enciende Merge. No es un check genérico de vértices coincidentes: las importaciones partidas por normales y las tarjetas de doble cara los tienen a propósito. Atajo marcado: lee `obj.data`, no la malla de los modificadores anteriores al Mirror, y se salta un Mirror con objeto espejo.
- **UCX cóncavo** (`check_collisions`): WARNING si una colisión cerrada deja vacío más del 1 % de su casco convexo (`bmesh.ops.convex_hull`). Una abierta no tiene volumen y no se juzga. Sin Fix: hacerla convexa es lo que ya hace Unreal; la pista dice partirla en piezas convexas.
- **Pivote lejos** (`check_pivot`, solo assets, paso "Object setup"): WARNING si el origen está más lejos de la caja que el lado mayor. Un pivote en la base o en una esquina no avisa. El fixture FarFromOrigin nunca tuvo la geometría a 10 km: `Mesh.transform()` con una tupla de filas la lee por columnas, el 10000 cae en la fila de perspectiva y no mueve nada (sonda: con `Matrix.Translation` los vértices y la caja sí se mueven). Lo destapó el stress (missed pivot); el primer test usaba la misma tupla, y lo achaqué a una caja sin actualizar hasta que la sonda miró los vértices. Era el único uso de esa forma en el repo.
- **LODs hechos a mano** (`core/roles.py`): un mesh `<asset>_LOD<n>` con ese asset en la escena es su LOD `n` (`hand_made_lod`, `lod_source`, `lod_level`, `lods_of`). Se valida como LOD, se exporta en el fichero del asset (grupo de Unreal, `_LOD0..n` de Unity), y las herramientas de UV no lo tocan. Generate LODs se salta un asset con LODs a mano y lo dice, en vez de borrarlos (antes, `lods_of` solo daba los generados y se borraban todos), y su informe no los cuenta como generados. Coste: `lods_of` miraba solo una propiedad; con la regex en cada objeto era 4 veces más lento (940 piezas: 0,8 s contra 0,2 s por pasada). Con la comparación del nombre delante, 0,43 s contra 0,29 s.
- Cada test nuevo falla sin su arreglo (7 mutaciones, todas cazadas). La del salto de Generate LODs hacía que el test leyera un objeto borrado y tumbaba el fichero entero; ahora compara por puntero y falla limpio.
- Stress: MirrorOpenSeam espera `modifiers`, FarFromOrigin `pivot` y Crate `collisions` además de `transforms`. Dos fixtures estaban mal y el stress lo destapó (missed): el UCX "cóncavo" de Crate bajaba la arista superior, un tejado inclinado que sigue siendo convexo (ahora tiene una esquina hundida), y la geometría de FarFromOrigin no se había movido (ver arriba). RockManual no espera nada: el runner apaga `check_location` y no ve ficheros; su agrupación en el export la prueba `check_validation`.
- 527 tests. Stress completo (64 casos, 2.683 s): 61 como se esperaba y los 3 fixtures de arriba; arreglados, esos casos y MirrorOpenSeam salen como se esperaba. Fuera de sus casos, los checks nuevos no avisan en ningún otro (solo el Mirror, también en la escena entera). Showroom: OK.
- Revisión: ponytail, un shrink (`lod_level`), aplicado. Code-review, 5 hallazgos arreglados: un UCX con una cara invertida daba volumen negativo (ahora se recalculan normales antes de medir); el Fix de nombres dejaba atrás los LOD hechos a mano (ahora los renombra con su asset); el Fix de polycount se saltaba los LOD hechos a mano (solo salta los generados); un `X_LOD1` de otra escena contaba como LOD de la escena activa (solo cuenta en la misma escena); la pista del pivote mandaba a un bucle (ahora Origin to Geometry y Alt+G). Cada uno con su test y control negativo atrapado; la pista es solo texto. 530 tests; los casos de stress tocados y el showroom, como se esperaba.

### Huecos pequeños del stress test (2026-12-23, rama `bugfix/stress-small-gaps` desde `bugfix/stress-gaps`, sin ticket)

Alcance elegido por el usuario: los cinco checks sencillos. Pivote lejos de la geometría, UCX cóncavo y LODs hechos a mano quedan para después (piden diseño: qué es "lejos", tolerancia de convexidad, nombres que cambian el export).

- **NaN**: ya salía. `Mesh.validate` cuenta un vértice NaN como malla inválida, así que el gate `mesh_data` lo cogía, con un mensaje que culpaba a "a stale selection, duplicate faces...". Ahora nombra los vértices NaN, y la pista dice que el Fix los deja en 0. Un check de vértices en `check_degenerate_faces` no llegaría a correr nunca (el gate salta la malla antes). Un `inf` no se puede poner desde la API: Blender lo recorta a FLT_MAX (sonda). Las comparaciones de transforms se escriben como `not abs(v) <= umbral`, para que una location, rotación o escala NaN cuente como sin aplicar.
- **UV sin área**: WARNING en `check_uvs` si todas las UVs de UV0 están en un mismo punto (nunca desplegado, o todo el objeto muestrea un téxel). No es ERROR, porque una muestra de paleta escalada a 0 es legítima. Una UV NaN deja el rango en NaN y no avisa aquí.
- **Slots sin caras**: WARNING en `check_materials` con los nombres (hasta 5). Un índice de material pasado del último slot cuenta para el último, como lo dibuja Blender, y una malla sin caras no se juzga. Sin Fix: `material_slot_remove_unused` devuelve FINISHED en segundo plano sin quitar nada (sonda), así que la pista da el menú.
- **Tamaño absurdo**: `check_size` (solo assets, paso "Object setup"), WARNING si el lado mayor está fuera de `geometry.min_size` (0,01 m) o `geometry.max_size` (1000 m). El tamaño se redondea a 6 cifras antes de comparar: en float32, Terrain1km mide 1000,00006 m y avisaba (stress); con 3 cifras, 1001 m ya no avisaba (test). Terrain1km pasa a `forbid` size. Unas dimensiones NaN (escala NaN) se dejan a transforms.
- **Socket sin padre**: los empties de socket entran en el conjunto de validación (`get_validation_objects`), con su rol, así que los checks de mallas no los ven. `check_sockets` (paso "Object setup") avisa del que no cuelga de una malla asset: sin padre, o con un Empty de padre (`role()` llama asset a cualquier Empty que no sea socket). Solo los sockets seleccionados, como el resto del conjunto.
- Cada test nuevo falla sin su arreglo: 9 mutaciones de una línea, todas cazadas y con los bytes restaurados. La primera tanda no valió: `run.ps1` lanzado desde un `subprocess` de Python leía un `_out` a medias (Blender moría al salir esa PowerShell); se repitió desde PowerShell.
- Stress: Screw1mm espera `size`, UVAllZero `uvs`, NaNVertex `mesh_data`, la lámpara selecciona también `SOCKET_Orphan` y espera `sockets`. Materials64 conserva su hueco del presupuesto de draw calls.
- Stress completo (64 casos, 2.780 s, `--timeout 1800`): todo como se esperaba. Fuera de sus fixtures, los checks nuevos avisan, con razón, en Bolts3000 (sus conos nunca tuvieron UVs: todas en 0,0) y en BooleanPanel y BooleanUnapplied (el Boolean añade el slot del cortador y ninguna cara lo usa). Rock5M salió por timeout en Fix All (1.698 s; validar, 560 s) mientras corría la suite a la vez; los checks nuevos cuestan 1,5 s (UVs) + 0,5-0,9 s (materiales) + 1 ms (tamaño) en una malla de 5,2M caras, así que no lo explican. Showroom: OK.
- 517 tests (`check_validation` 94). La primera pasada de la suite falló un test de tiempo de `check_regressions` (4,46 s) mientras corría el stress; repetido solo, pasa.
- **Revisión** (`/ponytail-review` sin recortes; `/code-review` con 5 hallazgos: 3 arreglados con un test que falla sin el arreglo, 1 refutado con una sonda, 1 aceptado como límite):
  - Export no pasaba los sockets por su validación (solo las mallas de cada asset), y sus resultados borraban el aviso de Validate. El gate valida ahora también los sockets seleccionados. El CLI tenía el mismo filtro de solo mallas: los tres sitios usan ahora `engine.validated`.
  - Los slots sin caras se contaban en `obj.data`: el material del borde de un Solidify (`material_offset_rim`) o uno que asigna Geometry Nodes salían como sin usar, y quitarlos rompería el export (sonda: la malla base usa el índice 0; la evaluada, 0 y 1). Ahora se cuentan en la malla evaluada.
  - Refutado: aplicar una location NaN (la pista del error de transforms) no escribe NaN en los vértices; Blender deja los vértices igual y la location en 0 (sonda).
  - Límite aceptado: con `use_selection`, un socket huérfano que no está seleccionado queda fuera del conjunto, como cualquier otro objeto, y no avisa (en modo escena sí). Dicho en el README y en el hueco de la lámpara del stress.
  - Tras los arreglos: 520 tests; los 12 casos del stress que tocan modificadores, Booleans, slots y la lámpara, como se esperaba; showroom OK.

### Huecos del stress test: la malla que se exporta (2026-12-22, rama `bugfix/stress-gaps` desde `bugfix/stress-noise`, sin ticket)

Alcance elegido por el usuario: el hueco raíz (los checks leen `obj.data` y el export escribe la malla evaluada) y los cortadores de Boolean. Los checks pequeños (NaN, UV sin área, socket sin padre, slots sin caras, tamaño absurdo, pivote lejos) quedan para después.

- **Sonda previa** (StressTest.blend, cada check sobre `obj.data` y sobre un objeto temporal con la malla evaluada): la malla evaluada destapa las caras degeneradas de SolidifyZero, el slot vacío y las UVs colapsadas del Boolean, los quads alabeados del Displace y el slot vacío del scatter. MirrorOpenSeam no da nada ni evaluado: ningún check busca vértices duplicados. Con Bevel, CrateGolden daría ngons y polos de Prep, y con Armature el brazo posado sale con caras hacia dentro.
- **`check_modifiers`** (`checks/modifiers.py`, en el paso "Mesh integrity"): para un objeto con modificadores, hornea la malla evaluada en un objeto temporal (sin enlazar a la escena) y le pasa los checks que leen `obj.data` (degeneradas, normales, manifold, materiales, topología, planitud, UVs, layout, lightmap). Solo informa de lo que `obj.data` no da ya, comparando sin nombre ni números: un Array que repite tres veces un aviso no añade nada. Cada resultado conserva su gravedad, nombra los modificadores y no tiene Fix ni selección (trabajan sobre `obj.data`). Bevel, Triangulate y Weighted Normal (los de Prep y el bake) y Armature (el FBX escribe la malla en reposo con la piel) se apagan al evaluar, y un objeto que solo tiene esos se salta. `_exported_ngons` y el check comparten `modifiers_off`.
- **Rol `cutter`** (`core/roles.py`): el objeto de un Boolean, o uno de su colección, no se valida, no se exporta como asset y las herramientas no lo tocan. Atajo marcado: solo se busca en los objetos mostrados como Wire/Bounds u ocultos en render (como los deja Bool Tool), para que `role()` siga siendo lineal; un cortador sólido y visible cuenta como asset. Blender no cuenta un operando de Boolean como usuario del objeto (sonda: `users` sigue en 1), así que hay que recorrer los modificadores.
- Cada test nuevo falla sin su arreglo (comprobado, también quitando la comparación sin números, el Bevel y el Armature de los que se apagan).
- **Coste**: sin modificadores (o solo los de Prep), el check no evalúa nada. Con modificadores, lo que costaría validar la malla aplicada: GrassScatter (481k triángulos) 13 s por validación, SubDUnapplied 0,7 s, Displace 0,2 s.
- 502 tests (506 tras la revisión). Stress completo (64 casos, 2.873 s): todo como se esperaba. `check_modifiers` suma 25,6 s en toda la pasada (whole scene 12,8 s, GrassScatter 12 s, SubD 0,8 s); el resto de la diferencia con los 2.375 s de la vez anterior no está en este check. Avisan BooleanUnapplied, SolidifyZero, DisplaceUnapplied, GrassScatter y la escena entera; ni CrateGolden ni el brazo con Armature.
- **Revisión** (`/ponytail-review` sin recortes; `/code-review` con 6 hallazgos, todos arreglados; los tres que dependían de Blender se comprobaron antes con una sonda, y cada test nuevo falla sin su arreglo):
  - La comparación sin números escondía lo que el modificador añade a un tipo que `obj.data` ya tiene (1 cara degenerada en la malla, muchas tras un Solidify de 0; un slot 1 vacío junto a un slot 0 vacío). Ahora compara gravedad y números, y solo los ignora si la pila solo repite la malla (Array, Mirror).
  - Coste cuadrático (sonda: 50 objetos con Mirror 0,17 s, 200 objetos 2,02 s): cada copia horneada era un ID nuevo, y cada uno reconstruye el grafo. Y un material enlazado al objeto no pasaba a la copia (sonda: "slot 0 is empty", un ERROR falso que bloquea el export). Ahora los checks leen el objeto evaluado, cuya malla es la que se exporta y cuyos slots y nombre son los del objeto, con los modificadores excluidos apagados mientras se lee: 0,10 s y 0,38 s.
  - El FBX escribía los modificadores con su ajuste de render (sonda: `use_mesh_modifiers_render` vale True por defecto) y todos los checks que evalúan leen el viewport. El export pasa `use_mesh_modifiers_render=False` (configurable), como ya hacía glTF.
  - `is_cutter` contaba Booleans apagados y objetos de otras escenas: ahora solo Booleans activos de la escena.
  - El README decía que las herramientas no tocan un cortador; Clean Topology, Retopologize y los heatmaps sí (como con los high). Corregido el texto.
  - No arreglado: el check vuelve a correr sobre `obj.data` los checks que la validación ya pasó, para comparar (coste lineal; reutilizarlos pediría pasar resultados entre checks).
- **Test inestable, no de esta rama:** "LODs of many parts scale with the parts" falló una vez con 8,3× y otra con 12,6× (límite 8×). A/B contra HEAD, 2 vueltas: HEAD 21,9× y 6,9×, la rama 6,8× y 6,7×. Los 200 trozos van de 4,4 a 14,3 s según la vuelta.
- **Siguen abiertos:** los vértices duplicados del Mirror sin Merge, la autointersección (Displace, Array) y el z-fighting (Solidify 0, que sí sale por su borde degenerado).

### Ruido del stress test (2026-12-22, rama `bugfix/stress-noise` desde `bugfix/stress-tools`, sin ticket)

Decidido con el usuario, uno por uno. Cada cambio tiene un test que falla sin él (comprobado). 493 tests:

- **Nombres de importación** (939 errores en el Gipsy, sin Fix): `check_naming` ofrece un Fix que sanea el nombre (primera letra en mayúscula; `.001`, espacios y guiones pasan a `_`) solo si el resultado cumple el patrón, y sigue siendo ERROR. Si el nombre ya está cogido, añade `_2`, `_3`... Las colisiones (`UCX_...`) y los high (`..._high`) del objeto se renombran con él, y el mesh toma el nombre del objeto en la misma pasada. Un nombre que el saneado no arregla (`Cañón_Ñandú_ü`: solo cambia separadores, no quita letras) sigue sin Fix.
- **Texel density** (avisaba en el 100 % de los assets reales): el WARNING compara cada isla con la densidad del propio objeto (mediana por área), no con el objetivo del perfil. Un objeto uniforme pero lejos del objetivo lo dice en el INFO ("target 512: 50% under it, Set Texel Density sets it"). Terrain1km (2 px/m uniforme) pasa de `expect` a solo INFO. El showroom cambia CrateTinyTexels por CrateUnevenTexels.
- **UVs apiladas a propósito**: `uv_overlap(..., stacked_ok=True)` (solo en `check_uvs`; el lightmap sigue estricto) quita, antes de la prueba de solape, cada cara cuyas esquinas UV son las de otra cara anterior, con cualquier orden o sentido (`stacked_copies`). Sirve para tarjetas apiladas y para un espejo soldado en el centro, que es una sola isla doblada sobre sí misma; por eso se compara por caras y no por islas (la primera versión, por islas, no eximía CharacterMirroredUV). Un solape parcial sigue avisando. El INFO de `uv_layout` cuenta las caras apiladas, y las islas hechas solo de copias no avisan de huecos (antes, 4 tarjetas apiladas avisaban de "closer than 8 px"). GrassCards y CharacterMirroredUV pasan de `artist_ok` a `forbid`, y la hoja de doble cara reparada deja de avisar de solape. El fixture de CharacterMirroredUV no tenía vértices en el plano del espejo (6 cortes), así que sus caras centrales se doblaban sobre sí mismas, un solape real; con 7 cortes tiene la fila de vértices que deja un Mirror (sonda: 288 de 384 caras son copias, y no queda más solape). En el showroom, BoxOverlappingUVs tenía las 6 caras en el mismo cuadrado (ahora exento): sus caras se desplazan un poco cada una.
  - Coste (hash por cara sin orden, con prueba exacta solo de las caras que comparten hash), contra HEAD, 2 vueltas: 100k caras apiladas, `check_uvs` de 0,45 a 0,23 s y `check_uv_layout` de 8,6-9,1 a 1,0 s; 100k islas sueltas, igual (0,42-0,49 s en los dos); esfera de 1M, `check_uvs` de 3,7-3,9 a 4,1 s (~10 %, dentro del ruido del total: 16,2-17,2 s en los dos).
- **Revisión** (`/ponytail-review` sin recortes; `/code-review` con 2 hallazgos, arreglados con un test que falla sin el arreglo):
  - La mediana del objeto contaba las islas tiling: un edificio con un 90 % de paredes tiling a 200 px/m avisaba de su puerta única a 512. `median_density` deja fuera ahora las islas que el check no juzga (tiling y color sólido).
  - La exención apagaba UV > Reset (las 6 caras de un cubo en el mismo cuadrado). **Decidido con el usuario:** una copia está exenta solo si está en otra pieza suelta en 3D (tarjetas, la hoja de doble cara reparada) o en la misma isla UV que la original (un espejo soldado, doblado). La misma pieza en otra isla es Reset UVs y avisa. Límite: dos mitades de espejo separadas por una costura en el centro también avisan. Piezas e islas solo se calculan si hay alguna copia exacta (el hash deja ~20 colisiones en la esfera de 1M, y calcularlas siempre la subía de 0,33 a 2,6 s).
- **Visto, sin arreglar:** TreeJoined sigue avisando porque las tarjetas de hojas caen sobre las UVs del tronco, con otro material (otra textura). Un solape entre materiales distintos no es un problema en motor; el check no mira materiales.
- ~~**Pendiente de decidir:** la rotación de importación sin Fix.~~ Decidido y hecho el 2026-12-23 (ver "Fix de transforms").

### Cuelgues del stress test arreglados (2026-11-08, rama `bugfix/stress-hangs` desde `bugfix/run2-findings`, sin ticket)

Cada arreglo tiene un test que falla sin él (comprobado) y se repitió el caso real del stress. 456 tests. `check_scene` sigue con los mismos 5 fallos de antes (comprobado en un worktree con el código anterior), y su validación completa pasa de 308 s a 292 s.

- **Solape de UVs** (`_any_triangles_overlap`):
  - La rejilla se dimensiona por el triángulo típico (mediana), no por √T. 8.000 tarjetas apiladas: de 46 s a 0,01 s.
  - Los triángulos que cubren más de 64 celdas salen de la rejilla y se prueban contra lo que toca su caja, por lotes (`_big_overlap`). 2.000 diagonales sobre 60k triángulos: de 65,6 s a 0,73 s. El lightmap del árbol pedía 23 GiB.
  - A cambio, 1.500 tiras finas sin solape tardan 2,2 s (antes 0,27 s).
- **`fix_degenerate_faces`**: un solo `weld_verts`, con cada cara fusionada consigo misma como antes. 3.000 caras en 90k vértices: de 123 s a 0,2 s. Dragón: Fix All en 66 s.
- **Make SubD High**: no crea el high si el low tiene caras de más de 64 lados (`_MAX_SUBD_SIDES`), y la línea lo dice. El Subdivision de Blender tarda 1,9 s con 200 lados y 24 s con 400. Atajo: lee las caras del low, no las que creen sus modificadores.
- **Generate LODs** con muchas piezas:
  - El decimado se hace en una escena temporal (`_AssetValidator_LOD`, se borra al acabar).
  - Las normales custom se quitan como atributo; el operador, que cuesta por objeto del fichero, solo queda para 4.2 (atajo marcado).
  - Todas las fuentes se evalúan con un solo depsgraph antes de crear nada, y los LODs se enlazan al final.
  - Causa medida: cada ID nuevo o borrado hace que el siguiente `evaluated_depsgraph_get()` reconstruya el grafo de toda la escena.
  - 200 piezas: de 59,7 s a 3,1 s; 400: de 240 s a 6,4 s. Gipsy: de más de 25 min a 391 s. Police: 179 s.
- **`check_shading`**: `to_mesh()` en vez de un datablock por objeto, por la misma causa. 400 objetos: de 4,33 s a 0,07 s.
- **Validate modal**: barra de estado y Esc (conserva los resultados anteriores).
  - `validation_steps` es un generador que corre cada check objeto a objeto y da una línea cada 0,1 s; `run_validation` lo recorre entero.
  - `check_transforms` se registra con `whole_set=True` porque compara padres e hijos.
  - La escena entera del stress (14,9M tris, 1.471 mallas) ya termina: unos 8 min de checks, `check_uv_layout` 200 s. Antes no acababa en 25 min.
- **Revisión (`/ponytail-review` + `/code-review`), arreglado:**
  - Celdas cuadradas en la rejilla de UVs: en una tira fina (trim sheet) todos los triángulos caían en todas las filas. 60k triángulos: de 75 s a 3,5 s.
  - `_big_overlap` hace lotes según el tamaño de la malla (con 5M triángulos eran 1,3 GB por lote).
  - LODs: la escena temporal usa el frame del artista, y tras un error se borran las bases que no se usaron.
  - Validate: si el generador falla, sale el error real, no un `AttributeError`.
- **Revisión, no arreglado (anotado):**
  - Un error en LODs deja sin LODs a las fuentes siguientes (atajo marcado).
  - La pasada de mallas inválidas corre antes del primer yield: no hay progreso ni Esc durante ella.
  - Un check que falla por config da un error por objeto.
  - `transfer_normals` evalúa la fuente una vez por nivel.
  - `lods_of` recorre todo `bpy.data.objects` por fuente.
- **Queda abierto:** Retopologize sobre 940 objetos sueltos (Gipsy) sigue pasando de 25 min, con el mismo patrón (`bake_mesh` y objetos en la escena por pieza). Y lo demás del informe: herramientas que rompen, ruido y huecos.

### Siguiente paso (para retomar, 2026-11-03)

1. ~~`/ponytail-review` y `/code-review` del bake helper y de `--jobs`.~~ Hecho el 2026-11-03 (ver arriba). Lo arreglado en esa revisión y el solape de UVs se revisaron el 2026-11-04 sin hallazgos nuevos (el reparto de `--jobs` con más jobs que ficheros, `check_bake_pairs` frente a `highs_of` con `low_suffix` vacío, la recursión de `_halves`), y se commitearon.
2. ~~Arreglar `check_uvs` en `suit_zipper`.~~ Arreglado el 2026-11-03 con una reproducción sintética (ver "Solape de UVs con islas lejanas"). Falta, en el equipo con `Addon_Test.blend`: medir `check_uvs` en `suit_zipper_suit_zipper_Cube.001` (eran 131 s), volver a medir la validación completa de la escena (309 s, con el Blender del usuario cerrado) y actualizar la **Línea base**. Si sigue pasando del límite lineal, lo siguiente es `check_uv_layout` (48 s en esa malla).
3. ~~Decidir qué hacer con Auto Unwrap/Prep en mallas enormes.~~ Decidido el 2026-11-04: modal con Esc (ver "Auto Unwrap y Prep modales"). `check_scene.py` sigue fallando NFR-1 con mallas enormes, porque el modal no las acelera. Queda decidir si `check_scene` debe probar las herramientas en la malla más grande o en una de tamaño "de juego".
4. Que el usuario pruebe Bake Normals y Export Bake Pairs con interfaz (zip reconstruido el 2026-11-03), con un par high/low de verdad y UV0 sin solapes.
5. ~~Problemas conocidos de Hard Surface Prep, citados en el mensaje del commit `f82c897`.~~ Comprobados y arreglados el 2026-11-04 (ver "Bugs conocidos de Prep").
6. El resto de la fase 2: ~~el crease para SubD (crear el `_high` desde el low)~~ (hecho el 2026-11-05, ver "Tercera parte") y las trim sheets.
7. Los abiertos del run 2 (ver "Pruebas con BlenderSuitTest_01, run 2"): ~~el 1, el 2 y el 3~~ arreglados el 2026-11-05; el 4 queda como límite conocido. Quedan los menores: avisar del tamaño del high de Make SubD High (falta decidir el umbral) y ~~decidir si Fix All debe aplicar rotación y escala~~ (hecho el 2026-12-23, ver "Fix de transforms"). También los triángulos UV anchos que deja el decimado de los LODs.

### Plan completo

- [x] **Hard Surface Prep** en un clic, encadenando operadores nativos:
  1. Smooth by Angle.
  2. Marcar sharp por ángulo (con `object.shade_smooth_by_angle`, que hace 1 y 2 a la vez; `mesh.set_sharpness_by_angle` es de Edit Mode).
  3. Seams en las aristas sharp y en los bordes de material.
  4. Unwrap y pack (`uv.pack_islands` con `shape_method="CONCAVE"`).
  5. Texel density.
  6. Modificador Weighted Normal con Keep Sharp.
- [x] Support loops: [x] bevel en las aristas sharp con N segmentos para mid-poly (sin `harden_normals`: el Weighted Normal lo cubre); [x] crease para SubD (Make SubD High, tercera parte).
- [x] Check de mid-poly: si el perfil lo pide, tiene que haber Weighted Normal.
- [x] **Bake helper** (segunda parte, arriba):
  - Empareja `_high` y `_low` por nombre y mide el cage (`cage_extrusion`) y la distancia de rayo a partir de las mallas.
  - Hornea con `object.bake` (`use_selected_to_active`, `cage_extrusion`, `normal_g`): `NEG_Y` en Unreal (DirectX), `POS_Y` en Unity y Godot (OpenGL).
  - Exporta pares con nombres compatibles con Substance Painter y Marmoset.
- [x] Trim sheets: mapear caras a las franjas de una hoja (Map to Trim y el aviso de islas fuera de su franja, ver "Trim sheets, criterios").

## Fase 3: entornos, colisiones y texturas

- [x] Modulares: medidas múltiplo del grid y bordes abiertos sobre el grid (`check_modular`). Herramienta de pivote, con base centrada o esquina (Set Pivot).
- [x] Aviso de tamaño absurdo (lado mayor de menos de 1 cm o más de 1 km), que delata unidades o escala mal (`check_size`).
- [x] Generar colisiones:
  - [x] UCX con casco convexo nativo (`bmesh.ops.convex_hull`), con tope de vértices (Generate Collision).
  - [x] Cajas, cápsulas y esferas ajustadas (UBX, UCP, USP), alineadas con los ejes locales.
  - [x] Descomposición convexa con CoACD (MIT), con las wheels dentro de la extensión (Decompose).
- [x] Check de UCX convexo: Unreal rehace el casco convexo de cada UCX, así que uno cóncavo colisiona mal (`check_collisions`).
- [x] Texturas:
  - [x] Potencia de 2 y resolución máxima según la plataforma (`materials.max_texture_size`).
  - [x] Non-Color en normal, ORM y roughness, y sRGB en Base Color y Emission, con Fix.
  - [x] Nombres `T_*_N/_D/_ORM`, con el sufijo según lo que alimenta (perfil Unreal).
- [x] Materiales: número de materiales (cada uno es un draw call) contra un presupuesto (`materials.max_materials`), y slots sin caras.
- [x] Prefijos de nombre según el motor (`SM_`, `SK_`, `T_`, `M_`, `MI_`), en `naming.prefixes` del perfil Unreal.
- [x] Botón para activar el Mesh Analysis nativo (grosor, intersecciones, distorsión) en vez de reimplementarlo.

## Fase 4: topología y LOD avanzados

- [x] ~~**LOD quitando loops enteros**~~: descartado tras un prototipo (se desvía de 2 a 25 veces más que el collapse al mismo número de triángulos y no llega al objetivo con polos). En su lugar, LODs en quads: el collapse y luego unir sus triángulos en quads planos (`lod.quads`; ver "LODs en quads, criterios").
- [x] Error de cada LOD respecto al original (percentil 99 de la distancia en los dos sentidos, con BVH), con heatmap y screen size sugerido, desde el que el error es menor de 1 px (`check_lod_error`; ver "Error de los LODs y screen size, criterios").
- [x] T-junctions (vértice apoyado en una arista que no es suya), caras duplicadas o coplanares (z-fighting), autointersecciones, piezas sueltas diminutas (`check_surface`; ver "Checks de geometría, criterios").
- [x] Micro-triángulos: la GPU sombrea en bloques de 2×2 píxeles. Más de 65.535 vértices GPU por malla en móvil (`check_micro_triangles` y `geometry.max_gpu_vertices`; ver "Micro-triángulos y límite de vértices GPU, criterios").
- [x] **Set Flow**: ajustar loops a la curvatura, como hace EdgeFlow. EdgeFlow es GPL, así que se reimplementa en vez de copiarlo (ver "Set Flow, criterios").
- [x] Remeshers externos opcionales: Instant Meshes (BSD-3), como opción *Remesher* de Retopologize con el ejecutable en Preferences (ver "Instant Meshes en Retopologize, criterios"). QuadWild Bi-MDF descartado: es GPL-3.

## Fase 5: personajes y orgánico

- [x] Influencias por vértice (4 u 8), vértices sin peso y grupos de vértices que no deforman (`check_skin_weights`; ver "Pesos de skinning, criterios"). Los pesos sin normalizar no se avisan: Blender y los motores ya los normalizan.
- [x] LODs que mantengan el Armature: en reposo, con los pesos interpolados y recortados a `skinning.max_influences`, y las articulaciones protegidas (ver "LODs que mantienen el Armature, criterios").
- [x] Flujo de escultura a retopo con los remeshers de la fase 4: el retopo de un `X_high` es su low `X`, y *Target Triangles* con el ratio limitado al presupuesto (ver "De escultura a retopo, criterios"). Voxel Remesh previo, un botón que lo encadene todo y Multires, descartados por el usuario.

## Fase 6: comercial

- [x] Vídeo de demo para el portfolio, regenerable por código (`demo/record_demo.py`; ver "Vídeo de demo").
- [x] Documentación y licencias: GPL-3.0-or-later, avisos de terceros y una guía para artistas (`docs/USER_GUIDE.md`; ver "Licencias y documentación, criterios").
- [x] Pulir la UI: los avisos, las pistas y la descripción del paso se parten en líneas en vez de cortarse (ver "Textos del panel que se parten, criterios"). Herramientas en subpaneles, cabeceras con recuento y botones de herramientas cortados, descartados por ahora.
- [x] Pasar los heatmaps a un overlay GPU (`draw_handler_add`) que no toque la malla (ver "Heatmaps como overlay GPU, criterios").
- [ ] Publicar en Superhive y/o extensions.blender.org.

## Lo que no se hace

- Ni empaquetador de UVs ni remesher propios: el pack nativo (CONCAVE, con rotación) y QuadriFlow bastan; lo externo va como opcional.
- No reimplementar Mesh Analysis.

## Pendiente de verificar en motor

En la máquina de desarrollo no hay Unreal ni Unity. Se ha comprobado la estructura del FBX/GLB exportado, pero no cómo lo importa cada motor.

- [ ] **Unreal**: con "Import Mesh LODs", ¿el Empty `LodGroup` se importa como un único Static Mesh con LOD0…n? ¿Se reconocen `UCX_<nombre>_LOD0_NN` y `SOCKET_`? La regla de que el UCX se llame como el LOD0 sale del código del importador y de ejemplos de la comunidad.
- [ ] **Unreal**: ejes y escala (`axis_forward`/`axis_up` de `default.json`) y la advertencia de smoothing groups (el perfil usa `mesh_smooth_type: FACE`).
- [ ] **LODs con Armature**: ¿Unreal importa el `LodGroup` de un asset con esqueleto como un Skeletal Mesh con sus LODs, y Unity el `_LOD0…n` skinned como LOD Group de Skinned Mesh Renderers? ¿Siguen al esqueleto sin saltos entre niveles?
- [ ] **Unity**: ¿un FBX con `_LOD0…n` crea el LOD Group? ¿La receta del perfil (`-Z`/`Y`, `FBX_SCALE_ALL`, `bake_space_transform`) importa con rotación 0 y escala 1?
- [ ] **Godot**: ¿el .glb importa `-colonly` como StaticBody3D y genera los LODs solo?
- [ ] **Unreal**: ¿lee UCP (cápsula) y USP (esfera) por la caja alineada a los ejes de sus vértices, como hace Generate Collision? ¿Acepta un UBX girado? Hoy la caja y la cápsula salen alineadas con los ejes locales del asset, por si acaso.
- [ ] **Substance Painter y Marmoset** (tampoco están instalados): ¿"Match by Mesh Name" empareja los `X_low`/`X_high` de Export Bake Pairs por el nombre del objeto del FBX? La regla de los sufijos sale de la documentación de Adobe, y la de Marmoset, de herramientas de terceros que dicen seguirla. ¿Las normal maps de Bake Normals se ven sin costuras en Unreal (`NEG_Y`) y en Unity (`POS_Y`) con el FBX triangulado?

## Línea base de rendimiento

Medido en Blender 5.2.3 con una UV sphere con UVs y sombreado smooth, antes de la fase 0:

| Triángulos | Total | check_uvs | check_shading | check_normals | check_quad_planarity |
|---|---|---|---|---|---|
| 16k | 0,5 s | 0,26 s | 0,20 s | 0,03 s | 0,03 s |
| 261k | ~10,7 s | 5,3 s | 3,8 s | 0,9 s | 0,46 s |
| 1M | 18 s sin UVs (~40 s con UVs, extrapolado) | — | 11,2 s | 3,0 s | 2,3 s |

Como cada Fix revalida, en modo guiado un asset de 1M de triángulos llegaba a más de 30 s por clic.

Después de la fase 0 (numpy en UVs, shading y planaridad), medido con `tests/bench.py`:

| Triángulos | Total | check_uvs | check_shading | check_normals | check_quad_planarity |
|---|---|---|---|---|---|
| 16k | 0,22 s | 0,06 s | 0,10 s | 0,04 s | 0,01 s |
| 261k | 3,1 s | 1,1 s | 0,66 s | 0,84 s | 0,11 s |
| 1M | 13,6 s | 5,4 s | 2,9 s | 3,3 s | 0,48 s |

Con el volumen con signo en `check_normals` (2026-10-28), medido el mismo día con el código anterior y con el nuevo:

| Triángulos | Total | check_uvs | check_shading | check_normals (antes → ahora) | check_quad_planarity |
|---|---|---|---|---|---|
| 16k | 0,30 s | 0,06 s | 0,13 s | 0,04 → 0,08 s | 0,01 s |
| 261k | 3,9 s | 1,4 s | 0,66 s | 0,88 → 1,38 s | 0,11 s |
| 1M | 16,8 s | 6,5 s | 3,2 s | 3,97 → 4,84 s | 0,52 s |

Con los checks de UV de la fase 1 y `check_weighted_normal` de la fase 2 (2026-10-29, `tests/bench.py`):

| Triángulos | Total | check_uvs | check_uv_layout | check_shading | check_normals | check_quad_planarity |
|---|---|---|---|---|---|---|
| 16k | 0,40 s | 0,04 s | 0,21 s | 0,08 s | 0,04 s | 0,01 s |
| 261k | 4,2 s | 0,89 s | 1,29 s | 0,57 s | 1,06 s | 0,08 s |
| 1M | 16,4 s | 3,93 s | 5,46 s | 2,20 s | 3,23 s | 0,37 s |

`check_lightmap_uv` y `check_weighted_normal` salen a 0,00 s: la esfera no tiene UV1, y el perfil por defecto no pide Weighted Normal. `check_uv_layout` es ahora el check más lento: un tercio del total.

Con los cortes en el solape de UVs (2026-11-03, `tests/bench.py`, en el equipo de `C:\Users\hugom\Documents\Assets`, que va más lento que el de la tabla anterior), una vuelta con HEAD y otra con el cambio, seguidas:

| Triángulos | Total (HEAD → ahora) | check_uvs | check_uv_layout | check_shading | check_normals |
|---|---|---|---|---|---|
| 16k | 0,48 → 0,51 s | 0,05 → 0,06 s | 0,26 → 0,27 s | 0,09 → 0,09 s | 0,05 → 0,06 s |
| 261k | 4,5 → 4,9 s | 1,01 → 1,07 s | 1,50 → 1,54 s | 0,62 → 0,59 s | 0,95 → 1,29 s |
| 1M | 18,8 → 19,1 s | 4,73 → 5,32 s | 6,16 → 6,60 s | 2,53 → 2,55 s | 3,64 → 2,86 s |

El ruido entre vueltas en este equipo llega al 25 %: `check_normals`, que no cambió, va de 3,64 a 2,86 s. `uv_overlap` sola, medida aparte en la esfera de 1M, da lo mismo con las dos versiones (4,8-5,0 s).

Lo que más tarda ahora:
- `check_uv_layout`: `uv_stats` y `face_islands`, que en el escaneo de 564k caras tardaban unos 5-6 s por llamada.
- `check_normals`: `loose_parts` es un recorrido en Python. Se aceleraría con una union-find en numpy.
- `check_shading`: el `np.unique` por filas. Se aceleraría con una vista `void`.
- ~~`check_uvs` en mallas enormes.~~ Arreglado el caso de las islas lejanas (2026-11-03); falta medirlo en `suit_zipper`.

## Investigación: datos clave y fuentes

- **Unity** solo crea el LOD Group con `Nombre_LOD0`, `_LOD1`… juntos en el mismo FBX ([manual](https://docs.unity3d.com/6/Documentation/Manual/importing-lod-meshes.html)).
- **Godot 4** genera los LODs al importar ([mesh LOD](https://docs.godotengine.org/en/4.5/tutorials/3d/mesh_lod.html)). Sufijos `-col`, `-convcol`, `-colonly`, `-convcolonly`, `-occ`, `-navmesh`, `-rigid`, `-noimp`… Valen `-`, `$` o `_`, y no distinguen mayúsculas ([import hints](https://docs.godotengine.org/en/stable/tutorials/assets_pipeline/importing_3d_scenes/node_type_customization.html)).
- **Unreal**: colisiones `UCX_`, `UBX_`, `USP_`, `UCP_` + nombre del mesh + `_NN`. Con varios meshes con colisión propia en un solo FBX, solo se importa la colisión del primero, así que va un FBX por asset ([FBX Static Mesh](https://docs.unrealengine.com/4.27/WorkingWithContent/Importing/FBX/StaticMeshes)). LOD Group desde Blender: un Empty con la propiedad `fbx_type = "LodGroup"` ([Better FBX FAQ](https://superhivemarket.com/products/better-fbx-importer--exporter/faq)). Comprobado en `export_fbx_bin.py` de Blender 5.2: la propiedad `fbx_type` decide el tipo de nodo que se escribe.
- **Blender 5.2**, comprobado con `get_rna_type()`:
  - `uv.unwrap` ofrece los métodos ANGLE_BASED, CONFORMAL y MINIMUM_STRETCH, con `iterations` y `use_weights`/`weight_group` (por defecto `uv_importance`).
  - `uv.pack_islands` admite `shape_method` CONCAVE, CONVEX o AABB.
  - `object.bake` admite `use_selected_to_active`, `cage_extrusion` y `normal_g`.
  - Existen el modificador `WEIGHTED_NORMAL`, `wm.collection_export_all` (Collection Exporters, desde 4.2) y `export_scene.gltf`.
  - Lleva numpy 2.3.4.
- **Baking en hard surface**: seam de UV = hard edge; triangular antes de hornear y exportar; mismas normales en el bake que en el motor ([80.lv](https://80.lv/articles/best-practices-for-hard-surface-normal-map-baking), [Polycount](https://polycount.com/discussion/comment/2805354)).
- **Micro-triángulos**: la GPU sombrea en bloques de 2×2 píxeles, así que los triángulos de pocos píxeles desperdician trabajo ([Self Shadow](https://blog.selfshadow.com/publications/overdraw-in-overdrive/)).
- **Remeshers**:
  - QuadriFlow tiene inestabilidades que vienen del propio algoritmo ([devtalk](https://devtalk.blender.org/t/quadriflow-integration/23156)).
  - QuadWild con Bi-MDF es más rápido y alinea los quads con las aristas marcadas ([Bi-MDF](https://cgg.unibe.ch/publication/011282/)).
  - EdgeFlow: [GitHub](https://github.com/BenjaminSauder/EdgeFlow).
- **Colisiones**: CoACD respeta mejor los huecos y las concavidades que V-HACD, a cambio de ser más lento ([comparativa](https://simready.artlabs.ai/compare/v-hacd-vs-coacd-vs-manual-hulls)).
- **UVs**: SLIM / Minimum Stretch ([80.lv](https://80.lv/articles/blender-received-new-uv-unwrapping-algorithm/)); xatlas en Python ([PyPI](https://pypi.org/project/xatlas)); presets de texel density habituales: 512 px/m para indie/PC y 1024 px/m para AAA ([Texelmaster](https://superhivemarket.com/products/texelmaster-texel-density-manager)).
- **Mesh Analysis** de Blender: grosor, intersecciones, distorsión, aristas afiladas y voladizos, solo en Edit Mode ([manual](https://docs.blender.org/manual/en/4.2/modeling/meshes/mesh_analysis.html)).
- **Extensiones** de Blender: [manual](https://docs.blender.org/manual/en/dev/advanced/extensions/getting_started.html).
