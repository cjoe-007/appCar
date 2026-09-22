import 'dart:convert';
import 'dart:io';

import 'package:appcar/data/api.dart';
import 'package:appcar/data/base_local.dart';
import 'package:appcar/data/repositorio.dart';
import 'package:appcar/models/plan.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:http/http.dart' as http;
import 'package:http/testing.dart';
import 'package:sqflite_common_ffi/sqflite_ffi.dart';

Map<String, dynamic> planJson(String codigo, {String estado = 'generado_ia'}) => {
      'codigo': codigo,
      'marca': 'Suzuki',
      'modelo': 'Swift',
      'anio_desde': 2018,
      'anio_hasta': 2023,
      'motor': '1.2 gasolina',
      'combustible': 'gasolina',
      'transmision': 'manual',
      'estado': estado,
      'confianza': 0.7,
      'fuentes': ['https://fabricante.example/manual'],
      'notas': null,
      'version_datos': 9,
      'items': [
        {'componente': 'aceite_motor', 'accion': 'cambiar', 'km': 10000, 'meses': 12},
      ],
    };

void main() {
  sqfliteFfiInit();
  late BaseLocal base;
  final paqueteBase = Paquete.fromJson(jsonDecode(File('assets/paquete_base.json').readAsStringSync()));

  setUp(() async {
    base = await BaseLocal.abrir(databaseFactoryFfi, inMemoryDatabasePath);
    await base.importar(paqueteBase);
  });
  tearDown(() => base.cerrar());

  Repositorio repoCon(Future<http.Response> Function(http.Request) servidor) =>
      Repositorio(base, ApiCliente(cliente: MockClient(servidor), base: 'http://servidor'));

  http.Response json(Object cuerpo, [int estado = 200]) =>
      http.Response.bytes(utf8.encode(jsonEncode(cuerpo)), estado, headers: {'content-type': 'application/json'});

  test('un plan rechazado en un paquete incremental se borra de la BD local', () async {
    final codigo = paqueteBase.planes.first.codigo;
    final rechazado = Plan.fromJson({...planJson(codigo, estado: 'rechazado'), 'marca': 'Chevrolet', 'modelo': 'Aveo Family'});
    await base.importar(Paquete(versionDatos: 2, componentes: const [], planes: [rechazado]));
    expect(await base.obtenerPlan(codigo), isNull);
  });

  test('busca con IA: consulta el estado hasta terminar y guarda el plan', () async {
    final peticiones = <String>[];
    var consultas = 0;
    final repo = repoCon((req) async {
      peticiones.add('${req.method} ${req.url.path}');
      if (req.method == 'POST') {
        expect(jsonDecode(req.body), {'marca': 'Suzuki', 'modelo': 'Swift', 'anio': 2020});
        return json({'id': 'abc', 'estado': 'pendiente', 'mensaje': 'En cola', 'planes': []}, 202);
      }
      consultas++;
      if (consultas < 2) return json({'id': 'abc', 'estado': 'procesando', 'mensaje': 'Buscando', 'planes': []});
      return json({'id': 'abc', 'estado': 'completado', 'mensaje': 'Listo', 'planes': [planJson('suzuki-swift-ia')]});
    });

    final estados = await repo.buscarConIA(' Suzuki ', 'Swift', 2020, intervalo: Duration.zero).map((s) => s.estado).toList();

    expect(estados, ['pendiente', 'procesando', 'completado']);
    expect(peticiones, ['POST /api/ia/solicitudes', 'GET /api/ia/solicitudes/abc', 'GET /api/ia/solicitudes/abc']);
    final local = await base.buscarPlanes('suzuki', 'swift', 2020);
    expect(local.single.estado, 'generado_ia');
    expect(local.single.fuentes, ['https://fabricante.example/manual']);
    expect(await base.versionDatos(), 1); // un plan suelto no adelanta la sincronización
  });

  test('si el plan ya existía en el servidor no hay que esperar', () async {
    final repo = repoCon((_) async =>
        json({'id': null, 'estado': 'completado', 'mensaje': 'Plan encontrado.', 'planes': [planJson('suzuki-swift-x')]}));
    final estados = await repo.buscarConIA('Suzuki', 'Swift', 2020, intervalo: Duration.zero).toList();
    expect(estados, hasLength(1));
    expect(await base.buscarPlanes('Suzuki', 'Swift', 2020), hasLength(1));
  });

  test('sin resultado no guarda nada', () async {
    final repo = repoCon((req) async => req.method == 'POST'
        ? json({'id': 'z', 'estado': 'pendiente', 'mensaje': 'En cola', 'planes': []}, 202)
        : json({'id': 'z', 'estado': 'sin_resultado', 'mensaje': 'No encontramos información', 'planes': []}));
    final ultimo = await repo.buscarConIA('Suzuki', 'Swift', 2020, intervalo: Duration.zero).last;
    expect(ultimo.estado, 'sin_resultado');
    expect(await base.buscarPlanes('Suzuki', 'Swift', 2020), isEmpty);
  });

  test('en revisión (sin fuentes confiables): termina sin planes y con el mensaje del servidor', () async {
    final repo = repoCon((req) async => req.method == 'POST'
        ? json({'id': 'r', 'estado': 'pendiente', 'mensaje': 'En cola', 'planes': []}, 202)
        : json({'id': 'r', 'estado': 'en_revision', 'mensaje': 'Un técnico la revisará antes de publicarla', 'planes': []}));
    final ultimo = await repo.buscarConIA('Suzuki', 'Swift', 2020, intervalo: Duration.zero).last;
    expect((ultimo.estado, ultimo.terminada), ('en_revision', true));
    expect(ultimo.mensaje, contains('técnico'));
    expect(await base.buscarPlanes('Suzuki', 'Swift', 2020), isEmpty);
  });

  test('el mensaje de error del servidor llega al usuario (límite de búsquedas)', () async {
    final repo = repoCon((_) async => json({'detail': 'Hiciste muchas búsquedas con IA en poco tiempo.'}, 429));
    expect(
      repo.buscarConIA('Suzuki', 'Swift', 2020).toList(),
      throwsA(isA<ApiError>().having((e) => e.mensaje, 'mensaje', contains('muchas búsquedas'))),
    );
  });

  test('deja de esperar si la búsqueda tarda demasiado', () async {
    final repo = repoCon((req) async => json({'id': 'lento', 'estado': 'procesando', 'mensaje': '…', 'planes': []}));
    expect(
      repo.buscarConIA('Suzuki', 'Swift', 2020, intervalo: const Duration(milliseconds: 5), limite: const Duration(milliseconds: 30)).toList(),
      throwsA(isA<ApiError>()),
    );
  });
}
