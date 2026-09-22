// Mismos casos que backend/tests/test_mantenimiento.py: si cambias uno, cambia el otro.

import 'package:appcar/logic/mantenimiento.dart';
import 'package:appcar/models/plan.dart';
import 'package:flutter_test/flutter_test.dart';

const aceite = ItemPlan(componente: 'aceite_motor', accion: 'cambiar', km: 5000, meses: 6);
const aire = ItemPlan(componente: 'filtro_aire', accion: 'cambiar', km: 20000, meses: 24, severoKm: 10000);
const soloTiempo = ItemPlan(componente: 'liquido_frenos', accion: 'cambiar', meses: 24);

void main() {
  final casos = <(String, ItemPlan, int, bool, EstadoItem, int?, int?, int?)>[
    ('justo en el múltiplo', aceite, 45000, false, EstadoItem.ahora, 45000, 0, 45000),
    ('pasó hace poco', aceite, 45800, false, EstadoItem.ahora, 45000, 0, 45000),
    ('está por llegar', aceite, 44200, false, EstadoItem.ahora, 45000, 800, 40000),
    ('próximo', aceite, 42000, false, EstadoItem.proximo, 45000, 3000, 40000),
    ('auto casi nuevo', aceite, 500, false, EstadoItem.proximo, 5000, 4500, null),
    ('al día', aire, 30500, false, EstadoItem.alDia, 40000, 9500, 20000),
    ('uso severo acorta el intervalo', aire, 30500, true, EstadoItem.ahora, 30000, 0, 30000),
    ('km cero', aire, 0, false, EstadoItem.alDia, 20000, 20000, null),
  ];

  for (final (nombre, item, km, severo, estado, objetivo, faltan, ultimo) in casos) {
    test(nombre, () {
      final ev = evaluarItem(item, km, usoSevero: severo);
      expect(ev.estado, estado);
      expect(ev.kmObjetivo, objetivo);
      expect(ev.kmFaltantes, faltan);
      expect(ev.ultimoKmProgramado, ultimo);
    });
  }

  test('ítem solo por tiempo', () {
    final ev = evaluarItem(soloTiempo, 30000);
    expect(ev.estado, EstadoItem.soloTiempo);
    expect(ev.kmObjetivo, isNull);
  });

  test('calcularPlan ordena por urgencia', () {
    const plan = Plan(
      codigo: 'x', marca: 'M', modelo: 'X', anioDesde: 2020, anioHasta: 2024, motor: '1.6',
      combustible: 'gasolina', estado: 'verificado', confianza: 1, fuentes: [], versionDatos: 1,
      items: [soloTiempo, aire, aceite],
    );
    final estados = calcularPlan(plan, 45000).map((e) => e.estado).toList();
    expect(estados, [EstadoItem.ahora, EstadoItem.alDia, EstadoItem.soloTiempo]);
  });

  group('con historial', () {
    final hoy = DateTime(2026, 6, 15);
    // Mismos casos que test_evaluar_con_historial en el backend.
    final casos = <(String, ItemPlan, int, int, DateTime, EstadoItem, int?, int?, DateTime, int)>[
      ('al día', aire, 22000, 20000, DateTime(2026, 5, 1), EstadoItem.alDia, 40000, 18000, DateTime(2028, 5, 1), 686),
      ('ahora por km', aceite, 44300, 40000, DateTime(2026, 5, 1), EstadoItem.ahora, 45000, 700, DateTime(2026, 11, 1), 139),
      ('ahora por tiempo', aceite, 41000, 40000, DateTime(2026, 1, 1), EstadoItem.ahora, 45000, 4000, DateTime(2026, 7, 1), 16),
      ('vencido por km', aceite, 46500, 40000, DateTime(2026, 5, 1), EstadoItem.vencido, 45000, -1500, DateTime(2026, 11, 1), 139),
      ('vencido por tiempo', aceite, 41000, 40000, DateTime(2025, 11, 1), EstadoItem.vencido, 45000, 4000, DateTime(2026, 5, 1), -45),
      ('próximo', aceite, 41000, 40000, DateTime(2026, 2, 1), EstadoItem.proximo, 45000, 4000, DateTime(2026, 8, 1), 47),
      ('solo por tiempo', soloTiempo, 30000, 10000, DateTime(2024, 7, 1), EstadoItem.ahora, null, null, DateTime(2026, 7, 1), 16),
    ];

    for (final (nombre, item, km, ultimoKm, ultimaFecha, estado, objetivo, faltanKm, fechaObj, faltanDias) in casos) {
      test(nombre, () {
        final ev = evaluarConHistorial(item, km, hoy: hoy, ultimoKm: ultimoKm, ultimaFecha: ultimaFecha);
        expect(ev.estado, estado);
        expect(ev.kmObjetivo, objetivo);
        expect(ev.kmFaltantes, faltanKm);
        expect(ev.fechaObjetivo, fechaObj);
        expect(ev.diasFaltantes, faltanDias);
      });
    }

    test('sin historial usa el cálculo por km', () {
      final ev = evaluarConHistorial(aceite, 45000, hoy: hoy);
      expect((ev.estado, ev.kmObjetivo), (EstadoItem.ahora, 45000));
    });

    test('sumarMeses ajusta fin de mes', () {
      expect(sumarMeses(DateTime(2026, 1, 31), 1), DateTime(2026, 2, 28));
      expect(sumarMeses(DateTime(2026, 11, 15), 3), DateTime(2027, 2, 15));
    });
  });

  group('estimación de km', () {
    final hoy = DateTime(2026, 6, 15);
    ({DateTime fecha, int km}) l(int a, int m, int d, int km) => (fecha: DateTime(a, m, d), km: km);
    // Mismos casos que test_estimar_km en el backend.
    final casos = <(String, List<({DateTime fecha, int km})>, int?, double?)>[
      ('sin lecturas', [], null, null),
      ('una sola lectura', [l(2026, 6, 1, 40000)], 40000, null),
      ('promedio 50 km/día', [l(2026, 5, 1, 40000), l(2026, 6, 1, 41550)], 42250, 50.0),
      ('desordenadas', [l(2026, 6, 1, 41550), l(2026, 5, 1, 40000)], 42250, 50.0),
      ('menos de 7 días', [l(2026, 5, 28, 40000), l(2026, 6, 1, 40300)], 40300, null),
      ('corrección hacia abajo', [l(2026, 5, 1, 40000), l(2026, 6, 1, 39000)], 39000, null),
      ('ignora lecturas viejas', [l(2025, 1, 1, 10000), l(2026, 5, 1, 40000), l(2026, 6, 1, 41550)], 42250, 50.0),
      ('error de digitación', [l(2026, 5, 1, 40000), l(2026, 5, 11, 90000)], 90000, null),
    ];
    for (final (nombre, lecturas, km, porDia) in casos) {
      test(nombre, () {
        final est = estimarKm(lecturas, hoy);
        if (km == null) {
          expect(est, isNull);
        } else {
          expect(est!.km, km);
          expect(est.kmPorDia, porDia);
        }
      });
    }
  });
}
