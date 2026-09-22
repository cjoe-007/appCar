// Datos del usuario que se sincronizan con el servidor (mismo formato que backend/app/schemas.py).
// Fechas: `fecha` como 'yyyy-MM-dd'; `actualizadoEn` en UTC.

String fechaIso(DateTime d) =>
    '${d.year.toString().padLeft(4, '0')}-${d.month.toString().padLeft(2, '0')}-${d.day.toString().padLeft(2, '0')}';

DateTime soloFecha(DateTime d) => DateTime(d.year, d.month, d.day);

class Vehiculo {
  final String id;
  final String? planCodigo;
  final String marca;
  final String modelo;
  final int anio;
  final String? alias;
  final String? placa;
  final int kmActual;
  final bool usoSevero;
  final DateTime actualizadoEn;
  final bool eliminado;

  const Vehiculo({
    required this.id,
    this.planCodigo,
    required this.marca,
    required this.modelo,
    required this.anio,
    this.alias,
    this.placa,
    required this.kmActual,
    this.usoSevero = false,
    required this.actualizadoEn,
    this.eliminado = false,
  });

  String get nombre => (alias != null && alias!.isNotEmpty) ? alias! : '$marca $modelo';

  Vehiculo copyWith({int? kmActual, bool? eliminado}) => Vehiculo(
        id: id,
        planCodigo: planCodigo,
        marca: marca,
        modelo: modelo,
        anio: anio,
        alias: alias,
        placa: placa,
        kmActual: kmActual ?? this.kmActual,
        usoSevero: usoSevero,
        actualizadoEn: actualizadoEn,
        eliminado: eliminado ?? this.eliminado,
      );

  Map<String, Object?> toJson() => {
        'id': id,
        'plan_codigo': planCodigo,
        'marca': marca,
        'modelo': modelo,
        'anio': anio,
        'alias': alias,
        'placa': placa,
        'km_actual': kmActual,
        'uso_severo': usoSevero,
        'actualizado_en': actualizadoEn.toUtc().toIso8601String(),
        'eliminado': eliminado,
      };

  factory Vehiculo.fromJson(Map<String, dynamic> j) => Vehiculo(
        id: j['id'],
        planCodigo: j['plan_codigo'],
        marca: j['marca'],
        modelo: j['modelo'],
        anio: j['anio'],
        alias: j['alias'],
        placa: j['placa'],
        kmActual: j['km_actual'],
        usoSevero: j['uso_severo'] == true || j['uso_severo'] == 1,
        actualizadoEn: DateTime.parse(j['actualizado_en']).toUtc(),
        eliminado: j['eliminado'] == true || j['eliminado'] == 1,
      );
}

class LecturaKm {
  final String id;
  final String vehiculoId;
  final int km;
  final DateTime fecha;
  final DateTime actualizadoEn;
  final bool eliminado;

  const LecturaKm({
    required this.id,
    required this.vehiculoId,
    required this.km,
    required this.fecha,
    required this.actualizadoEn,
    this.eliminado = false,
  });

  Map<String, Object?> toJson() => {
        'id': id,
        'vehiculo_id': vehiculoId,
        'km': km,
        'fecha': fechaIso(fecha),
        'actualizado_en': actualizadoEn.toUtc().toIso8601String(),
        'eliminado': eliminado,
      };

  factory LecturaKm.fromJson(Map<String, dynamic> j) => LecturaKm(
        id: j['id'],
        vehiculoId: j['vehiculo_id'],
        km: j['km'],
        fecha: DateTime.parse(j['fecha']),
        actualizadoEn: DateTime.parse(j['actualizado_en']).toUtc(),
        eliminado: j['eliminado'] == true || j['eliminado'] == 1,
      );
}

class Mantenimiento {
  final String id;
  final String vehiculoId;
  final DateTime fecha;
  final int km;
  final List<String> componentes;
  final String? taller;
  final double? costo;
  final String? notas;
  final DateTime actualizadoEn;
  final bool eliminado;

  const Mantenimiento({
    required this.id,
    required this.vehiculoId,
    required this.fecha,
    required this.km,
    required this.componentes,
    this.taller,
    this.costo,
    this.notas,
    required this.actualizadoEn,
    this.eliminado = false,
  });

  Mantenimiento eliminar(DateTime cuando) => Mantenimiento(
        id: id,
        vehiculoId: vehiculoId,
        fecha: fecha,
        km: km,
        componentes: componentes,
        taller: taller,
        costo: costo,
        notas: notas,
        actualizadoEn: cuando,
        eliminado: true,
      );

  Map<String, Object?> toJson() => {
        'id': id,
        'vehiculo_id': vehiculoId,
        'fecha': fechaIso(fecha),
        'km': km,
        'componentes': componentes,
        'taller': taller,
        'costo': costo,
        'notas': notas,
        'actualizado_en': actualizadoEn.toUtc().toIso8601String(),
        'eliminado': eliminado,
      };

  factory Mantenimiento.fromJson(Map<String, dynamic> j) => Mantenimiento(
        id: j['id'],
        vehiculoId: j['vehiculo_id'],
        fecha: DateTime.parse(j['fecha']),
        km: j['km'],
        componentes: List<String>.from(j['componentes']),
        taller: j['taller'],
        costo: (j['costo'] as num?)?.toDouble(),
        notas: j['notas'],
        actualizadoEn: DateTime.parse(j['actualizado_en']).toUtc(),
        eliminado: j['eliminado'] == true || j['eliminado'] == 1,
      );
}

