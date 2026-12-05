# Capas y efectos

Una `Composition` define lo que se dibuja. Las raíces de la escena siguen
recibiendo sus updaters, pero el dibujo sale de sus capas, de abajo arriba.
Dentro de una capa los objetos se dibujan como en la ruta directa; entre
capas la composición y los efectos trabajan con luz lineal premultiplicada.
Los tres shaders del fill descartan el triángulo Loop–Blinn de un lado
recto más fino que 2⁻⁹ px de ventana: lavapipe fabricaba en él un téxel NaN
que la ruta compuesta arrastraba bajo cualquier efecto. Poner
`_FILL_THIN_PX = 0` en `janim/backend/wgpu/pipelines.py` desactiva ese
descarte.

```python
from janim import *


class LayerExample(Scene):
    def construct(self):
        square = Square(fill_color=BLUE, fill_opacity=1)
        disc = Circle(fill_color=RED, fill_opacity=0.7).shift(RIGHT)
        blur = Blur(0.12)
        self.use_composition(
            Composition(
                Layer(square, effects=[blur]),
                Layer(disc, blend="screen"),
                background=(0.03, 0.04, 0.05, 1),
            ),
        )
        self.play(disc.animate.shift(LEFT))
        self.wait()
```

Los modos de mezcla son `normal`, `add`, `multiply`, `screen` y `overlay`;
cualquier otro nombre es un `ValueError` al construir la `Layer`.
La opacidad de capa multiplica su imagen terminada. `Layer(composition)`
anida una composición con acumuladores propios; `Layer(effects=[...])`
aplica sus efectos a lo compuesto debajo. Una capa de ajuste solo lleva
efectos: máscara, opacidad, blend, matte, cámara y ventana son errores.

`Mask(*mobjects, invert=False, feather=0, hard=False, luma=False)` recorta
el contenido. `crop(*mobjects, inside=shape)` y `crop(*mobjects, minus=shape)`
construyen esos recortes. La máscara se dibuja en el espacio del padre,
después de colocar la ventana. Su feather se mide también en ese espacio.
Un `matte="alpha"`, `"luma"`, `"alpha_inv"` o `"luma_inv"` consume la capa
siguiente: su imagen entera (contenido o precomp, cámara, efectos, ventana y
máscara) es la cobertura; su opacidad y su blend no se usan.

`Layer(*world, camera=view, window=rectangle)` crea una vista del mundo en
una ventana. `view` es un `CameraFrame`; el rectángulo se proyecta con la
cámara del padre y su aspecto recorta el centro de la vista. Sus efectos
se calculan antes de reducirla a la ventana, con la escala de su cámara.
Las cámaras interiores sobrescriben la vista heredada de una precomposición.

Los objetos compartidos se actualizan una vez. Primero corren las raíces
de escena, después los contenidos y máscaras, y finalmente las cámaras y
ventanas que aún no estaban en esas listas. `remove` y los reemplazos de
animación recorren también las capas anidadas. `clear` solo vacía raíces.
`describe(scene)` muestra el árbol de capas y máscaras además de las raíces.

Lo que añade la escena se dibuja solo si una capa lo contiene. Lo que una
animación construye para sí — el contorno de `Circumscribe` o `FlashAround`,
las líneas de `Flash`, las copias de `TransformFromCopy`, `FadeTransform` o
`TransformMatchingTex` — entra en la primera capa que dibuja el mobject al que
acompaña, tras el contenido de esa capa, mientras dura la animación (una que
retira su mobject lo saca otra vez; `TransformFromCopy` deja su destino en su
lugar). Un destino que es un punto va a la capa simple más alta (sin efectos,
máscara, matte, ventana ni cámara propia, mezcla normal y opacidad plena), y
si no hay ninguna la animación avisa. No se coloca nada que una capa ya
contenga, así que una escena que archiva sus añadidos en capas conserva su
elección. Una animación propia nombra el mobject al que acompaña en
`self.drawn_with` (`None` para un punto).

| Efecto | Parámetros principales | Unidad |
|---|---|---|
| `Blur(sigma, in_pixels=False)` | sigma | Escena, o píxeles explícitos |
| `BoxBlur(radius)` | radius | Escena |
| `DirectionalBlur(sigma, angle)` | sigma, angle | Escena y radianes |
| `RadialBlur(strength, center_point=(0, 0))` | strength, center_point | Fracción y escena |
| `Dof(focus=None, aperture=0.4, max_sigma=4)` | Distancia al plano focal | Escena |
| `Bloom(threshold=0.6, intensity=1, sigma=0.15)` | Umbral, ganancia, sigma | Luz lineal y escena |
| `Glitch()` | intensity, seed, rate, rgb_shift, slices, block | Escena y frames |
| `CRT()` | intensity, scanlines, scan_depth, mask, curvature, vignette, roll | Cantidades y fracciones |
| `VHS()` | intensity, seed, rate, chroma_bleed, jitter, noise, head_switch | Escena, frames y fracciones |
| `ColorAdjust()` | brightness, contrast, saturation, hue | Factores y radianes |
| `Pixelate(size=0.2)` | size | Escena |
| `Vignette()` | amount, radius, feather | Fracciones de la semidiagonal |
| `Grain()` | amount, seed, rate, levels=8 | Factores y frames |
| `ChromaticAberration(amount=0.1)` | amount | Escena |
| `Sharpen(amount=0.6, sigma=0.05)` | amount, sigma | Factor y escena |
| `Wave()` | amplitude, wavelength, angle, phase | Escena y radianes |
| `EdgeDetect()` | amount, color, thickness | Factor, color y píxeles |

