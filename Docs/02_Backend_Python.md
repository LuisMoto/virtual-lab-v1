# 02. Backend Python — Estado Real

**Última actualización**: 2026-12-03 · **Rama**: `semana-2/integracion-red`

> **Actualización 2026-12-03 (Fase 2.1)**: se agregó el canal WebSocket `WS /ws/simulation` con `SimulationSession` (`session.py`), el bucle de conexión (`ws_handler.py`) y sus pruebas — ver §12. `POST /simulate` ahora comparte con el WebSocket un candado de ejecución única (`exclusive_run`), por lo que una segunda simulación simultánea responde HTTP 409. Lo demás de este documento sigue vigente.

> Actualiza la auditoría del 2026-08-26 (rama `MVP_escenas`, antes de que existiera `server.py`). Lo de esa fecha sobre `main.py`/`utils.py`/`simulator.py`/`wave_simulator.py` en modo CLI sigue vigente — `main.py` no cambió — y se conserva abajo con las notas mínimas necesarias. Lo nuevo es todo lo de la Semana 2 del Plan Maestro, Pista A completa (A1–A4): el callback de progreso en `simulator.py`/`utils.py`, el servidor FastAPI real (`server.py`, incluyendo `GET /simulate/stream` ya no como borrador), y la Dockerización. Se agrega además, en esta misma fecha y ya con Pista A y Pista B committeadas, una pasada de *hardening* para que el escenario "visor inalámbrico" funcione de punta a punta y no solo "por partes" (§10) — motivada directamente por la pregunta de si ya estaba listo lo del Wi-Fi.

---

## 1. Inventario real de `Backend/`

```
Backend/
├── main.py                          (67 líneas — dispatcher CLI, sin cambios)
├── utils.py                         (127 líneas — I/O compartido, validación, progreso + cola thread-safe)
├── simulator.py                     (306 líneas — experimento Grangier/HWP + callback de progreso)
├── wave_simulator.py                (47 líneas — experimento Wave Interference, sin cambios)
├── server.py                        (238 líneas — API FastAPI: POST /simulate + GET /simulate/stream + WS /ws/simulation + banner de IP LAN, §10)
├── session.py                       (339 líneas — SimulationSession: estado y mensajes de una conexión WebSocket, §12)
├── ws_handler.py                    (170 líneas — bucle asíncrono de conexión WebSocket, §12)
├── requirements.txt                 (fastapi, uvicorn[standard])
├── Dockerfile                       (contenerización del backend, Fase 1.5)
├── .dockerignore
├── tests/                           (test_sse_client.py, test_session.py, test_ws_handler.py, test_ws_client.py — §9, §12.4)
├── input.json                       (última entrada real, gitignored)
├── output.json                      (última salida real, gitignored)
└── resultados_grangier_hwp_*.csv / results_grangier_hwp_*.csv
    (gitignored)
```

Los dos `.stub` que documentaban el diseño de A1/A2 (`simulator_progress_callback.py.stub`, `server_sse_handler.py.stub`) ya cumplieron su función — sus ideas centrales quedaron implementadas en `simulator.py`/`utils.py`/`server.py`, con algunos ajustes respecto al diseño original (ver §5.2) — pero se dejan en el repo como referencia histórica; no los importa ni ejecuta nada.

**Housekeeping** (sin cambios desde la auditoría anterior): la carpeta sigue acumulando CSVs de corridas pasadas. Sugerencia menor sigue en pie: moverlos a `Backend/runs/` o agregar un script de limpieza — no es un problema de repositorio, es higiene de disco local.

---

## 2. `main.py` — dispatcher CLI (legacy, sigue funcionando igual)

Sin cambios respecto a la auditoría anterior. Sigue siendo el punto de entrada para `python main.py <experimento>` vía subproceso — el modelo original que Unity usaba antes de B1-B3 (Pista B) y que `server.py` no reemplaza, sino que complementa como alternativa en red.

- `EXPERIMENTS = {"grangier_hwp": simulator, "wave_interference": wave_simulator}`.
- Flujo: `utils.read_input_with_retries()` → `utils.extract_parameters()` → `module.run(params)` → `utils.write_json_atomic()`.
- Código de salida `0`/`1` según `result.get("status")`.

## 3. `utils.py` — utilidades compartidas

