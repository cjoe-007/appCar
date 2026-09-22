// Mismo formato que PaqueteSchema del backend (backend/app/schemas.py).

class Componente {
  final String codigo;
  final String nombre;
  final String? descripcion;

  const Componente({required this.codigo, required this.nombre, this.descripcion});

  factory Componente.fromJson(Map<String, dynamic> j) =>
      Componente(codigo: j['codigo'], nombre: j['nombre'], descripcion: j['descripcion']);

  Map<String, Object?> toRow() => {'codigo': codigo, 'nombre': nombre, 'descripcion': descripcion};
}

class ItemPlan {
  final String componente;
  final String accion; // cambiar | inspeccionar | ajustar
  final int? km;
  final int? meses;
  final int? severoKm;
  final String? espec;
  final String? notas;

  const ItemPlan({
    required this.componente,
    required this.accion,
    this.km,
    this.meses,
    this.severoKm,
    this.espec,
    this.notas,
  });

  factory ItemPlan.fromJson(Map<String, dynamic> j) => ItemPlan(
        componente: j['componente'],
        accion: j['accion'],
        km: j['km'],
        meses: j['meses'],
        severoKm: j['severo_km'],
        espec: j['espec'],
        notas: j['notas'],
      );

  Map<String, Object?> toRow(String planCodigo) => {
        'plan_codigo': planCodigo,
        'componente': componente,
        'accion': accion,
        'km': km,
        'meses': meses,
        'severo_km': severoKm,
        'espec': espec,
        'notas': notas,
      };

  factory ItemPlan.fromRow(Map<String, Object?> r) => ItemPlan(
        componente: r['componente'] as String,
        accion: r['accion'] as String,
        km: r['km'] as int?,
        meses: r['meses'] as int?,
        severoKm: r['severo_km'] as int?,
        espec: r['espec'] as String?,
        notas: r['notas'] as String?,
      );
}

class Plan {
  final String codigo;
  final String marca;
  final String modelo;
  final int anioDesde;
  final int anioHasta;
  final String motor;
  final String combustible;
  final String? transmision;
  final String estado; // verificado | sin_verificar | generado_ia
  final double confianza;
  final List<String> fuentes;
  final String? notas;
  final int versionDatos;
  final List<ItemPlan> items;

  const Plan({
    required this.codigo,
    required this.marca,
    required this.modelo,
    required this.anioDesde,
    required this.anioHasta,
    required this.motor,
    required this.combustible,
    this.transmision,
    required this.estado,
    required this.confianza,
    required this.fuentes,
    this.notas,
    required this.versionDatos,
    required this.items,
  });

  bool get verificado => estado == 'verificado';

  String get descripcionVersion =>
      [motor, if (transmision != null) transmision, '$anioDesde–$anioHasta'].join(' · ');

  factory Plan.fromJson(Map<String, dynamic> j) => Plan(
        codigo: j['codigo'],
        marca: j['marca'],
        modelo: j['modelo'],
        anioDesde: j['anio_desde'],
        anioHasta: j['anio_hasta'],
        motor: j['motor'],
        combustible: j['combustible'],
        transmision: j['transmision'],
        estado: j['estado'],
        confianza: (j['confianza'] as num).toDouble(),
        fuentes: List<String>.from(j['fuentes'] ?? const []),
        notas: j['notas'],
        versionDatos: j['version_datos'] ?? 0,
        items: [for (final i in j['items']) ItemPlan.fromJson(i)],
      );
}

/// Estado de una búsqueda con IA (POST/GET /api/ia/solicitudes).
class SolicitudIA {
  final String? id; // null si el plan ya existía y no hizo falta buscar
  final String estado; // pendiente | procesando | completado | sin_resultado | error
  final String mensaje;
  final List<Plan> planes;

  const SolicitudIA({required this.id, required this.estado, required this.mensaje, this.planes = const []});

  bool get terminada => estado != 'pendiente' && estado != 'procesando';

  factory SolicitudIA.fromJson(Map<String, dynamic> j) => SolicitudIA(
        id: j['id'],
        estado: j['estado'],
        mensaje: j['mensaje'],
        planes: [for (final p in j['planes'] ?? const []) Plan.fromJson(p)],
      );
}

class Paquete {
  final int versionDatos;
  final List<Componente> componentes;
  final List<Plan> planes;

  const Paquete({required this.versionDatos, required this.componentes, required this.planes});

  factory Paquete.fromJson(Map<String, dynamic> j) => Paquete(
        versionDatos: j['version_datos'],
        componentes: [for (final c in j['componentes']) Componente.fromJson(c)],
        planes: [for (final p in j['planes']) Plan.fromJson(p)],
      );
}
