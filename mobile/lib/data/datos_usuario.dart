import 'dart:convert';

import 'package:flutter/foundation.dart';
import 'package:sqflite/sqflite.dart';
import 'package:uuid/uuid.dart';

import '../models/usuario.dart';

typedef Historial = Map<String, ({int km, DateTime fecha})>;

const _uuid = Uuid();
const _tablasUsuario = ['vehiculos', 'lecturas_km', 'mantenimientos', 'config_recordatorios'];

/// Vehículos, lecturas de km y mantenimientos del usuario, guardados localmente.
/// Todo cambio queda `pendiente` hasta que [Sincronizador] lo envía al servidor.
class DatosUsuario extends ChangeNotifier {
  final Database _db;
  final DateTime Function() _reloj;

  DatosUsuario(this._db, {DateTime Function()? reloj}) : _reloj = reloj ?? DateTime.now;

  static String nuevoId() => _uuid.v4();

  DateTime get _ahora => _reloj().toUtc();

  // --- Lectura ---

  Future<List<Vehiculo>> vehiculos() async {
    final filas = await _db.query('vehiculos', where: 'eliminado = 0');
    final lista = [for (final f in filas) Vehiculo.fromJson(jsonDecode(f['datos'] as String))];
    lista.sort((a, b) => a.nombre.toLowerCase().compareTo(b.nombre.toLowerCase()));
    return lista;
  }

  Future<Vehiculo?> vehiculo(String id) async {
    final filas = await _db.query('vehiculos', where: 'id = ? AND eliminado = 0', whereArgs: [id]);
    return filas.isEmpty ? null : Vehiculo.fromJson(jsonDecode(filas.first['datos'] as String));
  }

  /// Más reciente primero.
  Future<List<Mantenimiento>> mantenimientos(String vehiculoId) async {
    final filas = await _db.query('mantenimientos', where: 'vehiculo_id = ? AND eliminado = 0', whereArgs: [vehiculoId]);
    final lista = [for (final f in filas) Mantenimiento.fromJson(jsonDecode(f['datos'] as String))];
    lista.sort((a, b) {
      final c = b.fecha.compareTo(a.fecha);
      return c != 0 ? c : b.km.compareTo(a.km);
    });
    return lista;
  }

  Future<List<LecturaKm>> lecturas(String vehiculoId) async {
    final filas = await _db.query('lecturas_km', where: 'vehiculo_id = ? AND eliminado = 0', whereArgs: [vehiculoId]);
    return [for (final f in filas) LecturaKm.fromJson(jsonDecode(f['datos'] as String))];
  }

  Future<ConfigRecordatorio> configRecordatorio(String vehiculoId) async {
    final filas = await _db.query('config_recordatorios', where: 'id = ?', whereArgs: [vehiculoId]);
    return filas.isEmpty
        ? ConfigRecordatorio.porDefecto(vehiculoId)
        : ConfigRecordatorio.fromJson(jsonDecode(filas.first['datos'] as String));
  }

  /// Última vez que se hizo cada componente (por fecha).
  Future<Historial> historial(String vehiculoId) async {
    final Historial h = {};
    for (final m in (await mantenimientos(vehiculoId)).reversed) {
      for (final c in m.componentes) {
        h[c] = (km: m.km, fecha: m.fecha);
      }
    }
    return h;
  }

  // --- Escritura (todo queda pendiente de sincronizar) ---

  Future<Vehiculo> guardarVehiculo({
    String? id,
    required String? planCodigo,
    required String marca,
    required String modelo,
    required int anio,
    String? alias,
    String? placa,
    required int kmActual,
    required bool usoSevero,
  }) async {
    final anterior = id == null ? null : await vehiculo(id);
    final v = Vehiculo(
      id: id ?? nuevoId(),
      planCodigo: planCodigo,
      marca: marca.trim(),
      modelo: modelo.trim(),
      anio: anio,
      alias: _vacioANull(alias),
      placa: _vacioANull(placa)?.toUpperCase(),
      kmActual: kmActual,
      usoSevero: usoSevero,
      actualizadoEn: _ahora,
    );
    await _db.transaction((tx) async {
      await _escribir(tx, 'vehiculos', v.id, null, v.toJson(), pendiente: true);
      if (anterior?.kmActual != kmActual) await _nuevaLectura(tx, v.id, kmActual);
    });
    notifyListeners();
    return v;
  }