| Función | Propósito |
|---|---|
| `write_json_atomic()` | Sin cambios — `tempfile.mkstemp` + `os.fsync` + `os.replace`. |
| `try_write_text()` | Sin cambios. |
| `build_ok_response()` / `build_error_response()` | Sin cambios. |
| `read_input_with_retries()` | Sin cambios. |
| `extract_parameters()` | Sin cambios. |
| `validate_integer()` / `validate_float_range()` | Sin cambios. |
| `emit_progress()` | Ya **no** es "el mecanismo completo de streaming en vivo" (como decía la auditoría del 2026-08-26) — ahora es específicamente el *fallback* que usa `simulator.py::_emit_progress()` cuando nadie registró un callback (es decir, cuando corre bajo `main.py` en modo CLI/subproceso). Sigue siendo `print(json.dumps(...), flush=True)` sin cambios de implementación. |
| `create_progress_queue()` **(nuevo, A1)** | Crea un par `(queue.Queue, callback)` thread-safe. `server.py::init_progress_system()` la usa una sola vez al arrancar: el `callback` se registra en `simulator.py` vía `set_progress_callback()`, y la `queue.Queue` la consume `server.py::_progress_stream()` para alimentar `GET /simulate/stream`. `queue.Queue` (no `asyncio.Queue`) porque el productor corre en un hilo del threadpool de FastAPI, no en el hilo del event loop — `asyncio.Queue` no es thread-safe en ese escenario sin `loop.call_soon_threadsafe()` en cada `put()`. |

## 4. `simulator.py` — experimento Grangier (HWP)

### 4.1 Topes de seguridad

Sin cambios: `MAX_NUM_PULSES`, `MAX_RUNS`, `MAX_ANGLES`, `MAX_TOTAL_OPERATIONS`.

### 4.2 Progreso: callback en vez de `print()` directo **(nuevo, A1 — Semana 2)**

Antes, las 4 llamadas de progreso dentro de `simulator.py` (`_emit_run_progress()`, y los 3 puntos de `run()`: inicio/error/fin) llamaban directamente a `utils.emit_progress()` — siempre imprimían a stdout, sin importar quién estuviera corriendo el módulo.

Ahora todas pasan por una capa nueva:

```python
progress_callback = None

def set_progress_callback(fn):
    global progress_callback
    progress_callback = fn

def _emit_progress(payload):
    if progress_callback is not None:
        progress_callback(payload)
    else:
        utils.emit_progress(payload)
```

- **Modo CLI (`main.py`)**: nadie llama a `set_progress_callback()`, así que `_emit_progress()` cae exactamente al mismo `print()` de siempre — cero cambio de comportamiento para el flujo legacy.
- **Modo servidor (`server.py`)**: `init_progress_system()` (ver §5.2) registra un callback una sola vez al arrancar, que empuja cada payload a una `queue.Queue` — de ahí sale el progreso real que consume `GET /simulate/stream`.

El **contrato del payload no cambió** (mismos campos `type`/`experiment`/`angle_deg`/etc.) — la "Invarianza del Contrato de Datos" del Plan Maestro (§4) aplicada en la práctica: cambió el transporte, no el dato. Se verificó campo por campo contra `ProgressLineWire` en `Assets/Scripts/Controllers/SimulationControllerVR.cs` antes de tocar este archivo.

### 4.3 Funciones principales

Sin cambios respecto a la auditoría anterior (`hwp_transmittance()`, `generate_angles()`, `validate_params()`, `simulate_physical_experiment()`, `run()`), salvo que las llamadas de progreso ahora son `_emit_progress()` en vez de `utils.emit_progress()` directo (ver §4.2).

### 4.4 Contrato de salida (`output.json` / respuesta de `POST /simulate`)

Sin cambios — mismo sobre `status`/`experiment`/`results`/`meta` de siempre. `POST /simulate` en `server.py` devuelve exactamente este mismo diccionario como cuerpo de la respuesta HTTP, sin transformarlo.

**Nota histórica sin cambios**: la discrepancia `coincidences_Nc` vs. `coincidences` documentada en la auditoría anterior seguía siendo puramente local (archivo gitignored); no se volvió a observar.

## 5. `server.py` — API FastAPI **(A2, Semana 2 — ya no es borrador)**

La auditoría del 2026-08-26 señalaba que `server.py` no existía. Se agregó en Semana 1 con `POST /simulate` funcional y `GET /simulate/stream` como placeholder explícito; en Semana 2 el stream se conectó de verdad.

### 5.1 `POST /simulate`

