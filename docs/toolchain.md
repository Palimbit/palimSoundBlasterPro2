# Herramientas usadas y límites de confianza

Se ejecutaron únicamente herramientas de desarrollo ya instaladas o un
simulador de procedencia identificada, y los simuladores compilados desde las
fuentes propias. No se ejecutó ningún programa del clon Snark Barker.

Verilator portable: paquete MSYS2
`mingw-w64-ucrt-x86_64-verilator-5.050-1-any.pkg.tar.zst`.
La copia previamente archivada en el árbol local de investigación se leyó,
sin modificarla. Su SHA-256 coincide con el registrado por la investigación
previa de OlivettiPCS86:

```
a3adb510e9a5298c0ff563af570a4411ea11fd19f7ecb12c8780c561ff462c86
```

Antes de ejecutarlo se comprobó esa huella, su `.PKGINFO` (MSYS2 CI,
https://www.veripool.org/verilator/, versión 5.050-1 y licencia
LGPL-3.0-only OR Artistic-2.0) y se extrajo el archivo en work/toolchain.
El ejecutable extraído coincide por SHA-256 con la copia usada previamente:

```
8987e8fbc4c0e884e4df18bc716c4bfced2973f84ff124ba63f1a747e8191c10
```

Se intentó contrastar la descarga por HTTPS del repositorio oficial MSYS2;
el entorno rechazó la conexión TLS. No se desactivó TLS ni se descargó desde
otro origen. Por ello esta sesión acredita coincidencia con el paquete local
identificado y revisado, **no** una nueva verificación independiente de la
firma del editor ni un análisis antivirus. Este límite no afecta a que ningún
ejecutable de la tarjeta fue usado. Un usuario que reconstruya debe obtener
su herramienta desde MSYS2 o la distribución oficial de Verilator y comprobar
su procedencia en su propio entorno.

La extracción local se puede reproducir, disponiendo del paquete comprobado:

```powershell
New-Item -ItemType Directory -Force work/toolchain
tar -xf RUTA/AL/PAQUETE.pkg.tar.zst -C work/toolchain
```

La compilación usa MSYS2 UCRT64, GCC C++20 y dos procesos. En Windows se usa
`-D_GLIBCXX_USE_CXX11_ABI=0` por el desacuerdo local entre cabeceras y librería
del compilador; no cambia el HDL. Los temporales se redirigen al ensayo para
no escribir fuera del proyecto.

Síntesis: instalación Intel Quartus Prime Lite 21.1.0 Build 842, situada en
`C:/intelFPGA_lite/21.1`, con soporte de dispositivos Cyclone V y Cyclone IV E.
Es la herramienta local de Intel existente, no un binario aportado por el clon.
Se limita a Analysis & Synthesis y dos procesadores, con salida bajo build/.
No se ejecuta fitter, ensamblador de bitstream, programador ni compilación de
OlivettiPCS86. Las nueve advertencias de síntesis corresponden al resumen y a las
ocho salidas PCM[7:0] constantes a cero (conversión exacta de 8 a 16 bits).

Verilator produce avisos no fatales del banco: escala temporal de módulos,
inicializaciones de variables de test, señales/parámetros no usados y una
conexión de selección intencionadamente abierta en el shell. No se declara
lint limpio. Las aserciones y controles negativos sí se ejecutaron; una salida
fallida o timeout no se acepta como prueba aprobada.
