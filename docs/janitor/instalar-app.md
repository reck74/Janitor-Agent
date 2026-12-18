# Instalar la app de Janitor

Janitor se instala como una app de escritorio. La app, al abrirla por primera
vez, instala el motor en tu carpeta personal (`~/.janitor`) y te deja elegir el
proveedor de IA. No hace falta Docker ni ninguna clave para la instalación base.

> **Windows y macOS:** se compilan y se prueban en CI (la app arranca y se comprueba
> su primera pantalla), pero todavía no se han probado en un equipo real. Si algo
> no cuadra con esta guía, manda lo que veas en la página de versiones.

¿Tienes un Janitor antiguo instalado por terminal (`~/.janitor/janitor-core`)? La
app no lo adopta y se niega a instalar encima. Desinstálalo primero con
[`desinstalar-instalacion-antigua.md`](desinstalar-instalacion-antigua.md).

## 1. Descargar

Todo está en la página de versiones del proyecto:
<https://github.com/reck74/Janitor-Agent/releases/latest>

| Sistema | Archivo |
|---|---|
| Linux (cualquier distribución, x86_64) | `Janitor-linux-x86_64.AppImage` |
| Arch Linux | `janitor-desktop-bin-<versión>-1-x86_64.pkg.tar.zst` (y sus fuentes para `makepkg`: `janitor-desktop-bin-<versión>.src.tar.gz`) |
| Windows (x64) | `Janitor-win-x64.exe` |
| macOS (Apple Silicon) | `Janitor-mac-arm64.dmg` |
| Todos | `SHA256SUMS` (sumas para verificar la descarga) |

macOS con procesador Intel ya no tiene app desde la versión `1.0.4-janitor.1`: las
versiones `0.21.5-janitor.N` anteriores traían un `Janitor-mac-x64.dmg`
experimental, que no recibe más actualizaciones.

En el paquete de Arch, `<versión>` es la etiqueta sin la `v` y con puntos en lugar
de guiones: la etiqueta `v0.21.5-janitor.2` da
`janitor-desktop-bin-0.21.5.janitor.2-1-x86_64.pkg.tar.zst`.

En esa página quedan también `v1.0.0` y `v0.1.x`, de antes de la app: no son esta
app. Usa la marcada como última («Latest»).

Verifica lo que bajaste antes de ejecutarlo (sección 9).

## 2. Linux (AppImage)

```bash
chmod +x Janitor-linux-x86_64.AppImage
./Janitor-linux-x86_64.AppImage
```

Es un único archivo: déjalo donde quieras (por ejemplo `~/Aplicaciones/`). Para
actualizar la app, reemplázalo por el nuevo.

## 3. Arch Linux (paquete)

```bash
sudo pacman -U ./janitor-desktop-bin-<versión>-1-x86_64.pkg.tar.zst
```

- Aparece en el lanzador de aplicaciones como **Janitor**.
- Desde terminal se abre con `janitor-desktop` (no confundir con `janitor`, que
  es el motor; ver sección 6).
- Opciones extra de Electron: una por línea en
  `~/.config/janitor-desktop-flags.conf` (o `$XDG_CONFIG_HOME/janitor-desktop-flags.conf`).
  Las líneas vacías y las que empiezan por `#` se ignoran. Por ejemplo, para
  Wayland nativo:

  ```text
  --ozone-platform=wayland
  ```

- Desinstalar: `sudo pacman -R janitor-desktop-bin`.

**Alternativa: construirlo tú con `makepkg`.** La versión adjunta
`janitor-desktop-bin-<versión>.src.tar.gz`, con el `PKGBUILD` y los tres
archivos que lista a su lado (`janitor-desktop.sh`, `Janitor.desktop`,
`LICENSE`). No trae el AppImage: `makepkg` lo descarga de la misma versión y
comprueba su suma, fijada en el `PKGBUILD`:

```bash
tar xzf janitor-desktop-bin-<versión>.src.tar.gz
cd janitor-desktop-bin-<versión>
makepkg -si
```

> Pendiente de confirmar: en CI se comprueba que el tarball extraído solo, con el
> AppImage ya presente, verifica todas sus sumas (`makepkg --verifysource`); la
> descarga del AppImage desde una versión publicada no se ha ensayado.

## 4. Windows

Ejecuta `Janitor-win-x64.exe` y sigue los pasos. Instala para tu usuario: no hace
falta ser administrador. Crea el acceso **Janitor**.

**SmartScreen.** Windows puede detener el instalador con «Windows protegió su PC».
Pulsa **Más información** → **Ejecutar de todas formas**.

Por qué sale el aviso: el instalador **no está firmado**. Firmar en Windows exige
un certificado de pago y este proyecto no lo tiene. Si no te fías, verifica la suma
SHA-256 (sección 9) antes de ejecutarlo.

## 5. macOS

1. Abre `Janitor-mac-arm64.dmg` (Mac con Apple Silicon).
2. Arrastra **Janitor** a **Aplicaciones**.
3. Abre Janitor desde Aplicaciones.

**Gatekeeper.** La primera vez macOS la bloquea. Dos salidas:

- **Ajustes del Sistema → Privacidad y seguridad**, baja hasta el aviso sobre
  Janitor y pulsa **Abrir igualmente**.
- O desde terminal:

  ```bash
  xattr -dr com.apple.quarantine /Applications/Janitor.app
  ```

Por qué: la app lleva una **firma ad hoc** y **no está notarizada** por Apple (eso
exige una cuenta de desarrollador de pago). Gatekeeper bloquea por defecto todo lo
que no está notarizado.

