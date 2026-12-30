# SBPROBE: diagnóstico DOS del DSP

[Integración MiSTer](mister-integration.md) · [Pruebas de placa](mister-board-validation.md) ·
[Evidencia](dos-probe-validation.json)

`SBPROBE.COM` es un programa propio de **786 bytes**, ensamblado para 8086,
que comprueba el DSP en **220h**. Ejecuta reset, lectura de versión, los
256 valores del comando de eco y un segundo reset con nueva lectura de
versión. Acepta Creative 2.02 y Anchor 2.01, con selección estricta opcional.

**Estado:** el binario pasa pruebas locales contra el MCU real en RTL y ambos
firmwares identificados. Su ejecución dentro de un DOS completo y en placa
sigue pendiente. No contiene firmware y no cambia el hardware de la tarjeta.

## Compilar

Se necesitan Python y NASM. La compilación sola no necesita ROM, Unicorn ni
herramientas FPGA:

```powershell
python -X utf8 tools/build_dos_probe.py --output build/dos-probe-local
```

Se generan `SBPROBE.COM`, el listado y `build.json` con las versiones y hashes.
Si NASM no está en PATH ni en la ubicación local de MSYS2, pasar
`--nasm C:/ruta/nasm.exe`.

Con NASM **2.16.03**, SHA-256 del COM:

```text
dfc02298316bfda3e3d1e77e251a0a70bfeef5ace456985f91c87dd50f827880
```

El ensamblador aplica la directiva `cpu 8086`. Las fuentes propias son MIT;
los COM y demás ejecutables generados están excluidos de Git.

## Usar en DOS

Cargar previamente el BIN de firmware desde el menú MiSTer, elegir
`Card=Snark Barker` y el perfil correspondiente, y aplicar reset global si
se cambió la selección. Copiar el COM a una copia del disco de trabajo.
Ejecutarlo **con la reproducción y captura detenidas**, porque reinicia el DSP.

```dos
SBPROBE /C
SBPROBE /A
```

`/C` exige Creative 2.02; `/A` exige Anchor 2.01. Sin argumentos acepta
cualquiera de los dos. `SBPROBE /?` muestra ayuda sin acceder a los puertos.
La utilidad siempre usa 220h y no busca tarjetas en otras direcciones.

Ejemplo para Creative:

```text
SBPROBE 0.1 - DSP at 220h
DSP version (hex): 02.02
PASS: reset, version, 256 echoes, warm reset
```

La versión se muestra como dos bytes hexadecimales; Anchor muestra `02.01`.
La utilidad no cambia el banco elegido en el menú. El segundo reset comprueba
que el DSP vuelve a responder; este programa no inspecciona la retención de
la RAM interna del MCU.

| ERRORLEVEL | Resultado |
|---:|---|
| 0 | Prueba correcta o ayuda solicitada. |
| 1 | Respuesta de reset ausente o diferente de `AAh`. |
| 2 | Argumentos incorrectos. |
| 3 | Tiempo de espera agotado al enviar un comando o leer su respuesta. |
| 4 | Versión distinta de la admitida o del perfil solicitado. |
| 5 | Respuesta de eco incorrecta. |

Las esperas se limitan a 65.535 consultas por operación. Su duración depende
de la CPU; no son un temporizador de milisegundos. El pulso de reset tiene
una espera por instrucciones, pensada para el XT de 10 MHz de esta integración.

## Qué se ha comprobado localmente

El mismo COM se ejecuta en modo x86 de 16 bits con
[Unicorn 2.1.4](https://www.unicorn-engine.org/docs/tutorial.html). Sólo se
interceptan la consola y salida DOS mediante `INT 21h`. Cada `IN` y `OUT`
de una prueba positiva se envía a Icarus y al **`sb_card_mcu` de producción**,
su puente e IRAM, JT8051 sin modificar y una ROM privada identificada.
La prueba no sustituye las respuestas del firmware por una tabla de comandos.

- Creative con `/C` y sin argumentos; Anchor con `/A` y sin argumentos:
  **1.024 ecos** correctos en total, con reset y versión antes y después.
- Ayuda y dos errores de argumentos sin accesos de hardware.
- Seis controles negativos: dos selecciones de perfil equivocadas, DSP siempre
  ocupado, ausencia de datos, un eco alterado y puertos de dispositivo ausente.
  Se comprueban los códigos de salida previstos.
- El servidor RTL rechaza cualquier sobrescritura del buzón del MCU; el
  ejecutor rechaza accesos a otros puertos o servicios DOS de archivos.

La simulación añade 250 ciclos del reloj de tarjeta de 50 MHz tras cada acceso. Es una comprobación
funcional del programa y del DSP, **sin precisión de ciclos x86**. No ejecuta
el núcleo PC completo, un kernel DOS, PIC/DMA, el cargador HPS ni el backend
de audio. Las pruebas físicas B03/B04 y la parte de reset de B10 siguen
pendientes aunque el diagnóstico ya esté preparado.

Para repetir la cualificación se necesitan además las dependencias MCU ya
identificadas por el proyecto y ambos firmwares locales:

```powershell
python -m pip install --no-deps --only-binary=:all: --target work/dos-probe-deps unicorn==2.1.4
python -X utf8 tools/qualify_dos_probe.py --output build/dos-probe-tests-local --negative-controls
```

El recibo versionado identifica fuentes, microcódigo, imágenes por hash,
ensamblador, biblioteca de CPU y cada resultado. Las ROM y las dependencias
descargadas permanecen fuera de Git. El fitting anterior se conserva: esta
etapa sólo añade el diagnóstico y su banco de pruebas, sin cambios de RTL
funcional, relojes o backend MiSTer.
