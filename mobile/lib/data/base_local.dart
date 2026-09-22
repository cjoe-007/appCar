import 'dart:convert';

import 'package:sqflite/sqflite.dart';

import '../models/plan.dart';

/// BD SQLite local con los planes de mantenimiento. Se alimenta con paquetes JSON.
class BaseLocal {
  final Database _db;

  BaseLocal._(this._db);

  /// Acceso compartido para [DatosUsuario], que guarda sus tablas en la misma BD.
  Database get db => _db;

  static Future<BaseLocal> abrir(DatabaseFactory factory, String ruta) async {
    final db = await factory.openDatabase(
      ruta,
      options: OpenDatabaseOptions(
        version: 3,
        onCreate: (db, version) async {
          await _crearV1(db);
          await _crearV2(db);
          await _crearV3(db);
        },
        onUpgrade: (db, anterior, nueva) async {
          if (anterior < 2) await _crearV2(db);
          if (anterior < 3) await _crearV3(db);
        },
      ),
    );
    return BaseLocal._(db);
  }

  /// v2: datos del usuario. Cada registro se guarda como JSON (formato del servidor) más las columnas
  /// que se usan para filtrar y sincronizar. `pendiente` = cambiado localmente y aún no enviado.
  static Future<void> _crearV2(Database db) async {
    final batch = db.batch();
    for (final tabla in ['vehiculos', 'lecturas_km', 'mantenimientos']) {
      batch.execute('''
        CREATE TABLE $tabla (
          id TEXT PRIMARY KEY, vehiculo_id TEXT, datos TEXT NOT NULL,
          actualizado_en TEXT NOT NULL, eliminado INTEGER NOT NULL DEFAULT 0,
          pendiente INTEGER NOT NULL DEFAULT 0)''');
      batch.execute('CREATE INDEX idx_${tabla}_vehiculo ON $tabla(vehiculo_id)');
    }
    await batch.commit(noResult: true);
  }

  /// v3: preferencias de recordatorio por vehículo (mismo formato que las tablas de v2).
  static Future<void> _crearV3(Database db) => db.execute('''
        CREATE TABLE config_recordatorios (
          id TEXT PRIMARY KEY, vehiculo_id TEXT, datos TEXT NOT NULL,
          actualizado_en TEXT NOT NULL, eliminado INTEGER NOT NULL DEFAULT 0,
          pendiente INTEGER NOT NULL DEFAULT 0)''');

  static Future<void> _crearV1(Database db) async {
    final batch = db.batch()
      ..execute('''
        CREATE TABLE planes (
          codigo TEXT PRIMARY KEY, marca TEXT NOT NULL, modelo TEXT NOT NULL,
          anio_desde INTEGER NOT NULL, anio_hasta INTEGER NOT NULL,
          motor TEXT NOT NULL, combustible TEXT NOT NULL, transmision TEXT,
          estado TEXT NOT NULL, confianza REAL NOT NULL, fuentes TEXT NOT NULL,
          notas TEXT, version_datos INTEGER NOT NULL)''')
      ..execute('''
        CREATE TABLE items (
          id INTEGER PRIMARY KEY AUTOINCREMENT,
          plan_codigo TEXT NOT NULL REFERENCES planes(codigo) ON DELETE CASCADE,
          componente TEXT NOT NULL, accion TEXT NOT NULL,
          km INTEGER, meses INTEGER, severo_km INTEGER, espec TEXT, notas TEXT)''')
      ..execute('CREATE INDEX idx_items_plan ON items(plan_codigo)')
      ..execute('CREATE TABLE componentes (codigo TEXT PRIMARY KEY, nombre TEXT NOT NULL, descripcion TEXT)')
      ..execute('CREATE TABLE meta (clave TEXT PRIMARY KEY, valor TEXT NOT NULL)');
    await batch.commit(noResult: true);
  }

  Future<void> cerrar() => _db.close();

  /// Versión del último paquete completo o incremental importado (0 = BD vacía).
  Future<int> versionDatos() async {
    final filas = await _db.query('meta', where: 'clave = ?', whereArgs: ['version_datos']);
    return filas.isEmpty ? 0 : int.parse(filas.first['valor'] as String);
  }

