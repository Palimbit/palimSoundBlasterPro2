# Licencias y dependencias

[Inicio](../README.md) · [Documentación](README.md) · [Uso](usage.md)

La licencia se determina **por archivo**. Los ficheros propios del proyecto
son GPL-3.0-or-later desde el 9 de diciembre de 2026 (antes, la mayoría eran
MIT); el `LICENSE` de la raíz es el texto de la GPL versión 3. La licencia
raíz no cambia la de las dependencias ni la del material de referencia. Los
documentos fechados y los registros de validación anteriores describen la
licencia de su momento y se conservan tal como se escribieron.

| Material | Tratamiento |
|---|---|
| RTL, bancos, herramientas, proyectos de síntesis y composiciones propios (SPDX GPL-3.0-or-later) | [GPL versión 3](../LICENSE), con la opción de versiones posteriores indicada en cada archivo. |
| PCM compacto adaptado de Palimbit/OlivettiPCS86 (cuatro ficheros con SPDX MIT) | [Licencia MIT](../LICENSES/MIT.txt), conservada con su procedencia. |
| JT8051 externo | Jose Tejada Gomez (Jotego), JTCORES; GPL-3.0-or-later; consumido sin modificar y fijado por manifiesto. |
| JTOPL2 externo (FM de la tarjeta Pro 2) | Jose Tejada Gomez (Jotego), [jotego/jtopl](https://github.com/jotego/jtopl); GPL-3.0-or-later; **incluido sin modificar** en `rtl/jtopl` con su `LICENSE` y fijado por [manifiesto](../config/jtopl2-dependency.json). |
| SAA1099 externo | Sorgelig; su cabecera reconoce SAA1099.v de Miguel Angel Rodriguez Jodar y SAASound de Dave Hooper. GPL-2.0-or-later en su cabecera; composiciones compatibles GPL-3.0-or-later. |
| OPL2 y adaptador externos usados en los ensayos | LGPL-3.0-or-later y GPL-3.0-or-later según archivo; preparación adaptada preexistente, sólo lectura. |
| Referencia Snark Barker | README declara CC BY-SA 4.0; el inventario recoge evidencia por archivo. No se copia al repositorio propio. |
| ROM Creative/Anchor | No se distribuyen ni se consideran cubiertas por las licencias anteriores. Uso local identificado; disponer de un archivo no concede derechos de redistribución. |
| Macromodelos y herramientas descargadas | Material local bajo sus propios términos; excluido de Git y de las entregas de fuentes. |
| Modelo de RAM Intel `altera_mf.v` | Biblioteca de simulación de Quartus Lite 21.1, utilizada localmente y con hash registrado; no distribuida. La instancia del cargador es propia. |

## Revisiones fijadas

| Dependencia | Referencia |
|---|---|
| Snark Barker | `56ed836bd18a120ae084216a1a2f9f8f1fc77076` — `reference-inventory.json`. |
| Desensamblados sb-firmware | `a45580807f0aaec4469977e6b8a9d32f060319c9` — `sbv202.asm` y `anchor_modded.asm`; sólo referencia local. |
| JT8051 / jtcores | `f64dbe2fd4a93df954d74248bf65b4abe8d97a57` — preparador y manifiestos locales. |
| JTOPL2 / jtopl | `7ac0c819ad274e208206f2acccbbde80aa06ed1a` — copia en `rtl/jtopl`, SHA-256 por fichero en `jtopl2-dependency.json`. |
| SAA1099 / SAM-Coupe_MiSTer | `9888045b41b0a9a51cf6a1c56dc7fde6d3e9d264` — `cms-dependency.json`. |
| Integración MiSTer | Snapshot `mister-video-fifo-20261022-r1`, hashes de 407 entradas y RBF preservado; [detalle](mister-integration.md). |
| OPL2 upstream (gtaylormb/opl2_fpga) | `e1abf4b83052be781d74b2e3e4c76bc641d7328e` — clon local en `reference/`, preparado por `tools/prepare_opl.py`; [manifiesto](../config/opl2-dependency.json). |
| Evidencia OPL de OlivettiPCS86 (antes fpgaMach) | `79f77377df80c7f696925c84900b86d018a3c4f9` — origen de los adaptadores y de la preparación anterior; [detalle y procedencia](opl.md). |

El OPL consumido en los ensayos contiene adaptaciones al upstream; no se
presenta como una copia sin modificar del núcleo original. Las adaptaciones
están en [un parche LGPL-3.0-or-later](../patches/opl2_fpga/0001-palimbit-opl2-adaptations.patch)
y el HDL del sintetizador se obtiene del upstream público, fuera de Git.
Los adaptadores `rtl/opl/adlib/cpu_pcs86_adlib_byte.sv` y `rtl/opl/adlib/pcs86_adlib_timers.sv`
son de Palimbit, GPL-3.0-or-later, importados sin cambios de OlivettiPCS86.
El texto de la LGPL está en [LICENSES/LGPL-3.0.txt](../LICENSES/LGPL-3.0.txt).

OlivettiPCS86 se llamó fpgaMach hasta octubre de 2026. Los resúmenes JSON de
evidencia conservan el nombre antiguo en claves y textos históricos.

Las identidades de ambas ROM, con nombre, perfil y SHA-256 completo del HEX,
se recogen en [Firmware de los ensayos](../README.md#firmware-de-los-ensayos).
La [guía de obtención y ensamblado](firmware.md) y su
[manifiesto de hashes](firmware-provenance.json) documentan la reproducción
local sin incorporar archivos externos al contenido versionado.

## Firmware y permiso de redistribución

**Creative:** el checkout fijado de
[`schlae/sb-firmware`](https://github.com/schlae/sb-firmware/tree/a45580807f0aaec4469977e6b8a9d32f060319c9)
contiene README y dos ASM, sin archivo de licencia ni concesión explícita de
redistribución en el material revisado. El README los describe como
desensamblados de tarjetas, con finalidad educativa y capaces de regenerar el
código original. La cabecera de `sbv202.asm` atribuye los comentarios a
TubeTime. No se trata de firmware nuevo escrito para este proyecto.
El HEX Creative usado aquí se ensambló localmente con AS31; ese paso no
acredita derechos de redistribución sobre el código original.

**Snark Barker:** su README declara CC BY-SA 4.0 para el trabajo. Esa licencia
permite compartir el material cubierto conservando atribución, enlace de
licencia y avisos, y somete las adaptaciones a sus condiciones de compartir
igual. No lo convierte en MIT.
[Condiciones de CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/).
El `firmware/sb.hex` identificado corresponde al firmware Anchor modificado,
no a una implementación independiente de autoría íntegra acreditada del
proyecto. El inventario no acredita permiso específico de sus titulares
originales para redistribuirlo. La declaración general del README no basta
para resolver los derechos subyacentes de terceros.

Con la evidencia disponible, **no incorporamos `sbv202.asm`, los demás
desensamblados ni los HEX** al repositorio propio. Conservamos enlaces,
commits, hashes y documentación propia. Esto distingue el permiso que consta
del que aún no se ha acreditado; no afirma que cualquier uso sea ilícito.
Que un archivo sea público en GitHub no equivale a una licencia general de
redistribución. [Explicación de GitHub sobre licencias](https://docs.github.com/en/repositories/managing-your-repositorys-settings-and-features/customizing-your-repository/licensing-a-repository).

El proyecto MiSTer generado conserva la BIOS privada del PC de su base. Su
RBF permanece local: los hashes de este repositorio no autorizan distribuirlo.
El firmware DSP se carga desde SD y no está incrustado en ese RBF.

## Importación de PCM compacto

Los dos módulos de PCM compacto y sus bancos MIT se adaptan de
Palimbit/OlivettiPCS86, commit `49ba3189dc6f9819de251aaa0f8ae1b090c6faa1`.
El ajuste de tonos del cualificador deriva de su herramienta MIT
`tools/compare-card-audio.py`. Se conservan avisos y origen; los hashes y
la evidencia previa constan en [PCM compacto](compact-pcm.md).
La composición sigue siendo GPL-3.0-or-later. La exportación como
[submódulo](submodule.md) no incluye el checkout JT8051, SAA1099, OPL2,
microcódigo generado, BIOS ni firmware DSP.

La posterior carga de BIOS desde SD pertenece al core donante. El preparador
histórico de este repositorio aún reproduce un snapshot con BIOS privada;
no debe confundirse con el exportador de fuentes genéricas, que no usa BIOS.

## Qué no debe entrar en Git

Firmware (`.hex`, ROM binaria o sus bytes incrustados), microcódigo generado,
referencias completas, ejecutables, bibliotecas del fabricante, herramientas,
bitstreams y cachés. Los vectores propios y las trazas derivadas no se deben
confundir con autorización para publicar el firmware que los produjo.

La publicación de fuentes no acredita pruebas físicas del commit. La escucha
comunicada por el propietario corresponde al build donante identificado;
no se ejecutaron los EXE de Snark Barker. Para cambiar una dependencia, revisar
su procedencia, licencia, diferencias y pruebas antes de actualizar el pin.
