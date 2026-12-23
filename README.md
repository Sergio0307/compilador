# Instinct — Simulador de Criaturas

> Compilador e intérprete para el lenguaje **Instinct (`.ins`)** + motor de simulación
> de criaturas en un mundo 2D + aplicación visual en **Pygame**.

---

## 📋 Descripción

**Instinct** es un lenguaje minimalista para definir el comportamiento de criaturas
autónomas. Cada criatura ejecuta su programa (archivo `.ins`) turno a turno, percibe su
entorno, toma decisiones y actúa.

El proyecto incluye:

- **Compilador** completo: léxico → sintáctico → semántico → intérprete (100
  instrucciones por turno, variables persistentes).
- **Motor de simulación** independiente de la UI: mundo 2D, terreno/objetos con reserva,
  criaturas, percepciones, 7 acciones básicas, combate, consumo, reproducción, vejez,
  RNG con semilla.
- **Cargadores** de recursos: `.te` (terrenos), `.ob` (objetos), `.map` (mapas),
  `.ins` (criaturas), con reporte de errores por archivo/línea y carga resiliente.
- **CLI** para ejecutar simulaciones desde terminal.
- **Aplicación visual Pygame** en `ui/`: carga de recursos, mapas/especies, colocación y
  retirada en preparación, play/pausa/paso/velocidades, reinicio, registro y inspector.

---

## 🚀 Instalación

Requisitos: Python 3.10+ y Pygame (`pygame>=2.5`).

```bash
cd compilador
pip install -e .          # instala dependencias (pygame) y comandos `instinct` / `instinct-ui`
# o solo para ejecutar sin instalar:
pip install pygame
```

---

## 🎮 Uso rápido

### 1. Ejecutar una simulación por CLI

```bash
# Usando el entry point raíz (delega a cli.main)
python main.py creatures/uruk.ins creatures/hobbit.ins --ticks 100 --seed 7

# O directamente como módulo
python -m cli.main creatures/uruk.ins creatures/hobbit.ins \
    --map "Plain with rocks" --ticks 100 --seed 7

# Si instalaste el paquete
instinct creatures/uruk.ins --ticks 50 --seed 3
```

Argumentos CLI:

| Argumento | Descripción | Default |
|-----------|-------------|---------|
| `archivo.ins ...` | Especies a simular (1+) | **requerido** |
| `--ticks N` | Máximo de rondas (`>= 1`) | `100` |
| `--width N` | Ancho del mapa si no se usa `--map` (`>= 1`) | `40` |
| `--height N` | Alto del mapa si no se usa `--map` (`>= 1`) | `20` |
| `--seed N` | Semilla RNG (reproducible) | aleatoria |
| `--terrains DIR` | Directorio de terrenos `.te` | `terrains` |
| `--objects DIR` | Directorio de objetos `.ob` | `objects` |
| `--maps DIR` | Directorio de mapas `.map` | `maps` |
| `--map NOMBRE` | Nombre del mapa a usar (primera línea del `.map`) | sin mapa |

Los archivos `.ins` inválidos se reportan con su error/línea y se omiten; se simulan las
especies válidas. Sale con código 1 si no queda ninguna especie válida.

### 2. Abrir la aplicación visual (Pygame)

```bash
python run_ui.py
# o, si está instalado:
instinct-ui
# opcionales: directorio base de recursos, semilla y arranque en pantalla completa
python run_ui.py --dir . --seed 42
python run_ui.py --fullscreen
```

La interfaz es una ventana redimensionable con estética de cuaderno de campo
(paleta bosque/pergamino/ámbar, tipografía serif para títulos, sans para controles
y mono para datos). Se adapta a ventana, resize y pantalla completa.

Controles:

- **Preparación**: elige mapa y especie con `‹`/`›` o haciendo clic en el campo
  central para desplegar la lista (selección con ratón, `↑`/`↓` + `Enter`, `Esc` para
  cerrar). Alterna **Colocar/Quitar**. Clic izquierdo aplica el modo; clic derecho
  retira. No se puede colocar fuera del mapa, sobre objetos ni sobre otra criatura.
  **Play** inicia la simulación y bloquea la edición.
- **Juego**: **Pausa/Reanudar**, **Paso** (1 tick y pausa), velocidades
  **2 / 10 / 30 tps**, **Reiniciar** vuelve a preparación con mundo nuevo.
- **Pantalla completa**: botón en la cabecera, `F11`, o `python run_ui.py --fullscreen`.
  `Esc` sale de pantalla completa (si está activa) o cierra la app.
