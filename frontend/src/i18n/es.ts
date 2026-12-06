/**
 * Spanish (default language, RNF-03). Keys are the source of truth:
 * en.ts must define the same ones.
 */
export const es = {
  'app.tagline': 'Intelligent routes. Smarter Logistics.',
  'app.skip': 'Saltar al contenido',

  'nav.home': 'Inicio',
  'nav.data': 'Datos',
  'nav.fleet': 'Flota',
  'nav.optimize': 'Optimización',
  'nav.results': 'Resultados',
  'nav.map': 'Mapa',
  'nav.compare': 'Comparar',

  'topbar.mock': 'Modo demo',
  'topbar.mockHint':
    'Datos simulados y optimizador en el navegador. El backend no se usa.',
  'topbar.toLight': 'Cambiar a modo claro',
  'topbar.toDark': 'Cambiar a modo oscuro',
  'topbar.language': 'Idioma',
  'clock.mataro': 'Hora de Mataró',
  'clock.zone.CET': 'horario de invierno (CET)',
  'clock.zone.CEST': 'horario de verano (CEST)',
  'fuel.title': 'Combustible en Mataró',
  'fuel.subtitle':
    'Precios de las estaciones de Mataró, donde repostan los camiones.',
  'fuel.diesel': 'Gasóleo A',
  'fuel.dieselHint':
    'Los camiones repostan gasóleo A en Mataró: su precio fija el coste de ' +
    'cada optimización.',
  'fuel.status.live': 'En directo',
  'fuel.status.stale': 'Último precio conocido',
  'fuel.status.reference': 'Precio de referencia',
  'fuel.status.staleHint':
    'El servicio del Ministerio no responde ahora: se usa la última ' +
    'lectura.',
  'fuel.status.referenceHint':
    'Sin lectura del Ministerio todavía: se usa un precio de referencia.',
  'fuel.published': 'Actualizado {time}',
  'fuel.stations': '{n} estaciones',
  'fuel.range': 'De {min} a {max} · {stations}',
  'fuel.source': 'Fuente: {source}',
  'fuel.demoSource': 'datos de demostración, sin conexión al Ministerio',
  'topbar.reset': 'Restablecer demo',
  'topbar.resetHint':
    'Borra los escenarios, flotas y ejecuciones creados y vuelve a los ' +
    'datos iniciales.',
  'topbar.resetConfirm':
    '¿Borrar todos los escenarios, flotas y ejecuciones creados en el modo ' +
    'demo y empezar de cero?',

  'common.loading': 'Cargando…',
  'common.error': 'No se ha podido cargar la información.',
  'common.retry': 'Reintentar',
  'common.save': 'Guardar',
  'common.delete': 'Eliminar',
  'common.search': 'Buscar…',
  'common.rows': '{n} filas',
  'common.none': '—',
  'common.close': 'Cerrar',
  'common.edit': 'Editar',
  'common.optional': 'Opcional',

  'unit.trucks': 'camiones',
  'unit.orders': 'pedidos',
  'unit.units': 'unidades',
  'unit.lines': 'líneas',

  'algo.clarke_wright': 'Clarke-Wright',
  'algo.ortools': 'OR-Tools',
  'algo.metaheuristic': 'Metaheurística',
  'algo.clarke_wright.desc':
    'Solución de referencia por ahorros. Responde en milisegundos.',
  'algo.ortools.desc':
    'Solver principal con búsqueda local guiada durante el tiempo límite.',
  'algo.metaheuristic.desc':
    'Recocido simulado propio a partir de Clarke-Wright. Mejora camiones y ' +
    'km.',

  'reason.does_not_fit': 'No cabe en un camión',
  'reason.would_expire': 'Caducaría antes de llegar',

  'kpi.trucks': 'Camiones',
  'kpi.km': 'Km totales',
  'kpi.cost': 'Coste de combustible',
  'kpi.fuel': 'Gasóleo consumido',
  'kpi.fuelHint': '{consumption} L/100 km a {price} €/L',
  'kpi.costPerKm': 'Coste por km',
  'kpi.costPerKmHint': 'Gasóleo de Mataró al lanzar la optimización',
  'kpi.revenue': 'Ventas',
  'kpi.lostRevenue': 'Ventas perdidas (inviables): {amount}',
  'kpi.profit': 'Beneficio',
  'kpi.loss': 'Pérdida',
  'kpi.profitMargin': 'Margen sobre ventas: {pct}',
  'kpi.noFuelData': 'Ejecución anterior a los costes de combustible',
  'kpi.hours': 'Tiempo total',
  'kpi.load': 'Ocupación media',
  'kpi.margin': 'Margen medio de caducidad',
  'kpi.served': 'Pedidos servidos',
  'kpi.infeasible': 'Pedidos inviables',
  'kpi.time': 'Tiempo de cálculo',
  'kpi.lowerBound': 'Cota inferior',
  'kpi.lowerBoundHint': 'Ningún plan puede usar menos camiones que {n}.',

  'home.title': 'Panel de control',
  'home.subtitle':
    'Flota mínima y rutas de reparto de perecederos desde Mataró a toda la ' +
    'España peninsular.',
  'home.lastRun': 'Última ejecución',
  'home.noRuns':
    'Todavía no hay ninguna ejecución. Elige un escenario y lanza la ' +
    'primera optimización.',
  'home.optimizeNow': 'Optimizar',
  'home.viewResults': 'Ver resultados',
  'home.currentFleet': 'Flota actual',
  'home.scenarios': 'Escenarios disponibles',
  'home.steps': 'Cómo empezar',
  'home.step1': 'Carga o genera un escenario en Datos.',
  'home.step2': 'Revisa la capacidad, velocidad y consumo en Flota.',
  'home.step3': 'Elige algoritmo y tiempo límite en Optimización.',
  'home.step4': 'Revisa rutas, simulador e inviables en Resultados.',

  'data.title': 'Datos',
  'data.subtitle': 'Escenarios, importación de ficheros y catálogo.',
  'data.tab.scenarios': 'Escenarios',
  'data.tab.import': 'Importar',
  'data.tab.catalog': 'Catálogo',
  'data.scenarios.empty': 'No hay escenarios.',
  'data.col.name': 'Nombre',
  'data.col.type': 'Tipo',
  'data.col.orders': 'Pedidos',
  'data.col.lines': 'Líneas',
  'data.col.units': 'Unidades',
  'data.col.seed': 'Semilla',
  'data.col.created': 'Creado',
  'data.type.training': 'Entrenamiento',
  'data.type.real': 'Real',
  'data.viewOrders': 'Ver pedidos',
  'data.deleteConfirm':
    '¿Eliminar el escenario «{name}» y sus pedidos? No se puede deshacer.',
  'data.orders.title': 'Pedidos de {name}',
  'data.col.order': 'Pedido',
  'data.col.date': 'Fecha',
  'data.col.customer': 'Cliente',
  'data.col.destination': 'Destino',
  'data.col.product': 'Producto',
  'data.col.quantity': 'Cantidad',
  'data.col.price': 'Precio venta',
  'data.col.manufacturing': 'Fabricación (días)',
  'data.col.shelfLife': 'Caducidad (días)',
  'data.col.lat': 'Latitud',
  'data.col.lon': 'Longitud',
  'data.col.id': 'ID',

  'gen.title': 'Generador de escenarios sintéticos',
  'gen.hint': 'Misma semilla y mismos parámetros, mismo escenario (RNF-05).',
  'gen.name': 'Nombre',
  'gen.nOrders': 'Número de pedidos',
  'gen.meanLines': 'Líneas por pedido (media)',
  'gen.maxUnits': 'Unidades máximas por línea',
  'gen.seed': 'Semilla',
  'gen.submit': 'Generar escenario',
  'gen.presets': 'Plantillas de la memoria',
  'gen.preset.s1': 'S1 Pequeño',
  'gen.preset.s2': 'S2 Mediano',
  'gen.preset.s3': 'S3 Enunciado',
  'gen.done': 'Escenario «{name}» generado: {n} pedidos.',

  'import.title': 'Importar ficheros',
  'import.hint':
    'CSV con separador «;» y punto decimal, o Excel (.xlsx). La primera ' +
    'fila es la cabecera.',
  'import.dataset': 'Tipo de datos',
  'import.ds.products': 'Productos',
  'import.ds.destinations': 'Destinos',
  'import.ds.orders': 'Pedidos y líneas',
  'import.expected': 'Columnas esperadas',
  'import.file': 'Fichero',
  'import.fileOrders': 'Fichero de pedidos',
  'import.fileLines': 'Fichero de líneas de pedido',
  'import.drop': 'Arrastra un fichero o haz clic para elegirlo',
  'import.scenarioName': 'Nombre del escenario',
  'import.scenarioType': 'Tipo de escenario',
  'import.valid': '{n} filas válidas',
  'import.invalid': '{n} errores: corrige el fichero y vuelve a cargarlo.',
  'import.submit': 'Importar',
  'import.success': 'Importación completada: {n} registros.',
  'import.errors': 'Errores de validación',
  'import.col.row': 'Fila',
  'import.col.field': 'Campo',
  'import.col.reason': 'Motivo',
  'import.col.value': 'Valor',
  'import.readError': 'No se ha podido leer el fichero.',
  'import.err.missing_column': 'Falta la columna',
  'import.err.empty': 'Campo vacío',
  'import.err.invalid_number': 'No es un número válido',
  'import.err.not_positive': 'Debe ser mayor que 0',
  'import.err.invalid_date': 'Fecha no válida (AAAA-MM-DD)',
  'import.err.duplicate': 'Registro duplicado',
  'import.err.unknown_id': 'Identificador inexistente',

  'catalog.products': 'Productos',
  'catalog.destinations': 'Destinos',

  'fleet.title': 'Flota',
  'fleet.subtitle': 'Flota homogénea: todos los camiones son iguales.',
  'fleet.capacity': 'Capacidad del camión',
  'fleet.capacityHint':
    'Unidades de producto. Debe ser al menos el pedido más grande.',
  'fleet.speed': 'Velocidad media',
  'fleet.cost': 'Coste por km',
  'fleet.consumption': 'Consumo de gasóleo',
  'fleet.consumptionHint':
    'Igual para todos los camiones. 32 L/100 km: media de un camión ' +
    'frigorífico articulado en larga distancia.',
  'fleet.costNow': '≈ {cost} por km con el gasóleo a {price} €/L en Mataró',
  'fleet.drivingLimit': 'Limitar horas de conducción',
  'fleet.drivingLimitHint':
    'Un solo conductor: pausa de 45 min cada 4,5 h y descanso de 11 h ' +
    '(Reglamento (CE) 561/2006).',
  'fleet.maxHours': 'Horas máximas de conducción al día',
  'fleet.save': 'Guardar configuración',
  'fleet.saved': 'Configuración guardada y activa.',
  'fleet.history': 'Configuraciones guardadas',
  'fleet.current': 'Actual',
  'fleet.preset': 'Usar flota de prueba de la memoria',
  'fleet.err.positive': 'Debe ser mayor que 0',
  'fleet.err.integer': 'Debe ser un número entero',
  'fleet.err.max100': 'Debe ser como máximo 100',
  'fleet.noLimit': 'Sin límite',
  'fleet.form': 'Configuración de la flota',
  'fleet.col.capacity': 'Capacidad',
  'fleet.col.speed': 'Velocidad',
  'fleet.col.consumption': 'Consumo',
  'fleet.col.maxHours': 'Horas máx./día',

  'opt.title': 'Optimización',
  'opt.subtitle': 'Calcula la flota mínima y las rutas para un escenario.',
  'opt.form': 'Nueva optimización',
  'opt.scenario': 'Escenario',
  'opt.distanceProvider': 'Proveedor de distancias',
  'distance.haversine': 'Haversine (estimación)',
  'distance.osrm': 'OSRM por carretera (perfil de automóvil)',
  'distance.fixed_matrix': 'Matriz fija',
  'map.osrmSchematic': 'Trazado esquemático. Los kilómetros se calcularon con OSRM local (perfil de automóvil).',
  'map.illustrative': 'El trazado del mapa es orientativo. Los kilómetros proceden del cálculo de la ejecución.',
  'opt.algorithm': 'Algoritmo',
  'opt.timeLimit': 'Tiempo límite',
  'opt.timeLimitHint': 'Solo afecta a OR-Tools y a la metaheurística.',
  'opt.fleet': 'Flota',
  'opt.start': 'Optimizar',
  'opt.running': 'Optimizando…',
  'opt.progress': 'Progreso',
  'opt.done': 'Optimización terminada.',
  'opt.failed': 'La optimización ha fallado.',
  'opt.viewResults': 'Ver resultados',
  'opt.noScenario': 'Primero genera o importa un escenario en Datos.',
  'opt.seconds': '{n} s',

  'res.title': 'Resultados',
  'res.run': 'Ejecución',
  'res.noRuns': 'No hay resultados todavía.',
  'res.goOptimize': 'Ir a Optimización',
  'res.map': 'Mapa de rutas',
  'res.mapHint':
    'Rutas por colores y simulador de camiones, en su propia pantalla.',
  'res.openMap': 'Abrir mapa y simulador',
  'res.routes': 'Rutas y paradas',
  'res.infeasible': 'Pedidos inviables',
  'res.noInfeasible': 'Todos los pedidos se pueden servir.',
  'res.exportRoutes': 'Exportar rutas (CSV)',
  'res.exportKpis': 'Exportar indicadores (CSV)',
  'res.col.truck': 'Camión',
  'res.col.stops': 'Paradas',
  'res.col.km': 'Km',
  'res.col.duration': 'Duración',
  'res.col.units': 'Unidades',
  'res.col.load': 'Ocupación',
  'res.col.fuel': 'Gasóleo',
  'res.col.fuelCost': 'Coste combustible',
  'res.col.revenue': 'Ventas',
  'res.col.departure': 'Salida',
  'res.col.return': 'Vuelta',
  'res.col.stop': 'Parada',
  'res.col.arrival': 'Llegada estimada',
  'res.col.margin': 'Margen',
  'res.col.reason': 'Motivo',
  'res.showAll': 'Ver todas',
  'res.selected': 'Camión {n} seleccionado',
  'res.msg.mock_ortools':
    'Modo demo: OR-Tools se simula con la metaheurística del navegador.',
  'res.msg.approximate_distances':
    'Las distancias del plan se estiman con Haversine y un factor de ' +
    'corrección.',
  'res.msg.fallback_reference':
    'El solver no encontró solución en el tiempo límite: se muestra la ' +
    'solución de referencia.',
  'res.validation':
    'Validación: ninguna ruta supera la capacidad ni llega después de la ' +
    'caducidad.',
  'res.validationFailed':
    'El validador ha detectado restricciones incumplidas:',
  'res.depot': 'Mataró (depósito)',

  'backend.offline':
    'No se puede conectar con el servidor de SynapLogix ({url}). Comprueba ' +
    'que el backend está en marcha.',
  'backend.contract':
    'El servidor ha respondido con datos que no siguen el contrato de la ' +
    'API: {detail}',
  'notFound.title': 'Página no encontrada',
  'notFound.text': 'Esta dirección no existe en SynapLogix.',
  'notFound.home': 'Volver al inicio',
  'error.title': 'Algo ha fallado',
  'error.text':
    'Esta pantalla no se ha podido mostrar. Recarga la página o vuelve al ' +
    'inicio.',
  'error.reload': 'Recargar',

  'map.title': 'Mapa y simulador',
  'map.toResults': 'Ver indicadores',
  'map.roadsLoading':
    'Trazando las rutas por carretera… {done} de {total} camiones.',
  'map.roadsFailed':
    'No se pudo obtener el trazado por carretera de {n} rutas (sin ' +
    'conexión con el servicio de rutas). Se muestran discontinuas entre ' +
    'paradas.',
  'map.roadsRetry': 'Reintentar',

  'sim.title': 'Simulador',
  'sim.play': 'Reproducir',
  'sim.pause': 'Pausa',
  'sim.reset': 'Reiniciar',
  'sim.speed': 'Velocidad',
  'sim.speedValue': '{n} h/s',
  'sim.clock': 'Hora simulada',
  'sim.fleet': 'Camiones en ruta',
  'sim.waiting': 'En Mataró',
  'sim.driving': 'En ruta',
  'sim.returning': 'Volviendo',
  'sim.done': 'Terminado',
  'sim.nextStop': 'Próxima parada',
  'sim.eta': 'Llegada',
  'sim.margin': 'Margen',
  'sim.delivered': '{n}/{total} entregados',

  'cmp.title': 'Comparar',
  'cmp.subtitle': 'Indicadores de varias ejecuciones lado a lado.',
  'cmp.select': 'Ejecuciones guardadas',
  'cmp.selectHint': 'Elige de 2 a 4 ejecuciones. La primera es la referencia.',
  'cmp.empty': 'Necesitas al menos dos ejecuciones guardadas para comparar.',
  'cmp.metric': 'Indicador',
  'cmp.indicators': 'Indicadores',
  'cmp.best': 'Mejor',
  'cmp.vsRef': 'vs. referencia',
  'cmp.chart': 'Gráfico',
  'cmp.capacity': 'Capacidad',
  'cmp.lostRevenue': 'Ventas perdidas',
  'cmp.delete': 'Eliminar ejecución',
  'cmp.deleteConfirm':
    '¿Eliminar la ejecución {id} y sus resultados? No se puede deshacer.',
} as const;

export type MessageKey = keyof typeof es;
