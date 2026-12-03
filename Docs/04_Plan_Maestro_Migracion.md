# 04. Plan Maestro de Migración — Simulador Óptico VR

**Tipo de documento**: Plan de proyecto (fuente: `PLAN_MAESTRO_10_SEMANAS.pdf`, fecha original 2026-08-22). Este archivo es la versión versionada en Markdown del mismo plan — vive en `Docs/` junto con el resto de la documentación técnica para que no dependa de un PDF suelto y quede sujeto a control de versiones como cualquier otro documento del proyecto.
**Estado de ejecución** (actualizado 2026-12-03): la fecha límite del replan (2026-11-25) **ya venció** con la Fase 1 sin verificar en el visor y la Fase 2 solo escrita, no probada en Unity. Ver §5.2 para el estado real frente al roadmap, qué está comprobado y qué no, y qué decisión de fechas queda abierta. Contexto del replan anterior: entre el 19-sep y el 19-oct no se avanzó ninguna semana nueva del plan; el único commit de ese periodo (`aa1c299`) fue la actualización manual de `backendUrl`. Ver §3 y §5.1.

---

## 1. Resumen

La arquitectura actual del simulador opera bajo un esquema de procesamiento por lotes, donde la comunicación entre Unity y el backend de Python depende de la escritura de archivos locales (`input.json` y `output.json`) y el sondeo de subprocesos locales. Esta dependencia del disco y la dispersión de la lógica de navegación representan una limitación crítica para la escalabilidad del proyecto.

El objetivo de este Plan Maestro es ejecutar una migración hacia una **arquitectura basada en red**. Esta evolución técnica permitirá la interacción en tiempo real mediante **WebSockets** y centralizará el flujo de eventos, garantizando que el sistema sea lo suficientemente robusto para la expansión funcional de las Fases 1 a 3 sin incurrir en retrabajos estructurales durante la integración de nuevos experimentos físicos y mejoras visuales.

**Relación con el resto de la documentación**: la arquitectura vigente hoy en producción (subproceso CLI + `stdout` + archivos) está documentada en `00_Overview_Arquitectura.md` §2 y `02_Backend_Python.md`. Ese patrón **no se retira de golpe** — coexiste con esta migración durante las Fases 1 y 2, y solo se da por completado cuando el estado de avance de este documento (§5) marque como cerradas las fases correspondientes. `ESTANDARES_DOCUMENTACION_TECNICA.md` es quien traduce cada fase de este plan a convenciones de código concretas (ver su §2, §5.11, §6 y §7.4).

---

## 2. Plan de Trabajo por Fases

### Fase 1 — Infraestructura de Red y Centralización

| # | Entregable | Descripción |
|---|---|---|
| 1.1 | Reestructuración Arquitectónica | Implementación del singleton `SceneController.cs` como punto único de entrada para navegación y experimentos, desacoplando la UI y el XR Interaction Toolkit de la lógica de simulación. |
| 1.2 | Generación Dinámica de Parámetros | Eliminación del uso de `input.json` manual; captura de parámetros en memoria mediante DTOs serializables en tiempo de ejecución. |
| 1.3 | Backend como API (FastAPI + SSE) | Creación de `server.py` utilizando FastAPI para endpoints REST y `StreamingResponse` (SSE) para el reporte de progreso en vivo. |
| 1.4 | Flujo de Datos en Vivo en Unity | Sustitución de `System.Diagnostics` por `UnityWebRequest`, permitiendo la actualización de la interfaz sin lectura de disco local. |
| 1.5 | Contenerización | Implementación de Docker para el entorno de backend, facilitando el despliegue y la consistencia entre desarrolladores. |

### Fase 2 — Interacción en Tiempo Real (WebSockets)

| # | Entregable | Descripción |
|---|---|---|
| 2.1 | Gestión de Sesión Backend | Implementación de endpoints de WebSocket para actualizaciones de alta frecuencia y clase `SimulationSession` para manejar el estado en memoria. |
| 2.2 | Integración NativeWebSocket en Unity | Transición de `UnityWebRequest` a conexiones bidireccionales persistentes para manipulación física continua. |
| 2.3 | Gating de Mesa y Validación XR | Uso de `XRSocketInteractor` y `TableValidator.cs` para validación local de configuraciones antes de la apertura de red. |