  Future<void> eliminarVehiculo(Vehiculo v) async {
    final borrado = Vehiculo.fromJson({...v.toJson(), 'eliminado': true, 'actualizado_en': _ahora.toIso8601String()});
    await _db.transaction((tx) => _escribir(tx, 'vehiculos', v.id, null, borrado.toJson(), pendiente: true));
    notifyListeners();
  }

  Future<void> registrarKm(Vehiculo v, int km) async {
    await _db.transaction((tx) async {
      final actualizado = Vehiculo.fromJson({...v.toJson(), 'km_actual': km, 'actualizado_en': _ahora.toIso8601String()});
      await _escribir(tx, 'vehiculos', v.id, null, actualizado.toJson(), pendiente: true);
      await _nuevaLectura(tx, v.id, km);
    });
    notifyListeners();
  }

  /// Registra una visita al taller. Si el km es mayor al actual del vehículo, también lo actualiza.
  Future<void> registrarMantenimiento({
    required Vehiculo vehiculo,
    required DateTime fecha,
    required int km,
    required List<String> componentes,
    String? taller,
    double? costo,
    String? notas,
  }) async {
    final m = Mantenimiento(
      id: nuevoId(),
      vehiculoId: vehiculo.id,
      fecha: soloFecha(fecha),
      km: km,
      componentes: componentes,
      taller: _vacioANull(taller),
      costo: costo,
      notas: _vacioANull(notas),
      actualizadoEn: _ahora,
    );
    await _db.transaction((tx) async {
      await _escribir(tx, 'mantenimientos', m.id, vehiculo.id, m.toJson(), pendiente: true);
      if (km > vehiculo.kmActual) {
        final v = Vehiculo.fromJson({...vehiculo.toJson(), 'km_actual': km, 'actualizado_en': _ahora.toIso8601String()});
        await _escribir(tx, 'vehiculos', v.id, null, v.toJson(), pendiente: true);
        await _nuevaLectura(tx, v.id, km);
      }
    });
    notifyListeners();
  }

  Future<void> eliminarMantenimiento(Mantenimiento m) async {
    final borrado = m.eliminar(_ahora);
    await _db.transaction((tx) => _escribir(tx, 'mantenimientos', m.id, m.vehiculoId, borrado.toJson(), pendiente: true));
    notifyListeners();
  }

  /// [cambiar] recibe la configuración actual y la marca de tiempo que debe llevar la nueva.
  Future<ConfigRecordatorio> guardarConfig(
    String vehiculoId,
    ConfigRecordatorio Function(ConfigRecordatorio actual, DateTime ahora) cambiar,
  ) async {
    final nueva = cambiar(await configRecordatorio(vehiculoId), _ahora);
    await _db.transaction(
        (tx) => _escribir(tx, 'config_recordatorios', vehiculoId, vehiculoId, nueva.toJson(), pendiente: true));
    notifyListeners();
    return nueva;
  }

  /// No avisar de este componente hasta dentro de [dias] días.
  Future<void> posponer(String vehiculoId, String componente, {int dias = 7}) => guardarConfig(vehiculoId, (c, ahora) {
        final hasta = soloFecha(_reloj()).add(Duration(days: dias));
        return c.copyWith(pospuestos: {...c.pospuestos, componente: hasta}, actualizadoEn: ahora);
      });

  Future<void> silenciar(String vehiculoId, String componente, {bool silenciado = true}) => guardarConfig(
        vehiculoId,
        (c, ahora) => c.copyWith(
          silenciados: silenciado
              ? {...c.silenciados, componente}.toList()
              : c.silenciados.where((x) => x != componente).toList(),
          actualizadoEn: ahora,
        ),
      );