Sin cambios de contrato desde Semana 1: recibe `{"experiment": "...", "parameters": {"num_pulses": ..., "num_runs": ...}}` validado por Pydantic (`SimulationRequest`/`SimulationParameters`), llama a `EXPERIMENTS[experiment].run(params)`, devuelve el mismo sobre que `main.py`. Nuevo en Semana 2: antes de correr, vacía la cola de progreso compartida (`_drain_progress_queue()`) para que progreso sin consumir de una corrida anterior no se mezcle con la nueva.

### 5.2 `GET /simulate/stream` — implementación real

- `init_progress_system()` corre una sola vez, en `@app.on_event("startup")`: crea la cola (`utils.create_progress_queue()`) y registra el callback en cada módulo de `EXPERIMENTS` (hoy solo `simulator`/`grangier_hwp`).
- El generador `_progress_stream()` traduce cada payload de la cola a un frame SSE (`data: {...}\n\n`), y termina el stream cuando ve `{"type": "end", ...}`.
- **Detalle de diseño importante, corregido respecto al `.stub` original**: `queue.Queue.get(timeout=...)` es bloqueante. Llamarlo directamente dentro de una función `async def` bloquearía el event loop de asyncio entero durante ese tiempo — congelando *todas* las requests concurrentes, no solo el stream (eso es justo lo que hacía `server_sse_handler.py.stub`, llamando `.get()` directo dentro del generador async). La implementación real usa `await asyncio.to_thread(_progress_queue.get, True, timeout)`: corre la llamada bloqueante en un hilo del threadpool, dejando el event loop libre para atender otras requests mientras espera. Verificado con una prueba dedicada — ver §9.
- Si no hay progreso nuevo dentro de `_STREAM_POLL_TIMEOUT_S` (1 segundo), se manda un comentario SSE `: keep-alive\n\n` — evita que proxies/load balancers cierren la conexión por inactividad, sin que Unity lo interprete como progreso real (`SSEStreamReader.cs` ya ignora líneas que no empiezan con `data:`).
- Headers de la respuesta (`Cache-Control: no-cache`, `Connection: keep-alive`, `X-Accel-Buffering: no`) evitan que un proxy intermedio bufferee el stream completo antes de entregarlo — sin esto, Unity podría recibir todo el progreso de golpe al final en vez de en vivo.

### 5.3 Limitación conocida (aceptada para este MVP)

El SSE lee una sola cola de progreso **global**, compartida por todas las peticiones HTTP, y `simulator.py` guarda un único callback de progreso global. Por eso desde la Fase 2 una simulación a la vez es una regla del proceso: `session.exclusive_run()` la hace cumplir para HTTP y WebSocket (una segunda simulación recibe HTTP 409 o el error `simulation_busy`), de modo que el progreso de dos clientes ya no se mezcla. Lo que sigue sin existir es concurrencia real: dos visores no pueden simular a la vez. Se acepta porque el modelo de uso es un único visor disparando un experimento a la vez desde el GameObject "Boton" (`SimulationControllerVR.RunGrangierSimulation()`).

## 6. `wave_simulator.py` — experimento Wave Interference

Sin cambios respecto a la auditoría anterior (`FIXED_VISIBILITY_MVP`, sin punto de entrada en ninguna escena). No se le agregó soporte de callback de progreso en A1 porque nada lo invoca todavía vía red — si se activa en el futuro, seguiría el mismo patrón que `simulator.py` (§4.2) y debe agregarse también a `server.py::EXPERIMENTS` para heredar el callback automáticamente vía `init_progress_system()`.

## 7. Contrato `input.json` (solo modo CLI)

Sin cambios — sigue aplicando únicamente a `main.py`. `server.py` no lee `input.json`; recibe los parámetros en el body de `POST /simulate`.

## 8. Dockerización **(A3, Semana 2)**

`Backend/Dockerfile` empaqueta el servidor FastAPI:

- Base `python:3.10-slim` — misma versión de Python que corre localmente en esta auditoría, elegida a propósito para no introducir diferencias de comportamiento entre el entorno de desarrollo y el contenedor.
- Copia `requirements.txt` antes que el resto del código, para cachear la capa de `pip install` mientras no cambien las dependencias.
- Corre como usuario sin privilegios (`appuser`), no como root.
- `CMD` usa `uvicorn server:app --host 0.0.0.0 --port 8000` directamente — **no** el bloque `if __name__ == "__main__"` de `server.py`, que añade `reload=True` y está pensado para desarrollo local. `--host 0.0.0.0` es lo que hace que el puerto publicado sea alcanzable desde fuera del contenedor.