### Fase 3 — Expansión y Fidelidad Visual

| # | Entregable | Descripción |
|---|---|---|
| 3.1 | Integración de Experimentos | Inclusión de dos nuevos módulos de física en el backend y sus correspondientes escenas y configuraciones en Unity. |
| 3.2 | Interfaces Diegéticas | Evolución de paneles planos a pantallas integradas visualmente en el entorno VR para una experiencia más inmersiva. |
| 3.3 | Acabado Visual Profesional | Implementación de URP, materiales PBR y Lightmapping para alcanzar estándares visuales sin comprometer el rendimiento (FPS). |

---

## 3. Cronograma del Proyecto

**Cronograma original (vigente hasta el 2026-10-19 — ver §5.1 para el replan activo):**

| Semana | Hitos Principales y Entregables |
|---|---|
| Semana 1 | Lanzamiento de `SceneController`, limpieza de C# y borrador inicial de FastAPI POST. |
| Semana 2 | Integración de `UnityWebRequest` + SSE, pruebas de flujo y Dockerización. |
| Semana 3 | Desarrollo de Endpoint WebSocket, `SimulationSession` y cliente `NativeWebSocket`. |
| Semana 4 | Configuración de `XRSocketInteractor` y lógica de `TableValidator`. |
| Semana 5 | Cierre de Fase 2: pruebas de integración, latencia y pulido de eventos de destrucción. |
| Semana 6 | Implementación de la física para nuevos experimentos en el backend. |
| Semana 7 | Creación de nuevas escenas y `TableLayoutConfig` en Unity. |
| Semana 8 | Diseño de interfaces diegéticas y refinamiento de inputs. |
| Semana 9 | Configuración de URP, PBR y procesos de Lightmapping. |
| Semana 10 | Cierre de Proyecto: control de calidad final, medición de rendimiento y pulido general. |

**Cronograma replanteado (vigente desde el 2026-10-19 — reemplaza la tabla de arriba de aquí en adelante; ver §5.1 para el razonamiento completo del replan):**

| Semana (fecha de inicio) | Hitos Principales y Entregables | Pista A (Nathalia) | Pista B (Luis) |
|---|---|---|---|
| Semana 3 (2026-10-20) | Cierre real de Fase 1 (verificación física del visor Wi-Fi, checklist en `02_Backend_Python.md` §10.5) + arranque de Fase 2 | Diseño de `SimulationSession` y endpoint WebSocket (2.1) | Verificación end-to-end del visor Wi-Fi (B4 pendiente) + investigación de `NativeWebSocket` para Unity |
| Semana 4 (2026-10-27) | Fase 2 en progreso: WebSocket funcional de lado servidor y cliente | `SimulationSession` completo + endpoint WS (2.1) | Integración `NativeWebSocket` en Unity (2.2) |
| Semana 5 (2026-11-03) | Cierre de Fase 2: integración, latencia, gating de mesa | Soporte de pruebas de latencia/integración desde el backend | `XRSocketInteractor` + `TableValidator` (2.3) + pruebas de integración end-to-end |
| Semana 6 (2026-11-10) | Fase 3 (alcance recortado — ver §5.1): física del experimento nuevo priorizado | Física del **1 experimento nuevo priorizado** (3.1 recortado) | Escena/`TableLayoutConfig` para ese mismo experimento |
| Semana 7 (2026-11-17) | Fase 3: integración del experimento nuevo + pulido mínimo viable | Soporte/ajustes de datos según pruebas en Unity | Integración del experimento en escena + ajustes de inputs (3.2 recortado a lo esencial, sin paneles diegéticos nuevos si el tiempo no alcanza) |
| Semana 8 (2026-11-24, cierre 2026-11-25) | Cierre de proyecto: QA final, pulido visual mínimo (sin Lightmapping completo salvo que quede tiempo), entrega | QA de backend, docs finales | QA de Unity, pulido visual mínimo viable, entrega |

