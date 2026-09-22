// Respuesta de GET /api/talleres (backend/app/schemas.py → TallerOut / TalleresOut).

class Taller {
  final String id;
  final String origen; // osm | aliado
  final String nombre;
  final String tipo;
  final double lat;
  final double lon;
  final int distanciaM;
  final String? direccion;
  final String? telefono;
  final String? horario;
  final String? sitioWeb;
  final List<String> servicios;
  final String? notas;

  const Taller({
    required this.id,
    required this.origen,
    required this.nombre,
    required this.tipo,
    required this.lat,
    required this.lon,
    required this.distanciaM,
    this.direccion,
    this.telefono,
    this.horario,
    this.sitioWeb,
    this.servicios = const [],
    this.notas,
  });

  bool get aliado => origen == 'aliado';

  factory Taller.fromJson(Map<String, dynamic> j) => Taller(
        id: j['id'],
        origen: j['origen'],
        nombre: j['nombre'],
        tipo: j['tipo'],
        lat: (j['lat'] as num).toDouble(),
        lon: (j['lon'] as num).toDouble(),
        distanciaM: j['distancia_m'],
        direccion: j['direccion'],
        telefono: j['telefono'],
        horario: j['horario'],
        sitioWeb: j['sitio_web'],
        servicios: List<String>.from(j['servicios'] ?? const []),
        notas: j['notas'],
      );
}

class RespuestaTalleres {
  final List<Taller> talleres;
  final bool osmDisponible;
  final String atribucion;

  const RespuestaTalleres({required this.talleres, required this.osmDisponible, required this.atribucion});

  factory RespuestaTalleres.fromJson(Map<String, dynamic> j) => RespuestaTalleres(
        talleres: [for (final t in j['talleres']) Taller.fromJson(t)],
        osmDisponible: j['osm_disponible'] ?? true,
        atribucion: j['atribucion'] ?? '© Colaboradores de OpenStreetMap',
      );
}