```bash
cd Backend
docker build -t virtual-lab-backend .
docker run --rm -p 8000:8000 virtual-lab-backend

# Equivalente, vía docker-compose.yml (incluido junto al Dockerfile):
docker compose up --build
```

**Conexión con el objetivo de "visor inalámbrico"**: una vez el contenedor corre en una máquina de la red local, cualquier dispositivo en la misma red Wi-Fi puede llegar a `http://<IP-local-de-esa-máquina>:8000` — incluido el visor VR. El cambio del lado de Unity es actualizar el campo `backendUrl` de `SimulationClient`/`SSEStreamReader` (hoy `http://localhost:8000` en `Scene_DosDet.unity`/`Scene_TresDet.unity`) a esa IP; no hace falta tocar ningún script para eso — ambos componentes ya exponen `backendUrl` como campo serializado editable desde el Inspector. `localhost` solo seguiría funcionando si el propio visor corriera el contenedor, que no es el caso de un visor standalone conectado por Wi-Fi a una PC. **Esto no basta por sí solo para que el visor ya instalado (standalone) funcione** — ver §10 para el resto (bloqueo de HTTP sin cifrar en Android, y un bug independiente en cómo arrancaba `server.py` fuera de Docker).

## 9. Estado de las pruebas (A4, Semana 2)

Esta sandbox tiene una restricción de red saliente hacia `pypi.org` (confirmada, no intermitente — ver nota de infraestructura en `04_Plan_Maestro_Migracion.md`), así que no fue posible instalar `fastapi`/`uvicorn` aquí ni levantar `server.py` de verdad para probar `GET /simulate/stream` con una request HTTP real de punta a punta. Esto es una limitación del entorno donde se escribió este código, no del código en sí — se documenta explícitamente en vez de dar por hecho que "ya se probó".

Lo que **sí** se verificó en esta sesión sin depender de FastAPI/uvicorn:

- `python3 -m py_compile` sobre `simulator.py`, `utils.py` y `server.py` — sintaxis válida.
- Integración real del callback de progreso (A1): se registró un callback con `utils.create_progress_queue()`, se corrió `simulator.run()` de verdad, y se confirmó que la cola recibe exactamente los eventos esperados (`start` → N × `progress` → `end`) en el orden correcto, y que `run()` sigue devolviendo `status: "ok"` con normalidad.
- La lógica exacta de `_progress_stream()` (misma implementación, sin FastAPI alrededor) corriendo `simulator.run()` en un hilo de fondo mientras un "ticker" de asyncio corre concurrentemente en el mismo event loop: confirma que el loop **no** se bloquea (15/15 ticks del ticker se completaron durante el streaming) y que los 18 eventos esperados (`start` + 16 `progress` + `end`) llegan en orden — la prueba concreta de que `asyncio.to_thread()` sí resuelve el problema descrito en §5.2.

Lo que **no** se pudo probar en esta sandbox (pendiente de correr una sola vez en una máquina con acceso normal a internet — no requiere nada más que estos comandos):

```bash
# 1. Instalar dependencias
cd Backend
pip install -r requirements.txt

# 2. Levantar el servidor
uvicorn server:app --host 0.0.0.0 --reload

# 3. En otra terminal: disparar una simulación
curl -X POST http://127.0.0.1:8000/simulate \
  -H "Content-Type: application/json" \
  -d '{"experiment": "grangier_hwp", "parameters": {"num_pulses": 500, "num_runs": 2}}'

# 4. En otra terminal más (abrirla antes o durante el paso 3): ver el stream SSE real
curl -N http://127.0.0.1:8000/simulate/stream
```

Con el paso 4 corriendo, se debería ver aparecer en vivo cada línea `data: {...}` a medida que el paso 3 avanza, terminando en `data: {"type": "end", "status": "ok", ...}`. Si en cambio todo llega de golpe al final, revisar que ningún proxy intermedio esté bufferizando (ver headers en §5.2). Este mismo comando de Docker (§8) es una alternativa equivalente a los pasos 1-2.

## 10. Visor inalámbrico (Wi-Fi) — hardening final (Semana 2, cierre)

