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
}