- Teclas: `Espacio` play/pausa, `S` paso, `R` reiniciar, `M` siguiente mapa en
  preparación, `1`/`2`/`3` velocidades 2/10/30 tps, `F11` pantalla completa.
- Clic en una criatura durante el juego la muestra en la **Ficha de criatura**
  (especie, facción, vida sin tope máximo, edad, posición, visión, pc y variables).
- El **Registro** muestra errores de carga con línea, `say`, `roar`, nacimientos y
  muertes/ictus. Los rugidos también aparecen como burbuja sobre la casilla.
- La cabecera muestra fase, tick y criaturas vivas; el pie del mapa recuerda los
  atajos y la coordenada bajo el cursor aparece junto al tamaño del mapa.

---

## 📝 Sintaxis del Lenguaje `.ins`

### Cabecera (obligatoria, 5 claves)

Primera línea no vacía: `creature Nombre`. Las demás claves en cualquier orden:

```instinct
creature Uruk
faction isengard
health 80          # > 0
vision 6           # >= 1
lifespan 400       # > 0
```

Los campos numéricos exigen literales enteros (no comillas). `creature`/`faction` son
nombres.

### Cuerpo (desde `start:`)

```instinct
start:
    if health < 20 goto flee
    if enemy_dist == 1 goto bite
    goto wander

wander:
    move(random % 3 - 1, random % 3 - 1, 1)
    goto start

flee:
    move(-enemy_dx, -enemy_dy, 3)
    goto start
```

Formas de línea válidas:
- `# comentario` (también al final de cualquier línea)
- `etiqueta:`
- `goto etiqueta`
- `if expr goto etiqueta`
- `variable = expr`
- `accion(arg, ...)` (sola en su línea; admite 0 args)

Palabras reservadas: solo `if`, `goto`, `and`, `or`, `not`. La indentación es libre.
Al llegar al final del archivo, la criatura continúa desde `start:` en el **siguiente**
turno. Máximo 100 instrucciones por turno.

### Expresiones

- Literales enteros: `0`, `42`, `-7`.
- Literales de texto entre comillas dobles: `"grass"`, `""`. Sin escapes.
- Variables propias, percepciones y constantes (`NONE`, `GROUND`, `OBJECT`, `ALLY`,
  `ENEMY`).
- Funciones reservadas: `see(x, y)`, `name(x, y)`.
- Aritmética: `+ - * / %` (`/` es división entera `//`, `%` resto Python), menos unario,
  paréntesis.
- Comparaciones: `< <= > >= == !=` (devuelven 1/0; encadenables estilo Python:
  `0 <= x < 10` evalúa cada operando una vez).
- Lógica: `and`, `or`, `not` (cortocircuito; devuelven 0/1; falso = `0` y `""`).

Precedencia (spec 2.5): paréntesis/llamadas → `-` unario y `not` → `* / %` →
`+ -` → comparaciones → `and` → `or` (así `not a < b` se parsea como `(not a) < b`).
Todos los operadores salvo lógicos exigen mismo
tipo; texto solo admite `==`/`!=`; aritmética/orden solo números. Un error de tipo en
tiempo de ejecución mata a la criatura con un **ictus** registrado con archivo/línea.

### Acciones (7 básicas)

| Acción | Argumentos | Efecto |
|--------|------------|--------|
| `wait(n)` | `n` entero | Espera `n` turnos (`n < 1` cuenta como `1`). |
| `move(dx, dy, speed)` | `dx,dy ∈ {-1,0,1}`, `speed` | Avanza hasta `speed` casillas; se detiene ante borde, objeto o criatura. Consume 1 turno. |
| `attack(dx, dy, damage)` | `dx,dy ∈ {-1,0,1}`, `damage` | Daña criatura/objeto/terreno adyacente; `(0,0)` = terreno bajo la criatura. |
| `consume(dx, dy, damage, heal)` | idem + `heal` | Como `attack` y además cura `heal` sin tope. |
| `reproduce(dx, dy, health)` | `dx,dy ∈ {-1,0,1}`, `health` | Cría en casilla adyacente libre si la madre tiene `> health` vida; pierde `health`; cría nace con `health`, edad 0 y variables vacías. |
| `roar(value)` | cualquier valor (se guarda como texto) | Los que lo oigan en visión el tick siguiente leen `last_roar`. |
| `say(value)` | cualquier valor | Muestra/loguea texto. **Única acción que no consume turno.** |

Toda acción salvo `say` consume el turno aunque falle. `wait(n < 1)` equivale a `wait(1)`.

### Constantes y funciones