Pista A (A1–A4) y Pista B (B1–B4) quedaron completas y committeadas por separado (`386025c` sobre `a5e9b2e`, ambas en `semana-2/integracion-red`), pero "cada pista completa" no es lo mismo que "el escenario inalámbrico funciona de punta a punta" — al auditar específicamente ese escenario (visor Quest standalone, sin cable, conectado solo por Wi-Fi al backend) aparecieron dos problemas independientes que ninguna de las dos pistas cubría, más un par de ayudas de diagnóstico. Ninguno requirió rediseño — son correcciones puntuales — pero sin ellas el escenario inalámbrico habría fallado en la práctica pese a que "todo el código ya estaba".

### 10.1 Bug: `server.py` seguía atado a loopback fuera de Docker

El `CMD` de `Backend/Dockerfile` (§8) ya usaba `--host 0.0.0.0` correctamente. Pero el bloque `if __name__ == "__main__":` al final de `server.py` — el que se ejecuta con `python server.py` directo, sin Docker — todavía tenía `uvicorn.run("server:app", host="127.0.0.1", port=8000, ...)`. `127.0.0.1` solo acepta conexiones que se originan en el propio equipo: con ese host, el visor jamás podría conectarse por Wi-Fi aunque estuviera en la misma red, sin importar qué tan bien estuviera todo lo demás. Corregido a `host="0.0.0.0"`. La recomendación de `uvicorn server:app --reload` (documentada arriba en §9 y en el docstring de `server.py`) tenía el mismo problema — `--host 0.0.0.0` no era el default de uvicorn — y también se corrigió.

### 10.2 Ayuda nueva: banner de IP LAN al arrancar

`server.py` ahora imprime, en `@app.on_event("startup")`, la IP de red local del equipo (vía `_get_lan_ip()` — truco estándar de `socket` UDP "conectado" a una IP externa, que no manda tráfico real, solo le pregunta al sistema operativo qué interfaz usaría) y la URL completa a poner en `backendUrl`. Antes había que buscar esa IP a mano con `ipconfig`/`ifconfig` cada vez que cambiaba de red — ahora aparece directo en la consola al levantar el servidor.

### 10.3 Bug: Android bloquea HTTP sin cifrar desde API 28 (Android 9+)

Este es el que más fácil se pasa por alto: desde Android 9, el sistema **bloquea por default** cualquier tráfico HTTP sin cifrar de una app — y `server.py` corre en `http://`, no `https://` (correcto para una red local de confianza, pero Android no lo sabe). `AndroidTargetSdkVersion` en este proyecto está en "Automatic" (`ProjectSettings.asset`), que hoy resuelve muy por encima de 28. Esta política **no aplica** en el Editor de Unity, y **tampoco** aplica corriendo por Quest Link/Air Link (en ambos casos, `Application.platform` reporta el sistema operativo de la PC, no Android, porque ahí es donde realmente se ejecuta la app) — por eso es fácil no detectarlo probando de esas dos formas y que solo aparezca ya con el visor standalone. El síntoma sería un error de red poco claro en el visor ("CLEARTEXT communication not permitted" en el log de Android), sin relación obvia con la causa real.

Arreglado con dos piezas, **ambas necesarias** (una sin la otra no alcanza):

1. `Assets/Plugins/Android/AndroidManifest.xml` (nuevo) — fragmento de manifest con `android:usesCleartextTraffic="true"` (además del permiso `INTERNET`). Unity lo fusiona vía el manifest merger de Gradle con el manifest que genera automáticamente y con los de los paquetes XR/Oculus/OpenXR (esos viven aparte, en `Library/PackageCache`, y no se tocan).
2. `ProjectSettings/ProjectSettings.asset` → `useCustomMainManifest: 1` (antes `0`) — Player Settings > Android > Publishing Settings > "Custom Main Manifest". **Sin este flag, Unity ignora el archivo del punto 1 en silencio** — es la parte fácil de olvidar que habría dejado el fix anterior sin efecto.

`usesCleartextTraffic="true"` es deliberadamente amplio (cualquier host por HTTP, no solo la IP del backend) porque esa IP no es fija en tiempo de build — depende de en qué máquina/red se levante `server.py` cada vez (ver §10.2). Aceptable para un simulador de laboratorio en red local de confianza; si esto se expusiera fuera de una red confiable, lo correcto sería servir el backend por HTTPS en vez de mantener este permiso abierto. Se evaluó y **se descartó a propósito** agregar CORS a `server.py`: CORS es una restricción del navegador y solo aplicaría a un build WebGL — este proyecto usa `UnityWebRequest` nativo sobre Android/OpenXR (Editor, Quest Link o standalone), que no pasa por el sandbox de un navegador y no está sujeto a CORS. Agregarlo habría sido complejidad sin ningún problema real que resolver.

