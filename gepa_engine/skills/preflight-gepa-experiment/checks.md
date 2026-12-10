# Señales y comprobaciones del preflight

Referencia condicional de [SKILL.md](SKILL.md): lee las filas afectadas por el
cambio o fallo. Reutiliza evidencia vigente; no es una suite obligatoria.

| Error posible | Señal que importa | Verificación mínima pertinente |
| --- | --- | --- |
| Propuesta sin cambio efectivo | Cambia la explicación; el ejecutor ignora el candidato | Compara artefacto mutable antes/después y su identidad consumida. Verifica límites de mutabilidad y transformación con la API efectiva; distingue original, padre y delta relativo. |
| Capacidad o feedback insuficientes | Schemas incompatibles, referencias irresolubles o familias sin contexto | Inspecciona solicitud y recibo completos: schema, implementación, permisos, procedencia, denominadores y datos efectivamente entregados al proponente. Prueba una capacidad solo si la tarea la necesita; preparación y ejecución acreditan hitos distintos. |
| Score de otra cohorte o modelo | Hash válido con partición, entradas, escala o artefacto distintos | Verifica manifest, IDs exactos, conteo, completitud, métrica, escala, evaluador y modelo real. Empareja baseline/candidato y comprueba también la identidad presentada en feedback. |
| Test o gold contaminados | Selección usa reservado o la salida redefine la referencia | Comprueba procedencia, exposición, agrupación y referencia independiente. Registra límites: hashes distintos no prueban independencia semántica; una interpretación visual del LLM no es gold. |
| Colisión de caché | IDs iguales entre particiones o reutilización con otro contexto | Inspecciona clave y namespace efectivos. Si falta prueba, usa train/val expuestos con IDs coincidentes y confirma evaluaciones lógicamente distintas. Incluye contexto que pueda alterar el resultado. |
| Fallo terminal absorbido | Completed tras error de infraestructura; hay otro despacho tras fatal | Reutiliza prueba vigente o comprueba el borde afectado de forma aislada. Observa causa original, estado durable y número de despachos; una excepción aislada no prueba cierre. |
| Reintento de operación incierta | Checkpoint pendiente pero el efecto podría existir | Reconcilia identidad y recibos con el ejecutor antes de despachar. Conserva acciones completadas y resuelve una sola vez el efecto pendiente, o declara bloqueo. |
| Presupuesto distinto del efectivo | Prepara pero falla al ejecutar; termina sin acción válida | Inspecciona petición real, servidor y recibo terminal. Cuenta historia/template y reserva salida; distingue contexto, salida, razonamiento si existe, acciones, tiempo por operación y presupuesto global. |
| Historial parcial | Aparece el mejor pero faltan negativos, fallos o desconocidos | Contrasta solicitud real e inventario de intentos/recibos. Conserva evidencia recuperable y permisos; distingue desconocido de fracaso y genealogía de historial completo. |
| Duplicado conocido presentado como propuesta nueva | Hay cambio respecto al padre, pero la misma receta y contexto ya tienen resultado | Compara la identidad canónica del artefacto y el contexto de evaluación con el historial. Distingue un control o reuso justificado de una repetición sin información nueva. Reutiliza el resultado y señala la repetición improductiva; comprueba el feedback y las alternativas del proponente sin exigir que cada candidato mejore ni imponer una parada nueva. |
| Meta o versión espuria | NaN/inf satisface predicado; misma etiqueta con otro código o datos | Comprueba finitud, sentido de mejora, escala y contrato de parada. Vincula versiones/hashes efectivos de código, GEPA, adaptador, evaluador, modelo y datos; revalida solo lo afectado. |

## Traslado, procesos o I/O externos

Aplica estas filas solo cuando el experimento utilice esas fronteras.

| Error posible | Señal que importa | Verificación mínima pertinente |
| --- | --- | --- |
| Rutas o entorno no portables | Faltan padres, recursos, permisos; cambia intérprete o dependencia | Prueba topología real con una entrada expuesta representativa e identidad efectiva de intérprete/librerías. Metadata e imports solos no prueban materialización o ejecución. |
| Endpoint equivocado o sesión dependiente | Localhost apunta a otro host; PID sin progreso al desconectar | Desde el host ejecutor comprueba endpoint y acceso requerido sin exponer credenciales. Para autonomía verifica propietario, handle, checkpoint y progreso nuevo tras desconexión autorizada. |
| Bytes o representación alterados | SHA previo correcto pero receptor consume otro contenido | Compara archivo, serialización, transporte y receptor. Conserva representación emitida/consumida y vínculo con entradas/versiones; normaliza solo una transformación demostrada y autorizada. |
| Descendientes o limpieza inciertos | Padre termina sin recibo; SSH impide cierre local | Comprueba topología real, hijos y evento terminal. Cierra recursos propios con autorización; registra limpieza remota pendiente independientemente del cierre local. |
| Owner inválido en evidencia reutilizada | Cache íntegro con owner ausente, activo o sin cierre válido | Valida bytes, pertenencia, permisos y lifecycle al crear y reutilizar. Recalcular SHA no valida el estado del propietario. |
