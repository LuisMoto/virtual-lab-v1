# Guía Paso a Paso: Conectar el Visor VR por Wi-Fi

Esta guía recorre los pasos físicos para que el Quest se conecte al backend por Wi-Fi, sin cable y sin que el backend corra en el mismo equipo. Complementa `02_Backend_Python.md` §10.5, que es la versión resumida, y no sustituye la verificación en el visor: hasta que se ejecute, el escenario inalámbrico figura como **no verificado** en `04_Plan_Maestro_Migracion.md` §5.2.

---

## PASO 1: Confirmar que PC y Quest están en la misma red Wi-Fi (sin aislamiento)

### En la PC (donde corre el backend):

1. Abre **Configuración de Red** (Windows):
   - Haz clic en el icono de Wi-Fi en la esquina inferior derecha del escritorio.
   - Verás una lista de redes disponibles.
   - **Anota el nombre exacto** de la red a la que estás conectada (p. ej., "MOVISTAR_5G", "Mi_Red_Casa", etc.).
   - Confirma que tiene una ✓ o un ✓ indicando que estás conectada.

2. **Obtén la dirección IP de la PC:**
   - Abre **PowerShell** o **Command Prompt** (teclea `cmd` en el buscador de Windows).
   - Escribe este comando y presiona Enter:
     ```
     ipconfig
     ```
   - Busca la línea que dice **"IPv4 Address"** en la sección de tu adaptador Wi-Fi (algo como "Wireless LAN adapter WiFi" o "Ethernet adapter").
   - **Anota ese número**, algo como `192.168.1.50` o `192.168.100.25`. **Este número es importante — lo necesitarás en pasos posteriores.**

### En el Quest:

1. Pon el visor en tu cabeza o sostenlo frente a ti.
2. Abre el **menu principal** (botón Home en el control derecho).
3. Ve a **Configuración** (el icono de engranaje).
4. Busca **Wi-Fi** en el menú de configuración.
5. Selecciona **la misma red** que anotaste en el paso anterior de la PC.
6. Ingresa la contraseña si te lo pide.
7. Espera a que aparezca **"Conectado"** al lado del nombre de la red.

**Verificación rápida de aislamiento de clientes:**
- Si tu router tiene activado "aislamiento de clientes" o "AP isolation", el Quest y la PC no podrán comunicarse incluso estando en la misma red.
- Si después de seguir todos estos pasos el Quest no puede conectar al backend, **entra al router** (generalmente en `192.168.1.1` o `192.168.0.1` en un navegador de tu PC) y busca una opción como "Aislamiento de clientes", "AP Isolation", o "Client Isolation" — **desactívala**.

---

## PASO 2: Aceptar el aviso del Firewall de Windows

### La primera vez que levantes el backend:

1. Windows te mostrará un aviso que dice algo como:
   ```
   "¿Deseas permitir que Python acceda a la red?"
   "Firewall de Windows Defender ha bloqueado algunos características de Python"
   ```

2. Verás dos botones: **"Permitir acceso"** (o botones separados para "Redes privadas" y "Redes públicas").

3. **Haz clic en "Permitir acceso"** o al menos en **"Redes privadas"** (lo importante es que sea "privadas", porque estamos en una red local de laboratorio, no en internet público).

4. Si el aviso desaparece sin que lo hayas visto, **no hay problema** — significa que ya estaba permitido o se permitió automáticamente.

**Si NO ves el aviso:**
- Es posible que Python/uvicorn ya esté permitido en tu Firewall. Sigue al paso 3.
- Si después el Quest sigue sin conectar, es probable que tengas un antivirus/software de seguridad adicional bloqueando el puerto 8000 — en ese caso, agrégalo a las excepciones también.

---

## PASO 3: Levantar el backend y anotar la IP

### En la PC:

1. Abre **PowerShell** o **Command Prompt** (teclea `cmd` en el buscador).

2. **Navega a la carpeta `Backend`** del proyecto:
   ```
   cd C:\Users\arman\Documents\virtual-lab-v1\Backend
   ```
   (Reemplaza `arman` con tu usuario de Windows si es diferente.)

3. **Instala las dependencias** (si no lo has hecho antes):
   ```
   pip install -r requirements.txt
   ```
   - Verás muchas líneas de descarga e instalación. Espera a que termine (puede tomar 1-2 minutos).
   - Cuando termine, aparecerá algo como `Successfully installed fastapi-...` y la línea de comando estará lista de nuevo.

