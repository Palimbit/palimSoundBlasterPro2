# Obtener y comprobar el firmware

[Inicio](../README.md) · [Documentación](README.md) · [Uso](usage.md) · [Licencias](licensing.md)

Esta guía reproduce las entradas locales de los ensayos: Anchor 2.01 desde
el HEX de Snark Barker y Creative 2.02 ensamblado desde su desensamblado.
Git conserva **esta guía y los metadatos de comprobación**, sin los ASM,
HEX, fuentes de AS31 ni ejecutables externos. La procedencia y los límites
de redistribución están en [Licencias](licensing.md).

## Revisiones y huellas

| Entrada | Repositorio | Commit |
|---|---|---|
| Anchor: `firmware/sb.hex` | [schlae/snark-barker](https://github.com/schlae/snark-barker) | `56ed836bd18a120ae084216a1a2f9f8f1fc77076` |
| Creative: `sbv202.asm` | [schlae/sb-firmware](https://github.com/schlae/sb-firmware) | `a45580807f0aaec4469977e6b8a9d32f060319c9` |
| Ensamblador AS31 | [igormichalak/as31](https://github.com/igormichalak/as31) | `9ec8aae078b27f3f0efb10aca2f28eb210a29d4f` |

El [manifiesto de procedencia](firmware-provenance.json) registra tamaños y
SHA-256 completos de los dos firmware, la fuente Creative y los siete
archivos usados para compilar AS31. Solo contiene metadatos.

| Archivo de entrada/salida | SHA-256 de la copia Windows con CRLF |
|---|---|
| Anchor `sb.hex` | `2174ce7def44c6db44f81855e4332d05fb635b6ec55c1bad2ac688ce532ef29d` |
| Creative `sbv202.asm` | `5ab5fb8f571765c5483c3756ad20240acf16847d48b0281183470da94496e20c` |
| Creative `sbv202.hex`, generado aquí | `993ff1e228433339b7f239cd8d147dfa9a258f73e4167bd6b9d3cf70a4693635` |

**Finales de línea:** los blobs originales de Git usan LF; las copias de
trabajo de los ensayos históricos usan CRLF. La receta siguiente fija CRLF
en los clones nuevos y usa AS31 nativo de Windows. Los campos `sha256_lf`
del manifiesto permiten verificar la representación LF. Cambiar los finales
de línea altera el hash textual, aunque la imagen de firmware sea idéntica.
La comprobación binaria del último apartado evita esa ambigüedad.

## Preparar el entorno

Ejecuta los bloques en la misma sesión de **PowerShell**, desde la raíz del
proyecto. Necesitas Git, Python 3 y, para construir AS31, GCC y Bison de MSYS2.
La receta se comprobó con GCC 16.1.0 UCRT64 y GNU Bison 3.8.2.
Los ejecutables se obtienen de tu instalación de herramientas; aquí se
compila AS31 desde fuentes, sin usar un binario descargado del repositorio.

Carga los metadatos y define las comprobaciones:

```powershell
$firmwarePins = Get-Content -Raw docs/firmware-provenance.json | ConvertFrom-Json

function Assert-FileHash($filePath, $expectedHash) {
    $actualHash = (Get-FileHash -Algorithm SHA256 -LiteralPath $filePath -ErrorAction Stop).Hash
    if ($actualHash -ne $expectedHash) { throw "SHA-256 distinto: $filePath" }
}

function Get-PinnedCheckout($repositoryUrl, $checkoutPath, $expectedCommit) {
    if (-not (Test-Path -LiteralPath $checkoutPath)) {
        git clone --no-checkout --config core.autocrlf=true $repositoryUrl $checkoutPath
        if ($LASTEXITCODE -ne 0) { throw "No se pudo clonar $repositoryUrl" }
        git -C $checkoutPath checkout --detach $expectedCommit
        if ($LASTEXITCODE -ne 0) { throw "No se pudo seleccionar $expectedCommit" }
    }
    $actualCommit = git -C $checkoutPath rev-parse HEAD
    if ($LASTEXITCODE -ne 0 -or $actualCommit -ne $expectedCommit) {
        throw "Revisión distinta en $checkoutPath; no se modifica el checkout existente"
    }
}
```

Si ya existe una referencia, la función comprueba su commit y no cambia
sus archivos ni su configuración. Los hashes posteriores comprueban las
entradas utilizadas. Ante una diferencia, detente y revisa su causa;
no cambies los hashes esperados ni la referencia para ocultarla.

## Obtener Anchor 2.01

```powershell
Get-PinnedCheckout $firmwarePins.firmware.anchor.repository reference/snark-barker $firmwarePins.firmware.anchor.commit
Assert-FileHash reference/snark-barker/firmware/sb.hex $firmwarePins.firmware.anchor.hex.sha256_crlf
```

Ese archivo ya es Intel HEX: **no necesita ensamblado**. Se mantiene en su
ubicación original, sin modificarlo. No se ejecuta ningún EXE de Snark Barker.
La coincidencia estática con `anchor_modded.asm` y su versión observada se
documentan en [Alternativa MCU](mcu-alternative.md).

## Obtener la fuente Creative 2.02

```powershell
Get-PinnedCheckout $firmwarePins.firmware.creative.repository reference/sb-firmware $firmwarePins.firmware.creative.commit
Assert-FileHash reference/sb-firmware/sbv202.asm $firmwarePins.firmware.creative.source.sha256_crlf
```

`sbv202.asm` es el desensamblado publicado por TubeTime; no es una nueva
implementación escrita aquí. El `sbv202.hex` usado por este proyecto se
genera localmente a partir de esa fuente.

## Compilar AS31 en una copia de trabajo

```powershell
Get-PinnedCheckout $firmwarePins.assembler.repository reference/as31-source $firmwarePins.assembler.commit
foreach ($sourcePin in $firmwarePins.assembler.sources) {
    Assert-FileHash (Join-Path reference/as31-source $sourcePin.path) $sourcePin.sha256_crlf
}

if (Test-Path work/firmware-local) { throw 'Usa una carpeta de trabajo nueva' }
New-Item -ItemType Directory -Path work/firmware-local/as31 -ErrorAction Stop | Out-Null
Copy-Item -Path reference/as31-source/*.c, reference/as31-source/*.h, reference/as31-source/parser.y -Destination work/firmware-local/as31

# Ajusta estas rutas si MSYS2 está instalado en otro lugar.
$firmwareBuildPath = $env:PATH
$env:PATH = 'C:/msys64/ucrt64/bin;C:/msys64/usr/bin;' + $env:PATH
Push-Location work/firmware-local/as31
try {
    bison -d -o parser.c parser.y
    if ($LASTEXITCODE -ne 0) { throw 'Falló Bison' }
    gcc -O2 -Wall -o as31.exe as31.c run.c lexer.c parser.c symbol.c emitter.c
    if ($LASTEXITCODE -ne 0) { throw 'Falló GCC' }
} finally {
    Pop-Location
    $env:PATH = $firmwareBuildPath
}
```

El parser generado, los objetos y `as31.exe` quedan bajo `work/`. No se
ejecuta el Makefile externo ni se escribe en las fuentes de referencia.
El hash del ejecutable puede cambiar con el compilador: se verifican sus
fuentes y el firmware resultante, sin prometer un ejecutable idéntico.

## Ensamblar Creative y comprobar el resultado

Copia la fuente verificada para que AS31 escriba junto a la copia local:

```powershell
Copy-Item -LiteralPath reference/sb-firmware/sbv202.asm -Destination work/firmware-local/sbv202.asm
Assert-FileHash work/firmware-local/sbv202.asm $firmwarePins.firmware.creative.source.sha256_crlf
& ./work/firmware-local/as31/as31.exe work/firmware-local/sbv202.asm
if ($LASTEXITCODE -ne 0) { throw 'Falló el ensamblado Creative' }
Assert-FileHash work/firmware-local/sbv202.hex $firmwarePins.firmware.creative.hex.sha256_crlf
```

AS31 informa de dos pasadas y genera Intel HEX por defecto. El archivo
esperado tiene **11.546 bytes** y el SHA-256 indicado arriba. El 20 de octubre
de 2026 se repitió la compilación de AS31 y el ensamblado en una carpeta
aislada: el HEX coincidió byte por byte con el utilizado en los ensayos.
Este paso solo ensambla y comprueba archivos; no ejecuta el firmware.

## Comprobar las imágenes decodificadas

La herramienta propia valida los registros Intel HEX y calcula el SHA-256
del espacio de 4.096 bytes, rellenando direcciones no pobladas con `FF`:

```powershell
New-Item -ItemType Directory -Force build | Out-Null
python -X utf8 tools/firmware_identity.py reference/snark-barker/firmware/sb.hex work/firmware-local/sbv202.hex --output build/firmware-local-identity.json
if ($LASTEXITCODE -ne 0) { throw 'Falló la lectura de Intel HEX' }

$firmwareIdentity = Get-Content -Raw build/firmware-local-identity.json | ConvertFrom-Json
if ($firmwareIdentity.images[0].sha256_4k -ne $firmwarePins.firmware.anchor.sha256_image_4k_ff) { throw 'Imagen Anchor distinta' }
if ($firmwareIdentity.images[1].sha256_4k -ne $firmwarePins.firmware.creative.sha256_image_4k_ff) { throw 'Imagen Creative distinta' }
```

| Perfil | Bytes poblados | SHA-256 de la imagen de 4 KiB con relleno FF |
|---|---:|---|
| Anchor 2.01 | 4.095 | `b1aa3b2bcd0747dd61a68bbd626559d780ae7440dc758789351acbeccb051ad4` |
| Creative 2.02 | 4.096 | `ca043adee25ca2414d810fe5678d1c08522ab2035b466dc5ecad072a6d133cf2` |

El informe contiene hashes y comparaciones, sin bytes de firmware. Si usas
otro sistema, una representación LF puede tener distinto hash textual y
seguir coincidiendo en esta imagen binaria. Esa coincidencia no sustituye
la comprobación de procedencia y revisión de la fuente.

Las ROM verificadas pueden usarse en [las pruebas MCU](usage.md). Por ejemplo,
con las demás dependencias preparadas:

```powershell
python -X utf8 tools/qualify_card.py --output build/tarjeta-firmware-local --creative work/firmware-local/sbv202.hex --negative-controls
```

## Mantener los archivos fuera de Git

`reference/`, `work/` y `build/` están ignorados. Comprueba las exclusiones y
el contenido candidato antes de preparar un commit:

```powershell
git check-ignore reference/snark-barker/firmware/sb.hex reference/sb-firmware/sbv202.asm work/firmware-local/sbv202.asm work/firmware-local/sbv202.hex work/firmware-local/as31/as31.exe
python -X utf8 tools/check_repository.py
```

No uses `git add -f` para estas entradas. La disponibilidad de las fuentes
en sus repositorios y su ensamblado local no autorizan a incluirlas en
nuestra entrega. Se versionan únicamente esta documentación y el manifiesto
de metadatos, junto con las herramientas propias de comprobación.
