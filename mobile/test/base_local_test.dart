import 'dart:convert';
import 'dart:io';

import 'package:appcar/data/base_local.dart';
import 'package:appcar/models/plan.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:sqflite_common_ffi/sqflite_ffi.dart';

void main() {
  sqfliteFfiInit();
  late BaseLocal base;
  final paqueteBase = Paquete.fromJson(jsonDecode(File('assets/paquete_base.json').readAsStringSync()));

  setUp(() async {
    base = await BaseLocal.abrir(databaseFactoryFfi, inMemoryDatabasePath);
  });

  tearDown(() => base.cerrar());

  test('BD nueva está vacía', () async {
    expect(await base.versionDatos(), 0);
    expect(await base.marcas(), isEmpty);
  });

  test('importa el paquete base', () async {
    await base.importar(paqueteBase);
    expect(await base.versionDatos(), 1);
    expect(await base.marcas(), ['Chevrolet', 'Hyundai', 'Kia', 'Toyota']);
    expect(await base.modelos('toyota'), ['Corolla', 'Hilux']);
    expect((await base.componentes())['aceite_motor']?.nombre, 'Aceite de motor');
  });

  test('busca por marca, modelo y año sin importar mayúsculas', () async {
    await base.importar(paqueteBase);
    final planes = await base.buscarPlanes(' chevrolet', 'SAIL', 2018);
    expect(planes.single.codigo, 'chevrolet-sail-1.5-gasolina-mt-2015-2024');
    expect(planes.single.items, hasLength(14));
    expect(await base.buscarPlanes('Chevrolet', 'Sail', 2010), isEmpty);
  });

  test('reimportar reemplaza el plan sin duplicar ítems', () async {
    await base.importar(paqueteBase);
    await base.importar(paqueteBase);
    final plan = (await base.buscarPlanes('Kia', 'Rio', 2015)).single;
    expect(plan.items, hasLength(12));
  });

  test('plan suelto no cambia la versión de sincronización', () async {
    final plan = paqueteBase.planes.first;
    await base.importar(Paquete(versionDatos: 9, componentes: const [], planes: [plan]), actualizarVersion: false);
    expect(await base.versionDatos(), 0);
    expect(await base.buscarPlanes(plan.marca, plan.modelo, plan.anioDesde), hasLength(1));
  });

  test('migra una BD v1 (fase 1-2) sin perder los planes', () async {
    final ruta = '${Directory.systemTemp.createTempSync('appcar').path}/v1.db';
    final v1 = await databaseFactoryFfi.openDatabase(ruta, options: OpenDatabaseOptions(
      version: 1,
      onCreate: (db, _) async {
        await db.execute("CREATE TABLE planes (codigo TEXT PRIMARY KEY, marca TEXT NOT NULL, modelo TEXT NOT NULL, "
            "anio_desde INTEGER NOT NULL, anio_hasta INTEGER NOT NULL, motor TEXT NOT NULL, combustible TEXT NOT NULL, "
            "transmision TEXT, estado TEXT NOT NULL, confianza REAL NOT NULL, fuentes TEXT NOT NULL, notas TEXT, "
            "version_datos INTEGER NOT NULL)");
        await db.execute("INSERT INTO planes VALUES ('x', 'Kia', 'Rio', 2012, 2023, '1.4', 'gasolina', null, "
            "'sin_verificar', 0.5, '[]', null, 1)");
      },
    ));
    await v1.close();

    final migrada = await BaseLocal.abrir(databaseFactoryFfi, ruta);
    expect(await migrada.marcas(), ['Kia']);
    final tablas = await migrada.db.rawQuery("SELECT name FROM sqlite_master WHERE type = 'table'");
    expect(tablas.map((t) => t['name']),
        containsAll(['vehiculos', 'lecturas_km', 'mantenimientos', 'config_recordatorios']));
    await migrada.cerrar();
  });
}