4. **Levanta el servidor:**
   ```
   uvicorn server:app --host 0.0.0.0 --reload
   ```
   - Verás un montón de líneas de salida. Busca un **recuadro con líneas de `=`** (el texto del recuadro está en inglés) que dice algo como:
     ```
     ======================================================================
       Backend reachable on your local network at: http://192.168.1.50:8000
       -> Use that URL as 'backendUrl' (SimulationClient and
          SSEStreamReader, Unity Inspector) to connect the
          VR headset over Wi-Fi.
       'http://localhost:8000' only works if Unity runs on THIS
       same machine (Editor or Quest Link), not from a standalone
       headset connected only over Wi-Fi.
     ======================================================================
     ```

5. **Anota el número de IP que aparece en ese recuadro** (p. ej., `192.168.1.50`). **Este es el número que necesitas para el siguiente paso.**

6. **Deja esta ventana abierta** — el servidor tiene que seguir corriendo mientras pruebes. No cierres ni minimices esta ventana.

**Si algo sale mal aquí:**
- Si ves un error como `ModuleNotFoundError: No module named 'fastapi'`, significa que `pip install` no funcionó — reintenta el paso 3.3.
- Si ves `Address already in use` o `port 8000 already in use`, significa que algo más ya está usando el puerto 8000 — cierra otras apps o reinicia la PC.
- Si ves un error de `Firewall`, es el paso 2 — acepta el aviso.

---

## PASO 4: Actualizar `backendUrl` en Unity (ambas escenas)

Este paso lo haces **en el Editor de Unity**, en la PC donde está abierto el proyecto.

### En el Editor de Unity:

1. **Abre el proyecto** si no lo tienes abierto ya:
   - Abre **Unity Hub**.
   - Busca el proyecto `virtual-lab-v1`.
   - Haz clic en él para abrir el Editor.

2. **Primera escena: Scene_DosDet.unity**
   - En el panel **Project** (a la izquierda), navega a: `Assets > Scenes > Scene_DosDet.unity`
   - Haz doble clic para abrir esa escena en el Editor.
   - En el panel **Hierarchy** (izquierda superior), busca el GameObject llamado **"GestorSimulacion"**.
   - Haz clic en él para seleccionarlo.
   - En el panel **Inspector** (derecha), verás un montón de componentes. Busca **"SimulationClient"** (debería estar ahí).
   - Expande el componente SimulationClient si está colapsado (haz clic en el nombre).
   - Busca el campo **"Backend Url"** (o `backendUrl` — será una caja de texto).
   - **Borra lo que dice ahora** (probablemente `http://localhost:8000`).
   - **Escribe la URL que anotaste en el Paso 3**, p. ej.: `http://192.168.1.50:8000`
   - Presiona Enter para confirmar.

3. **Mismo GameObject, segundo componente: SSEStreamReader**
   - En el mismo GameObject "GestorSimulacion", busca el componente **"SSEStreamReader"** (debería estar debajo de SimulationClient).
   - Expándelo si lo necesitas.
   - Busca el campo **"Backend Url"** (o `backendUrl`).
   - **Borra lo que dice ahora** (probablemente `http://localhost:8000`).
   - **Escribe exactamente la misma URL que en SimulationClient**, p. ej.: `http://192.168.1.50:8000`
   - Presiona Enter para confirmar.

4. **Segunda escena: Scene_TresDet.unity**
   - Repite exactamente lo mismo (pasos 2-3) pero abriendo `Scene_TresDet.unity` en vez de `Scene_DosDet.unity`.
   - Ambas escenas tienen su propio GameObject "GestorSimulacion", así que **ambas necesitan la misma actualización**.

5. **Guarda los cambios:**
   - Presiona `Ctrl + S` (o File > Save Scene).
   - Hazlo en ambas escenas.

**Verificación rápida:**
- Después de cambiar ambas escenas, selecciona "GestorSimulacion" en cada una y confirma que los dos campos de `backendUrl` digan lo mismo (la IP que anotaste).

---

## PASO 4b: Permitir HTTP en los ajustes del Player de Unity

El backend usa `http://`, no `https://`. Unity puede rechazar peticiones `UnityWebRequest` a `http://` según un ajuste del proyecto.

1. En el Editor: **Edit > Project Settings > Player > Other Settings**.
2. Baja hasta la sección **Configuration** y busca **Allow downloads over HTTP**.
3. Si dice **Not allowed**, cámbialo a **Always allowed** (o **Development builds only** si solo vas a instalar builds de desarrollo).
4. Guarda el proyecto (`Ctrl + S`).

Cámbialo desde esa pantalla, no editando `ProjectSettings/ProjectSettings.asset` a mano. Hoy el archivo trae `insecureHttpOption: 0`, que corresponde a *Not allowed*; si al abrir Unity ya aparece otra opción, no hay nada que hacer.

---

