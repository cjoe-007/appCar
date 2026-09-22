import 'dart:convert';

import 'package:flutter/services.dart' show rootBundle;

import '../models/plan.dart';
import 'api.dart';
import 'base_local.dart';

enum Origen { local, servidor }

class ResultadoBusqueda {
  final List<Plan> planes;
  final Origen origen;
  const ResultadoBusqueda(this.planes, this.origen);
}

/// Primero busca en la BD local; si no está, pregunta al servidor y guarda la respuesta.
class Repositorio {
  final BaseLocal local;
  final ApiCliente api;

  Repositorio(this.local, this.api);

  /// En el primer arranque carga el paquete que viene incluido en la app (funciona sin internet).
  Future<void> cargarPaqueteBaseSiHaceFalta() async {
    if (await local.versionDatos() > 0) return;
    final json = await rootBundle.loadString('assets/paquete_base.json');
    await local.importar(Paquete.fromJson(jsonDecode(json)));
  }

  Future<ResultadoBusqueda> buscar(String marca, String modelo, int anio) async {
    final locales = await local.buscarPlanes(marca, modelo, anio);
    if (locales.isNotEmpty) return ResultadoBusqueda(locales, Origen.local);

    final remotos = await api.buscarPlanes(marca, modelo, anio);
    if (remotos.isNotEmpty) {
      await local.importar(
        Paquete(versionDatos: 0, componentes: const [], planes: remotos),
        actualizarVersion: false,
      );
    }
    return ResultadoBusqueda(remotos, Origen.servidor);
  }

  /// Pide al servidor buscar el plan con IA y va informando el estado hasta que termina.
  /// Los planes encontrados se guardan en la BD local.
  Stream<SolicitudIA> buscarConIA(
    String marca,
    String modelo,
    int anio, {
    Duration intervalo = const Duration(seconds: 4),
    Duration limite = const Duration(minutes: 5),
  }) async* {
    var s = await api.solicitarIA(marca, modelo, anio);
    yield s;
    final fin = DateTime.now().add(limite);
    while (!s.terminada && s.id != null) {
      if (DateTime.now().isAfter(fin)) {
        throw const ApiError('La búsqueda está tardando más de lo normal. Vuelve a consultar en unos minutos.');
      }
      await Future<void>.delayed(intervalo);
      s = await api.estadoIA(s.id!);
      yield s;
    }
    if (s.planes.isNotEmpty) {
      await local.importar(Paquete(versionDatos: 0, componentes: const [], planes: s.planes), actualizarVersion: false);
    }
  }

  /// Plan de un vehículo guardado. Puede no estar local si el vehículo se creó en otro teléfono.
  Future<Plan?> planPorCodigo(String codigo) async {
    final plan = await local.obtenerPlan(codigo);
    if (plan != null) return plan;
    final remoto = await api.obtenerPlan(codigo);
    await local.importar(Paquete(versionDatos: 0, componentes: const [], planes: [remoto]), actualizarVersion: false);
    return remoto;
  }

  /// Descarga los planes nuevos o modificados desde la última sincronización. Devuelve cuántos llegaron.
  Future<int> sincronizar() async {
    final paquete = await api.paquete(desde: await local.versionDatos());
    await local.importar(paquete);
    return paquete.planes.length;
  }
}
