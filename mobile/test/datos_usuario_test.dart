import 'dart:io';

import 'package:appcar/data/api.dart';
import 'package:appcar/data/base_local.dart';
import 'package:appcar/data/datos_usuario.dart';
import 'package:appcar/models/usuario.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:sqflite_common_ffi/sqflite_ffi.dart';

void main() {
  sqfliteFfiInit();
  late BaseLocal base;
  late DatosUsuario datos;
  var reloj = DateTime.utc(2026, 6, 1, 12);

  setUp(() async {
    reloj = DateTime.utc(2026, 6, 1, 12);
    base = await BaseLocal.abrir(databaseFactoryFfi, inMemoryDatabasePath);
    datos = DatosUsuario(base.db, reloj: () => reloj);
  });

  tearDown(() => base.cerrar());

  Future<Vehiculo> nuevoVehiculo({int km = 40000}) => datos.guardarVehiculo(
        planCodigo: 'chevrolet-sail-1.5-gasolina-mt-2015-2024',
        marca: ' Chevrolet ',
        modelo: 'Sail',
        anio: 2018,
        alias: '',
        placa: 'pbc-1234',
        kmActual: km,
        usoSevero: false,
      );

  test('guardar vehículo normaliza campos y deja pendiente el vehículo y una lectura de km', () async {
    final v = await nuevoVehiculo();
    expect(v.marca, 'Chevrolet');
    expect(v.alias, isNull);
    expect(v.placa, 'PBC-1234');

    final pendientes = await datos.cambiosPendientes();
    expect(pendientes['desde_revision'], 0);
    expect(pendientes['vehiculos'], hasLength(1));
    expect((pendientes['lecturas'] as List).single, containsPair('km', 40000));
  });

  test('registrar mantenimiento con más km actualiza el vehículo', () async {
    final v = await nuevoVehiculo();
    await datos.registrarMantenimiento(
      vehiculo: v,
      fecha: DateTime(2026, 6, 1),
      km: 41000,
      componentes: ['aceite_motor', 'filtro_aceite'],
      costo: 45.5,
    );
    expect((await datos.vehiculo(v.id))!.kmActual, 41000);
    final h = await datos.historial(v.id);
    expect(h['aceite_motor'], (km: 41000, fecha: DateTime(2026, 6, 1)));
  });

  test('el historial toma el registro más reciente por fecha', () async {
    final v = await nuevoVehiculo(km: 50000);
    await datos.registrarMantenimiento(vehiculo: v, fecha: DateTime(2026, 5, 1), km: 45000, componentes: ['aceite_motor']);
    await datos.registrarMantenimiento(vehiculo: v, fecha: DateTime(2025, 11, 1), km: 40000, componentes: ['aceite_motor']);
    expect((await datos.historial(v.id))['aceite_motor']!.km, 45000);
  });

  test('eliminar es lógico y se sincroniza', () async {
    final v = await nuevoVehiculo();
    await datos.eliminarVehiculo(v);
    expect(await datos.vehiculos(), isEmpty);
    final pendiente = (await datos.cambiosPendientes())['vehiculos'] as List;
    expect(pendiente.single, containsPair('eliminado', true));
  });

  test('aplicar la respuesta del servidor limpia pendientes y guarda la revisión', () async {
    final v = await nuevoVehiculo();
    final enviado = await datos.cambiosPendientes();
    // El servidor devuelve lo mismo que recibió (formato JSON idéntico)
    await datos.aplicarSync(RespuestaSync.fromJson({
      'revision': 7,
      'vehiculos': enviado['vehiculos'],
      'lecturas': enviado['lecturas'],
      'mantenimientos': const [],
    }));
    final despues = await datos.cambiosPendientes();
    expect(despues['desde_revision'], 7);
    expect(despues['vehiculos'], isEmpty);
    expect(despues['lecturas'], isEmpty);
    expect((await datos.vehiculo(v.id))!.kmActual, 40000);
  });

  test('un cambio local más nuevo no se pisa con la respuesta del servidor', () async {
    final v = await nuevoVehiculo(km: 40000);
    final enviado = await datos.cambiosPendientes();
    reloj = reloj.add(const Duration(minutes: 5));
    await datos.registrarKm(v, 42000); // editado mientras la sincronización estaba en curso

    await datos.aplicarSync(RespuestaSync.fromJson({
      'revision': 3,
      'vehiculos': enviado['vehiculos'],
      'lecturas': const [],
      'mantenimientos': const [],
    }));
    expect((await datos.vehiculo(v.id))!.kmActual, 42000);
    expect((await datos.cambiosPendientes())['vehiculos'], hasLength(1));
  });

  test('datos que llegan de otro dispositivo se guardan', () async {
    final remoto = Vehiculo(
      id: DatosUsuario.nuevoId(),
      marca: 'Kia',
      modelo: 'Rio',
      anio: 2020,
      kmActual: 15000,
      actualizadoEn: DateTime.utc(2026, 5, 1),
    );
    await datos.aplicarSync(RespuestaSync(revision: 1, vehiculos: [remoto], lecturas: const [], mantenimientos: const []));
    expect((await datos.vehiculos()).single.nombre, 'Kia Rio');
  });

  group('recordatorios', () {
    test('sin configuración usa los valores por defecto', () async {
      final v = await nuevoVehiculo();
      final c = await datos.configRecordatorio(v.id);
      expect((c.activo, c.kmAntes, c.diasAntes, c.hora, c.repetirDias), (true, 500, 7, 8, 3));
    });

    test('guardar, posponer y silenciar quedan pendientes de sincronizar', () async {
      final v = await nuevoVehiculo();
      await datos.guardarConfig(v.id, (c, ahora) => c.copyWith(hora: 19, repetirDias: () => null, actualizadoEn: ahora));
      await datos.posponer(v.id, 'aceite_motor');
      await datos.silenciar(v.id, 'llantas_rotacion');

      final c = await datos.configRecordatorio(v.id);
      expect(c.hora, 19);
      expect(c.repetirDias, isNull);
      expect(c.pospuestos['aceite_motor'], DateTime(2026, 6, 8));
      expect(c.pospuesto('aceite_motor', DateTime(2026, 6, 7)), isTrue);
      expect(c.pospuesto('aceite_motor', DateTime(2026, 6, 8)), isFalse);
      expect(c.silenciados, ['llantas_rotacion']);

      final json = ((await datos.cambiosPendientes())['configuraciones'] as List).single as Map;
      expect(json['id'], v.id);
      expect(json['vehiculo_id'], v.id);
      expect(json['pospuestos'], {'aceite_motor': '2026-06-08'});

      await datos.silenciar(v.id, 'llantas_rotacion', silenciado: false);
      expect((await datos.configRecordatorio(v.id)).silenciados, isEmpty);
    });

    test('la configuración llega de otro dispositivo', () async {
      final v = await nuevoVehiculo();
      await datos.aplicarSync(RespuestaSync.fromJson({
        'revision': 5,
        'vehiculos': const [],
        'lecturas': const [],
        'mantenimientos': const [],
        'configuraciones': [
          {'id': v.id, 'vehiculo_id': v.id, 'activo': false, 'dias_antes': 3, 'km_antes': 1000, 'hora': 7,
           'repetir_dias': 7, 'silenciados': ['bateria'], 'pospuestos': {}, 'actualizado_en': '2026-06-01T13:00:00Z',
           'eliminado': false, 'revision': 5},
        ],
      }));
      final c = await datos.configRecordatorio(v.id);
      expect((c.activo, c.kmAntes, c.hora), (false, 1000, 7));
      expect(c.silenciados, ['bateria']);
    });
  });

  test('borrarTodo al cerrar sesión', () async {
    await nuevoVehiculo();
    await datos.borrarTodo();
    expect(await datos.vehiculos(), isEmpty);
    expect((await datos.cambiosPendientes())['desde_revision'], 0);
  });

  // Prueba contra el backend real. Correr con el backend en modo dev:
  //   AUTH_MODO=dev uvicorn app.main:app --port 8765
  //   API_URL_TEST=http://127.0.0.1:8765 flutter test test/datos_usuario_test.dart
  final apiTest = Platform.environment['API_URL_TEST'];
  test('sincroniza con el backend real', () async {
    final api = ApiCliente(base: apiTest!);
    final token = 'dev:prueba-${DateTime.now().microsecondsSinceEpoch}';
    final v = await nuevoVehiculo();
    await datos.registrarMantenimiento(vehiculo: v, fecha: DateTime(2026, 6, 1), km: 40000, componentes: ['aceite_motor']);

    await datos.aplicarSync(await api.sync(token, await datos.cambiosPendientes()));
    expect((await datos.cambiosPendientes())['vehiculos'], isEmpty);

    // Otro teléfono con la misma cuenta recibe todo
    final base2 = await BaseLocal.abrir(databaseFactoryFfi, inMemoryDatabasePath);
    final datos2 = DatosUsuario(base2.db);
    await datos2.aplicarSync(await api.sync(token, await datos2.cambiosPendientes()));
    expect((await datos2.vehiculos()).single.id, v.id);
    expect((await datos2.mantenimientos(v.id)).single.componentes, ['aceite_motor']);

    // La configuración de recordatorios también viaja entre teléfonos
    await datos2.guardarConfig(v.id, (c, ahora) => c.copyWith(hora: 20, actualizadoEn: ahora));
    await datos2.aplicarSync(await api.sync(token, await datos2.cambiosPendientes()));
    await datos.aplicarSync(await api.sync(token, await datos.cambiosPendientes()));
    expect((await datos.configRecordatorio(v.id)).hora, 20);

    // Registro del dispositivo y bandeja (vacía: el programador aún no corrió)
    await api.registrarDispositivo(token, 'token-fcm-de-prueba-$token', 'android');
    expect(await api.notificaciones(token), isEmpty);
    await api.quitarDispositivo(token, 'token-fcm-de-prueba-$token');
    await base2.cerrar();
  }, skip: apiTest == null ? 'Define API_URL_TEST para probar contra el backend' : false);
}
