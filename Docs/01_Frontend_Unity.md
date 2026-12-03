# 01. Frontend Unity — Estado Real

**Fecha de auditoría inicial**: 2026-08-26 · **Rama**: `MVP_escenas`
**Última actualización**: 2026-12-03 (Fase 2: cliente WebSocket y validación de mesa)

Ver advertencia sobre estado del repo en `00_Overview_Arquitectura.md`.

---

## 1. Inventario de scripts (`Assets/Scripts/`)

```
Assets/Scripts/
├── Controllers/
│   ├── LaserSource.cs                  (láser; ToggleLaser/TurnOn/TurnOff públicos)
│   ├── BboCrystal.cs
│   ├── BeamSplitter.cs
│   ├── DetectorLogic.cs                (stub)
│   └── SimulationControllerVR.cs       (puente Unity↔backend por HTTP+SSE; define también ProgressLine/ProgressLineWire)
├── Managers/
│   ├── SceneController.cs              (singleton de navegación)
│   ├── DialogueManager.cs
│   ├── SimulationUIController.cs
│   └── TableGate.cs                    (Fase 2.3 — une la validación de mesa con la sesión de red)
├── Models/
│   ├── GrangierDataReader.cs           (DTOs de output.json + paneles flotantes)
│   ├── SimulationSessionState.cs       (Fase 2.2 — estado de la sesión que reporta el servidor)
│   ├── SessionStartedInfo.cs           (Fase 2.2 — anuncio de sesión)
│   ├── TableLayoutConfig.cs            (Fase 2.3 — ScriptableObject con los slots que exige un experimento)
│   ├── TableSlotRequirement.cs         (Fase 2.3)
│   └── TableValidationResult.cs        (Fase 2.3)
├── Interfaces/
│   └── IWebSocketTransport.cs          (Fase 2.2 — contrato del transporte WebSocket)
├── Networking/
│   ├── SimulationClient.cs             (POST /simulate)
│   └── SSEStreamReader.cs              (GET /simulate/stream)
├── WebSocket/
│   ├── SimulationSocketClient.cs       (Fase 2.2 — sesión persistente /ws/simulation)
│   ├── SimulationSocketProtocol.cs     (Fase 2.2 — mensajes, constructores y parsers)
│   └── NativeWebSocketTransport.cs     (Fase 2.2 — transporte sobre NativeWebSocket; compila solo con VIRTUALLAB_NATIVE_WEBSOCKET)
├── XR/
│   ├── TableValidator.cs               (Fase 2.3 — valida la mesa a partir de los XRSocketInteractor)
│   ├── TablePiece.cs                   (Fase 2.3 — identifica una pieza agarrable)
│   └── TableSocketBinding.cs           (Fase 2.3 — asocia un slot con un socket)
├── Utils/
│   └── TableLayoutEvaluator.cs         (Fase 2.3 — reglas de validación puras, sin Unity)
└── Editor/
    └── (herramientas de editor)
```

**Cambio desde auditoría inicial (2026-08-26)**:
- Reestructuración por capas implementada en Semana 1.
- `SceneController.cs` — singleton nuevo, punto único de entrada para navegación.
- Scripts reasignados a carpetas según responsabilidad (Controllers, Managers, etc.).

**Notas sobre reorganización (resuelta)**:
- Carpetas antiguas (`Dialogue/`, `Optics/`, `VR/`, `Utils/`) remplazadas por estructura por capas (Controllers, Managers, Models, etc.) según `ESTANDARES_DOCUMENTACION_TECNICA.md`.
- `VolumetricLines` movido a `Assets/ThirdPartyOverrides/VolumetricLines/`.
- Ver `03_Cumplimiento_y_Brechas.md` para detalles de cambios previos.

---

## 2. El nuevo punto de entrada: `SceneController.cs` (Semana 1)

- Singleton que centraliza la navegación entre escenas (`LoadIntro()`, `LoadDosDetectores()`, `LoadTresDetectores()`).
- Mantiene el estado del experimento actual (`CurrentExperiment`, `CurrentDetectorMode`).
- Desacopla UI y XR Interaction Toolkit de la lógica de simulación.
- `DialogueManager.SelectOption()` delega a `SceneController` en lugar de llamar directamente a `SceneManager.LoadScene()`.

---

## 3. Los tres scripts de simulación (Managers)

### 3.1 `SimulationControllerVR.cs` — el puente Unity↔Python

