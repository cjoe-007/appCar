// Cálculo de qué mantenimiento toca.
// Misma lógica que backend/app/mantenimiento.py; si cambias una, cambia la otra.
//
// - evaluarItem: solo con el kilometraje (consulta rápida, sin historial). Supone que el vehículo sigue el plan
//   desde 0 km y busca el múltiplo del intervalo más cercano.
// - evaluarConHistorial: con la última vez que el usuario registró ese componente. Cuenta el intervalo desde ahí,
//   en km y en meses (lo que ocurra primero), y puede decir si está vencido.

import '../models/plan.dart';

const ventanaKm = 1000; // margen alrededor del km objetivo para decir "toca ahora"
const horizonteKm = 5000; // hasta dónde se muestran los "próximos"
const ventanaDias = 30;
const horizonteDias = 90;

enum EstadoItem { vencido, ahora, proximo, alDia, soloTiempo }

class Evaluacion {
  final ItemPlan item;
  final EstadoItem estado;
  final int? intervaloKm;
  final int? kmObjetivo;
  final int? kmFaltantes;
  final int? ultimoKmProgramado;
  final DateTime? fechaObjetivo;
  final int? diasFaltantes;

  const Evaluacion(
    this.item,
    this.estado, {
    this.intervaloKm,
    this.kmObjetivo,
    this.kmFaltantes,
    this.ultimoKmProgramado,
    this.fechaObjetivo,
    this.diasFaltantes,
  });
}

int? _intervalo(ItemPlan item, bool usoSevero) => (usoSevero && item.severoKm != null) ? item.severoKm : item.km;

DateTime sumarMeses(DateTime fecha, int meses) {
  final total = fecha.month - 1 + meses;
  final anio = fecha.year + total ~/ 12;
  final mes = total % 12 + 1;
  final ultimoDia = DateTime(anio, mes + 1, 0).day;
  return DateTime(anio, mes, fecha.day > ultimoDia ? ultimoDia : fecha.day);
}

int _diasEntre(DateTime desde, DateTime hasta) =>
    DateTime.utc(hasta.year, hasta.month, hasta.day).difference(DateTime.utc(desde.year, desde.month, desde.day)).inDays;

Evaluacion evaluarItem(ItemPlan item, int kmActual, {bool usoSevero = false}) {
  final intervalo = _intervalo(item, usoSevero);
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

/// [ultimoKm]/[ultimaFecha]: última vez que se registró este componente. Null = nunca registrado.
Evaluacion evaluarConHistorial(
  ItemPlan item,
  int kmActual, {
  required DateTime hoy,
  int? ultimoKm,
  DateTime? ultimaFecha,
  bool usoSevero = false,
}) {
  if (ultimoKm == null || ultimaFecha == null) return evaluarItem(item, kmActual, usoSevero: usoSevero);

  final intervalo = _intervalo(item, usoSevero);
  final kmObj = intervalo != null ? ultimoKm + intervalo : null;
  final fechaObj = item.meses != null ? sumarMeses(ultimaFecha, item.meses!) : null;
  final faltanKm = kmObj != null ? kmObj - kmActual : null;
  final faltanDias = fechaObj != null ? _diasEntre(hoy, fechaObj) : null;

  bool cumple(int limiteKm, int limiteDias) =>
      (faltanKm != null && faltanKm <= limiteKm) || (faltanDias != null && faltanDias <= limiteDias);

  final EstadoItem estado;
  if ((faltanKm != null && faltanKm < -ventanaKm) || (faltanDias != null && faltanDias < 0)) {
    estado = EstadoItem.vencido;
  } else if (cumple(ventanaKm, ventanaDias)) {
    estado = EstadoItem.ahora;
  } else if (cumple(horizonteKm, horizonteDias)) {
    estado = EstadoItem.proximo;
  } else {
    estado = EstadoItem.alDia;
  }
  return Evaluacion(item, estado,
      intervaloKm: intervalo,
      kmObjetivo: kmObj,
      kmFaltantes: faltanKm,
      ultimoKmProgramado: ultimoKm,
      fechaObjetivo: fechaObj,
      diasFaltantes: faltanDias);
}

/// Evalúa todo el plan y lo ordena por urgencia. [historial]: componente → última vez que se hizo.
List<Evaluacion> calcularPlan(
  Plan plan,
  int kmActual, {
  bool usoSevero = false,
  Map<String, ({int km, DateTime fecha})> historial = const {},
  DateTime? hoy,
}) {
  final fecha = hoy ?? DateTime.now();
  final lista = [
    for (final i in plan.items)
      evaluarConHistorial(i, kmActual,
          hoy: fecha, ultimoKm: historial[i.componente]?.km, ultimaFecha: historial[i.componente]?.fecha, usoSevero: usoSevero),
  ];
  lista.sort((a, b) {
    final c = a.estado.index.compareTo(b.estado.index);
    return c != 0 ? c : (a.kmFaltantes ?? 0).compareTo(b.kmFaltantes ?? 0);
  });
  return lista;
}

// --- Estimación de kilometraje (misma lógica que estimar_km en el backend) ---
// El usuario no registra el km todos los días: se estima con su promedio reciente de km/día.

const ventanaPromedioDias = 180; // lecturas que se usan para el promedio
const minDiasPromedio = 7; // con menos días entre lecturas el promedio no es confiable
const maxKmDia = 1000; // por encima de esto se asume un error de digitación

/// [kmPorDia] null = no hay suficientes datos; [km] es la última lectura.
typedef EstimacionKm = ({int km, double? kmPorDia});

EstimacionKm? estimarKm(List<({DateTime fecha, int km})> lecturas, DateTime hoy) {
  if (lecturas.isEmpty) return null;
  final ordenadas = [...lecturas]..sort((a, b) {
      final c = a.fecha.compareTo(b.fecha);
      return c != 0 ? c : a.km.compareTo(b.km);
    });
  final ultima = ordenadas.last;
  final base = ordenadas.firstWhere((l) => _diasEntre(l.fecha, ultima.fecha) <= ventanaPromedioDias);
  final dias = _diasEntre(base.fecha, ultima.fecha);
  if (dias < minDiasPromedio || ultima.km <= base.km) return (km: ultima.km, kmPorDia: null);
  final porDia = (ultima.km - base.km) / dias;
  if (porDia > maxKmDia) return (km: ultima.km, kmPorDia: null);
  final transcurridos = _diasEntre(ultima.fecha, hoy);
  return (km: ultima.km + (porDia * (transcurridos < 0 ? 0 : transcurridos)).round(), kmPorDia: porDia);
}
