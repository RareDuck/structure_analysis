# Guía práctica — Cálculo de estructuras 2D con PyNite

Referencia rápida para la implementación propia `FEModel2D`, `RectangularSection` y las funciones de visualización y exportación. Se trabaja en el plano XY, con análisis elástico lineal de primer orden y sin peso propio automático.

## 0. Instalación e importación

```bash
python -m pip install PyniteFEA "pyvista[jupyter]" matplotlib numpy
```

Importar las clases y funciones desde el módulo donde esté guardada la implementación (aquí se supone que se llama `estructuras.py`):

```python
from estructuras import (
    FEModel2D,
    show_momentos, show_cortantes, show_axiles,
    print_momentos, print_cortantes, print_axiles,
)
```

Si la implementación está en el mismo archivo, no hace falta esta importación.

**Unidades:** m, kN, kN·m, kN/m, kN/m² para módulos elásticos, m² para áreas y m⁴ para inercias. Todas las dimensiones deben introducirse en metros.

## 1. Crear el modelo

```python
modelo = FEModel2D()
```

El constructor no requiere argumentos y registra automáticamente el material `HA25`:

| Propiedad | Valor | Significado |
|---|---:|---|
| `E` | 31 000 000 kN/m² | Módulo elástico longitudinal |
| `nu` | 0.2 | Coeficiente de Poisson |
| `G` | E / (2 · (1 + nu)) | Módulo de rigidez transversal |
| `rho` | 25 kN/m³ | Peso específico |

Para añadir otro material: `modelo.add_material(nombre, E, G, nu, rho)`. Los valores de HA25 son aproximados. Declarar `rho` no aplica el peso propio: no se añade ninguna carga de peso propio en esta guía.

## 2. Declarar los nudos

```python
modelo.add_node("A", 0, 0)
modelo.add_node("B", 0, 3)
modelo.add_node("C", 6, 3)
modelo.add_node("D", 6, 0)
```

`add_node(name, X, Y)`:

| Input | Descripción |
|---|---|
| `name` | Nombre único del nudo |
| `X` | Coordenada horizontal (m) |
| `Y` | Coordenada vertical (m) |

La implementación asigna Z = 0 automáticamente.

## 3. Declarar las secciones rectangulares

```python
modelo.add_rectangular_section("Viga", 0.30, 0.60)
modelo.add_rectangular_section("Pilar", 0.30, 0.30)
```

`add_rectangular_section(nombre, b, h)`:

| Input | Descripción |
|---|---|
| `nombre` | Identificador único de la sección |
| `b` | Base (m), dimensión en z local |
| `h` | Canto (m), dimensión en y local |

La clase `RectangularSection` hereda de `Section` y calcula:

- `A = b*h`: área (m²).
- `Iy = h*b**3/12`: inercia respecto a y local (m⁴).
- `Iz = b*h**3/12`: inercia respecto a z local (m⁴).
- `w = b*h**2/6`: módulo resistente elástico respecto a z local (m³).
- `J = 1`: valor auxiliar de torsión, válido únicamente como propiedad ficticia del modelo plano restringido.

Se conservan `b` y `h` como atributos propios. No modificar estas dimensiones directamente después de crear la sección: las propiedades derivadas no se recalculan automáticamente.

## 4. Declarar las barras

```python
modelo.add_member("AB", "A", "B", "HA25", "Pilar")
modelo.add_member("BC", "B", "C", "HA25", "Viga")
modelo.add_member("DC", "D", "C", "HA25", "Pilar")
```

`add_member(name, i_node, j_node, material_name, section_name)`:

| Input | Descripción |
|---|---|
| `name` | Identificador único de la barra |
| `i_node` | Nudo inicial (x local = 0) |
| `j_node` | Nudo final (x local = L) |
| `material_name` | Nombre de un material existente |
| `section_name` | Nombre de una sección existente |

El orden de los nudos define el sentido del eje longitudinal local. Mantener una orientación coherente facilita interpretar los signos.

## 5. Declarar apoyos y restricciones 2D

```python
modelo.def_support("A", True, True, True)
modelo.def_support("D", True, True, True)
modelo.def_support("B", False, False, False)
modelo.def_support("C", False, False, False)
```

`def_support(node_name, support_DX, support_DY, support_RZ)`:

| Input | Descripción |
|---|---|
| `node_name` | Nudo al que se aplica la restricción |
| `support_DX` | Impedir desplazamiento horizontal |
| `support_DY` | Impedir desplazamiento vertical |
| `support_RZ` | Impedir giro en el plano |

`True` = restringido; `False` = libre.

| Tipo | DX | DY | RZ |
|---|---|---|---|
| Empotramiento | True | True | True |
| Articulación exterior | True | True | False |
| Apoyo móvil horizontal | False | True | False |
| Nudo libre en el plano | False | False | False |

