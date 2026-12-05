# La rama fix-manimgl: qué entró en main, qué no y por qué (2026-12-05)

Lo escribe el coordinador de la revisión, en la máquina Linux (Ryzen 7 9700X, GPU AMD dedicada, RADV, Mesa 26.2.8,
Python 3.14.8). El dueño pidió que cada decisión quedara escrita con su motivo; este archivo es ese registro. Los commits
llevan los mismos motivos con más detalle.

## 1 · Qué era la rama

`fix-manimgl` eran 49 commits sobre `main` (`ef2c00b`), escritos el 2026-11-30 en otra máquina (Ryzen 5 5600G)
mientras se adaptaban a Janim unas skills sacadas del código de los vídeos de 3b1b. Cada commit arreglaba un problema
que esas skills tenían que rodear. Los escribieron diez agentes, una zona cada uno, con una instrucción que importa para
lo que sigue: el dueño no estaba disponible, así que decidieron solos, con una sola regla suya («evita lo que falla por
diseño»). El ManimGL que midieron es el fork del dueño, `manimgl_3b1b` (github zavden/manimgl_3b1b: upstream
`fafa083`, el renderer posterior a WebGPU, más arreglos para correr los vídeos de 3b1b). Los mensajes lo llaman «the fork
at b73d53ff», un hash que no está en su historia publicada.

## 2 · Cómo se revisó

- Tres revisores, uno por zona (la escena y las animaciones compuestas; el renderer, el compositor y los efectos; los
  mobjects, la geometría y los números), y el coordinador para los ocho commits de documentación. Cada hallazgo de un
  revisor lo volvió a ejecutar el coordinador antes de creérselo.
- Referencias ejecutadas, no recordadas: ManimGL 1.7 (`manim_3b1b` en `08c5586e`, la versión que porta Janim),
  ManimGL master (`new_manimgl` en `9d57bcf9`), el fork del dueño (`manimgl_3b1b` en `014db0f2`) y ManimCE 0.22.0.
- Tests en la punta de la rama: 28 de 29 ficheros en verde. El rojo, `test_hull_norms`, afirmaba que BLAS y la norma
  escrita a mano coinciden «en esta máquina»: cierto en el 5600G y falso aquí (difieren 424 de 4000: OpenBLAS elige otro
  núcleo en Zen 5 con AVX-512), que es justo el motivo por el que el commit tenía razón. Contra `ef2c00b`, 17 de los 19
  ficheros de test nuevos se ponen en rojo, como deben (`test_z_index` fija un diseño y pasa en los dos). Los 10 ficheros
  anteriores pasan en los dos, y la rama no edita ninguno.
- Frames (el arnés, 640×360 a 10 fps, las 140 escenas de ejemplo): 113 idénticas y 27 distintas. Las 26 que predecían
  los mensajes están todas, y las escenas afectadas, selladas en 12 puntos de la cadena, cambian exactamente en el commit
  que las anuncia. La única sorpresa, `Formulas` (un píxel por un nivel), se bisecó hasta el commit del orden de dibujo.
  El tiempo total de render no cambia (129,5 s frente a 128,9 s).

## 3 · Los veredictos

35 commits estaban bien tal como venían. Ocho necesitaron un arreglo (sección 4). Cinco eran cambios de diseño que nadie
había consultado al dueño, y se decidieron así.

### 3.1 Orden de dibujo miembro a miembro (`3417653`, con `744576b`): se queda

Dentro de un tramo de un grupo, cada miembro dibuja ahora su relleno antes que su contorno; antes un tramo dibujaba
todos los rellenos y luego todos los contornos, así que el contorno de un miembro anterior caía sobre el relleno de uno
posterior (un halo agrupado oscurecía su texto; el borde de una tarjeta se veía a través de la tarjeta puesta encima).

Por qué se queda: ManimCE dibuja miembro a miembro, y también el renderer WebGPU de ManimGL (el de upstream, no solo el
del fork: su `can_follow` deja compartir un dibujo solo a miembros sin relleno o agrupados con `draw_fills_together`).
El orden de ManimGL 1.7 es un efecto secundario de su lienzo de winding por lotes, no un diseño declarado. El coste,
medido aquí con 400 cuadrados con relleno y contorno girando a 1280×720, es +0,7 %.