### 10.4 Diagnóstico nuevo: aviso si `backendUrl` sigue en localhost dentro del visor

`SimulationClient.cs` y `SSEStreamReader.cs` ahora revisan en `Awake()` si `Application.platform == RuntimePlatform.Android && !Application.isEditor` (es decir: build standalone real, instalado en el visor — no Editor, no Quest Link/Air Link, que reportan el SO de la PC) y si `backendUrl` todavía contiene `localhost`/`127.0.0.1`. Si ambas cosas son ciertas, loguean un `Debug.LogWarning` explicando que en el visor standalone "localhost" es el visor mismo, no la PC que corre el backend. Es un error fácil de cometer (compila y corre perfecto en el Editor, donde "localhost" sí es válido) y que antes fallaba en silencio o con un error de red poco claro ya instalado en el visor; ahora al menos queda un mensaje claro en los logs de Android (`adb logcat` o la consola de Meta Quest Developer Hub).

### 10.5 Checklist físico — lo que sigue siendo trabajo manual de Luis

Todo lo de arriba (§10.1–§10.4) ya está en el código, committeado. Lo que **no se puede hacer desde este entorno** (sin LAN real, sin el visor físico, sin un Editor de Unity con GUI) y queda como pasos manuales, en orden:

1. **Misma red Wi-Fi**: confirmar que la PC que va a correr `server.py` y el Quest están en la misma red Wi-Fi. Ojo con routers que tienen "aislamiento de clientes"/"AP isolation" (común en redes de invitados u oficinas): con eso activado, dos dispositivos en el mismo Wi-Fi no pueden verse entre sí aunque tengan internet cada uno — si los pasos siguientes no funcionan y todo lo demás parece correcto, es lo primero a revisar en la configuración del router.
2. **Firewall de Windows** (si el backend corre en una PC con Windows): la primera vez que corra `uvicorn`/`python server.py`, Windows puede mostrar un aviso de "Firewall de Windows Defender" preguntando si permitir el acceso — hay que aceptarlo (redes privadas al menos) para que el puerto 8000 acepte conexiones entrantes desde el Quest. Si ese aviso no aparece o se rechazó por error, el Quest se quedará sin poder conectar sin ningún mensaje claro del lado de Unity.
3. **Levantar el backend y leer el banner**: correr `uvicorn server:app --host 0.0.0.0 --reload` (o `docker compose up --build`, §8) y anotar la IP que imprime el banner nuevo (§10.2) — algo como `http://192.168.1.50:8000`.
4. **Actualizar `backendUrl` en Unity**: en el Inspector, sobre el GameObject que tiene `SimulationClient` y `SSEStreamReader` (en ambas escenas, `Scene_DosDet.unity` y `Scene_TresDet.unity`), cambiar el campo `backendUrl` de ambos componentes de `http://localhost:8000` a la URL del paso 3. Deben coincidir entre sí.
4b. **Permitir HTTP en Unity**: Edit > Project Settings > Player > Other Settings > Configuration > *Allow downloads over HTTP*. Si el desplegable muestra *Not allowed* (en `ProjectSettings.asset` figura `insecureHttpOption: 0`), `UnityWebRequest` hacia `http://` puede rechazarse con un error del tipo "Insecure connection not allowed", incluso en el Editor. Elegir *Always allowed* (o *Development builds only* si solo se instalan builds de desarrollo). Cambiarlo desde el desplegable de Unity, no editando `ProjectSettings.asset` a mano. Este punto no se pudo comprobar desde el entorno donde se escribió el código.
5. **Reconstruir y reinstalar el APK en el Quest**: el fix de `AndroidManifest.xml`/`useCustomMainManifest` (§10.3) solo toma efecto en un build nuevo — no en un APK ya instalado. Hace falta abrir el proyecto en el Editor de Unity (2022.3.62f3), File > Build Settings > Android > Build (o Build and Run con el Quest conectado por USB/ADB), y reinstalar. Si el Quest ya tiene una versión instalada de antes de este fix, esa versión seguirá bloqueando el tráfico HTTP aunque el resto de la red esté bien configurada.

Ningún paso de esta lista es de diseño ni de código — son verificación/ejecución de una sola vez. Si después de los pasos algo sigue sin conectar, revisar en este orden: el paso 1 (aislamiento de clientes del router), un error de tipeo o una IP desactualizada en el paso 4 (la IP de la PC cambia con la red), y el paso 4b. Una guía más detallada de cada paso está en `05_Guia_Visor_Wireless.md`.