| `see(x,y)` | Valor |
|------------|-------|
| `NONE` | `-1` fuera del radio de visión (se comprueba antes que todo) |
| `GROUND` | `0` solo terreno |
| `OBJECT` | `1` objeto; también fuera del mapa dentro de visión (muro) |
| `ALLY` | `2` criatura aliada (la propia casilla devuelve `ALLY`) |
| `ENEMY` | `3` criatura de otra facción |

`name(x,y)` devuelve nombre de especie/objeto/terreno, o `""` fuera de visión/mapa.

### Percepciones (31, solo lectura; snapshot al inicio del turno)

| Categoría | Variables |
|-----------|-----------|
| **Yo** | `health`, `age`, `lifespan`, `vision`, `species`, `faction`, `x`, `y`, `terrain_here`, `reserve_here` |
| **Mundo** | `width`, `height`, `tick`, `total_creatures`, `total_allies`, `total_enemies`, `random` |
| **Cerca** (Chebyshev ≤ visión) | `allies_near`, `enemies_near`, `objects_near`, `enemy_dist`, `enemy_dx`, `enemy_dy`, `ally_dist`, `ally_dx`, `ally_dy`, `object_dist`, `object_dx`, `object_dy`, `roars_near`, `last_roar` |

Notas:
- `total_creatures`, `total_allies`, `total_enemies` **excluyen a la propia criatura**.
- `random` es un entero 0..99 **distinto en cada lectura**, muestreado del RNG sembrado
  del mundo (también el orden de turnos sale de ese RNG).
- `last_roar` es texto (`""` si no oyó rugidos en el tick anterior).
- Si no hay objetivo visible: `*_dist = -1`, `*_dx = *_dy = 0`.

### Reglas de turno y cierre de tick

1. Cada tick las criaturas vivas actúan en orden aleatorio (RNG sembrado).
2. Al inicio del turno se refrescan sus percepciones.
3. La criatura sigue desde donde quedó (primera vez: `start:`); `say`, asignaciones,
   etiquetas y saltos no consumen turno.
4. Al final del tick (después de TODOS los turnos): cada criatura viva pierde 1 HP y
   gana 1 edad, salvo una recién nacida en su tick de nacimiento (su primer turno es el
   siguiente). Mueren las de HP ≤ 0 o edad ≥ `lifespan`. Los terrenos regeneran `regen`
   hasta `resource_max`; los objetos con reserva ≤ 0 desaparecen. Las criaturas muertas
   se retiran del mapa y quedan en el registro.

### Errores

- **Compilación** (se informa archivo/línea; el archivo se rechaza y siguen los demás):
  línea inválida, etiqueta inexistente/duplicada, falta clave de cabecera o `start:`,
  valor inválido, expresión mal formada, asignación a percepción/constante, acción o
  función desconocida o con aridad incorrecta, número entre comillas en cabecera.
- **Ejecución** (la criatura muere de ictus y el mensaje con archivo/línea va al log):
  división por cero, variable leída antes de asignarse, `dx`/`dy` fuera de `{-1,0,1}`,
  mezcla de tipos en operador, texto donde se espera número.

---

## 🌍 Recursos y formato

Directorios por defecto (ya incluidos en el repo):

```text
terrains/
├── grass.te          # terrain Grass / char . / resource_max 100 / regen 2
├── high_ground.te    # Dota 2 High Ground / char ^ / 200 / regen 1
├── radiant_ground.te # Dota 2 Radiant Ground / char r / 120 / regen 2
├── river.te          # Dota 2 River / char ~ / 80 / regen 4
└── the_dire.te       # Dota 2 Dire Ground / char d / 120 / regen 2
objects/
├── rock.ob           # object Rock / char # / resource_max 100
├── tower.ob          # Dota 2 Tower / char T / 220
├── barracks.ob       # Dota 2 Barracks / char B / 150
├── rune.ob           # Dota 2 Rune / char * / 20
└── aegis.ob          # Dota 2 Aegis / char A / 60
maps/
├── valle.map                # "Plain with rocks"
├── dota_radiant_vs_dire.map # "Radiant vs Dire"
└── dota_roshan_pit.map      # "Roshan's Pit"
creatures/
├── hobbit.ins
├── ent.ins
├── dwarf.ins
├── uruk.ins
├── crystal_maiden.ins # Dota 2 CrystalMaiden (Radiant)
├── sniper.ins         # Dota 2 Sniper (Radiant)
├── pudge.ins          # Dota 2 Pudge (Dire)
├── meepo.ins          # Dota 2 Meepo (Dire, se divide)
├── roshan.ins         # Dota 2 Roshan (facción roshan)
├── radiant_creep.ins  # Dota 2 RadiantCreep
└── dire_creep.ins     # Dota 2 DireCreep
```

