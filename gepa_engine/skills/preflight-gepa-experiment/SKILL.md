---
name: preflight-gepa-experiment
description: Comprueba la ejecución y medida de GEPA y su adaptador al terminar de preparar un experimento, antes de iniciar, reintentar o trasladar, y al cambiar adaptador, evaluación o entorno. No se activa para consultar estado, cancelar o revisar resultados.
license: MIT
metadata:
  version: "0.1.0"
  engine: "gepa==0.1.4"
---

# preflight-gepa-experiment

Comprueba si la siguiente acción autorizada puede ejecutar y medir el artefacto
previsto. Sirve para el motor empaquetado y para GEPA con una integración propia.
La comprobación conserva las aprobaciones vigentes; no aprueba ni lanza trabajos.

## 1. Recuperar contrato y estado

Lee petición, materiales y evidencia antes de preguntar o crear recursos.
Identifica objetivo, siguiente acción, autorización, original, artefacto mutable,
adaptador, ejecutor, evaluador, datos, modelos y entorno. Para recuperar o trasladar,
localiza también checkpoint, operaciones pendientes y propietario.
Usa solo interfaces CLI/MCP existentes; inspecciona ayuda o código ante dudas.
Para el motor empaquetado, consulta [prepare](../prepare-gepa-experiment/SKILL.md)
y [optimize](../optimize-with-gepa/SKILL.md). Para GEPA directo o un adaptador
propio, conserva su interfaz, formatos e instalación: JEV y Skill son dos casos,
no los únicos. Esta skill no añade una tool ni un comando de preflight.
Listo cuando nombras la acción y sus entradas efectivas o su incertidumbre crítica.

## 2. Reutilizar evidencia y delimitar el delta

Vincula versiones o identidades de código, GEPA, adaptador, artefactos, evaluador,
datos y configuración efectiva. Reutiliza previews, recibos y pruebas vigentes;
identifica el cambio o la incertidumbre que exige cada comprobación nueva.
Un ajuste operacional no exige repetir el piloto ni el dataset completo.
Resuelve faltantes con train/val ya expuestos; reserva test para su evaluación final.
Conserva gold y referencias independientes con procedencia: la interpretación del
propio LLM no los reemplaza ni autoriza corregirlos.
Listo cuando cada faltante tiene un motivo concreto; recuperar contexto no invalida
toda la evidencia anterior.

## 3. Comprobar las garantías aplicables

Inspecciona configuración, solicitudes y recibos reales. Ante un fallo, una brecha
o un cambio, lee las filas pertinentes de [checks.md](checks.md) y prueba solo lo
que falte. Vincula cada garantía aplicable a evidencia o a un faltante concreto:

- **Mutabilidad:** cambia el artefacto previsto y el ejecutor consume ese cambio,
  dentro del alcance permitido; identifica original, candidato, padre y delta relativo.
- **Capacidad y feedback:** comprueba los schemas y verifica o reutiliza la
  [entrega al proponente](checks.md#entrega-al-proponente) en cada vía aplicable.
  Exige herramientas solo si la tarea las necesita.
- **Medida:** score y comparación usan partición, cohorte, entradas, métrica, escala,
  evaluador, modelo y candidato correctos. Un hash no prueba cohorte; NaN/inf no cumplen metas.
  Revisa [variabilidad](checks.md#variabilidad) al comparar o repetir mediciones.
- **Caché:** la clave separa partición, ejemplo y contexto relevante de ejecución,
  incluidos candidato, modelo y evaluación cuando puedan variar.
- **Errores:** el fallo terminal conserva causa y estado durable a través de las capas;
  infraestructura rota no se vuelve score y una operación incierta no se reintenta a ciegas.
- **Presupuestos:** entrada, salida, acciones, tiempo y llamadas corresponden al pedido
  realmente enviado y al servidor efectivo, con reserva para una respuesta terminal válida.
  Distingue límites globales, por operación y condiciones de parada del experimento.
- **Continuidad:** la solicitud real cubre original, mejor resultado e intentos negativos
  relevantes con evidencia y permisos; genealogía no equivale a historial completo.
- **Recuperación:** checkpoint y recibos distinguen completado, pendiente e incierto;
  permiten continuar conservando acciones, referencias y padre sin duplicar efectos.

Para traslado o I/O externo comprueba además lo aplicable: rutas/directorios,
intérprete y dependencias, endpoints desde el host real, bytes, propietario/cierre,
progreso tras desconectar y limpieza local independiente del éxito de SSH.
Listo cuando cada garantía aplicable tiene evidencia o un faltante con impacto definido.

## 4. Completar el eslabón faltante

Si falta evidencia crítica, usa el menor ciclo real ya autorizado sobre train/val
expuestos: propuesta → artefacto cambiado → ejecución que lo consume → salida y
feedback → score comparable → estado durable. Una preview existente cubre solo los
eslabones ejecutados. Si ninguna interfaz existente permite observar un eslabón sin
la propia acción autorizada, como la primera propuesta del motor empaquetado,
márcalo **pendiente**, con responsable y señal a comprobar en los primeros eventos
del trabajo. Ese resultado necesariamente futuro no bloquea por sí solo el arranque;
un fallo concreto o una precondición crítica incumplida sí lo bloquea.
Prueba errores/recuperación de forma aislada preservando trabajo vivo.
Conserva el alcance autorizado: el preflight no lanza búsquedas ni consume test ni amplía
permisos. Si una prueba crítica requiere autorización adicional, registra ese faltante.
Un candidato válido que empeora acredita una medición útil; no se exige mejora ni
una revisión causal del dominio. Listo con los eslabones críticos acreditados,
los pendientes que dependen de la acción autorizada asignados a su observación
inicial, o el bloqueo identificado con evidencia, responsable y siguiente acción mínima.

## 5. Entregar al workflow solicitante

Guarda el informe en el proyecto: acción, versiones, delta, evidencia reutilizada y
resultado por garantía: **verificado**, **pendiente**, **no aplicable** o **bloqueo**.
Bloquea solo incertidumbres críticas para ejecutar o medir correctamente; enumera las
opcionales sin convertirlas en gates. Separa funcionamiento, calidad del candidato y
recursos propios retenidos con su motivo. Cierra cuando el informe dice si puede seguir
la acción ya autorizada o qué falta para hacerlo; el workflow solicitante ejecuta su paso.