## 11. Pendiente de verificación en una máquina con red

Lo siguiente no se pudo ejecutar donde se escribió el código y sigue sin comprobarse:

| Qué | Por qué falta | Cómo comprobarlo |
|---|---|---|
| `uvicorn server:app` levantando con el endpoint WebSocket | `fastapi` y `uvicorn` no se pudieron instalar (red bloqueada hacia `pypi.org`). | `pip install -r requirements.txt` y `uvicorn server:app --host 0.0.0.0`; ver la salida del banner de IP. |
| Pruebas de integración contra el servidor real | Dependen del punto anterior. | Con el servidor corriendo: `python tests/test_sse_client.py` y `python tests/test_ws_client.py`. Deben pasar 3/3 y 10/10. |
| `docker build` / `docker run` | `docker` no está instalado en el entorno de desarrollo. | `docker compose up --build` desde `Backend/`. |

Lo que sí se verificó está en §9 (A1/A2) y §12.4 (WebSocket).

## 12. Canal WebSocket — Fase 2.1

### 12.1 Qué es y por qué existe

`WS /ws/simulation` es una conexión persistente por visor. A diferencia de `POST /simulate` (una petición, una respuesta), mantiene estado en el servidor entre mensajes: el ángulo actual del half-wave plate, si la mesa fue validada y si hay una simulación en curso. Es la base de la manipulación física continua que describe el entregable 2.1 del Plan Maestro.

| Archivo | Responsabilidad |
|---|---|
| `session.py` | `SimulationSession`: estado en memoria y validación de cada mensaje. No depende de ningún framework web, por eso se prueba con `unittest` sin instalar nada. También define `exclusive_run()`, el candado que serializa las simulaciones de todo el proceso. |
| `ws_handler.py` | `serve_connection()`: bucle asíncrono de una conexión. Recibe y envía a través de dos funciones, no de un objeto de FastAPI. `serve_websocket()` adapta el `WebSocket` de Starlette a esas funciones. |
| `server.py` | Registra la ruta `/ws/simulation` y llama a `serve_websocket()`. |

### 12.2 Protocolo (versión 1)

Mensajes JSON de texto, un objeto por mensaje, con un campo `type`. El esquema completo está en el docstring de `session.py`.

| Cliente → servidor | Efecto |
|---|---|
| `{"type": "ping", "token": "..."}` | Responde `pong` con el mismo `token`; sirve para medir latencia. |
| `{"type": "update", "component": "hwp", "value": 22.5}` | Guarda el ángulo del HWP (−360 a 360). Responde `state`. |
| `{"type": "table_state", "valid": true}` | Informa si la mesa está validada. Responde `state`. |
| `{"type": "run", "experiment": "grangier_hwp", "parameters": {...}}` | Barrido completo. Requiere mesa válida. |
| `{"type": "measure", "experiment": "grangier_hwp", "parameters": {...}}` | Una sola medición en el ángulo guardado. Requiere mesa válida. |
| `{"type": "cancel"}` | Aborta la simulación en curso en la siguiente emisión de progreso. |

| Servidor → cliente | Contenido |
|---|---|
| `session_started` | `session_id` y `protocol_version`. Es siempre el primer mensaje. |
| `state` | `hwp_angle_deg`, `table_valid`, `running`. |
| `start`, `progress`, `end` | Los mismos payloads que emite `simulator.py` y que ya viajan por SSE — **el contrato de datos no cambia** (Plan Maestro §4). |
| `result` | El sobre de respuesta del experimento (`status`, `results`, `meta`) más `type: "result"`. Siempre es el último mensaje de una simulación. |
| `error` | `code` estable, `message` legible y `request` con el `type` del mensaje que lo causó (se omite si el mensaje no pudo decodificarse). |

Códigos de error: `invalid_json`, `invalid_message`, `unknown_message_type`, `unknown_component`, `invalid_value`, `invalid_field`, `table_not_validated`, `unknown_experiment`, `simulation_busy`, `session_closed`, `internal_error`.

Una simulación cancelada no emite `end`: su `result` trae un sobre con `status: "error"` y mensaje `Simulation cancelled.`. Un error de protocolo nunca cierra la conexión.

### 12.3 Decisiones de diseño

