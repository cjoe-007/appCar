import 'package:flutter/material.dart';

import '../data/repositorio.dart';
import '../logic/mantenimiento.dart';
import '../models/plan.dart';
import 'formato.dart' as fmt;

class ResultadoScreen extends StatefulWidget {
  final Plan plan;
  final int kmActual;
  final bool usoSevero;
  final Repositorio repo;

  const ResultadoScreen({
    super.key,
    required this.plan,
    required this.kmActual,
    required this.usoSevero,
    required this.repo,
  });

  @override
  State<ResultadoScreen> createState() => _ResultadoScreenState();
}

class _ResultadoScreenState extends State<ResultadoScreen> {
  Map<String, Componente> _componentes = {};

  @override
  void initState() {
    super.initState();
    widget.repo.local.componentes().then((c) {
      if (mounted) setState(() => _componentes = c);
    });
  }

  @override
  Widget build(BuildContext context) {
    final plan = widget.plan;
    final evaluaciones = calcularPlan(plan, widget.kmActual, usoSevero: widget.usoSevero);
    List<Evaluacion> de(EstadoItem e) => evaluaciones.where((x) => x.estado == e).toList();

    final ahora = de(EstadoItem.ahora);
    final proximos = de(EstadoItem.proximo);
    final alDia = de(EstadoItem.alDia);
    final soloTiempo = de(EstadoItem.soloTiempo);

    return Scaffold(
      appBar: AppBar(title: Text('${plan.marca} ${plan.modelo}')),
      body: ListView(
        padding: const EdgeInsets.all(16),
        children: [
          Text(plan.descripcionVersion, style: Theme.of(context).textTheme.titleMedium),
          Text('${fmt.km(widget.kmActual)}${widget.usoSevero ? ' · uso severo' : ''}'),
          const SizedBox(height: 12),
          if (!plan.verificado) _AvisoNoVerificado(plan: plan),
          _Seccion(
            titulo: 'Toca ahora',
            icono: Icons.warning_amber_rounded,
            color: Colors.red.shade700,
            vacio: 'Nada pendiente en este kilometraje.',
            items: ahora,
            componentes: _componentes,
          ),
          _Seccion(
            titulo: 'Próximos ${fmt.km(horizonteKm)}',
            icono: Icons.schedule,
            color: Colors.orange.shade800,
            vacio: 'Nada en los próximos kilómetros.',
            items: proximos,
            componentes: _componentes,
          ),
          if (alDia.isNotEmpty || soloTiempo.isNotEmpty)
            ExpansionTile(
              tilePadding: EdgeInsets.zero,
              leading: Icon(Icons.check_circle_outline, color: Colors.green.shade700),
              title: Text('Resto del plan (${alDia.length + soloTiempo.length})'),
              children: [
                for (final e in [...alDia, ...soloTiempo]) _ItemTile(e, _componentes[e.item.componente]),
              ],
            ),
        ],
      ),
    );
  }
}

class _AvisoNoVerificado extends StatelessWidget {
  final Plan plan;
  const _AvisoNoVerificado({required this.plan});

  @override
  Widget build(BuildContext context) {
    final texto = plan.estado == 'generado_ia'
        ? 'Plan generado por IA a partir de fuentes públicas.'
        : 'Plan referencial, aún no verificado con el manual del fabricante.';
    return Card(
      color: Colors.amber.shade100,
      child: Padding(
        padding: const EdgeInsets.all(12),
        child: Row(
          children: [
            const Icon(Icons.info_outline),
            const SizedBox(width: 12),
            Expanded(child: Text('$texto Confirma con tu manual o tu taller de confianza.')),
          ],
        ),
      ),
    );
  }
}

class _Seccion extends StatelessWidget {
  final String titulo;
  final IconData icono;
  final Color color;
  final String vacio;
  final List<Evaluacion> items;
  final Map<String, Componente> componentes;

  const _Seccion({
    required this.titulo,
    required this.icono,
    required this.color,
    required this.vacio,
    required this.items,
    required this.componentes,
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
          if (items.isEmpty)
            Padding(padding: const EdgeInsets.symmetric(vertical: 8), child: Text(vacio))
          else
            for (final e in items) _ItemTile(e, componentes[e.item.componente]),
        ],
      ),
    );
  }
}

class _ItemTile extends StatelessWidget {
  final Evaluacion ev;
  final Componente? componente;

  const _ItemTile(this.ev, this.componente);

  String get _cuando => switch (ev.estado) {
        EstadoItem.ahora when ev.kmFaltantes == 0 => 'Tocaba a los ${fmt.km(ev.kmObjetivo!)}',
        EstadoItem.ahora || EstadoItem.proximo =>
          'A los ${fmt.km(ev.kmObjetivo!)} (faltan ${fmt.km(ev.kmFaltantes!)})',
        EstadoItem.alDia => 'Siguiente a los ${fmt.km(ev.kmObjetivo!)}',
        EstadoItem.soloTiempo => 'Por tiempo',
      };

  @override
  Widget build(BuildContext context) {
    final item = ev.item;
    final nombre = componente?.nombre ?? item.componente;
    final detalles = [
      _cuando,
      fmt.intervalo(ev.intervaloKm, item.meses),
      if (item.espec != null) item.espec!,
      if (item.notas != null) item.notas!,
    ];
    return Card(
      margin: const EdgeInsets.symmetric(vertical: 4),
      child: ListTile(
        title: Text('${fmt.accion(item.accion)}: $nombre'),
        subtitle: Text(detalles.join('\n')),
        isThreeLine: detalles.length > 1,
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
