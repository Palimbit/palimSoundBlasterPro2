# Documentación

[Inicio](../README.md) · [Uso](usage.md) · [Estado](project-status.md) · [Licencias](licensing.md)

## Para empezar

| Documento | Qué resuelve |
|---|---|
| [Estado del proyecto](project-status.md) | Qué está implementado, qué se ha ensayado y qué falta. |
| [Guía de uso](usage.md) | Herramientas, dependencias, simulaciones y lectura de resultados. |
| [Obtener el firmware](firmware.md) | Repositorios, commits, compilación de AS31, ensamblado Creative y hashes de comprobación. |
| [Tarjeta, XT y plataformas](xt-target-boundary.md) | MiSTer/EP4CE55 con DeMiSTify, opciones al compilar y prevención de duplicaciones. |
| [Segmentación de audio y reset](audio-timing.md) | Fidelidad bit a bit, calendario de eventos, etapas aritméticas y sincronizadores de reset. |
| [Integración experimental MiSTer](mister-integration.md) | HPS/SD/OSD, DMA1/IRQ3, OPL compartido, volumen independiente y fitting con rutas internas cualificadas. |
| [Auditoría de E/S MiSTer](mister-io-audit.md) | 4 entradas y 50 salidas heredadas, pines, modos compartidos y restricciones externas pendientes. |
| [Pruebas de placa MiSTer](mister-board-validation.md) | Protocolo pendiente de ejecución: carga física, ambas ROM, DMA/IRQ, audio y resets. |
| [Diagnóstico DOS del DSP](dos-probe.md) | SBPROBE para 8086: reset, versión, 256 ecos y errores acotados; cualificado con ambos firmwares en RTL. |
| [Composición de producción](production.md) | Un JT8051, menú frío, contrato con el XT y audio económico a 50 MHz. |
| [Cargador y memoria de firmware](firmware-store.md) | Contrato síncrono, 4/8 KiB, comprobaciones, reset y memoria Intel explícita. |
| [Alcance de fidelidad](fpga-fidelity-scope.md) | Qué comportamiento conservar y cómo usar equivalentes de los circuitos. |
| [Licencias](licensing.md) | MIT/GPL por archivo, dependencias fijadas y firmware excluido. |
| [Contribución y Git](contributing.md) | Cambios reproducibles y preparación del contenido versionado. |

## DSP, firmware y periféricos

- [Consumo como submódulo](submodule.md): destino Git, fuentes genéricas,
  dependencia JT8051 y adaptador MiSTer/PCS86 separados.
- [PCM compacto](compact-pcm.md): nivel, DC, volumen previo a saturación,
  filtros conservados y procedencia del build probado.

- [Interfaz del prototipo](interface.md), [alternativa MCU](mcu-alternative.md),
  [perfiles y reset](profiles.md), [tarjeta digital](card.md).
- [ADPCM](fidelity.md), [streams y modos rápidos](streams.md),
  [causa de las diferencias](adpcm-cause.md), [límites DMA/IRQ](limits.md).
- [OPL2 y espera de bus](opl.md), [envolventes CMS](envelopes.md),
  [captura ADC variable y DMA](adc-dynamic.md).

## Audio

- **Recorrido actual:** [cadena hasta PCM](audio-chain.md),
  [respuesta global](audio-response.md), [transitorios y márgenes](audio-transients.md).
- **Fuentes nativas:** [CMS complejo](cms-complex.md),
  [prefiltro CMS](cms-prefilter.md), [alias CMS](cms-alias.md),
  [alineación OPL/CMS](opl-alignment.md), [DAC nativo del MCU](native-dsp-audio.md).
- **Bloques y alternativas:** [DAC lineal](dac-linear.md),
  [mute y acoplamiento](dac-switched.md), [volumen](dac-volume.md),
  [mezcla](mixer-equiv.md), [apertura temporal](audio-aperture.md),
  [FIR](audio-decimator.md), [normalización PCM](audio-normalize.md).
- **Entrada de micrófono:** [previo aislado](mic-input.md),
  [contraste AGC en SPICE](agc-spice.md).

## Fuentes, herramientas y evidencia

[Investigación](research.md) · [Etapas analógicas](analog-stages.md) ·
[Herramientas y límites de confianza](toolchain.md)

Los archivos `*-validation.json` registran resultados, alcance y hashes de
revisiones concretas. No deben interpretarse como una ejecución nueva del
checkout actual. Los directorios de trazas `*-evidence/` son productos locales
excluidos de Git; se generan mediante las herramientas de cada hito.
La guía de uso explica los requisitos de reproducción.

Los documentos de hitos anteriores se conservan por trazabilidad. Para las
decisiones vigentes prevalecen el estado consolidado y los contratos actuales;
el [registro histórico](history/development-log-2026-10-20.md) no es una guía
de instalación ni una afirmación de compatibilidad actual.