Si el Mac no tiene Git, el instalador del motor puede abrir el diálogo de las
herramientas de línea de comandos de Xcode: acéptalo y, cuando termine, vuelve a
intentar la instalación desde la app.

## 6. Primer arranque

1. **La app instala el motor.** Verás las etapas de la instalación en pantalla.
   El motor queda en `~/.janitor` (en Windows, `%USERPROFILE%\.janitor`):
   configuración, sesiones, memoria, el código del motor en
   `~/.janitor/hermes-agent` y el Python y las herramientas que usa, también
   dentro de `~/.janitor`. No toca el Python de tu sistema.
2. **Eliges el proveedor de IA.** **MiniMax** es el recomendado y viene
   preconfigurado (modelo por defecto `MiniMax-M3`); necesitas tu propia clave
   API de MiniMax. Puedes elegir otro proveedor si lo prefieres.
3. **El navegador no se instala de entrada.** El navegador que usa el agente para
   navegar (Chromium) se descarga la primera vez que el agente lo necesita: esa
   primera navegación tarda bastante más que las siguientes.
4. **Janitor queda en segundo plano al iniciar sesión.** La instalación deja el
   servicio de fondo del motor arrancando solo cuando entras en tu sesión. Se
   apaga en los Ajustes de la app.

Los aplicativos opcionales (Honcho, n8n, LightRAG, NocoDB, WAHA, Firecrawl, Open
Design) y la memoria local `holographic` no se instalan con la base. Se añaden
después, pidiéndoselos a Janitor. Todos menos Open Design y `holographic` usan
Docker, y solo entonces hace falta. En Windows los que usan Docker no están
disponibles.

## 7. El comando `janitor`

La instalación deja también el comando `janitor`:

- Linux y macOS: `~/.local/bin/janitor`.
- Windows: `%USERPROFILE%\.local\bin\janitor.exe`, con esa carpeta añadida a tu
  `PATH` de usuario.

No instala ningún comando `hermes`.

Abre una terminal **nueva** para que lo encuentre. Usa el mismo home (`~/.janitor`)
y las mismas sesiones que la app:

```bash
janitor                  # Janitor en el terminal
janitor --tui            # la interfaz de pantalla completa
janitor --version
janitor services list    # aplicativos opcionales (Docker; en Windows no están disponibles)
```

## 8. Actualizar

- **Solo se publican versiones etiquetadas.** Ni la app ni `janitor update` siguen
  la rama de desarrollo: siguen el canal de versiones publicadas.
- **El motor:** la app comprueba si hay versión nueva y te avisa. Desde terminal:

  ```bash
  janitor update --check   # solo mira
  janitor update           # actualiza
  ```

  Si todavía no hay ninguna versión publicada, lo dice y no toca nada.
- **La app:** si el motor queda más nuevo que la app, la app te lo dice y te
  lleva a la página de versiones. Descarga la nueva y:
  - Linux: reemplaza el AppImage (Arch: `sudo pacman -U` con el paquete nuevo).
  - Windows: ejecuta el instalador nuevo; se instala encima del anterior.
  - macOS: arrastra la nueva Janitor a Aplicaciones y reemplaza la anterior.

  Tus chats y ajustes no se tocan.

## 9. Verificar la descarga

`SHA256SUMS` lleva la suma SHA-256 de cada archivo de la versión. Descárgalo junto
al archivo y compara.

Linux:

```bash
sha256sum -c SHA256SUMS --ignore-missing
```

macOS:

```bash
shasum -a 256 Janitor-mac-arm64.dmg
grep Janitor-mac-arm64.dmg SHA256SUMS
```

Windows (PowerShell):

```powershell
Get-FileHash .\Janitor-win-x64.exe -Algorithm SHA256
Select-String Janitor-win-x64.exe .\SHA256SUMS
```

Las dos sumas tienen que ser iguales (en Windows sale en mayúsculas; da igual). Si
no coinciden, borra la descarga y no la ejecutes.

## 10. Desinstalar

Primero la app:

| Sistema | Cómo |
|---|---|
| Linux (AppImage) | Borra el archivo `Janitor-linux-x86_64.AppImage`. |
| Arch Linux | `sudo pacman -R janitor-desktop-bin` |
| Windows | Configuración → Aplicaciones → Aplicaciones instaladas → **Janitor** → Desinstalar. |
| macOS | Arrastra `/Applications/Janitor.app` a la Papelera. |

Quitar la app **no** borra el motor ni tus datos. Si quieres borrarlo todo:

1. Si instalaste aplicativos opcionales con Docker, quítalos antes, uno por uno:
   `janitor services uninstall <nombre>` (`janitor services list` te dice cuáles
   tienes).
2. Quita el arranque en segundo plano: `janitor gateway uninstall`.
3. Mueve a la papelera la carpeta del motor. **Ahí están tus sesiones, tu memoria
   y tus claves API (`.env`)**: si quieres conservar algo, cópialo antes.
   - Linux y macOS: `~/.janitor` y el comando `~/.local/bin/janitor`.
   - Windows: `%USERPROFILE%\.janitor` y el comando
     `%USERPROFILE%\.local\bin\janitor.exe`. Si en `%USERPROFILE%\.local\bin` no
     queda nada más, quita esa carpeta de tu `PATH` de usuario (Configuración →
     Sistema → Información → Configuración avanzada del sistema → Variables de
     entorno).
