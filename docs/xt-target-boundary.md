# Una Sound Blaster fiel para PC XT en MiSTer y EP4CE55

Actualizado el 24 de octubre de 2026. Objetivo confirmado por el usuario:
tarjeta clon SB para un core de PC XT, destinada a **MiSTer y EP4CE55 con
DeMiSTify**. Se conserva la
fidelidad de funciones, tiempos y audio; se evita reproducir infraestructura
que ya proporciona el XT o la placa. No se integra aquí ninguna máquina.

## Destinos que condicionan el diseño

| Destino | Dispositivo de referencia | Consecuencia |
|---|---|---|
| MiSTer / DE10-Nano | Cyclone V 5CSEBA6U23I7 | Presupuesto compartido con el XT y el backend MiSTer. |
| EP4CE55 con DeMiSTify | Cyclone IV E; EP4CE55F23C8 como referencia de síntesis | Presupuesto compartido con XT y controlador DeMiSTify. La revisión de placa, pinout y relojes se concretarán antes del port. |

SiDi deja de condicionar el diseño por decisión del usuario sobre el
presupuesto disponible. MiST tampoco forma parte de los dos objetivos activos.
Las referencias anteriores se conservan como historia, sin presentar una
prueba de encaje o imposibilidad universal en esos dispositivos.
La plataforma MiSTer se referencia a
[DE10-Nano de Terasic](https://www.terasic.com.tw/attachment/archive/1046/Getting_Started_Guide.pdf).
Los modelos de dispositivo no sustituyen la revisión de placa, pines o relojes.

## Propiedad de cada función

| Función | Responsable en el conjunto XT + tarjeta |
|---|---|
| CPU x86, RAM del PC, controlador SDRAM, DMA 8237, PIC 8259 | Core XT existente; la tarjeta solicita DMA/IRQ y participa en sus ciclos. No se añade una segunda copia. |
| 8051 del DSP | Tarjeta: un MCU que ejecuta la ROM seleccionada. Creative/Anchor son alternativas de firmware, no dos DSP simultáneos. |
| OPL2 / AdLib | Una única instancia con propietario definido. Si el XT ya incluye AdLib, compartir/enrutar esa instancia y sus alias; evitar dos decodificadores que respondan a la vez. |
| CMS | Un par de SAA1099 cuando se presenta CMS instalado. Elegir generación interna o externa, sin dos pares activos para la misma tarjeta. |
| Mezcla y filtros de tarjeta | Una ruta equivalente con niveles, polos, mute, estados y saturación pertinentes. No encadenar las alternativas de investigación. |
| Salida física, I2S/delta-sigma y volumen maestro de plataforma | Backend de cada placa. La mezcla con el altavoz del PC no convierte ese altavoz en una fuente pasada por todos los filtros de la SB. |
| HDMI, PLL de vídeo, reescaneo y cambios de frecuencia | Plataforma MiSTer existente. La tarjeta entrega PCM al mezclador común desde su reloj fijo; estas funciones no forman parte del periférico SB. |
| Remuestreo | Un responsable por cada conversión concreta de tasa; coordinar con el backend. Un filtro de tarjeta y un antialias pueden cumplir funciones distintas, no se eliminan por tener nombres parecidos. |
| Captura | Adaptador de entrada de plataforma → escala definida → comparador/8051 y transporte SB. Mantener la función; usar un equivalente del previo/AGC donde sea pertinente, sin resolver transistores en ejecución. |
| Gameport | Mantener tiempos y registros. Posiciones físicas/USB y escalado pertenecen al adaptador; un único dueño del puerto 201h si el XT ya lo implementa. |
| MIDI | UART del 8051 y protocolo SB. No se sustituye por una UART COM del XT sólo porque ambas sean UART. Transporte físico/USB depende de la plataforma. |
| Menú de firmware | Menú de la plataforma → selección ya definida al reset global; reset DSP conserva perfil e IRAM. No se duplica un menú dentro de la tarjeta. |

«Equivalente» requiere comparar la conducta y la respuesta con la referencia.
No significa reducir funciones ni declarar que la entrada analógica original
ya es fiel. Sus limitaciones de calibración permanecen documentadas.

## Frontera de integración MiSTer

El trabajo de tarjeta conecta cargador HPS, E/S, DMA/IRQ y PCM, comparte el
OPL2 y conserva independiente el PC Speaker. Se comprueba la temporización
de los bloques y puentes añadidos. La salida usa el backend de audio existente.

El reescaneo HDMI puede cambiar la frecuencia de vídeo de MiSTer. La tarjeta
continúa en su dominio fijo de 50 MHz; el receptor puede perder y recuperar
sincronía durante el cambio de modo. La prueba de integración comprueba que
ese cambio no reinicie el PC ni el DSP y que el audio se recupere.

Una auditoría completa de HDMI, carga de sus pines o todos los modos de la
PLL es una tarea de plataforma separada. Las limitaciones heredadas se
documentan con su evidencia; no amplían automáticamente la implementación
de la tarjeta ni la presentan como una certificación de todo MiSTer.

## Revisión histórica de la composición de desarrollo

La revisión siguiente corresponde a la composición de desarrollo, con hashes
en `xt-target-boundary.json`. La nueva [composición de producción](production.md)
resuelve los puntos pendientes de separación MCU/prototipo, cargador y selección
de audio; no modifica la máquina anfitriona.

Inspección histórica:

1. **Hay una duplicación de motores en la composición de desarrollo:**
   `sb_card` instancia tanto `sb_card_mcu` como el prototipo `sb_dsp` y permite
   seleccionarlos en ejecución. Sus activaciones son excluyentes, pero eso
   no evita por sí solo sintetizar ambos. La composición final para XT debe
   seleccionar por construcción el camino MCU fiel y conservar el prototipo
   por comandos como herramienta separada. Aún no se ha aplicado ese cambio.
2. **Las dos rutas de audio son alternativas:** `sb_card` usa el sumador
   simple `sb_card_audio`; el banco nativo de `sb_audio_chain` instancia
   directamente MCU, un OPL externo y un par CMS. No encadena ese sumador
   simple delante de la cadena nueva. La cadena nueva tampoco instancia
   `sb_dac_volume` o `sb_mixer_equiv`, que duplicarían polos ya incorporados.
   No se ha encontrado ahí un doble filtrado activo en el banco inspeccionado.
3. `sb_card_opl_system` contiene una instancia del OPL existente; el wrapper
   `sb_card_opl_isa` sólo proporciona el enlace. En un XT que ya tenga OPL
   debe elegirse el wrapper adecuado, no añadir ambas instancias.
4. `INTERNAL_CMS` selecciona mediante `generate` el par interno o las entradas
   externas. Esa alternativa ya está prevista; el valor elegido y su cableado
   deberán comprobarse en la composición final.
5. `sb_mic_linear`, los cálculos de potencia y SPICE no forman parte de la
   cadena nativa inspeccionada. No se añaden al core por existir en el proyecto.
   El previo RTL es una referencia costosa aislada, no la implementación
   final comprometida para las tres placas.

La revisión es del proyecto de tarjeta. **No se ha inspeccionado ni modificado
el core XT de destino**, por lo que una duplicación con OPL/gameport/backend
del anfitrión sigue siendo un riesgo de composición, no un fallo ya observado
en una máquina integrada. OlivettiPCS86 permanece fuera del trabajo y en sólo lectura.

## Área y siguiente trabajo útil

### Selección al compilar, también para MiSTer

El usuario aclara que MiSTer también es destino pleno y que la implementación
debe ser opcional al compilar. Se seleccionarán por separado **placa destino**
(`mister`, `ep4ce55-demistify`) e **implementación de audio** (`equivalent`,
`reference`). MiSTer podrá usar la ruta detallada si cabe, o la equivalente;
no quedará forzado por el antiguo objetivo SiDi.
La ruta económica ya está implementada y contrastada bit a bit con la
referencia, compartiendo multiplicadores sin cambiar filtros o precisión.
Es distinta del antiguo sumador simple y se cualifica a 50 MHz.

Los bloques opcionales se excluirán mediante parámetros/generación constante:
una alternativa no seleccionada no debe consumir lógica. Es distinto de
desactivar un bloque existente desde el menú. El selector Creative/Anchor
puede seguir en el menú de arranque usando un único MCU, sin duplicar motores.

Esta selección queda definida en `config/fidelity-scope.json` y en el parámetro
`ECONOMY` de `sb_card_production`; no se afirma que ya existan
builds completos de las dos plataformas. Las variantes disponibles y sus recursos
se validarán por separado, sin incorporar modelos SPICE a síntesis.

Los mapas disponibles para Cyclone IV usan **EP4CE55F23C8**, ahora el dispositivo
de referencia del objetivo DeMiSTify. Son estimaciones aisladas; no prueban
el encaje del conjunto XT más tarjeta. La cadena detallada de audio ronda 14.000 LE por sí sola
y excluye motores, ROM, bus y XT. La tarjeta digital tiene otro mapa separado.
No se suman sin más como área final, ni se usan para prometer fitting.

La composición y las estimaciones nuevas se detallan en [producción](production.md).
La lista siguiente se conserva como el orden de trabajo de la revisión anterior:

1. Preparar una composición MCU para XT que excluya por construcción el
   prototipo por comandos y el mezclador antiguo cuando se use la ruta nueva.
2. Medir esa composición y una ruta de audio equivalente económica en
   MiSTer y EP4CE55; mantener los modelos detallados como oráculos de error.
3. Revisar multiplicadores anchos, cálculo compartido, ancho fijo y filtrado/
   reducción de tasa. Conservar calidad, alias, niveles y transitorios mediante
   criterios medibles; no quitar filtros a ciegas para reducir LE.
4. Cerrar cobertura funcional DMA, IRQ, captura, gameport y MIDI. La profundización
   en macromodelos analógicos sólo continúa si resuelve una discrepancia que
   afecte a esos objetivos o a la respuesta de audio elegida.

El fitting final requiere el XT completo y cada backend. Esta etapa sólo
prepara contratos, RTL aislado, simulación y estimaciones; no autoriza cargar
placas, publicar o integrar otra máquina. El nuevo
[cargador de firmware](firmware-store.md) se conecta ahora a `sb_card_production`; no cambia las composiciones de
desarrollo inspeccionadas en la revisión histórica.
