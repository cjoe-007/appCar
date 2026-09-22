import 'dart:convert';

import 'package:appcar/auth/servicio_auth.dart';
import 'package:appcar/data/api.dart';
import 'package:appcar/data/base_local.dart';
import 'package:appcar/data/datos_usuario.dart';
import 'package:appcar/data/repositorio.dart';
import 'package:appcar/models/taller.dart';
import 'package:appcar/push/servicio_push.dart';
import 'package:appcar/servicios.dart';
import 'package:appcar/ubicacion/servicio_ubicacion.dart';
import 'package:appcar/ui/formato.dart' as fmt;
import 'package:appcar/ui/talleres_screen.dart';
import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:http/http.dart' as http;
import 'package:http/testing.dart';
import 'package:sqflite_common_ffi/sqflite_ffi.dart';

final respuestaServidor = {
  'osm_disponible': true,
  'atribucion': '© Colaboradores de OpenStreetMap',
  'talleres': [
    {
      'id': 'aliado:1', 'origen': 'aliado', 'nombre': 'Taller Aliado', 'tipo': 'Taller aliado',
      'lat': -0.17, 'lon': -78.48, 'distancia_m': 1250, 'direccion': 'Av. 6 de Diciembre',
      'telefono': '0999 999 999', 'horario': 'Lun-Vie 8:00-18:00', 'sitio_web': null,
      'servicios': ['Cambio de aceite', 'Frenos'], 'notas': '10 % de descuento',
    },
    {
      'id': 'osm:node/2', 'origen': 'osm', 'nombre': 'Mecánica Cercana', 'tipo': 'Taller mecánico',
      'lat': -0.18, 'lon': -78.48, 'distancia_m': 350, 'direccion': null, 'telefono': null,
      'horario': null, 'sitio_web': null, 'servicios': [], 'notas': null,
    },
  ],
};

class UbicacionFalsa implements ServicioUbicacion {
  final ResultadoUbicacion resultado;
  UbicacionFalsa(this.resultado);
  @override
  Future<ResultadoUbicacion> obtener() async => resultado;
  @override
  Future<void> abrirAjustes() async {}
}

void main() {
  sqfliteFfiInit();

  test('distancias legibles', () {
    expect(fmt.distancia(350), '350 m');
    expect(fmt.distancia(1250), '1,3 km');
    expect(fmt.distancia(15400), '15 km');
  });

  test('parsea la respuesta del servidor', () {
    final r = RespuestaTalleres.fromJson(respuestaServidor);
    expect(r.talleres.first.aliado, isTrue);
    expect(r.talleres.first.servicios, ['Cambio de aceite', 'Frenos']);
    expect(r.talleres.last.direccion, isNull);
  });

  test('la API envía coordenadas y radio', () async {
    late Uri pedida;
    final api = ApiCliente(
      base: 'http://servidor',
      cliente: MockClient((req) async {
        pedida = req.url;
        return http.Response.bytes(utf8.encode(jsonEncode(respuestaServidor)), 200);
      }),
    );
    final r = await api.talleres(-0.18, -78.48, radioKm: 10);
    expect(pedida.path, '/api/talleres');
    expect(pedida.queryParameters, {'lat': '-0.18', 'lon': '-78.48', 'radio_km': '10.0'});
    expect(r.talleres, hasLength(2));
  });

  group('pantalla', () {
    late BaseLocal base;
    late List<Uri> peticiones;

    setUp(() async {
      base = await BaseLocal.abrir(databaseFactoryFfi, inMemoryDatabasePath);
      peticiones = [];
    });
    tearDown(() => base.cerrar());

    Servicios servicios(ResultadoUbicacion ubicacion, {Object? respuesta, int estado = 200}) {
      final api = ApiCliente(
        base: 'http://servidor',
        cliente: MockClient((req) async {
          peticiones.add(req.url);
          return http.Response.bytes(utf8.encode(jsonEncode(respuesta ?? respuestaServidor)), estado);
        }),
      );
      return Servicios(
        repo: Repositorio(base, api),
        datos: DatosUsuario(base.db),
        auth: DevServicioAuth(),
        push: ServicioPushInactivo(),
        ubicacion: UbicacionFalsa(ubicacion),
      );
    }

    Future<void> abrir(WidgetTester tester, Servicios s) async {
      await tester.pumpWidget(MaterialApp(home: TalleresScreen(servicios: s, mostrarTeselas: false)));
      await tester.pumpAndSettle();
    }

    testWidgets('con ubicación: lista con el aliado primero y detalle con acciones', (tester) async {
      await abrir(tester, servicios(const ResultadoUbicacion(EstadoUbicacion.ok, -0.2, -78.5)));

      expect(peticiones.single.queryParameters['lat'], '-0.2');
      expect(find.text('Taller Aliado'), findsOneWidget);
      expect(find.text('Taller aliado · 1,3 km\nAv. 6 de Diciembre'), findsOneWidget);
      expect(find.text('Taller mecánico · 350 m'), findsOneWidget);

      await tester.tap(find.text('Taller Aliado'));
      await tester.pumpAndSettle();
      expect(find.text('Cómo llegar'), findsOneWidget);
      expect(find.text('Llamar'), findsOneWidget);
      expect(find.text('10 % de descuento'), findsOneWidget);
      expect(find.text('Frenos'), findsOneWidget);
    });

    testWidgets('sin permiso: avisa y busca alrededor de Quito', (tester) async {
      await abrir(tester, servicios(const ResultadoUbicacion(EstadoUbicacion.sinPermiso)));
      expect(find.textContaining('Sin permiso de ubicación'), findsOneWidget);
      expect(peticiones.single.queryParameters['lat'], '${centroPorDefecto.latitude}');
    });

    testWidgets('si OpenStreetMap no respondió lo indica', (tester) async {
      await abrir(tester, servicios(
        const ResultadoUbicacion(EstadoUbicacion.ok, -0.2, -78.5),
        respuesta: {...respuestaServidor, 'osm_disponible': false},
      ));
      expect(find.textContaining('solo talleres aliados'), findsOneWidget);
    });

    testWidgets('error del servidor: permite reintentar', (tester) async {
      await abrir(tester, servicios(const ResultadoUbicacion(EstadoUbicacion.ok, -0.2, -78.5),
          respuesta: {'detail': 'Servicio no disponible'}, estado: 503));
      expect(find.text('Servicio no disponible'), findsOneWidget);
      await tester.tap(find.text('Reintentar'));
      await tester.pumpAndSettle();
      expect(peticiones, hasLength(2));
    });

    testWidgets('sin resultados sugiere ampliar el radio', (tester) async {
      await abrir(tester, servicios(const ResultadoUbicacion(EstadoUbicacion.ok, -0.2, -78.5),
          respuesta: {'osm_disponible': true, 'talleres': []}));
      expect(find.textContaining('Prueba con un radio mayor'), findsOneWidget);
    });
  });
}
