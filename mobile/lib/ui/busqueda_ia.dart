import 'dart:async';

import 'package:flutter/material.dart';

import '../data/api.dart';
import '../data/repositorio.dart';
import '../models/plan.dart';

/// Cuando el vehículo no está en la BD: ofrece buscar su plan con IA y muestra el progreso.
/// Devuelve los planes encontrados (vacío si el usuario no quiso, no se encontró nada o hubo un error).
Future<List<Plan>> buscarConIA(BuildContext context, Repositorio repo, String marca, String modelo, int anio) async {
  final aceptar = await showDialog<bool>(
    context: context,
    builder: (context) => AlertDialog(
      title: const Text('Vehículo no encontrado'),
      content: Text('Todavía no tenemos el plan de mantenimiento del $marca $modelo $anio.\n\n'
          '¿Quieres que lo busquemos con IA en manuales y fuentes públicas? Puede tardar un par de minutos.'),
      actions: [
        TextButton(onPressed: () => Navigator.pop(context, false), child: const Text('No, gracias')),
        FilledButton(onPressed: () => Navigator.pop(context, true), child: const Text('Buscar con IA')),
      ],
    ),
  );
  if (aceptar != true || !context.mounted) return const [];

  final resultado = await showDialog<_Resultado>(
    context: context,
    barrierDismissible: false,
    builder: (_) => _DialogoProgreso(repo.buscarConIA(marca, modelo, anio)),
  );
  if (!context.mounted || resultado == null) return const [];
  if (resultado.planes.isEmpty) {
    ScaffoldMessenger.of(context).showSnackBar(SnackBar(content: Text(resultado.mensaje)));
  }
  return resultado.planes;
}

class _Resultado {
  final List<Plan> planes;
  final String mensaje;
  const _Resultado(this.planes, this.mensaje);
}

class _DialogoProgreso extends StatefulWidget {
  final Stream<SolicitudIA> estados;
  const _DialogoProgreso(this.estados);

  @override
  State<_DialogoProgreso> createState() => _DialogoProgresoState();
}

class _DialogoProgresoState extends State<_DialogoProgreso> {
  StreamSubscription<SolicitudIA>? _sub;
  String _mensaje = 'Enviando solicitud…';
  SolicitudIA? _ultima;

  @override
  void initState() {
    super.initState();
    _sub = widget.estados.listen(
      (s) => setState(() {
        _ultima = s;
        _mensaje = s.mensaje;
      }),
      onError: (Object e) => _cerrar(_Resultado(const [], e is ApiError ? e.mensaje : 'No se pudo completar la búsqueda.')),
      onDone: () {
        final s = _ultima;
        _cerrar(_Resultado(s?.planes ?? const [], s?.mensaje ?? 'No se pudo completar la búsqueda.'));
      },
    );
  }

  void _cerrar(_Resultado r) {
    if (mounted) Navigator.of(context).pop(r);
  }

  @override
  void dispose() {
    _sub?.cancel();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    return AlertDialog(
      title: const Text('Buscando con IA'),
      content: Row(
        children: [
          const CircularProgressIndicator(),
          const SizedBox(width: 20),
          Expanded(child: Text(_mensaje)),
        ],
      ),
      actions: [
        // Cancelar solo deja de esperar: la búsqueda sigue en el servidor y el plan quedará disponible luego.
        TextButton(
          onPressed: () => _cerrar(const _Resultado([], 'La búsqueda sigue en segundo plano. Vuelve a consultar en unos minutos.')),
          child: const Text('Seguir en segundo plano'),
        ),
      ],
    );
  }
}
