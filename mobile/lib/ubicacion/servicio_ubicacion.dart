import 'package:geolocator/geolocator.dart';

enum EstadoUbicacion { ok, sinPermiso, permisoBloqueado, servicioApagado, error }

class ResultadoUbicacion {
  final EstadoUbicacion estado;
  final double? lat;
  final double? lon;
  const ResultadoUbicacion(this.estado, [this.lat, this.lon]);

  String get mensaje => switch (estado) {
        EstadoUbicacion.ok => '',
        EstadoUbicacion.sinPermiso => 'Sin permiso de ubicación. Mueve el mapa hasta tu zona.',
        EstadoUbicacion.permisoBloqueado =>
          'El permiso de ubicación está bloqueado. Actívalo en Ajustes, o mueve el mapa hasta tu zona.',
        EstadoUbicacion.servicioApagado => 'La ubicación del teléfono está apagada. Actívala o mueve el mapa.',
        EstadoUbicacion.error => 'No se pudo obtener tu ubicación. Mueve el mapa hasta tu zona.',
      };
}

abstract class ServicioUbicacion {
  /// Pide permiso si hace falta y devuelve la posición actual.
  Future<ResultadoUbicacion> obtener();

  /// Abre los ajustes de la app (cuando el permiso quedó bloqueado).
  Future<void> abrirAjustes();
}

class ServicioUbicacionGeolocator implements ServicioUbicacion {
  @override
  Future<ResultadoUbicacion> obtener() async {
    try {
      if (!await Geolocator.isLocationServiceEnabled()) {
        return const ResultadoUbicacion(EstadoUbicacion.servicioApagado);
      }
      var permiso = await Geolocator.checkPermission();
      if (permiso == LocationPermission.denied) permiso = await Geolocator.requestPermission();
      if (permiso == LocationPermission.deniedForever) return const ResultadoUbicacion(EstadoUbicacion.permisoBloqueado);
      if (permiso == LocationPermission.denied) return const ResultadoUbicacion(EstadoUbicacion.sinPermiso);

      // Primero la última conocida (instantánea); si no hay, se pide una nueva con precisión media.
      final posicion = await Geolocator.getLastKnownPosition() ??
          await Geolocator.getCurrentPosition(
            locationSettings: const LocationSettings(accuracy: LocationAccuracy.medium, timeLimit: Duration(seconds: 15)),
          );
      return ResultadoUbicacion(EstadoUbicacion.ok, posicion.latitude, posicion.longitude);
    } catch (_) {
      return const ResultadoUbicacion(EstadoUbicacion.error);
    }
  }

  @override
  Future<void> abrirAjustes() => Geolocator.openAppSettings();
}