---

## 4. Estrategia para Evitar Retrabajos

La eficiencia del desarrollo se basa en cuatro pilares de diseño preventivo:

- **Transporte de red agnóstico**: al establecer FastAPI desde la Fase 1, la transición a WebSockets en la Fase 2 es una mejora de protocolo que no altera la estructura del servidor persistente.
- **Centralización de Control**: el `SceneController` unifica la lógica de navegación desde el inicio, permitiendo añadir validaciones de seguridad (gating) sin modificar los bindings de cada escena individualmente.
- **Invarianza del Contrato de Datos**: el DTO `ProgressLine` se mantiene constante a través de todas las fases, garantizando que los scripts de visualización no queden acoplados a un protocolo de transporte específico ni deban reescribirse cuando cambie el transporte de red.
- **Escalabilidad de Configuración**: el patrón `TableValidator`/`TableLayoutConfig` permite la expansión de experimentos mediante datos y no mediante código, reduciendo la probabilidad de errores en la Fase 3.

---

## 5. Estado de Avance

Esta sección se actualiza conforme avanza cada semana — es el punto donde este documento deja de ser solo el plan original y empieza a reflejar qué tan cerca está el código real de cumplirlo.

### Semana 1 (2026-08-26) — Completada

| Entregable del plan | Estado | Dónde |
|---|---|---|
| 1.1 — `SceneController.cs` (Singleton) | Implementado | `Assets/Scripts/Managers/SceneController.cs` — navegación (`LoadIntro`/`LoadDosDetectores`/`LoadTresDetectores`) y estado del experimento (`CurrentExperiment`) centralizados; `DialogueManager.SelectOption()` ya delega ahí. |
| Reestructuración de `Assets/Scripts/` a organización por capas | Implementado | `Controllers/`, `Managers/`, `Models/`, `Networking/` (nueva, vacía) — migrado con `git mv` para preservar GUIDs; ver `ESTANDARES_DOCUMENTACION_TECNICA.md` §3. |
| Preparación de interacción física del láser (previo a 3.3) | Implementado | `LaserSource.cs` — se quitó `Input.GetKeyDown`; se agregaron `ToggleLaser()`/`TurnOn()`/`TurnOff()` públicos, listos para conectarse en el Inspector. |
| 1.3 (parcial) — borrador inicial de FastAPI POST | Borrador funcional | `Backend/server.py` — `POST /simulate` funcional (reutiliza `simulator.run()`); `GET /simulate/stream` (SSE) es un placeholder explícito, sin progreso real todavía. `Backend/requirements.txt` agregado (`fastapi`, `uvicorn[standard]`). |
| Documentación alineada al plan | Implementado | `ESTANDARES_DOCUMENTACION_TECNICA.md` v2.2.0 — integra `SceneController` como estándar (§5.11) y documenta FastAPI/SSE/WebSocket como objetivo activo (§7.4), no como arquitectura ficticia. |

**Pendiente explícito para Semana 2** (no adelantado esta semana, a propósito): conectar el progreso real de la simulación al endpoint SSE (hoy `simulator.py` solo emite progreso por `stdout` vía `utils.emit_progress()`, un mecanismo pensado para el subproceso de `main.py`, no para un servidor persistente); implementar el cliente `UnityWebRequest` en Unity (1.4); Dockerización del backend (1.5).

### Semana 2 (2026-09-17) — Completada (Pista A + Pista B; ver notas de infraestructura)