La implementación bloquea automáticamente DZ, RX y RY al llamar a `def_support()`. **Llamar a este método para todos los nudos**, incluso los interiores, salvo que se haya automatizado esta restricción dentro de `add_node()`.

Una articulación interna entre barras no se define liberando RZ del nudo: requiere liberaciones de extremo de barra.

## 6. Declarar las cargas

Usar `FX` y `FY` para fuerzas en ejes globales. `Fx` y `Fy` indican ejes locales de barra. Las fuerzas hacia abajo tienen FY negativo. El parámetro `case` identifica el grupo de cargas; si se omite, se usa `Case 1`.

### 6.1. Puntual sobre un nudo

```python
modelo.add_node_load("B", "FX", 10, case="W")
```

`add_node_load(nudo, direccion, P, case=...)`:

- `nudo`: nombre del nudo.
- `direccion`: `FX`, `FY` (fuerzas) o `MZ` (momento nodal).
- `P`: magnitud con signo (kN o kN·m para momentos).
- `case`: caso de carga.

### 6.2. Puntual sobre una barra

```python
modelo.add_member_pt_load("BC", "FY", -30, 2, case="Q")
```

`add_member_pt_load(barra, direccion, P, x, case=...)`:

- `barra`: nombre de la barra.
- `direccion`: dirección global (`FX`, `FY`) o local (`Fx`, `Fy`).
- `P`: fuerza con signo (kN).
- `x`: distancia desde el nudo inicial, entre 0 y L (m).
- `case`: caso de carga.

### 6.3. Distribuida rectangular

```python
modelo.add_member_dist_load("BC", "FY", -20, -20, case="G")
```

`add_member_dist_load(barra, direccion, w1, w2, x1=None, x2=None, case=...)`:

- `barra`: nombre de la barra.
- `direccion`: dirección global o local.
- `w1`, `w2`: intensidades inicial y final (kN/m); iguales para carga rectangular.
- `x1`, `x2`: posiciones inicial y final desde el nudo inicial (m); si se omiten, se carga toda la barra.
- `case`: caso de carga.

Para cargar únicamente entre los metros 1 y 4:

```python
# Alternativa a la carga anterior; no ejecutar ambas salvo que se quieran sumar.
modelo.add_member_dist_load("BC", "FY", -20, -20, 1, 4, case="G")
```

## 7. Crear combinaciones de carga

```python
modelo.add_load_combo("ELU", {"G": 1.35, "Q": 1.50})
modelo.add_load_combo("ELS", {"G": 1.0, "Q": 1.0})
modelo.add_load_combo("Viento", {"W": 1.0})
```

`add_load_combo(nombre, factores)`:

- `nombre`: identificador único de la combinación.
- `factores`: diccionario `{caso_de_carga: coeficiente}`. Los casos omitidos no intervienen.

Las combinaciones anteriores son ejemplos, no una generación completa de combinaciones del CTE. Si no se asignó ningún `case` a las cargas: `modelo.add_load_combo("Total", {"Case 1": 1.0})`.

Consultar coeficientes: `modelo.load_combos["ELU"].factors`.

## 8. Calcular la estructura

```python
modelo.analyze_linear()
```

Sin argumentos obligatorios. Resuelve todas las combinaciones declaradas mediante análisis elástico lineal. Ejecutarlo de nuevo si se modifican la geometría, los materiales, las secciones, los apoyos o las cargas.

## 9. Visualizar y exportar diagramas

Funciones propias, una vez calculado el modelo:

```python
show_momentos(modelo, "ELU", scale=5)
show_cortantes(modelo, "ELU", scale=5)
show_axiles(modelo, "ELU", scale=5)

print_momentos(modelo, "momentos", "ELU", scale=5)
print_cortantes(modelo, "cortantes", "ELU", scale=5)
print_axiles(modelo, "axiles", "ELU", scale=5)
```

| Input | Descripción |
|---|---|
| `modelo` | Modelo estructural calculado |
| `combo` | Nombre de la combinación que se quiere representar |
| `scale` | Escala gráfica del diagrama; no altera los esfuerzos (por defecto 5) |
| `nombre` | Nombre del archivo sin extensión, solo en funciones `print_*` |

Las funciones `show_*` abren el visor y `print_*` guardan un PNG en el directorio de trabajo. Los identificadores internos del visualizador son `Mz` (momento), `Fy` (cortante) y `Fx` (axil).

Para mostrar la geometría y las cargas antes de calcular:

```python
from Pynite.Rendering import Renderer

visor = Renderer(modelo)
visor.case = "G"  # o visor.combo_name = "ELU"
visor.render_loads = True
visor.render_model()
```

