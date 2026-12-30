# Contribución y preparación de Git

[Inicio](../README.md) · [Documentación](README.md) · [Uso](usage.md) · [Estado](project-status.md)

El proyecto es independiente de OlivettiPCS86 (antes fpgaMach). Las reglas
de trabajo están en esta guía; el alcance de la tarjeta y las plataformas se describe en
[la frontera con el XT](xt-target-boundary.md).

## Rutas locales

Las herramientas no contienen rutas de una máquina concreta. El único checkout
externo es el core MiSTer anfitrión, que sólo necesita `tools/stage_mister.py`.
Se indica con `--core`, con la variable `PALIM_MISTER_CORE` o con la clave
`mister_core` en `work/local-paths.json` (no versionado).

El OPL2 se prepara desde el upstream público con `tools/prepare_opl.py`; véase
[OPL2](opl.md). Los resultados registran etiquetas portables (`<repo>/…`,
`<mister-core>/…`; `<pcs86>/…` en evidencias anteriores a esa preparación). `tools/check_repository.py` rechaza rutas absolutas dentro
de un directorio de usuario. Los resúmenes anteriores se redactaron con
`tools/redact_paths.py`; [la tabla de redacción](path-redaction.json) asocia
cada hash original con el redactado.

## Qué se conserva

Git contiene fuentes propias, bancos de prueba, herramientas, proyectos de
estimación, contratos, documentación y resúmenes de validación con hashes.
Las licencias se identifican por archivo; consulta [Licencias](licensing.md)
antes de incorporar material externo.

Las referencias originales, ROM, microcódigo generado, herramientas
descargadas, trazas extensas, compilaciones y paquetes son locales. Las reglas
de [.gitignore](../.gitignore) no autorizan a forzar su inclusión. No se
incorporan firmware ni dependencias HDL externas a la entrega propia, salvo
JTOPL2 en `rtl/jtopl`, sin modificar y fijado por hash.

[.gitattributes](../.gitattributes) conserva los bytes al guardar y recuperar
archivos: los manifiestos identifican fuentes mediante SHA-256. Los nuevos
archivos se escriben con LF; no normalices en bloque las fuentes históricas
sin registrar el cambio y renovar sus comprobaciones.

Los documentos de hitos y el historial conservan resultados anteriores.
Actualiza el [estado consolidado](project-status.md) cuando cambie una
conclusión vigente; evita acumular todo el historial en la portada.

## Antes de preparar cambios

Para consumo como submódulo, el punto de entrada es
[el exportador de fuentes](submodule.md). Su perfil genérico no requiere el
core PCS86 ni BIOS. La ruta compacta se comprueba con
`tools/qualify_compact_pcm.py --output build/pcm-local --negative-controls`;
su síntesis con `tools/synthesize_production.py --output build/area-local --compact-only`.
Antes de publicar una revisión ejecutar también `tools/check_git_history.py`:
comprueba los blobs de todo el historial alcanzable, además del índice final.

```powershell
python -X utf8 tools/check_repository.py
```

La revisión comprueba los archivos candidatos que Git no ignora: rutas y
extensiones excluidas, tamaño, avisos SPDX de las fuentes, JSON y enlaces
Markdown locales. También contrasta los 53 archivos de la referencia Snark
Barker si existe localmente. No modifica archivos ni el índice de Git.
No sustituye una revisión de código, de licencias o una auditoría de seguridad.

Al cambiar comportamiento, ejecuta la [simulación básica](usage.md) con
controles negativos y las pruebas específicas del bloque. Si cambia RTL,
repite la síntesis de área correspondiente. Conserva los hashes y distingue
simulación, estimación, fitting y prueba física. Para cambios exclusivos de
documentación, revisa enlaces, exactitud y contenido del índice.

No cambies las referencias fijadas como parte de una limpieza. Un cambio de
dependencia requiere identificar revisión, derechos y efectos en las pruebas.
Mantén separadas la alternativa MCU y el prototipo por comandos; no añadas
infraestructura XT duplicada ni otro OPL para la tarjeta.

## Preparar el índice

Tras revisar los candidatos, añade explícitamente el contenido del proyecto:

```powershell
git add .gitattributes .gitignore LICENSE LICENSES NOTICE.md README.md config docs rtl synth tests tools
python -X utf8 tools/check_repository.py --staged
git diff --cached --stat
git diff --cached --check
```

`--staged` revisa el contenido preparado, incluso si el archivo de trabajo
tiene cambios posteriores. Comprueba el diff antes de crear un commit.
Preparar el índice no crea un commit ni publica el proyecto. La configuración
de un remoto, la publicación y la integración en una máquina son pasos
posteriores y separados.

## Documentar una aportación

Explica el comportamiento que cambia y su motivo, las pruebas realizadas y
los límites que sigan abiertos. Una función prevista debe figurar como tal;
no presentes una opción de diseño como una opción ya conectada al top.
Las variantes de compilación deben eliminar la rama no elegida durante
elaboración y conservar los criterios de fidelidad documentados.