Cuando un filtro integrado toma una muestra fuera de la imagen de la capa,
lee el téxel del borde más cercano. Un desenfoque o un halo que toca un lado
se queda en ese lado. Los shaders registrados con `effect_shader` usan el
modo de repetición.

Los lugares y las direcciones son los de la escena en todas las rutas: el
`center_point` de `RadialBlur` es un punto del cuadro, `DirectionalBlur` y
`Wave` actúan según `angle` medido en sentido antihorario desde +x, la banda
del cambio de cabezal del VHS rasga la parte de abajo de la imagen y un
`roll` positivo del `CRT` mueve la imagen hacia abajo. El ruido y las
rejillas de píxeles (las bandas de `Glitch`, `Grain`, las celdas de
`Pixelate`, las filas del VHS) se apoyan en los píxeles de la propia textura.

Los campos son mutables y pueden cambiar desde un updater. `rate` cuenta
frames. El ruido mezcla la semilla con el nombre del tipo y el índice de
frame de la escena; no consulta un reloj externo. Un campo `current_frame`
recibe ese índice automáticamente y requiere un objeto mutable.

El `intensity` de `VHS` es su mando maestro: escala por igual el temblor, el
desgarro del cambio de cabezal, el ruido y el corrimiento de color, así que el
corrimiento llega a `chroma_bleed × intensity` unidades de escena. Los valores
por defecto (`intensity=0.5`, `chroma_bleed=0.30`) corren 0,15, lo que un
`VHS()` por defecto corrió siempre.

Un efecto con sus mandos en identidad omite el pase —también `RadialBlur(0)`
y un `VHS` o un `CRT` con todos los demás mandos a cero— con dos
excepciones: `BoxBlur(0)` usa al menos un píxel de radio, y
`Bloom(intensity=0)` conserva su suma saturante `min(capa, 1)`, un solo pase
en vez de la pirámide.

Una gaussiana —`Blur`, `Dof`, cada nivel de `Bloom`, `DirectionalBlur`,
`Sharpen`, el `feather` de una máscara— es el mismo σ en unidades de escena
a cualquier resolución. El pase de desenfoque admite un radio de 63 píxeles
(σ hasta 21 px); un σ mayor se calcula como una tienda de 2s − 1 píxeles
seguida de la gaussiana muestreada cada s píxeles, dos pases que caben en el
kernel y siguen la curva analítica tan de cerca como uno que cabe (0,3 de un
nivel de 8 bits en un borde). Un kernel de caja de más de 63 píxeles sigue
avisando y se recorta.

Un shader propio se registra con `effect_shader`. El handler se registra
por tipo y recibe la ranura de origen; devuelve esa misma ranura si es
identidad, o una ranura temporal con el resultado. Ejemplo mínimo:

```python
from dataclasses import dataclass
from janim import apply_effect, effect_shader
from janim.backend.wgpu.uniforms import quad_params


@dataclass
class Posterize:
    levels: float = 6


effect_shader(
    "posterize",
    """
    @fragment
    fn fs_posterize(in: QuadOut) -> @location(0) vec4<f32> {
        let c = sample_a(in.uv);
        let s = floor(unpremult(c) * P.f0.x + 0.5) / P.f0.x;
        return vec4<f32>(s * c.a, c.a);
    }
    """,
)


@apply_effect.register(Posterize)
def posterize(effect, compositor, source):
    if effect.levels <= 1:
        return source
    return compositor._quad(
        "posterize",
        compositor._scratch(source),
        source,
        params=quad_params(f0=(effect.levels,)),
    )
```

El registro añade `sample_a`, `sample_b`, `P`, las funciones de ruido,
`unpremult`/`luma` y las funciones de orientación. Registrar de nuevo el
mismo nombre recompila en el siguiente uso. Los nombres de fábrica están
reservados. Los efectos de color deben dividir por alfa antes de operar y
multiplicarlo al terminar.

`in.uv` es la coordenada de la textura, y el orden de sus filas depende de la
ruta: una `Scene` (vídeo, `render_frame`) guarda la imagen con la fila de
arriba primero, así que el uv (0, 0) es la esquina superior izquierda;
`render_composition` (con su `flip_y=False` por defecto) y `read_layer_rgba`
la guardan con la fila de abajo primero. `P.flip_y` vale 1 en el primer caso,
y `compositor.flip_y` le dice lo mismo al handler. Un efecto con un lugar o
una dirección trabaja en `janim_upright_uv(in.uv)` —(0, 0) abajo a la
izquierda e y hacia arriba en todas las rutas— y muestrea en
`janim_texture_uv(p)`; un punto del cuadro en un handler es
`v = 0.5 + y / FRAME_HEIGHT` derecho, `1 - v` en la textura cuando
`compositor.flip_y` es verdadero.

Para usos fuera de `Scene`, `render_composition(comp, camera, rv=rv, cg=cg)`
devuelve RGB de arriba abajo. `read_layer_rgba(layer, camera, rv=rv, cg=cg)`
devuelve RGBA recto, con la primera fila abajo. Los efectos dan la misma
imagen por las dos y por una `Scene`; solo el ruido y las rejillas de
píxeles, que siguen las filas de la textura, cambian de una ruta a otra.