Para representar la deformada después de calcular:

```python
visor = Renderer(modelo)
visor.combo_name = "ELU"
visor.render_loads = False
visor.deformed_shape = True
visor.deformed_scale = 100
visor.render_model()
```

`deformed_scale` amplifica visualmente los desplazamientos. Para exportar cualquier vista configurada:

```python
visor.window_width = 2400
visor.window_height = 1600
visor.screenshot("diagrama.png", interact=False, reset_camera=True)
```

`interact=False` guarda sin interacción y `reset_camera=True` ajusta el encuadre.

## 10. Obtener resultados numéricos de una barra

```python
barra = modelo.members["BC"]
L = barra.L()
combo = "ELU"
```

### 10.1. Esfuerzos en cualquier punto

```python
x = 2.0
N = barra.axial(x, combo)
V = barra.shear("Fy", x, combo)
M = barra.moment("Mz", x, combo)
```

| Input | Descripción |
|---|---|
| `x` | Posición desde el inicio de la barra, entre 0 y L (m) |
| `combo` | Combinación de carga calculada |
| `Fy` | Cortante en y local (kN) |
| `Mz` | Momento alrededor de z local (kN·m) |

`axial()` devuelve el axil en kN. PyNite utiliza sus propias convenciones de signos; el axil positivo corresponde a compresión y el negativo a tracción.

Posiciones habituales: `x = 0` (inicio), `x = L` (final), `x = L/2` (centro geométrico del vano, no necesariamente el extremo del momento).

```python
for x in (0, L/2, L):
    print(x, barra.axial(x, combo),
          barra.shear("Fy", x, combo),
          barra.moment("Mz", x, combo))
```

### 10.2. Máximos y mínimos de toda la barra

```python
N_max = barra.max_axial(combo)
N_min = barra.min_axial(combo)

V_max = barra.max_shear("Fy", combo)
V_min = barra.min_shear("Fy", combo)

M_max = barra.max_moment("Mz", combo)
M_min = barra.min_moment("Mz", combo)
```

Los máximos y mínimos son algebraicos. Para obtener el de mayor magnitud conservando el signo:

```python
M_critico = max(M_max, M_min, key=abs)
```

### 10.3. Diagramas numéricos y extremo interior del vano

```python
x_M, M = barra.moment_array("Mz", 1000, combo)
x_V, V = barra.shear_array("Fy", 1000, combo)
x_N, N = barra.axial_array(1000, combo)
```

El número `1000` indica la cantidad de puntos de evaluación solicitados. Cada resultado contiene las posiciones y los esfuerzos correspondientes.

Para localizar aproximadamente el máximo y mínimo algebraicos en el interior del vano, excluyendo ambos extremos:

```python
interior = (x_M > 0) & (x_M < L)
x_int, M_int = x_M[interior], M[interior]

if M_int.size:
    i_max = M_int.argmax()
    i_min = M_int.argmin()
    print("Máximo interior:", x_int[i_max], M_int[i_max])
    print("Mínimo interior:", x_int[i_min], M_int[i_min])
```

Es una aproximación por muestreo, no una búsqueda exacta de extremos locales. Para localizar extremos reales, comprobar los ceros del cortante y los puntos de discontinuidad o cambio de carga. Ante fuerzas puntuales, comprobar el cortante a ambos lados de la discontinuidad.

### 10.4. Consultar geometría de la barra

```python
barra.section.b    # Base (m)
barra.section.h    # Canto (m)
barra.section.A    # Área (m²)
barra.section.Iz   # Inercia (m⁴)
barra.section.w    # Módulo resistente (m³)
barra.material.E   # Módulo elástico (kN/m²)
barra.L()          # Longitud (m)
```

### 10.5. Recorrer barras y combinaciones

```python
for nombre, barra in modelo.members.items():
    for combo in modelo.load_combos:
        print(nombre, combo,
              barra.min_moment("Mz", combo),
              barra.max_moment("Mz", combo))
```

Para dimensionar a flexocompresión, conservar N, V y M simultáneos de la misma posición y combinación; no mezclar máximos independientes como si fueran simultáneos.

## Referencias y alcance

- [Documentación de PyNite](https://pynite.readthedocs.io/en/latest/)
- [Repositorio de PyNite](https://github.com/JWock82/Pynite)

Guía basada en la implementación propia compartida. El pórtico de ejemplo tiene ambos pilares de 3 m, un vano de 6 m y bases empotradas. Las cargas y combinaciones son ilustrativas. No incluye comprobaciones normativas, fisuración, pandeo ni efectos de segundo orden. Los fragmentos no se han ejecutado en el entorno instalado del usuario.
