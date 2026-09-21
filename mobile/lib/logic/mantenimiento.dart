// Cálculo de qué mantenimiento toca según el kilometraje.
// Misma lógica que backend/app/mantenimiento.py; si cambias una, cambia la otra.

import '../models/plan.dart';

const ventanaKm = 1000; // margen alrededor de un múltiplo del intervalo para decir "toca ahora"
const horizonteKm = 5000; // hasta dónde se muestran los "próximos"

enum EstadoItem { ahora, proximo, alDia, soloTiempo }

class Evaluacion {
  final ItemPlan item;
  final EstadoItem estado;
  final int? intervaloKm;
  final int? kmObjetivo;
  final int? kmFaltantes;
  final int? ultimoKmProgramado;

  const Evaluacion(
    this.item,
    this.estado, {
    this.intervaloKm,
    this.kmObjetivo,
    this.kmFaltantes,
    this.ultimoKmProgramado,
  });
}

Evaluacion evaluarItem(ItemPlan item, int kmActual, {bool usoSevero = false}) {
  final intervalo = (usoSevero && item.severoKm != null) ? item.severoKm : item.km;
  if (intervalo == null) return Evaluacion(item, EstadoItem.soloTiempo);

  final vueltas = kmActual ~/ intervalo;
  final ultimo = vueltas >= 1 ? vueltas * intervalo : null;
  final proximo = (vueltas + 1) * intervalo;

  Evaluacion ev(EstadoItem estado, int objetivo, int faltan) => Evaluacion(item, estado,
      intervaloKm: intervalo, kmObjetivo: objetivo, kmFaltantes: faltan, ultimoKmProgramado: ultimo);

  if (ultimo != null && kmActual - ultimo <= ventanaKm) return ev(EstadoItem.ahora, ultimo, 0);
  if (proximo - kmActual <= ventanaKm) return ev(EstadoItem.ahora, proximo, proximo - kmActual);
  if (proximo - kmActual <= horizonteKm) return ev(EstadoItem.proximo, proximo, proximo - kmActual);
  return ev(EstadoItem.alDia, proximo, proximo - kmActual);
}

List<Evaluacion> calcularPlan(Plan plan, int kmActual, {bool usoSevero = false}) {
  final lista = [for (final i in plan.items) evaluarItem(i, kmActual, usoSevero: usoSevero)];
  lista.sort((a, b) {
    final c = a.estado.index.compareTo(b.estado.index);
    return c != 0 ? c : (a.kmFaltantes ?? 0).compareTo(b.kmFaltantes ?? 0);
  });
  return lista;
}