División de trabajo detallada en `SEMANA_2_ENTREGABLES.md` (Pista A = Backend/Python, Pista B = Unity/C#).

| Entregable del plan | Estado | Dónde |
|---|---|---|
| 1.3 — `GET /simulate/stream` real (A2) | Implementado | `Backend/server.py` — ya no es placeholder: `init_progress_system()` en `@app.on_event("startup")`, generador `_progress_stream()` con `asyncio.to_thread()` para no bloquear el event loop (corrige un bug del diseño original en `server_sse_handler.py.stub`, que llamaba `.get()` bloqueante directo dentro del generador async). Ver `02_Backend_Python.md` §5. |
| 1.3 (soporte) — callback de progreso (A1) | Implementado | `Backend/simulator.py` (`set_progress_callback()`/`_emit_progress()`) + `Backend/utils.py` (`create_progress_queue()`) — el modo CLI (`main.py`) no cambia de comportamiento; el modo servidor alimenta la cola que consume el SSE. Ver `02_Backend_Python.md` §3-4. |
| 1.4 — Cliente `UnityWebRequest` + SSE (B1-B3) | Implementado y committeado | `Assets/Scripts/Networking/SimulationClient.cs`, `SSEStreamReader.cs`, integrados en `SimulationControllerVR.cs`. Commit `a5e9b2e` en `semana-2/integracion-red` (local). |
| 1.5 — Dockerización (A3) | Implementado, sin build-test en esta sesión | `Backend/Dockerfile` + `Backend/docker-compose.yml` + `Backend/.dockerignore` — imagen `python:3.10-slim`, usuario sin privilegios, expone `0.0.0.0:8000`. **No se pudo ejecutar `docker build`/`docker run`** en el entorno donde se escribió (sin `docker` instalado ahí) — pendiente de un build real antes de considerarlo cerrado del todo. |
| A4 — Testing + docs | Parcial | `Backend/tests/test_sse_client.py` (nuevo, integración vía `http.client`, sin dependencias nuevas) — escrito y con su lógica de parseo SSE verificada de forma aislada, pero **no ejecutado contra un servidor real** (mismo bloqueo de red que impidió `docker build`: no se pudo instalar `fastapi`/`uvicorn` para levantar `server.py`). `02_Backend_Python.md` actualizado en vez de `Backend/README.md` (no existía; se prefirió no crear una segunda fuente de verdad junto a los `Docs/` numerados que ya documentan el backend). |
| B4 — Pruebas end-to-end | No verificado en esta sesión | Requiere Unity Editor abierto (visor o Play Mode) con el backend corriendo — ninguna de las dos cosas es posible en esta sandbox. El wiring de escena (`Scene_DosDet.unity`/`Scene_TresDet.unity`) se hizo a mano vía YAML y se validó por diff/conteo de documentos, no visualmente. |

**Bloqueos de infraestructura pendientes, no de código** (ver detalle en `02_Backend_Python.md` §9 y comentario de A3 arriba): el entorno donde se implementó todo esto tiene salida de red bloqueada hacia `github.com` (impide `git push`) y `pypi.org` (impide `pip install fastapi/uvicorn`, y por lo tanto tanto levantar `server.py` como construir la imagen Docker). Ambos son pasos de segundos desde una máquina normal — no representan trabajo pendiente de diseño o código, solo verificación en vivo que falta correr una vez.

**Hardening adicional post-cierre (2026-09-17, misma fecha, tras committear Pista A)**: al preguntarse explícitamente si el escenario "visor inalámbrico" ya funcionaba con Pista A + Pista B completas, se encontró que no del todo — "cada pista completa" no garantizaba que el visor Quest standalone pudiera de verdad hablarle al backend por Wi-Fi. Se corrigieron dos problemas independientes que ninguna de las dos pistas había cubierto, y se agregaron dos ayudas de diagnóstico:

| Problema/ayuda | Estado | Dónde |
|---|---|---|
| `server.py` fuera de Docker seguía en `host="127.0.0.1"` (loopback) en su bloque `__main__`, aunque el `CMD` de Docker ya usaba `0.0.0.0` | Corregido | `Backend/server.py` — ver `02_Backend_Python.md` §10.1. |
| Sin forma rápida de saber la IP LAN a poner en `backendUrl` | Agregado | `Backend/server.py::_get_lan_ip()`/`_print_lan_banner()` — banner al arrancar. Ver `02_Backend_Python.md` §10.2. |
| Android (API 28+) bloquea HTTP sin cifrar por default — habría fallado ya instalado en el visor, sin fallar ni en Editor ni por Quest Link | Corregido | `Assets/Plugins/Android/AndroidManifest.xml` (nuevo) + `ProjectSettings.asset` (`useCustomMainManifest: 1`). Ver `02_Backend_Python.md` §10.3. |
| Sin aviso si `backendUrl` queda en `localhost` dentro de un build standalone ya instalado | Agregado | `Assets/Scripts/Networking/SimulationClient.cs` y `SSEStreamReader.cs` — `Debug.LogWarning` en `Awake()`, solo en build Android real (no Editor, no Quest Link). Ver `02_Backend_Python.md` §10.4. |

Checklist físico restante (no es código, ver `02_Backend_Python.md` §10.5 para el detalle completo): confirmar misma red Wi-Fi sin aislamiento de clientes, aceptar el aviso del Firewall de Windows la primera vez que corra el backend, leer la IP del banner nuevo, actualizarla en `backendUrl` (ambos componentes, ambas escenas) y reconstruir/reinstalar el APK en el Quest — el fix de Android solo aplica a un build nuevo, no a uno ya instalado.

### Semanas 3–10 (plan original) — No iniciadas, reemplazadas por el replan de §5.1

El plan original numeraba la Fase 2 en Semanas 3-5 y la Fase 3 en Semanas 6-10, contando desde el 2026-08-26. Nunca se avanzó ninguna de ellas — ver §5.1 para el diagnóstico del atraso y el cronograma que las reemplaza.

## 5.1 Replan (2026-10-19)

**Diagnóstico**: entre el cierre de Semana 2 (2026-09-17, más el hardening Wi-Fi del 2026-09-19) y hoy (2026-10-19) pasaron 4 semanas sin avanzar ninguna semana nueva del plan. El único commit de ese periodo (`aa1c299`, 2026-09-19, de Luis) actualizó `backendUrl` a `http://192.168.100.32:8000` en ambas escenas — un paso real del checklist físico de §10.5 — pero no se completó el resto de ese checklist (no hay evidencia de rebuild/reinstalación del APK, el commit mismo dice "without apk in meta quest"), así que B4 (pruebas end-to-end) sigue sin verificarse, y Fase 2 no inició. Con 10 semanas originales planeadas desde el 2026-08-26, el plan terminaría el 2026-11-04; a la fecha de este replan ya pasaron 8 de esas 10 semanas con solo 2 semanas de trabajo real completadas.

**Decisión de negocio (confirmada con Luis el 2026-10-19)**: la fecha límite se mueve del 2026-11-04 al **2026-11-25** (3 semanas adicionales) para absorber el atraso sin sacrificar la Fase 2 completa. El equipo que ejecuta el resto del plan son **Nathalia (Pista A, backend) y Luis (Pista B, Unity)** — el mismo split de Semana 2 — sin Ernesto Pérez en esta etapa.

**Qué se preserva sin recorte**: toda la Fase 2 (2.1 `SimulationSession`+WebSocket, 2.2 `NativeWebSocket` en Unity, 2.3 `XRSocketInteractor`+`TableValidator`) se mantiene completa, en Semanas 3-5 del nuevo cronograma — es la pieza arquitectónica central del plan maestro y recortarla invalidaría el objetivo de "interacción en tiempo real" que motiva todo el proyecto.

**Qué se recorta y por qué**: la Fase 3 original (3.1 dos experimentos nuevos, 3.2 interfaces diegéticas, 3.3 URP+PBR+Lightmapping completo) no cabe entera en las 3 semanas que quedan (Semanas 6-8 del nuevo cronograma) después de proteger la Fase 2 completa. Recortes concretos:
- **3.1**: de **dos** experimentos nuevos a **uno solo**, el que se priorice como más demostrable/relevante para el objetivo didáctico del proyecto (ver `README.md` §"Por qué existe este proyecto") — pendiente de que Luis/Nathalia elijan cuál.
- **3.2**: interfaces diegéticas se reducen a "lo esencial" (ajustes de inputs para que el experimento nuevo funcione en VR), no la evolución visual completa de paneles a pantallas integradas que describía el plan original.
- **3.3**: Lightmapping/PBR completo queda como aspiracional ("si queda tiempo en Semana 8"), no como entregable garantizado — se prioriza que el proyecto cierre funcional sobre que cierre visualmente pulido.

**Qué pasa si este replan tampoco se cumple**: si para el cierre de Semana 5 (2026-11-10) la Fase 2 no está completa, la Fase 3 completa queda fuera de alcance del 2026-11-25 — en ese escenario, la recomendación sería entregar con Fase 1+2 cerradas y Fase 3 explícitamente fuera de alcance, en vez de forzar una Fase 3 a medias que comprometa la calidad de lo ya construido.

---

## 5.2 Estado real frente al roadmap (2026-12-03)

### Lectura corta

| | Roadmap (replan) | Estado real |
|---|---|---|
| Fecha límite | 2026-11-25 | **Vencida hace 8 días.** El replan no se cumplió. |
| Fase 1 (SSE, Docker, `UnityWebRequest`) | Cerrada en Semana 3 (2026-10-20) | Código completo; **sin verificar en el visor** (B4), `docker build` sin ejecutar, `uvicorn` sin levantar con la versión actual. |
| Fase 2.1 (`SimulationSession` + WebSocket) | Semanas 3–4 | **Escrita y probada** a nivel de lógica y de bucle de conexión; **no probada contra `uvicorn`**. |
| Fase 2.2 (`NativeWebSocket` en Unity) | Semana 4 | **Escrita; sin compilar en Unity.** Falta instalar el paquete y el símbolo de compilación. |
| Fase 2.3 (`TableValidator`, gating de mesa) | Semana 5 | **Escrita; sin compilar en Unity y sin cablear en ninguna escena.** Las escenas no tienen ningún `XRSocketInteractor`. |
| Fase 3 (experimento nuevo, UI diegética, URP/PBR) | Semanas 6–8 | No iniciada. |

El avance de esta etapa es de **código y de pruebas del lado del servidor**. Todo lo que depende de abrir Unity o de usar el visor sigue sin ejecutarse, y es justamente lo que decide si una fase se puede dar por cerrada.

### Qué se comprobó y cómo

| Componente | Cómo se comprobó | Qué no demuestra |
|---|---|---|
| `session.py`, `ws_handler.py` | 47 pruebas unitarias y de bucle asíncrono (`tests/test_session.py`, `tests/test_ws_handler.py`) y prueba de mutación manual con 20 defectos introducidos a propósito: 18 detectados por una aserción y 2 solo porque la suite no termina (ver `02_Backend_Python.md` §12.4). | Que `uvicorn` y `fastapi` los carguen: no se pudieron instalar. |
| Protocolo sobre sockets reales | `tests/test_ws_client.py` (10 pruebas, cliente RFC 6455 propio en la biblioteca estándar) contra un servidor Tornado que reutiliza `ws_handler` y `session`: 10/10. | No es `uvicorn`. Es evidencia del protocolo y de la lógica, no del despliegue. |
| Código C# nuevo | Verificación estructural (llaves y paréntesis balanceados, un tipo por archivo, nombre de archivo = tipo, GUIDs únicos, `.meta` presentes) y contraste de las firmas de XR Interaction Toolkit con su código fuente en `Library/PackageCache`. | **No se compiló.** No hay `mono`, `dotnet` ni `mcs` en el entorno de desarrollo y la red está bloqueada. Además, `NativeWebSocketTransport.cs` se escribió contra la API de NativeWebSocket recordada de memoria, porque el paquete no está en el repositorio. Puede haber errores de compilación. |
| Comentarios/estándares | Huella del código ejecutable (sin comentarios, docstrings ni texto de cadenas) antes y después de reescribir comentarios: idéntica en `simulator.py`, `utils.py`, `main.py`, `wave_simulator.py` y en los 6 `.cs` heredados. Es una verificación hecha con scripts propios que no están en el repositorio. | Dos cambios sí alteran código ejecutable, a propósito: la propiedad `BackendUrl` en `SimulationClient.cs` y el contenido de `server.py` (nuevo endpoint, candado de ejecución única). Los mensajes de usuario de `server.py` y de los `.cs` pasaron de español a inglés (regla §1.1). |

### Lo que falta para cerrar cada fase

**Fase 1**
- `pip install -r Backend/requirements.txt` y `uvicorn server:app --host 0.0.0.0`; con el servidor arriba, `python tests/test_sse_client.py` (3 pruebas).
- `docker compose up --build` desde `Backend/`.
- Abrir el proyecto en Unity y comprobar que no hay errores de compilación.
- Comprobar *Player Settings > Other Settings > Allow downloads over HTTP* (`02_Backend_Python.md` §10.5, paso 4b).
- Reconstruir el APK, instalarlo en el Quest y ejecutar una simulación por Wi-Fi (B4). Pasos en `05_Guia_Visor_Wireless.md`.

**Fase 2**
- Con el servidor arriba: `python tests/test_ws_client.py` (10 pruebas) contra `uvicorn`.
- Instalar NativeWebSocket (*Window > Package Manager > Add package from git URL*, repositorio `endel/NativeWebSocket`, ruta `#upm`) y añadir `VIRTUALLAB_NATIVE_WEBSOCKET` en *Player Settings > Scripting Define Symbols* para Android y Standalone. Sin ambos, el cliente WebSocket informa un error y no conecta.
- Añadir `SimulationSocketClient` al GameObject `GestorSimulacion` de `Scene_DosDet` y `Scene_TresDet` (el único que existe en esas dos escenas; `Scene_1Intro` no lo tiene); usará el `backendUrl` de `SimulationClient`.
- Crear los `XRSocketInteractor` de la mesa y los `TablePiece` de las piezas, un `SO_TableLayout` por experimento (*Create > VirtualLab > Table Layout Config*), y cablear `TableValidator` y `TableGate`.
- Decidir la interacción con el láser: `LaserSource.ToggleLaser()` existe pero ningún evento de escena lo invoca (los métodos del botón de las escenas solo llaman a `RunExperiment`).
- Medir latencia con `SimulationSocketClient.Ping()` en el visor (entregable de la Semana 5 del replan).

### Decisión de fechas pendiente

El replan asumía arrancar el 2026-10-20. El trabajo de código de la Fase 2 se hizo en diciembre, 6 semanas después. Quedan tres caminos y la elección es del equipo, no se asume aquí:

1. **Nuevo plazo**, contando las verificaciones físicas de Fase 1 y 2 como entregables propios (son lo que más tiempo real consume y lo que aún no se ha hecho).
2. **Entregar con Fase 1 y 2 verificadas** y declarar la Fase 3 fuera de alcance, como ya preveía §5.1 para este caso.
3. **Recortar la Fase 2 a 2.1 + 2.2** (sin gating de mesa) para llegar a una demostración de WebSocket en el visor.

---

## 6. Ver también

- `00_Overview_Arquitectura.md` §2 — arquitectura vigente hoy (subproceso + `stdout` + archivos), y cómo coexiste con esta migración.
- `02_Backend_Python.md` §10.5 — checklist físico pendiente de verificación (B4) antes de poder cerrar Fase 1 del todo.
- `02_Backend_Python.md` — detalle de los módulos que `server.py` reutiliza sin duplicar (`simulator.py`, `utils.py`).
- `ESTANDARES_DOCUMENTACION_TECNICA.md` §2, §5.11, §6, §7.4 — cómo cada fase de este plan se traduce en convenciones de código concretas.
- `03_Cumplimiento_y_Brechas.md` — brechas encontradas antes de que arrancara este plan; varias de sus recomendaciones pendientes (§4, folder por capas) ya se resolvieron como parte de la Semana 1.
- §5.1 (arriba) — el replan del 2026-10-19: fecha límite 2026-11-25 (vencida), equipo (Nathalia + Luis), y alcance recortado de Fase 3.
- §5.2 (arriba) — estado real frente al roadmap al 2026-12-03 y decisión de fechas pendiente.
- `05_Guia_Visor_Wireless.md` — guía detallada de los pasos físicos del visor inalámbrico.
- `02_Backend_Python.md` §12 — protocolo del canal WebSocket y sus pruebas.
- `01_Frontend_Unity.md` §8 — cliente WebSocket y validación de mesa en Unity.