## PASO 5: Reconstruir y reinstalar el APK en el Quest

**Importante:** El fix de Android (AndroidManifest.xml) **solo aplica a un build nuevo**. Si ya tenías una versión del app instalada en el Quest desde antes, **tienes que reconstruir y reinstalar**.

### En el Editor de Unity:

1. **Conecta el Quest a la PC por USB** (cable de carga).
   - Pon el visor en tu cabeza o sostenlo frente a ti.
   - Verás un aviso en el visor preguntando si permites acceso de USB — **selecciona "Permitir"** o "Allow".

2. **Abre Unity Build Settings:**
   - En el Editor, ve a **File > Build Settings**.
   - Se abrirá una ventana grande.

3. **Confirma que Android está seleccionado:**
   - En la lista de la izquierda, busca **"Android"**.
   - Si está coloreado/resaltado, ya está seleccionado. Si no, haz clic en él.
   - Luego haz clic en el botón **"Switch Platform"** (abajo a la derecha).
   - Espera a que Unity recompile los assets (puede tomar 1-2 minutos).

4. **Haz clic en "Build and Run"** (esquina inferior derecha de la ventana Build Settings):
   - Se abrirá un selector de carpeta preguntando dónde guardar el APK.
   - Elige una carpeta (p. ej., el Escritorio o la carpeta del proyecto).
   - Haz clic en **"Guardar"** o **"Save"**.
   - Unity comenzará a compilar el proyecto (puede tomar 5-10 minutos — esto es normal).
   - Verás una barra de progreso en la esquina inferior derecha.

5. **Cuando termine:**
   - Unity compilará el APK y lo enviará automáticamente al Quest (vía USB/ADB).
   - Verás un aviso en el visor: **"Instalando..."**.
   - Espera a que termine la instalación.
   - Cuando termine, el app se abrirá automáticamente en el Quest.

**Si algo sale mal aquí:**
- Si ves un error como `Android SDK not found`, significa que Unity no tiene el Android SDK configurado. Ve a **Edit > Preferences > External Tools** y configura el camino al Android SDK.
- Si el Quest no aparece en la ventana Build Settings, significa que la conexión USB no está funcionando. Intenta:
  - Desconecta y vuelve a conectar el cable USB.
  - Reinicia el Quest (apaga y enciende).
  - En el visor, ve a Settings > Developer > USB Connection y activa "USB Debugging" (si está disponible).

---

## ¡Ya está! Prueba ahora

1. **El Quest debería tener el app actualizado** (con el fix de Android).
2. **El backend está corriendo** en la PC (dejaste la ventana abierta en el Paso 3).
3. **backendUrl está actualizado** en ambas escenas de Unity.
4. **Ambas máquinas están en la misma red Wi-Fi**.

### Para probar:

1. En el visor, abre el app (ya debería estar abierto tras el "Build and Run", o busca su icono en el menú).
2. Ve a la escena que quieras (p. ej., "Dos Detectores" o "Tres Detectores").
3. Presiona el botón para simular (probablemente el botón "Play" o "Simular" en el visor).
4. Si todo funciona, verás:
   - El progreso de la simulación en vivo en el visor.
   - En la ventana PowerShell de la PC, verás líneas de log del servidor mostrando requests entrantes.

### Si no funciona:

Revisa en orden:
1. ¿El backend está corriendo? (¿ves la ventana PowerShell con uvicorn corriendo?)
2. ¿El Quest y la PC están en la misma red Wi-Fi? (revisa en Settings del Quest).
3. ¿Copiaste la IP correctamente en backendUrl? (busca en el banner del Paso 3 — debe coincidir exactamente).
4. ¿Reconstruiste el APK después de cambiar backendUrl? (sí, ya lo hiciste en el Paso 5).
5. ¿El router tiene aislamiento de clientes activado? (revisa en Settings del router, paso 1).

---

## Referencia rápida: Qué ver en cada paso si todo funciona

| Paso | Qué deberías ver |
|------|------------------|
| 1 | Quest conectado a la misma red Wi-Fi que la PC, con ✓ al lado de su nombre |
| 2 | Aviso del Firewall (o ningún aviso si ya estaba permitido) |
| 3 | Banner de uvicorn imprimiendo `http://192.168.1.XX:8000` (u otra IP tuya) |
| 4 | Inspector de Unity mostrando backendUrl con la IP en ambas escenas |
| 5 | "Instalando..." en el visor, luego el app se abre |
| Prueba | Visor muestra progreso en vivo, PC muestra logs de requests entrantes |

---

Contexto técnico de cada paso: `02_Backend_Python.md` §10. Estado del proyecto frente al plan: `04_Plan_Maestro_Migracion.md` §5.2.