Lo que cuesta: Janim.jl tenía el orden de GL 1.7, así que porta el mismo cambio en esta ronda. Y los vídeos aprobados
del dueño, si se vuelven a renderizar, cambian en los sprites arcade: cada pieza tapa ahora la tinta de la que tiene
debajo, así que el jefe pierde la línea de los hombros y la nave el contorno del fuselaje. Conservar el aspecto aprobado
es un cambio en el `kit/arcade.py` de los proyectos, no en el motor.

### 3.2 `number.animate.set_value(n)`: deforma, como antes (`ee2abca` revertido)

La rama lo hacía contar. ManimGL 1.7, el fork del dueño, ManimCE 0.22 y Janim.jl deforman los glifos; contar costaba
2,27 ms por frame frente a 0,029 ms; y contar ya tiene sus nombres (`ChangeDecimalToValue`, un updater con `set_value`).
Janim.py no debería apartarse de las tres referencias en una línea que escribe cualquier alumno de Manim. Lo que de
verdad estaba mal se arregla en su lugar: tras la deformación el número termina siendo `DecimalNumber(n)` (su valor, su
cadena y su número de glifos), cosa que `ef2c00b` no hacía.

### 3.3 `play(..., lag_ratio=x)` sobre un grupo: no hace nada, como en ManimGL (la parte de lag de `c6e07bd` revertida)

La rama hacía que un `lag_ratio` escrito por `play` reconstruyera los tiempos de un grupo. ManimGL 1.7, el fork y
ManimCE lo ignoran, y la reconstrucción llegaba a toda animación que es un grupo por dentro: con `lag_ratio=0.5` las
líneas de Flash se escalonaban, los anillos de Broadcast cambiaban de tiempos y `ShowPassingFlashWithThinningStrokeWidth`
pasaba de 1 s a 2 s. El código de 3b1b pasa un `lag_ratio` a `play` 63 veces, 44 de ellas junto a otras animaciones, para
las que va ese desfase. Con ella se fueron `77ff9fc` (que solo parcheaba el caso de Succession) y la parte de lag de
`d3e3b5f`. Se queda el `time_span` del grupo, que ManimGL master respeta desde `b44ba3d4` y del que depende el código de
3b1b (`LaggedStartMap(..., time_span=...)`).

### 3.4 Una Succession trae el mobject de cada animación en su turno (`5ec1042`): se queda

ManimGL añade el grupo entero cuando empieza el play, así que los mobjects de los turnos siguientes estaban en escena a
opacidad plena antes de su turno, desaparecían y volvían a aparecer con el fundido (11 momentos así en los vídeos
aprobados). ManimCE añade cada uno en su turno, y ahora Janim también; además cada turno empieza y termina en orden,
aunque dure menos de un frame.

### 3.5 Un degradado con `direction=`: se queda, con rampa lineal (`e1bc405` cambiado)

La rampa de la rama mezclaba los colores por cuadrados (el `interpolate_color` de ManimGL 1.7), así que una rampa de
negro a blanco salía como 255·√t, unos 180 a mitad de camino. ManimGL master, de donde viene la opción, mezcla el
degradado del relleno linealmente en su shader, y ManimCE mide 13/64/128/191/242 en t = .05/.25/.5/.75/.95; las dos
lecciones que la usan quieren una rampa de luma. A lo largo de una dirección los colores se mezclan ahora linealmente;
sin `direction=` nada cambia (los degradados por punto siguen con los cuadrados de ManimGL 1.7, de los que dependen los
trazos arcoíris).

## 4 · Los ocho arreglos

