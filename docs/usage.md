# Guía de uso

[Inicio](../README.md) · [Documentación](README.md) · [Estado](project-status.md) · [Licencias](licensing.md)

Este repositorio permite simular la tarjeta y preparar una integración
experimental MiSTer con fitting medido. Su bitstream local conserva la BIOS
privada del PC; la prueba física y el adaptador EP4CE55/DeMiSTify siguen
pendientes. [Integración y límites actuales](mister-integration.md).
Ejecuta los comandos desde la raíz del proyecto y utiliza un directorio nuevo
para cada ensayo: las herramientas evitan sobrescribir resultados anteriores.

Para preparar el diagnóstico de detección del DSP desde DOS, consultar
[SBPROBE](dos-probe.md). Su compilación sólo necesita Python y NASM; la
cualificación adicional con ambos firmwares y RTL tiene sus propios requisitos.

## Primera prueba, sin firmware

Necesitas Python 3, Verilator 5.x, un compilador C++ y Make. El entorno usado
es Windows con MSYS2 UCRT64; las versiones y particularidades se recogen en
[Herramientas](toolchain.md). La portabilidad completa de las herramientas
avanzadas a otros sistemas está pendiente.

```powershell
python -X utf8 tools/simulate.py --output build/primer-ensayo --negative-controls
```

Este ensayo compila el prototipo por comandos y su interfaz de bytes. Prueba
tres frecuencias, el bus y dos controles negativos. **No ejecuta JT8051 ni
certifica la tarjeta completa.** No necesita ROM, CMS, OPL ni referencias.

La herramienta busca Verilator en el sistema y en
`work/toolchain/ucrt64/`. Para otra instalación puedes indicar:

```powershell
python -X utf8 tools/simulate.py --output build/otro-ensayo --verilator RUTA/verilator --verilator-root RUTA/share/verilator --negative-controls
```

En Windows se añaden las rutas locales de MSYS2 indicadas en el script.
Si tu instalación difiere, revisa esas rutas y la compatibilidad entre
compilador, cabeceras y bibliotecas antes de compilar.
Opcionalmente, en el entorno local probado, se puede reducir el espacio de
compilación evitando las cabeceras precompiladas:

```powershell
$env:MAKEFILES = (Resolve-Path tools/low_disk_make.mk).Path.Replace('\', '/')
```

## Entender el resultado

Abre `build/primer-ensayo/result.json`. Incluye el resultado, las pruebas y
las huellas SHA-256 de las fuentes. Los subdirectorios contienen los registros
de compilación y simulación. Una prueba válida exige:

- Los casos normales terminan correctamente y producen su marca `PASS`.
- Los controles negativos son rechazados por la aserción esperada.
- Los hashes identifican las fuentes realmente ensayadas.

Una compilación correcta, un timeout o un fallo cualquiera de un control
negativo no bastan por sí solos. Conserva el directorio completo para revisar
un ensayo; no lo añadas a Git.

Los resúmenes `docs/*-validation.json` pertenecen a revisiones identificadas.
No son una ejecución automática del checkout actual y sus trazas no se
distribuyen. Los documentos de cada hito indican cómo reproducirlas.

## Preparar la alternativa MCU

Consulta primero [Investigación](research.md), el
[inventario de referencia](reference-inventory.json) y [Licencias](licensing.md).
Las dependencias y ROM se mantienen fuera del contenido versionado.

La [guía de firmware](firmware.md) proporciona el procedimiento para obtener
Anchor y ensamblar Creative con AS31, fijando repositorios, commits y hashes
de fuentes y resultados. Los valores también están en
[firmware-provenance.json](firmware-provenance.json).

| Entrada local | Preparación y alcance |
|---|---|
| `reference/jtcores/` | Checkout completo de Jotego, fijado al commit de `licensing.md`. JT8051 permanece sin modificaciones. |
| `build/mcu-deps/` | Microcódigo de JT8051 generado desde esas fuentes con Go; no es el firmware del DSP. |
| `reference/saa1099/` | `saa1099.sv` y `LICENSE` exactos de [cms-dependency.json](cms-dependency.json); no basta con cualquier versión del núcleo. |
| `reference/snark-barker/` | Referencia intacta en su commit registrado. Su EXE nunca se utiliza. |
| ROM Creative/Anchor | Archivos locales obtenidos con autorización propia; su disponibilidad no implica permiso de redistribución. |

