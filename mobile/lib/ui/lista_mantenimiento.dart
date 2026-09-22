import 'package:flutter/material.dart';

import '../logic/mantenimiento.dart';
import '../models/plan.dart';
import 'formato.dart' as fmt;

/// Secciones "Vencido / Toca ahora / Próximos / Resto del plan". Se usa en la consulta rápida y en cada vehículo.
class ListaMantenimiento extends StatelessWidget {
  final List<Evaluacion> evaluaciones;
  final Map<String, Componente> componentes;

  /// Acciones por ítem (solo en "Mis vehículos"; la consulta rápida no tiene historial ni recordatorios).
  final AccionesItem? acciones;

  const ListaMantenimiento({super.key, required this.evaluaciones, required this.componentes, this.acciones});

  @override
  Widget build(BuildContext context) {
    List<Evaluacion> de(EstadoItem e) => evaluaciones.where((x) => x.estado == e).toList();
    final vencidos = de(EstadoItem.vencido);
    final resto = [...de(EstadoItem.alDia), ...de(EstadoItem.soloTiempo)];

    Widget tile(Evaluacion e) => _ItemTile(e, componentes[e.item.componente], acciones);

    return Column(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        if (vencidos.isNotEmpty)
          _Seccion(
            titulo: 'Vencido',
            icono: Icons.error_outline,
            color: Colors.red.shade900,
            vacio: '',
            children: [for (final e in vencidos) tile(e)],
          ),
        _Seccion(
          titulo: 'Toca ahora',
          icono: Icons.warning_amber_rounded,
          color: Colors.red.shade700,
          vacio: 'Nada pendiente en este kilometraje.',
          children: [for (final e in de(EstadoItem.ahora)) tile(e)],
        ),
        _Seccion(
          titulo: 'Próximos',
          icono: Icons.schedule,
          color: Colors.orange.shade800,
          vacio: 'Nada en los próximos ${fmt.km(horizonteKm)}.',
          children: [for (final e in de(EstadoItem.proximo)) tile(e)],
        ),
        if (resto.isNotEmpty)
          ExpansionTile(
            tilePadding: EdgeInsets.zero,
            leading: Icon(Icons.check_circle_outline, color: Colors.green.shade700),
            title: Text('Resto del plan (${resto.length})'),
            children: [for (final e in resto) tile(e)],
          ),
      ],
    );
  }
}

class AccionesItem {
  final void Function(Evaluacion) registrar;
  final void Function(Evaluacion) posponer;
  final void Function(Evaluacion, bool silenciar) silenciar;

  /// Componentes sin recordatorio y pospuestos (para mostrarlo en cada ítem).
  final Set<String> silenciados;
  final Map<String, DateTime> pospuestos;

  const AccionesItem({
    required this.registrar,
    required this.posponer,
    required this.silenciar,
    this.silenciados = const {},
    this.pospuestos = const {},
  });
}

enum _Accion { registrar, posponer, silenciar, reactivar }

class _Seccion extends StatelessWidget {
  final String titulo;
  final IconData icono;
  final Color color;
  final String vacio;
  final List<Widget> children;

  const _Seccion({
    required this.titulo,
    required this.icono,
    required this.color,
    required this.vacio,
    required this.children,
  });

  @override
  Widget build(BuildContext context) {
    return Padding(
      padding: const EdgeInsets.only(top: 12),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Row(children: [
            Icon(icono, color: color),
            const SizedBox(width: 8),
            Text(titulo, style: Theme.of(context).textTheme.titleLarge?.copyWith(color: color)),
          ]),
          if (children.isEmpty)
            Padding(padding: const EdgeInsets.symmetric(vertical: 8), child: Text(vacio))
          else
            ...children,
        ],
      ),
    );
  }
}

class _ItemTile extends StatelessWidget {
  final Evaluacion ev;
  final Componente? componente;
  final AccionesItem? acciones;

  const _ItemTile(this.ev, this.componente, this.acciones);

  List<String> get _cuando {
    final partes = <String>[];
    final km = ev.kmObjetivo;
    final faltan = ev.kmFaltantes;
    if (km != null && faltan != null) {
      partes.add(switch (ev.estado) {
        EstadoItem.alDia => 'Siguiente a los ${fmt.km(km)}',
        _ when faltan > 0 => 'A los ${fmt.km(km)} (faltan ${fmt.km(faltan)})',
        _ when faltan == 0 => 'Tocaba a los ${fmt.km(km)}',
        _ => 'Tocaba a los ${fmt.km(km)} (pasado por ${fmt.km(-faltan)})',
      });
    }
    final fecha = ev.fechaObjetivo;
    if (fecha != null && ev.diasFaltantes != null) {
      final dias = ev.diasFaltantes!;
      partes.add(dias >= 0 ? 'Fecha límite: ${fmt.fecha(fecha)}' : 'Venció el ${fmt.fecha(fecha)}');
    }
    if (partes.isEmpty && ev.estado == EstadoItem.soloTiempo) partes.add('Por tiempo');
    return partes;
  }

  @override
  Widget build(BuildContext context) {
    final item = ev.item;
    final nombre = componente?.nombre ?? item.componente;
    final ultimo = ev.fechaObjetivo != null && ev.ultimoKmProgramado != null
        ? 'Último registrado: ${fmt.km(ev.ultimoKmProgramado!)}'
        : null;
    final a = acciones;
    final silenciado = a?.silenciados.contains(item.componente) ?? false;
    final pospuestoHasta = a?.pospuestos[item.componente];
    final hoy = DateTime.now();
    final pospuesto = pospuestoHasta != null && pospuestoHasta.isAfter(DateTime(hoy.year, hoy.month, hoy.day));
    final detalles = [
      ..._cuando,
      fmt.intervalo(ev.intervaloKm, item.meses),
      ?ultimo,
      ?item.espec,
      ?item.notas,
      if (silenciado) '🔕 Sin recordatorio',
      if (!silenciado && pospuesto) '⏸ Pospuesto hasta el ${fmt.fecha(pospuestoHasta)}',
    ].where((s) => s.isNotEmpty).toList();

    return Card(
      margin: const EdgeInsets.symmetric(vertical: 4),
      child: ListTile(
        title: Text('${fmt.accion(item.accion)}: $nombre'),
        subtitle: Text(detalles.join('\n')),
        isThreeLine: detalles.length > 1,
        trailing: a == null
            ? null
            : PopupMenuButton<_Accion>(
                tooltip: 'Acciones',
                onSelected: (accion) => switch (accion) {
                  _Accion.registrar => a.registrar(ev),
                  _Accion.posponer => a.posponer(ev),
                  _Accion.silenciar => a.silenciar(ev, true),
                  _Accion.reactivar => a.silenciar(ev, false),
                },
                itemBuilder: (_) => [
                  const PopupMenuItem(value: _Accion.registrar, child: Text('Registrar como hecho')),
                  if (!silenciado) const PopupMenuItem(value: _Accion.posponer, child: Text('Recordarme en 7 días')),
                  PopupMenuItem(
                    value: silenciado ? _Accion.reactivar : _Accion.silenciar,
                    child: Text(silenciado ? 'Volver a recordarme' : 'No recordarme esto'),
                  ),
                ],
              ),
        onTap: componente?.descripcion == null
            ? null
            : () => showDialog(
                  context: context,
                  builder: (context) => AlertDialog(
                    title: Text(nombre),
                    content: Text(componente!.descripcion!),
                    actions: [TextButton(onPressed: () => Navigator.pop(context), child: const Text('Cerrar'))],
                  ),
                ),
      ),
    );
  }
}