| Commit arreglado | Qué estaba mal | Arreglo |
|---|---|---|
| `46bdcfa` | la "i" y la "-i" de ComplexPlane, unos 0,1 a la izquierda de donde las dibuja ManimGL 1.7 (su `get_center()` es una vista de la caja, así que su recentrado no mueve nada) | sin recentrar: esquina, como toda etiqueta |
| `e9bb08a` | `cloud.match_style(Square())` lanzaba error; una nube rechazaba listas planas de puntos que los paths aceptan | match_style toma color y opacidad, sin contorno; una sola regla (`point_rows`) para toda entrada de puntos |
| `d3e3b5f` | un matching transform empezado dos veces copiaba su origen oculto: copias transparentes | no se vuelve a copiar mientras está oculto |
| `5a4f297` (y `5ec1042`) | `Transform(tex["x"], VGroup(3 cuadrados))`: los miembros que añadía `begin` no se dibujaban nunca | la regla de escena se vuelve a aplicar tras `begin` |
| `a46436d` | un play saltado terminaba antes de mover los updaters: 1,6 en vez del 0,6 del render completo | interpolar a 1, mover, terminar (el orden de ManimGL 1.7); la documentación dice que el salto ahorra poco con muchos updaters |
| `5af66bb` | todo `VHS()` por defecto perdía la mitad del corrimiento de color (su intensidad por defecto es 0,5) | `chroma_bleed` por defecto 0,30: un VHS() por defecto corre como antes |
| `58933ab` | un test afirmaba una propiedad de una máquina | imprime cuántas normas difieren aquí |
| `5d37324` | «como en CE y GL»: GL 1.7 solo ordena las raíces, al añadirlas | el texto dice qué ManimGL |

Con ellos fueron otros menores: el docstring de `render_frame_motion` dice qué updaters quedan en la línea de tiempo del
vídeo (los aditivos en dt), el aviso de «sin capa» apunta a la línea del play también desde un turno de Succession, y los
tests ya no citan etiquetas ni un hash que solo existían en la otra máquina.

## 5 · Los frames tras los arreglos

Frente a la punta de la rama se mueven cinco escenas, como se predijo antes de sellar: TrackMatte y LumaMask (la rampa
lineal: el extremo oscuro oculta más, el centro queda hasta 64 niveles más oscuro) y VHSLesson, EffectsGallery y
BroadcastScene (dan una intensidad explícita y el `chroma_bleed` por defecto, así que su corrimiento se duplica: 0,27 y
0,24 frente a 0,15 antes de la rama, el dial maestro haciendo su trabajo). Todo lo demás es idéntico.

## 6 · Lo que queda abierto (TODO.md)

- `ax.get_graph_label` centra su etiqueta en el punto de la curva más `buff`·dirección; ManimGL y ManimCE la ponen al lado
  del punto (`next_to`). La otra máquina la archivó como «por diseño»; espera al dueño.
- `render_frame(S, k / fps)` dibuja dos frames y devuelve el siguiente cuando el reloj queda un ulp corto del tiempo de la
  rejilla (27 % de los k/30). Hay un parche en la otra máquina; mueve el frame de vista previa de 24 lecciones.
- El `rate_func` propio de un grupo y los tramos iguales de Succession (ya en TODO.md, como ManimGL; ManimCE difiere).

## 7 · Janim.jl

El dueño pidió la misma ronda en Julia, y se portó el mismo día: la rama `fix-manimgl` de Janim.jl, con su registro en
`history/2026-12/FIX_MANIMGL_ROUND.md` de Janim.jl. Todo fallo de esta lista que Janim.jl compartía se arregla allí de
la misma manera y con las mismas decisiones; lo que no aplicaba (Janim.jl no tiene rectángulos de Riemann, ni
`time_span`, ni `lag_ratio` en `play!`, ni un `width` asignable) se dice punto por punto. La paridad de las dos
bibliotecas, medida con sus arneses de frames: de los 109 ficheros de ejemplo que tienen una escena en las dos, 85 daban
frames idénticos byte a byte en las dos antes de la ronda y los mismos 85 después, y 14 de ellos son escenas que la
ronda cambió (la Succession, el orden de dibujo, los efectos, el desenfoque ancho, VHS, la rampa lineal, las puntas de
los guiones): las dos bibliotecas las llevaron a los mismos píxeles nuevos.