  /// Guarda componentes y planes (reemplaza los que ya existan).
  /// [actualizarVersion] solo debe ser true para paquetes de sincronización, no para planes sueltos:
  /// si no, la próxima sincronización se saltaría planes que la app nunca descargó.
  Future<void> importar(Paquete paquete, {bool actualizarVersion = true}) async {
    await _db.transaction((tx) async {
      for (final c in paquete.componentes) {
        await tx.insert('componentes', c.toRow(), conflictAlgorithm: ConflictAlgorithm.replace);
      }
      for (final p in paquete.planes) {
        await tx.delete('items', where: 'plan_codigo = ?', whereArgs: [p.codigo]);
        if (p.estado == 'rechazado') {
          // El administrador lo rechazó: deja de mostrarse (llega en los paquetes incrementales).
          await tx.delete('planes', where: 'codigo = ?', whereArgs: [p.codigo]);
          continue;
        }
        await tx.insert(
          'planes',
          {
            'codigo': p.codigo,
            'marca': p.marca,
            'modelo': p.modelo,
            'anio_desde': p.anioDesde,
            'anio_hasta': p.anioHasta,
            'motor': p.motor,
            'combustible': p.combustible,
            'transmision': p.transmision,
            'estado': p.estado,
            'confianza': p.confianza,
            'fuentes': jsonEncode(p.fuentes),
            'notas': p.notas,
            'version_datos': p.versionDatos,
          },
          conflictAlgorithm: ConflictAlgorithm.replace,
        );
        for (final i in p.items) {
          await tx.insert('items', i.toRow(p.codigo));
        }
      }
      if (actualizarVersion) {
        await tx.insert('meta', {'clave': 'version_datos', 'valor': '${paquete.versionDatos}'},
            conflictAlgorithm: ConflictAlgorithm.replace);
      }
    });
  }

  Future<List<String>> marcas() async {
    final filas = await _db.rawQuery('SELECT DISTINCT marca FROM planes ORDER BY marca');
    return [for (final f in filas) f['marca'] as String];
  }

  Future<List<String>> modelos(String marca) async {
    final filas = await _db.rawQuery(
      'SELECT DISTINCT modelo FROM planes WHERE lower(marca) = lower(?) ORDER BY modelo',
      [marca.trim()],
    );
    return [for (final f in filas) f['modelo'] as String];
  }

  Future<List<Plan>> buscarPlanes(String marca, String modelo, int anio) async {
    final filas = await _db.query(
      'planes',
      where: 'lower(marca) = lower(?) AND lower(modelo) = lower(?) AND anio_desde <= ? AND anio_hasta >= ?',
      whereArgs: [marca.trim(), modelo.trim(), anio, anio],
      orderBy: 'motor',
    );
    return [for (final f in filas) await _planDesdeFila(f)];
  }

  Future<Plan?> obtenerPlan(String codigo) async {
    final filas = await _db.query('planes', where: 'codigo = ?', whereArgs: [codigo]);
    return filas.isEmpty ? null : _planDesdeFila(filas.first);
  }

  Future<Map<String, Componente>> componentes() async {
    final filas = await _db.query('componentes');
    return {
      for (final f in filas)
        f['codigo'] as String: Componente(
          codigo: f['codigo'] as String,
          nombre: f['nombre'] as String,
          descripcion: f['descripcion'] as String?,
        ),
    };
  }

  Future<Plan> _planDesdeFila(Map<String, Object?> f) async {
    final items = await _db.query('items', where: 'plan_codigo = ?', whereArgs: [f['codigo']], orderBy: 'id');
    return Plan(
      codigo: f['codigo'] as String,
      marca: f['marca'] as String,
      modelo: f['modelo'] as String,
      anioDesde: f['anio_desde'] as int,
      anioHasta: f['anio_hasta'] as int,
      motor: f['motor'] as String,
      combustible: f['combustible'] as String,
      transmision: f['transmision'] as String?,
      estado: f['estado'] as String,
      confianza: (f['confianza'] as num).toDouble(),
      fuentes: List<String>.from(jsonDecode(f['fuentes'] as String)),
      notas: f['notas'] as String?,
      versionDatos: f['version_datos'] as int,
      items: [for (final i in items) ItemPlan.fromRow(i)],
    );
  }
}
