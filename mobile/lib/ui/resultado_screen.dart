import 'package:flutter/material.dart';

import '../data/repositorio.dart';
import '../logic/mantenimiento.dart';
import '../models/plan.dart';
import 'formato.dart' as fmt;
import 'lista_mantenimiento.dart';

/// Resultado de la consulta rápida (sin historial: calcula por múltiplos del intervalo).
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
    return Scaffold(
      appBar: AppBar(title: Text('${plan.marca} ${plan.modelo}')),
      body: ListView(
        padding: const EdgeInsets.all(16),
        children: [
          Text(plan.descripcionVersion, style: Theme.of(context).textTheme.titleMedium),
          Text('${fmt.km(widget.kmActual)}${widget.usoSevero ? ' · uso severo' : ''}'),
          const SizedBox(height: 12),
          if (!plan.verificado) AvisoNoVerificado(plan: plan),
          ListaMantenimiento(
            evaluaciones: calcularPlan(plan, widget.kmActual, usoSevero: widget.usoSevero),
            componentes: _componentes,
          ),
          const SizedBox(height: 12),
          Text(
            'Sin historial se asume que el vehículo siguió el plan desde 0 km. '
            'Agrégalo en "Mis vehículos" para un cálculo con tus mantenimientos reales.',
            style: Theme.of(context).textTheme.bodySmall,
          ),
        ],
      ),
    );
  }
}

class AvisoNoVerificado extends StatelessWidget {
  final Plan plan;
  const AvisoNoVerificado({super.key, required this.plan});

  @override
  Widget build(BuildContext context) {
    final texto = plan.estado == 'generado_ia'
        ? 'Plan generado por IA a partir de fuentes públicas.'
        : 'Plan referencial, aún no verificado con el manual del fabricante.';
    return Card(
      color: Colors.amber.shade100,
      child: Padding(
        padding: const EdgeInsets.all(12),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Row(
              children: [
                Icon(plan.estado == 'generado_ia' ? Icons.auto_awesome : Icons.info_outline),
                const SizedBox(width: 12),
                Expanded(child: Text('$texto Confirma con tu manual o tu taller de confianza.')),
              ],
            ),
            if (plan.fuentes.isNotEmpty)
              Theme(
                data: Theme.of(context).copyWith(dividerColor: Colors.transparent),
                child: ExpansionTile(
                  tilePadding: EdgeInsets.zero,
                  title: Text('Fuentes (${plan.fuentes.length})'),
                  children: [
                    for (final f in plan.fuentes)
                      Align(alignment: Alignment.centerLeft, child: SelectableText(f, style: const TextStyle(fontSize: 12))),
                  ],
                ),
              ),
          ],
        ),
      ),
    );
  }
}