  Future<void> _nuevaLectura(Transaction tx, String vehiculoId, int km) {
    final l = LecturaKm(id: nuevoId(), vehiculoId: vehiculoId, km: km, fecha: soloFecha(_reloj()), actualizadoEn: _ahora);
    return _escribir(tx, 'lecturas_km', l.id, vehiculoId, l.toJson(), pendiente: true);
  }

  Future<void> _escribir(
    DatabaseExecutor ex,
    String tabla,
    String id,
    String? vehiculoId,
    Map<String, Object?> json, {
    required bool pendiente,
  }) =>
      ex.insert(
        tabla,
        {
          'id': id,
          'vehiculo_id': vehiculoId,
          'datos': jsonEncode(json),
          'actualizado_en': json['actualizado_en'],
          'eliminado': json['eliminado'] == true ? 1 : 0,
          'pendiente': pendiente ? 1 : 0,
        },
        conflictAlgorithm: ConflictAlgorithm.replace,
      );

  // --- Sincronización ---

  Future<int> revision() async {
    final filas = await _db.query('meta', where: 'clave = ?', whereArgs: ['revision_usuario']);
    return filas.isEmpty ? 0 : int.parse(filas.first['valor'] as String);
  }

  /// Cuerpo de POST /api/sync con todo lo pendiente.
  Future<Map<String, Object?>> cambiosPendientes() async {
    Future<List<Object?>> de(String tabla) async =>
        [for (final f in await _db.query(tabla, where: 'pendiente = 1')) jsonDecode(f['datos'] as String)];
    return {
      'desde_revision': await revision(),
      'vehiculos': await de('vehiculos'),
      'lecturas': await de('lecturas_km'),
      'mantenimientos': await de('mantenimientos'),
      'configuraciones': await de('config_recordatorios'),
    };
  }

  /// Aplica la respuesta del servidor. Un registro local pendiente que sea más nuevo que el del servidor
  /// (editado mientras la sincronización estaba en curso) se conserva y se enviará la próxima vez.
  Future<void> aplicarSync(RespuestaSync r) async {
    await _db.transaction((tx) async {
      Future<void> aplicar(String tabla, String id, String? vehiculoId, Map<String, Object?> json) async {
        final local = await tx.query(tabla, where: 'id = ?', whereArgs: [id]);
        if (local.isNotEmpty && local.first['pendiente'] == 1) {
          final localEn = DateTime.parse(local.first['actualizado_en'] as String);
          if (localEn.isAfter(DateTime.parse(json['actualizado_en'] as String))) return;
        }
        await _escribir(tx, tabla, id, vehiculoId, json, pendiente: false);
      }

      for (final v in r.vehiculos) {
        await aplicar('vehiculos', v.id, null, v.toJson());
      }
      for (final l in r.lecturas) {
        await aplicar('lecturas_km', l.id, l.vehiculoId, l.toJson());
      }
      for (final m in r.mantenimientos) {
        await aplicar('mantenimientos', m.id, m.vehiculoId, m.toJson());
      }
      for (final c in r.configuraciones) {
        await aplicar('config_recordatorios', c.vehiculoId, c.vehiculoId, c.toJson());
      }
      // El servidor no aceptó estos registros (p. ej. de un vehículo que ya no existe): se descartan.
      for (final id in r.rechazados) {
        for (final tabla in _tablasUsuario) {
          await tx.delete(tabla, where: 'id = ? AND pendiente = 1', whereArgs: [id]);
        }
      }
      await tx.insert('meta', {'clave': 'revision_usuario', 'valor': '${r.revision}'},
          conflictAlgorithm: ConflictAlgorithm.replace);
    });
    notifyListeners();
  }

  /// Al cerrar sesión: los datos pertenecen a la cuenta, no al teléfono.
  Future<void> borrarTodo() async {
    await _db.transaction((tx) async {
      for (final tabla in _tablasUsuario) {
        await tx.delete(tabla);
      }
      await tx.delete('meta', where: 'clave = ?', whereArgs: ['revision_usuario']);
    });
    notifyListeners();
  }

  static String? _vacioANull(String? s) => (s == null || s.trim().isEmpty) ? null : s.trim();
}