Comprueba las ROM antes de preparar las pruebas. Los SHA-256 completos de
`sbv202.hex` (Creative 2.02) y `sb.hex` (Anchor 2.01) están en la
[tabla de firmware del README](../README.md#firmware-de-los-ensayos).
En PowerShell:

```powershell
Get-FileHash -Algorithm SHA256 RUTA/sbv202.hex
Get-FileHash -Algorithm SHA256 RUTA/sb.hex
```

Se calcula la huella de todos los bytes del archivo Intel HEX, sin convertirlo
ni normalizar sus finales de línea. Otro formato textual puede dar un hash
distinto aun conteniendo las mismas instrucciones; la huella de una imagen
binaria de 4 KiB tampoco es intercambiable con la del archivo HEX.
Las copias locales verificadas ocupan 11.546 y 11.544 bytes, respectivamente.

Para un clon nuevo, puedes obtener JT8051 y fijar su revisión así:

```powershell
git clone https://github.com/jotego/jtcores.git reference/jtcores
git -C reference/jtcores checkout --detach f64dbe2fd4a93df954d74248bf65b4abe8d97a57
```

Con ese checkout y Go instalado, prepara una sola vez:

```powershell
python -X utf8 tools/prepare_mcu.py --output build/mcu-deps
python -X utf8 tools/prepare_cms.py
```

Puede indicarse `--go RUTA/go`. La generación verifica el commit y registra
hashes; Go puede necesitar descargar sus dependencias en la caché local.
El preparador CMS descarga únicamente el HDL y la licencia fijados, y
comprueba sus hashes antes de guardarlos bajo `reference/saa1099/`.
No se proporciona un instalador automático de firmware ni de todas las
dependencias externas.

Después, con CMS y ambas ROM disponibles:

```powershell
python -X utf8 tools/qualify_card.py --output build/tarjeta-local --creative RUTA/sbv202.hex --negative-controls
```

`--anchor` permite indicar otra ubicación del archivo Anchor; por defecto usa
`reference/snark-barker/firmware/sb.hex`. Este ensayo digital compara ambos
perfiles a 50 y 28,125 MHz. Usa modelos de bus externos para OPL/CMS; no
representa una validación acústica de sus núcleos. Véase [Tarjeta](card.md).

Las pruebas avanzadas conservan rutas concretas del entorno de investigación:
MSYS2, Verilator local, `build/mcu-deps/` y, en algunas, ROM identificadas bajo
`work/firmware-compare/`. No todas ofrecen parámetros para sustituirlas.
Revisa `--help` y las entradas del script antes de reproducir un hito.

## Audio y análisis numérico

Los análisis numéricos usan NumPy y, cuando dibujan gráficas, Matplotlib. Los
scripts contemplan una instalación local bajo `work/plot-deps/`:

```powershell
python -m pip install --target work/plot-deps numpy matplotlib
```

Este comando instala las versiones disponibles en tu entorno; no fija por sí
solo el entorno histórico. Los informes de cada ensayo son la referencia para
las herramientas y fuentes que se utilizaron.

Empieza por [Cadena de audio](audio-chain.md) y continúa con
[respuesta](audio-response.md), [transitorios](audio-transients.md) y
[captura ADC](adc-dynamic.md). Cada guía delimita sus estímulos, métricas,
dependencias y resultados. Los modelos de circuito y las herramientas SPICE
sirven como referencia local de contraste.

Las pruebas y síntesis con FM real necesitan el OPL2 adaptado. Se prepara
una vez desde el upstream público, fuera de Git:

```powershell
git clone https://github.com/gtaylormb/opl2_fpga.git reference/opl2_fpga
python -X utf8 tools/prepare_opl.py
```

`tools/opl_context.py` verifica `build/opl-deps` y los adaptadores de
`rtl/opl/adlib/` contra [el manifiesto](../config/opl2-dependency.json). La prueba
básica no lo necesita. Origen, parche y licencias: [OPL2](opl.md).

## Estimar recursos

Las herramientas de síntesis usan la instalación local de Quartus Lite 21.1
indicada en [Herramientas](toolchain.md). Por ejemplo:

```powershell
python -X utf8 tools/synthesize.py --output build/area-prototipo
python -X utf8 tools/synthesize_card.py --output build/area-tarjeta
```

El segundo requiere las dependencias MCU/CMS preparadas. Son ejecuciones de
**Analysis & Synthesis**, sin fitting, temporización final ni bitstream. Los
dispositivos de estimación y las exclusiones aparecen en cada informe; no
equivalen a todas las placas destino ni al consumo de XT más tarjeta.

## Elegir placa, audio y firmware

La selección independiente MiSTer/EP4CE55-DeMiSTify y audio detallado/equivalente es
un [contrato de diseño](xt-target-boundary.md). La composición final y la
ruta equivalente económica están pendientes: no existe aún un comando de
compilación de placa ni un `--target` operativo.

El selector Creative/Anchor sí está ensayado en la composición de perfiles.
Solo cambia con reset global de la máquina; el reset del puerto DSP conserva
perfil e IRAM. [Perfiles](profiles.md) detalla la conexión prevista al menú.

Para revisar lo que entrará en Git, usa la [guía de contribución](contributing.md).

El [cargador local de firmware](firmware-store.md) ya dispone de memoria y
protocolo de carga. Su adaptación al lector de archivos y al menú de cada
plataforma permanece pendiente; no sustituye el cargador SD del core XT.