Incluye un paquete temático de **Dota 2** con dos mapas (`Radiant vs Dire` y
`Roshan's Pit`), terrenos/objetos (High Ground, River, Radiant/Dire Ground, Tower,
Barracks, Rune, Aegis) y criaturas (CrystalMaiden, Sniper, Pudge, Meepo, Roshan y
creeps Radiant/Dire).

- `.te`: `terrain <Nombre>`, `char <c>` (un solo carácter no espacio), `resource_max >= 0`,
  `regen >= 0`. Sin claves duplicadas; nombres/chars únicos entre terrenos.
- `.ob`: `object <Nombre>`, `char <c>`, `resource_max >= 0`; char distinto de terrenos y
  otros objetos.
- `.map`: primera línea nombre del mapa (único); cada fila siguiente del mismo largo y
  con chars declarados por algún terreno/objeto. Si un char es de objeto, la casilla
  lleva ese objeto sobre el primer terreno declarado.
- `.ins`: ver arriba.

La UI carga en orden `terrains/ → objects/ → maps/ → creatures/` y reporta errores con
línea sin abortar la carga de los demás. Aunque no haya archivos, el motor garantiza la
base `Grass ('.', 100, 2)` y `Rock ('#', 100)`.

---

## 🧪 Tests

```bash
.venv/bin/python -m pytest -q          # 157 tests (configurado con testpaths=["tests"])
.venv/bin/python -m pytest tests/ -v   # detallado
```

Cobertura: lexer, parser, semántica, compilador, catálogo, intérprete, mundo, loaders,
CLI, recursos base/ejemplos y UI (controlador + render headless con SDL dummy).
Algunos archivos de test conservan funciones `main()` legadas; pytest es el runner
principal.

---

## 🏗️ Arquitectura

```text
compilador/
├── main.py                 # entry raíz -> cli.main.main
├── run_ui.py               # entry de la UI Pygame
├── lang/                   # compilador/intérprete
│   ├── lexer.py, tokens.py, errors.py
│   ├── parser.py           # cabecera + cuerpo -> AST
│   ├── ast_nodes.py        # SpeciesDef, instrucciones, expresiones (+ ChainedComparison)
│   ├── semantics.py        # validaciones de compilación (acumula errores)
│   ├── catalog.py          # acciones/funciones/constantes/percepciones
│   ├── values.py           # operadores y truthiness (clases polimórficas)
│   ├── actions.py          # Action ABC + 7 subclases + ACTION_BY_NAME
│   ├── interpreter.py      # Program, CreatureExecution, EvalContext, Interpreter
│   └── compiler.py         # lex -> parse -> semántica
├── world/                  # simulación headless
│   ├── world.py            # World, percepciones, see/name, acciones, rondas, RNG
│   ├── creature.py         # Creature (estado físico + ejecución)
│   └── terrain.py          # Terrain (terrenos/objetos/reservas, fallback Grass/Rock)
├── loaders/                # .te / .ob / .map con errores por línea
├── cli/main.py             # CLI (`python -m cli.main` / `instinct`)
├── ui/                     # aplicación Pygame
│   ├── app.py              # ResourceBundle, GameController, GameApp, fullscreen/layout
│   ├── theme.py            # paleta, tipografías, layout responsive y helpers
│   ├── renderer.py         # placa de mapa, criaturas, rugidos, hit-testing
│   ├── console.py          # registro de carga + eventos del mundo
│   ├── editor.py           # botones con iconos y estados
│   ├── inspector.py        # ficha de criatura seleccionada
│   └── __init__.py         # main() / entrada (usada por run_ui.py / instinct-ui)
├── terrains/, objects/, maps/, creatures/   # recursos base/ejemplos
└── tests/                  # suite pytest
```

Extensión del lenguaje:
- Nueva acción: clase en `lang/actions.py` + entrada en `lang/catalog.py` `ACTIONS`
  (la aridad se valida también en runtime y en `ACTION_BY_NAME`).
- Nueva función: implementación en `lang/interpreter.py` `FUNCTION_BY_NAME` + catálogo.
- Nueva percepción: catálogo `lang/catalog.py` + `World.update_perceptions`/`perception`.

Los reportes `REPORTE_COMPILADOR.md` y `PATRONES_DISENO_COMPILADOR.md` son documentos
históricos (convertidos a UTF-8); el estado vigente está en `CONTEXT.md` y la spec en
`instinct.pdf`.

---

## 📄 Licencia

MIT License — Libre para usar, modificar y distribuir.

**Autor:** Sergio0307 — [GitHub](https://github.com/Sergio0307)