- **Una sola cola de salida por conexión.** Todo lo que se envía al cliente pasa por una cola que drena una única tarea. El progreso llega desde el hilo de la simulación con `call_soon_threadsafe`, que conserva el orden de llegada; así `result` nunca se adelanta a un `progress`. Con `asyncio.run_coroutine_threadsafe` por cada mensaje (la primera versión) ese orden no estaba garantizado.
- **Gating de mesa también en el servidor.** `run` y `measure` se rechazan con `table_not_validated` hasta que el cliente informe `table_state` válido. La validación local en Unity (§2.3 del Plan) evita tráfico inútil; la del servidor evita que un cliente defectuoso o malicioso se la salte.
- **Una simulación a la vez en todo el proceso.** `simulator.py` guarda un único callback de progreso global, así que dos simulaciones simultáneas se mezclarían. `exclusive_run()` lo impide para HTTP y WebSocket: el segundo intento recibe `simulation_busy` (WebSocket) o HTTP 409 (`POST /simulate`).
- **Desconexión limpia.** Al cerrarse la conexión, la sesión se marca cerrada, lo que cancela la simulación en curso en su siguiente emisión de progreso; `serve_connection()` espera a que el hilo termine antes de volver, para que el candado quede libre.
- **El callback de progreso se restaura.** `SimulationSession` guarda el callback que había antes y lo repone al terminar, de modo que una corrida por WebSocket no deja al SSE sin su cola.

### 12.4 Pruebas y qué cubren

| Archivo | Tipo | Cobertura | Estado |
|---|---|---|---|
| `tests/test_session.py` | Unitarias, sin red | Validación de cada mensaje, ángulo (límites, NaN, booleanos), gating, `measure`, cancelación, cierre, candado entre hilos. | 26 pruebas, pasan |
| `tests/test_ws_handler.py` | Bucle asíncrono con transporte falso en memoria | Orden `start → progress → end → result`, errores con código sin cerrar la conexión, cargas hostiles (enteros gigantes, anidamiento extremo, `NaN`), excepción inesperada en un manejador, `measure`, cancelación, segunda simulación rechazada, desconexión a mitad de corrida, adaptador de Starlette con un doble. | 21 pruebas, pasan |
| `tests/test_ws_client.py` | Integración por sockets crudos (RFC 6455 en la biblioteca estándar) | Mismo recorrido contra un servidor real, incluidos dos clientes simultáneos. | 10/10 contra un servidor de **Tornado** con el mismo `ws_handler`; **no ejecutadas contra `uvicorn`** |

Además se aplicó una prueba de mutación manual (el script no se incluye en el repositorio): se introdujeron 20 defectos deliberados, uno a la vez, en `session.py` y `ws_handler.py` (quitar el gating, no liberar el candado, desordenar el progreso, no esperar al hilo al desconectar, dejar escapar excepciones de `json.loads` o de `float()`, etc.). Resultado: 18 los detecta una aserción que falla, con un mensaje que apunta a la causa; 2 solo porque la suite no termina dentro del límite con que se midieron (el progreso que se escribe en la cola de salida desde el hilo de la simulación sin pasar por el bucle de eventos, que la cola ordenada de §12.3 evita, y el candado que nunca se libera): detectados, pero con la señal más débil. Las primeras versiones de las pruebas dejaron pasar 4 defectos (la desconexión no cerraba la sesión; la segunda simulación no se rechazaba; las dos fugas de excepción con cargas hostiles); se añadieron pruebas para cada uno.

**Qué no se probó**: el código que une `serve_websocket()` con `fastapi.WebSocket` real (se probó con un doble que imita su interfaz, no con la clase de Starlette) y el arranque de `uvicorn`. Son los primeros dos puntos de §11.

## 13. Ver también

- `00_Overview_Arquitectura.md` §2 — ciclo de vida completo de una corrida (Unity ↔ Python).
- `01_Frontend_Unity.md` §2 — cómo consume Unity estas mismas líneas de progreso y el `output.json`.
- `03_Cumplimiento_y_Brechas.md` — brecha entre esta arquitectura y la descrita en la Guía de Estándares. **Nota**: no se auditó en esta pasada; puede estar desactualizado respecto a lo de Semana 2 y Fase 2 documentado aquí.
- `04_Plan_Maestro_Migracion.md` §5 y §5.2 — estado de avance de las Fases 1 y 2 frente al cronograma vigente.
- `05_Guia_Visor_Wireless.md` — guía paso a paso de los pasos físicos del visor inalámbrico (§10.5).
