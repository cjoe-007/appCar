import 'dart:convert';

import 'package:http/http.dart' as http;

import '../models/plan.dart';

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

  Future<Paquete> paquete({int desde = 0}) async {
    final uri = Uri.parse('$_base/api/paquete').replace(queryParameters: {'desde': '$desde'});
    return Paquete.fromJson(await _get(uri) as Map<String, dynamic>);
  }

  Future<Object?> _get(Uri uri) async {
    final http.Response r;
    try {
      r = await _http.get(uri).timeout(const Duration(seconds: 15));
    } catch (_) {
      throw const ApiError('No se pudo conectar con el servidor. Revisa tu conexión.');
    }
    if (r.statusCode != 200) throw ApiError('Error del servidor (${r.statusCode}).');
    return jsonDecode(utf8.decode(r.bodyBytes));
  }
}
