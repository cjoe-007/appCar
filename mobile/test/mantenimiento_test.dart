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
}
