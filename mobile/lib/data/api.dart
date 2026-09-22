import 'dart:convert';

import 'package:http/http.dart' as http;

import '../models/plan.dart';
import '../models/taller.dart';
import '../models/usuario.dart';

/// URL del backend. Se cambia al compilar: flutter run --dart-define=API_URL=https://tu-dominio
/// Por defecto apunta al PC anfitrión visto desde el emulador de Android.
const apiUrl = String.fromEnvironment('API_URL', defaultValue: 'http://10.0.2.2:8000');

class ApiError implements Exception {
  final String mensaje;
  const ApiError(this.mensaje);
  @override
  String toString() => mensaje;
}

class ApiCliente {
  final http.Client _http;
  final String _base;

  ApiCliente({http.Client? cliente, String base = apiUrl})
      : _http = cliente ?? http.Client(),
        _base = base.endsWith('/') ? base.substring(0, base.length - 1) : base;

  Future<List<Plan>> buscarPlanes(String marca, String modelo, int anio) async {
    final uri = Uri.parse('$_base/api/planes/buscar')
        .replace(queryParameters: {'marca': marca.trim(), 'modelo': modelo.trim(), 'anio': '$anio'});
    final lista = await _get(uri) as List;
    return [for (final p in lista) Plan.fromJson(p)];
  }

  Future<Plan> obtenerPlan(String codigo) async =>
      Plan.fromJson(await _get(Uri.parse('$_base/api/planes/${Uri.encodeComponent(codigo)}')) as Map<String, dynamic>);

  Future<SolicitudIA> solicitarIA(String marca, String modelo, int anio) async {
    final r = await _enviar(() => _http.post(
          Uri.parse('$_base/api/ia/solicitudes'),
          headers: {'Content-Type': 'application/json'},
          body: jsonEncode({'marca': marca.trim(), 'modelo': modelo.trim(), 'anio': anio}),
        ));
    return SolicitudIA.fromJson(jsonDecode(utf8.decode(r.bodyBytes)));
  }

  Future<SolicitudIA> estadoIA(String id) async =>
      SolicitudIA.fromJson(await _get(Uri.parse('$_base/api/ia/solicitudes/${Uri.encodeComponent(id)}')) as Map<String, dynamic>);

  Future<RespuestaTalleres> talleres(double lat, double lon, {double radioKm = 5}) async {
    final uri = Uri.parse('$_base/api/talleres')
        .replace(queryParameters: {'lat': '$lat', 'lon': '$lon', 'radio_km': '$radioKm'});
    return RespuestaTalleres.fromJson(await _get(uri) as Map<String, dynamic>);
  }

  Future<Paquete> paquete({int desde = 0}) async {
    final uri = Uri.parse('$_base/api/paquete').replace(queryParameters: {'desde': '$desde'});
    return Paquete.fromJson(await _get(uri) as Map<String, dynamic>);
  }

  Future<RespuestaSync> sync(String token, Map<String, Object?> cambios) async {
    final r = await _enviar(() => _http.post(
          Uri.parse('$_base/api/sync'),
          headers: {..._auth(token), 'Content-Type': 'application/json'},
          body: jsonEncode(cambios),
        ));
    return RespuestaSync.fromJson(jsonDecode(utf8.decode(r.bodyBytes)));
  }

  Future<void> borrarCuenta(String token) =>
      _enviar(() => _http.delete(Uri.parse('$_base/api/yo'), headers: _auth(token)));

  Future<void> registrarDispositivo(String token, String tokenFcm, String plataforma) => _enviar(() => _http.post(
        Uri.parse('$_base/api/dispositivos'),
        headers: {..._auth(token), 'Content-Type': 'application/json'},
        body: jsonEncode({'token': tokenFcm, 'plataforma': plataforma}),
      ));

  Future<void> quitarDispositivo(String token, String tokenFcm) => _enviar(
      () => _http.delete(Uri.parse('$_base/api/dispositivos/${Uri.encodeComponent(tokenFcm)}'), headers: _auth(token)));

  Future<List<Notificacion>> notificaciones(String token) async {
    final r = await _enviar(() => _http.get(Uri.parse('$_base/api/notificaciones'), headers: _auth(token)));
    return [for (final n in jsonDecode(utf8.decode(r.bodyBytes)) as List) Notificacion.fromJson(n)];
  }

  Future<void> marcarLeida(String token, int id) =>
      _enviar(() => _http.post(Uri.parse('$_base/api/notificaciones/$id/leida'), headers: _auth(token)));

  Future<void> marcarTodasLeidas(String token) =>
      _enviar(() => _http.post(Uri.parse('$_base/api/notificaciones/leidas'), headers: _auth(token)));

  static Map<String, String> _auth(String token) => {'Authorization': 'Bearer $token'};

  Future<Object?> _get(Uri uri) async {
    final r = await _enviar(() => _http.get(uri));
    return jsonDecode(utf8.decode(r.bodyBytes));
  }

  Future<http.Response> _enviar(Future<http.Response> Function() peticion) async {
    final http.Response r;
    try {
      r = await peticion().timeout(const Duration(seconds: 15));
    } catch (_) {
      throw const ApiError('No se pudo conectar con el servidor. Revisa tu conexión.');
    }
    if (r.statusCode == 401) throw const ApiError('Tu sesión venció. Vuelve a iniciar sesión.');
    if (r.statusCode >= 300) throw ApiError(_detalle(r) ?? 'Error del servidor (${r.statusCode}).');
    return r;
  }

  /// Mensaje de error del backend ({"detail": "..."}), p. ej. el límite de búsquedas con IA.
  static String? _detalle(http.Response r) {
    try {
      final detalle = (jsonDecode(utf8.decode(r.bodyBytes)) as Map)['detail'];
      return detalle is String ? detalle : null;
    } catch (_) {
      return null;
    }
  }
}