- Define `enum ExperimentType`, `RunGrangierSimulation()` (abre el stream SSE y lanza `POST /simulate` a través de `SimulationClient`/`SSEStreamReader`) y `ProcessProgressLine()` (parsea cada línea JSON de progreso). Ya no lanza ningún subproceso.
- Define el par de DTOs `ProgressLine` (pública, camelCase, consumida por el resto del código C#) / `ProgressLineWire` (privada, snake_case, espejo exacto de las claves JSON de Python) con un método estático `FromWire()` que traduce una a la otra.

### 3.2 `GrangierDataReader.cs` — lectura de resultados + panel flotante

- Define las DTOs `GrangierOutput` / `GrangierResults` / `SweepPoint` / `DetectorRuns` / `Run`, cada una con su contraparte `...Wire`, siguiendo el mismo patrón `FromWire()`.
- `UpdateFloatingPanels()`: lee `output.json` **una sola vez, en `Start()`**, y actualiza dos paneles flotantes en el mundo (`coincidencesPanel`, `g2Panel`) con el resultado. Usa `hwpSweep[0]` — correcto dado que Python solo escribe un punto en `hwp_sweep` (ver `02_Backend_Python.md`).
- `ShowLiveProgress(ProgressLine p)`: método completo, escrito específicamente para refrescar esos mismos paneles en tiempo real conforme llegan líneas de progreso. **Ahora se invoca**: `Start()` se suscribe por código (`GetComponent<SimulationControllerVR>().OnProgressReceived.AddListener(ShowLiveProgress)`), con `RemoveListener` simétrico en `OnDestroy()` — ver fix en `03_Cumplimiento_y_Brechas.md` §1. Nota aparte: en `Scene_DosDet.unity` los campos `coincidencesPanel`/`g2Panel` siguen sin asignar en el Inspector (no hay UI world-space creada para ellos todavía), así que hoy el método corre pero sale temprano tras loguear un warning — sigue pendiente crear esa UI.
- Presente como componente en `Scene_DosDet.unity` (confirmado por GUID `3400b660265c49a48a8412f5e87ec2ed`). **Ausente** en `Scene_TresDet.unity` y `Scene_1Intro.unity`.

### 3.3 `SimulationUIController.cs` — UI de canvas flotante (loading/terminal/summary)

- Maneja un flujo de 3 vistas: `loadingView` → `terminalView` → `summaryView`.
- `RunExperiment()`: resetea estado y muestra `loadingView` antes de lanzar la simulación. Antes solo `Scene_TresDet.unity` disparaba este método; `Scene_DosDet.unity` saltaba directo a `SimulationControllerVR.RunGrangierSimulation()`. Corregido — ver `03_Cumplimiento_y_Brechas.md` §2 — ambas escenas usan hoy el mismo flujo vía `RunExperiment()`.
- `HandleProgress()`: recibe cada `ProgressLine` y actualiza `terminalView` en vivo.
- `HandleCompletion()`: construye el resumen final — `BuildGrangierSummary()` a partir del último progreso recibido en vivo, o `BuildWaveSummary()` releyendo `output.json` para el experimento de interferencia.
- `HandleError()`: muestra los fallos reportados por el backend o por la red.
- Define también `WaveOutput` / `WaveResults` (con su `...Wire`), para el experimento de interferencia.

---

## 4. El pipeline óptico (Controllers)

Cadena de activación en cascada, cada script disparando al siguiente:

`LaserSource.cs` → `BboCrystal.cs` → `BeamSplitter.cs` → `DetectorLogic.cs`

- **`LaserSource.cs`**: ya no usa el teclado. Expone `ToggleLaser()`, `TurnOn()` y `TurnOff()` públicos para conectarlos a una interacción VR; **ningún evento de escena los invoca todavía**, así que hoy el láser no se enciende desde ninguna escena. Contraste con `DialogueManager.cs`, diseñado desde el inicio sin teclado (ver §5).
- **`BboCrystal.cs`**: `ActivateCrystal()` / `DeactivateCrystal()` configuran 3 `LineRenderer` (bombeo, señal, testigo) con colores y posiciones propias, y encadena a `BeamSplitter`.
- **`BeamSplitter.cs`**: `ActivateSplitter()` / `DeactivateSplitter()` configuran los haces transmitido y reflejado, y encadenan a `DetectorLogic`.
- **`DetectorLogic.cs`**: **stub** — `ActivateDetectors()` solo hace 3 `Debug.Log()`, sin lógica real de detección todavía.

---

## 5. Diálogo e introducción (DialogueManager)

- Sistema de diálogo tipeado (`TypeLine()` con efecto de máquina de escribir) + sistema de elección de experimento.
- Diseñado explícitamente para VR: el avance de diálogo y la selección de opciones se manejan mediante `Button.onClick`, activados por el ray interactor de los controles VR — **sin ninguna dependencia de teclado**, según el propio comentario del código ("There is no keyboard dependency anywhere in the script").
- `SelectOption(0)` → `SceneManager.LoadScene("Scene_DosDet")`; `SelectOption(1)` → `SceneManager.LoadScene("Scene_TresDet")`.
- Vive como prefab (`Assets/Prefabs/PF_DialogueManager.prefab`, junto con `PF_EventSystem.prefab`) instanciado en `Scene_1Intro.unity` — no como componente suelto en la escena. Confirmado por GUID del prefab (`02b5b195a1b1656449d55689f845e30f`, 64 referencias en la escena, correspondientes al `PrefabInstance` y sus overrides).
- Usa `[FormerlySerializedAs(...)]` en cada campo serializado renombrado (`botonAvanzar`→`advanceButton`, `panelDecisiones`→`choicesPanel`, `botonOpcion1`→`option1Button`, `botonOpcion2`→`option2Button`) — preserva los valores ya asignados en el Inspector a través del refactor de nombres español→inglés. Mismo patrón se repite en prácticamente todos los scripts del proyecto.

---

## 6. Inventario de componentes por escena (resuelto por GUID)

| Script | `Scene_1Intro` | `Scene_DosDet` | `Scene_TresDet` |
|---|---|---|---|
| `DialogueManager` (vía prefab `PF_DialogueManager`) | ✅ | — | — |
| `LaserSource` | ✅ (×1) | ✅ (×1) | ✅ (×1) |
| `BboCrystal` | ✅ (×2) | ✅ (×2) | ✅ (×2) |
| `BeamSplitter` | ✅ (×1) | ✅ (×1) | ✅ (×1) |
| `DetectorLogic` | — | ✅ (×1) | ✅ (×1) |
| `SimulationControllerVR` | — | ✅ (×1) | ✅ (×1) |
| `SimulationUIController` | — | ✅ (×1) | ✅ (×1) |
| `GrangierDataReader` | — | ✅ (×1) | **— (ausente)** |

La presencia de `BboCrystal`/`LaserSource`/`BeamSplitter` en `Scene_1Intro` corresponde a una vista previa del aparato durante el diálogo introductorio (no participa en el cálculo real, que ocurre en las escenas `DosDet`/`TresDet`).

---

## 7. XR: paquetes instalados vs. uso real (corregido)

**Corrección importante sobre este hallazgo**: la búsqueda original filtraba por un mapa de GUID construido desde `Assets/Scripts/**/*.cs.meta` — un método que **no puede** encontrar componentes de paquetes (XR Interaction Toolkit vive en `Library/PackageCache`, fuera de `Assets/Scripts/`). Es decir, el "0 coincidencias" medía una limitación de la búsqueda, no la ausencia real del componente. Repitiendo la búsqueda identificando el componente por la firma de sus campos serializados (`m_InteractionManager`, `m_SelectMode`, `m_FocusMode`, sin `m_AttachTransform`/`movementType` de un `XRGrabInteractable`) en vez de por GUID:

**El GameObject "Boton", presente en `Scene_DosDet.unity` y `Scene_TresDet.unity`, es un XR Interactable real**, y su evento `m_SelectEntered` es lo que dispara `SimulationUIController.RunExperiment()` — correr el experimento desde el control VR ya funciona vía XRI, sin teclado ni `Button.OnClick` de canvas. Ver `03_Cumplimiento_y_Brechas.md` §6 para el detalle completo de esta corrección.

Lo que sigue siendo cierto: XR Hands 1.6.2 y los paquetes de Meta/Oculus/OpenXR están instalados (`Packages/manifest.json`); no se re-verificó en este pase si la locomoción usa joystick o el sistema de locomoción de XRI (esa parte del hallazgo original se deja como estaba, sin auditar de nuevo).

Esto deja al proyecto en un estado mixto de "VR-readiness", más avanzado de lo que el hallazgo original sugería:
- `DialogueManager.cs` — migrado a interacción por ray interactor + `Button.onClick`, sin teclado.
- GameObject "Boton" (`Scene_DosDet`/`Scene_TresDet`) — XR Interactable real, `m_SelectEntered` sin teclado.
- `LaserSource.cs` — sin teclado, pero **sin interacción conectada**: a qué debería responder (¿un socket?, ¿un botón físico del laboratorio?, ¿el mismo select del botón "Boton"?) es una decisión de diseño pendiente del equipo.

---

## 8. Red: HTTP + SSE (Fase 1) y WebSocket (Fase 2)

**Fase 1 — implementada.** `SimulationClient` hace `POST /simulate` con `UnityWebRequest` y `SSEStreamReader` consume `GET /simulate/stream` con un `DownloadHandlerScript`. `SimulationControllerVR` los integra conservando su API pública, así que `SimulationUIController` no cambió. Unity ya no lanza Python ni escribe `input.json`. **Pero sigue leyendo `Backend/output.json` del disco en dos sitios** (ver brecha abajo). Falta además la verificación en el visor físico (B4) — ver `04_Plan_Maestro_Migracion.md` §5.2.

**Brecha abierta (Fase 1.4 incompleta): lectura de disco que sobrevive.** El plan (§2, entregable 1.4) pide eliminar la lectura de disco local. Hoy quedan dos lecturas de `../Backend/output.json` relativas a `Application.dataPath`:

| Dónde | Para qué | Efecto en un visor standalone |
|---|---|---|
| `GrangierDataReader.Start()` / `UpdateFloatingPanels()` | Rellena los paneles flotantes con el resultado de la corrida anterior. | En el Quest esa ruta no existe: registra un error al iniciar y no actualiza nada. En el Editor funciona solo si el backend corre en la misma máquina y escribió el archivo (`main.py`); `server.py` **no** escribe `output.json`. |
| `SimulationUIController.BuildWaveSummary()` | Resumen del experimento de interferencia de ondas. | Mismo problema; además ninguna escena dispara ese experimento. |

Ambas deberían alimentarse del JSON que ya entrega `SimulationClient.OnSimulationComplete` (el cuerpo de la respuesta de `POST /simulate`) o del `result` del WebSocket. No se tocó en esta etapa porque cambia comportamiento visible de las escenas y requiere probarlo en Unity.

**Fase 2.2 — escrita, sin compilar ni probar en Unity.** `SimulationSocketClient` mantiene una conexión persistente a `/ws/simulation` y expone eventos en el hilo principal: `OnSessionStarted`, `OnStateChanged`, `OnProgressLine` (mismo JSON que el SSE, por lo que se puede reutilizar el parseo de `ProgressLine`), `OnSimulationResult`, `OnSimulationError`, `OnServerError` y `OnLatencyMeasured`. Los mensajes salientes se envían uno a la vez y en orden. La URL se toma del `backendUrl` de `SimulationClient` en el mismo GameObject, o de un campo propio si se rellena.

El transporte está detrás de `IWebSocketTransport`. La implementación `NativeWebSocketTransport` usa el paquete NativeWebSocket y solo compila con el *scripting define symbol* `VIRTUALLAB_NATIVE_WEBSOCKET`. **Se escribió contra la API documentada del paquete (`WebSocket`, `OnOpen`/`OnClose`/`OnError`/`OnMessage`, `Connect`, `SendText`, `Close`, `DispatchMessageQueue`, `State`) recordada de memoria, no leída del código del paquete**, porque no está en el repositorio ni se pudo descargar; si la versión instalada difiere, ese archivo es el único que habrá que ajustar. sin él, `Connect()` informa un error claro en lugar de romper la compilación del proyecto. **Instalar el paquete y añadir el símbolo son pasos manuales** (ver `04_Plan_Maestro_Migracion.md` §5.2).

**Fase 2.3 — escrita, sin compilar ni probar en Unity.** La validación de la mesa se hace localmente, antes de abrir la red:

| Pieza | Función |
|---|---|
| `TableLayoutConfig` (ScriptableObject) | Declara, por experimento, qué pieza debe ocupar cada slot. Un experimento nuevo se agrega con otro asset, no con código. |
| `TablePiece` | Identifica con un `pieceId` cada componente agarrable. |
| `TableValidator` | Escucha `selectEntered`/`selectExited` de los `XRSocketInteractor` indicados y recalcula; expone `IsValid`, `Problems` y `OnValidityChanged`. |
| `TableLayoutEvaluator` | Reglas puras (sin Unity ni XRI): slot vacío, pieza equivocada, slot repetido, layout sin slots. |
| `TableGate` | Abre la conexión solo cuando la mesa es válida, informa `table_state` al servidor y bloquea `TryRun()` mientras no estén listas ambas cosas. |

El servidor repite la comprobación (rechaza `run`/`measure` con `table_not_validated`), de modo que el gating local es una optimización de experiencia y no la única barrera.

**No hay todavía en ninguna escena** un `SimulationSocketClient`, un `TableValidator`, un `TableGate`, un `SO_TableLayout` ni sockets XR: las escenas actuales no tienen ningún `XRSocketInteractor`. Cablearlo es trabajo de Unity Editor y de diseño de la mesa.

---

## 9. Ver también

- Hallazgo crítico (`ShowLiveProgress` nunca conectado) e inconsistencia de flujo (`Scene_DosDet` evita `SimulationUIController.RunExperiment()`): detallados con su análisis de impacto en `03_Cumplimiento_y_Brechas.md`.
- Contrato de datos consumido por estos scripts (`input.json`/`output.json`, formato de `ProgressLine`): `02_Backend_Python.md`.