/// Preferencias de recordatorio de un vehículo. `id` = id del vehículo (una por vehículo).
class ConfigRecordatorio {
  final String vehiculoId;
  final bool activo;
  final int diasAntes;
  final int kmAntes;
  final int hora; // hora local 0-23
  final int? repetirDias; // null = avisar una sola vez
  final List<String> silenciados;
  final Map<String, DateTime> pospuestos; // componente → hasta cuándo
  final DateTime actualizadoEn;

  const ConfigRecordatorio({
    required this.vehiculoId,
    this.activo = true,
    this.diasAntes = 7,
    this.kmAntes = 500,
    this.hora = 8,
    this.repetirDias = 3,
    this.silenciados = const [],
    this.pospuestos = const {},
    required this.actualizadoEn,
  });

  /// Mismos valores por defecto que el backend (app/recordatorios.py → Preferencias).
  factory ConfigRecordatorio.porDefecto(String vehiculoId) =>
      ConfigRecordatorio(vehiculoId: vehiculoId, actualizadoEn: DateTime.fromMillisecondsSinceEpoch(0, isUtc: true));

  /// [repetirDias] va envuelto en una función para poder asignarle null.
  ConfigRecordatorio copyWith({
    bool? activo,
    int? diasAntes,
    int? kmAntes,
    int? hora,
    int? Function()? repetirDias,
    List<String>? silenciados,
    Map<String, DateTime>? pospuestos,
    required DateTime actualizadoEn,
  }) =>
      ConfigRecordatorio(
        vehiculoId: vehiculoId,
        activo: activo ?? this.activo,
        diasAntes: diasAntes ?? this.diasAntes,
        kmAntes: kmAntes ?? this.kmAntes,
        hora: hora ?? this.hora,
        repetirDias: repetirDias != null ? repetirDias() : this.repetirDias,
        silenciados: silenciados ?? this.silenciados,
        pospuestos: pospuestos ?? this.pospuestos,
        actualizadoEn: actualizadoEn,
      );

  bool pospuesto(String componente, DateTime hoy) {
    final hasta = pospuestos[componente];
    return hasta != null && hasta.isAfter(soloFecha(hoy));
  }

  Map<String, Object?> toJson() => {
        'id': vehiculoId,
        'vehiculo_id': vehiculoId,
        'activo': activo,
        'dias_antes': diasAntes,
        'km_antes': kmAntes,
        'hora': hora,
        'repetir_dias': repetirDias,
        'silenciados': silenciados,
        'pospuestos': {for (final e in pospuestos.entries) e.key: fechaIso(e.value)},
        'actualizado_en': actualizadoEn.toUtc().toIso8601String(),
        'eliminado': false,
      };

  factory ConfigRecordatorio.fromJson(Map<String, dynamic> j) => ConfigRecordatorio(
        vehiculoId: j['vehiculo_id'],
        activo: j['activo'] ?? true,
        diasAntes: j['dias_antes'] ?? 7,
        kmAntes: j['km_antes'] ?? 500,
        hora: j['hora'] ?? 8,
        repetirDias: j['repetir_dias'],
        silenciados: List<String>.from(j['silenciados'] ?? const []),
        pospuestos: {
          for (final e in (j['pospuestos'] as Map? ?? const {}).entries)
            e.key as String: DateTime.parse(e.value as String),
        },
        actualizadoEn: DateTime.parse(j['actualizado_en']).toUtc(),
      );
}

/// Mensaje de la bandeja (GET /api/notificaciones). Lo genera el servidor; no se sincroniza.
class Notificacion {
  final int id;
  final String titulo;
  final String cuerpo;
  final Map<String, String> datos;
  final bool leida;
  final DateTime creadaEn;

  const Notificacion({
    required this.id,
    required this.titulo,
    required this.cuerpo,
    required this.datos,
    required this.leida,
    required this.creadaEn,
  });

  String? get vehiculoId => datos['vehiculo_id'];

  factory Notificacion.fromJson(Map<String, dynamic> j) => Notificacion(
        id: j['id'],
        titulo: j['titulo'],
        cuerpo: j['cuerpo'],
        datos: Map<String, String>.from(j['datos'] ?? const {}),
        leida: j['leida'],
        creadaEn: DateTime.parse(j['creada_en']).toLocal(),
      );
}

/// Respuesta de POST /api/sync.
class RespuestaSync {
  final int revision;
  final List<Vehiculo> vehiculos;
  final List<LecturaKm> lecturas;
  final List<Mantenimiento> mantenimientos;
  final List<ConfigRecordatorio> configuraciones;
  final List<String> rechazados;

  const RespuestaSync({
    required this.revision,
    required this.vehiculos,
    required this.lecturas,
    required this.mantenimientos,
    this.configuraciones = const [],
    this.rechazados = const [],
  });

  factory RespuestaSync.fromJson(Map<String, dynamic> j) => RespuestaSync(
        revision: j['revision'],
        vehiculos: [for (final v in j['vehiculos']) Vehiculo.fromJson(v)],
        lecturas: [for (final l in j['lecturas']) LecturaKm.fromJson(l)],
        mantenimientos: [for (final m in j['mantenimientos']) Mantenimiento.fromJson(m)],
        configuraciones: [for (final c in j['configuraciones'] ?? const []) ConfigRecordatorio.fromJson(c)],
        rechazados: List<String>.from(j['rechazados'] ?? const []),
      );
}
