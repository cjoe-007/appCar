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

  /// Descarga los planes nuevos o modificados desde la última sincronización. Devuelve cuántos llegaron.
  Future<int> sincronizar() async {
    final paquete = await api.paquete(desde: await local.versionDatos());
    await local.importar(paquete);
    return paquete.planes.length;
  }
}
