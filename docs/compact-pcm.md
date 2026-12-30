# Salida PCM compacta

[Producción](production.md) · [Submódulo](submodule.md) ·
[Procedencia y evidencia previa](compact-pcm-provenance.json)

La ruta `sb_audio_pcm` conserva filtros DSP, OPL y CMS, unión de tramas,
muestreo grueso y FIR antialias de `sb_audio_economy`. Sustituye la red pasiva
final y la normalización por `sb_pcm_output`: eliminación de DC con bits de
guarda, escala de un voltio equivalente, volumen digital y saturación PCM16.
La escala es una decisión de integración, no una calibración física.

El volumen se aplica **antes de saturar**. El DC se elimina antes de la
conversión para evitar que la componente unipolar del DAC consuma margen y
recorte muestras antes del eliminador de DC de una plataforma posterior.
Los filtros y el antialias permanecen; quitar la red final sí cambia su
respuesta espectral. Esta ruta no se presenta como equivalente bit a bit al
modelo completo de la salida analógica.

## Procedencia

Adaptación de fuentes propias MIT de
[`Palimbit/OlivettiPCS86`](https://github.com/Palimbit/OlivettiPCS86), introducidas
en `49ba3189dc6f9819de251aaa0f8ae1b090c6faa1` y consultadas en
`67dc15c9dde9c3bbabec7798d1421cd641ebf447`:

| Origen | Destino genérico |
|---|---|
| `rtl/platform/pcs86_card_audio_pcm.sv` | `rtl/analog/sb_audio_pcm.sv` |
| `rtl/platform/pcs86_card_pcm_output.sv` | `rtl/analog/sb_pcm_output.sv` |
| `tests/platform/pcs86_card_pcm_output_tb.sv` | `tests/sb_pcm_output_tb.sv` |
| `tests/platform/pcs86_card_audio_compare_tb.sv` | `tests/sb_audio_pcm_compare_tb.sv` |

Se conservan SPDX y procedencia en las cabeceras. Sólo se neutralizan nombres
de módulo y se añaden avisos de origen; las ecuaciones importadas no cambian.
La sincronización del volumen y la retirada de su segunda atenuación proceden
de la opción `--pcm-output` de `tools/stage-sound-sd-bios.py` del donante.
Aquí son conexiones explícitas del adaptador, no parches de texto necesarios
en el proyecto consumidor. No se importa el cargador de BIOS ni se cambia
ningún archivo o build estable del donante.

## Evidencia previa y nueva

`docs/mister-compact-audio.json` del donante registra tests a 48/96 kHz,
comparación de cadenas a 48 kHz y fitting MiSTer con 32.842 ALM, 496 bloques
RAM y 77 DSP; frente a la variante previa ahorra 719 ALM y 8 DSP.
Es evidencia del **core MiSTer completo de aquel build**. No es una estimación
de recursos del periférico aislado ni del commit nuevo.

También recoge el informe del propietario del 25 de octubre: AdLib, Sound
Blaster y PC Speaker se escuchan bien. No especifica de nuevo conector ni
ambos perfiles de firmware, y no constituye una medición de distorsión o
compatibilidad exhaustiva. La prueba adicional SBDAC fue dispensada, no pasada.

Las pruebas nuevas se identifican en [el recibo de submódulo](submodule-validation.json):
conversión PCM a ambas tasas, cadenas DSP/OPL/CMS y mezcla, volumen, silencio,
cadencia, tags y banda alta; controles que rechazan ganancia incorrecta,
silencio ignorado y saturación con wrap. El ensayo nativo del adaptador cubre
carga de ambos DSP, DMA/IRQ, volumen sincronizado, ausencia de atenuación
duplicada y separación del PC Speaker. Las pruebas físicas anteriores no se
atribuyen automáticamente al nuevo commit renombrado.
