import 'package:flutter/material.dart';
import 'package:flutter/services.dart';

import '../models/plan.dart';
import '../models/usuario.dart';
import '../servicios.dart';
import 'formato.dart' as fmt;

/// Registrar una visita al taller: fecha, km y qué se hizo.
class RegistrarMantenimientoScreen extends StatefulWidget {
  final Servicios servicios;
  final Vehiculo vehiculo;
  final Plan? plan;
  final Map<String, Componente> componentes;
  final List<String> preseleccion;

  const RegistrarMantenimientoScreen({
    super.key,
    required this.servicios,
    required this.vehiculo,
    required this.plan,
    required this.componentes,
    this.preseleccion = const [],
  });

  @override
  State<RegistrarMantenimientoScreen> createState() => _RegistrarMantenimientoScreenState();
}

class _RegistrarMantenimientoScreenState extends State<RegistrarMantenimientoScreen> {
  final _form = GlobalKey<FormState>();
  late final _km = TextEditingController(text: '${widget.vehiculo.kmActual}');
  final _taller = TextEditingController();
  final _costo = TextEditingController();
  final _notas = TextEditingController();
  late final Set<String> _seleccion = {...widget.preseleccion};
  DateTime _fecha = DateTime.now();
  bool _ocupado = false;

  /// Primero los componentes del plan del vehículo; si no tiene plan, el catálogo completo.
  List<String> get _opciones {
    final delPlan = widget.plan?.items.map((i) => i.componente).toSet().toList();
    return delPlan ?? (widget.componentes.keys.toList()..sort());
  }

  @override
  void dispose() {
    for (final c in [_km, _taller, _costo, _notas]) {
      c.dispose();
    }
    super.dispose();
  }

  Future<void> _elegirFecha() async {
    final hoy = DateTime.now();
    final f = await showDatePicker(
      context: context,
      initialDate: _fecha,
      firstDate: DateTime(1990),
      lastDate: hoy,
    );
    if (f != null) setState(() => _fecha = f);
  }

  Future<void> _guardar() async {
    if (!_form.currentState!.validate()) return;
    if (_seleccion.isEmpty) {
      ScaffoldMessenger.of(context).showSnackBar(const SnackBar(content: Text('Elige al menos un componente.')));
      return;
    }
    setState(() => _ocupado = true);
    await widget.servicios.datos.registrarMantenimiento(
      vehiculo: widget.vehiculo,
      fecha: _fecha,
      km: int.parse(_km.text),
      componentes: [for (final c in _opciones) if (_seleccion.contains(c)) c],
      taller: _taller.text,
      costo: double.tryParse(_costo.text.replaceAll(',', '.')),
      notas: _notas.text,
    );
    widget.servicios.sync.enSegundoPlano();
    if (mounted) Navigator.of(context).pop();
  }

  @override
  Widget build(BuildContext context) {
    const borde = OutlineInputBorder();
    return Scaffold(
      appBar: AppBar(title: const Text('Registrar mantenimiento')),
      body: Form(
        key: _form,
        child: ListView(
          padding: const EdgeInsets.all(16),
          children: [
            Row(
              children: [
                Expanded(
                  child: OutlinedButton.icon(
                    onPressed: _elegirFecha,
                    icon: const Icon(Icons.calendar_today),
                    label: Text(fmt.fecha(_fecha)),
                  ),
                ),
                const SizedBox(width: 12),
                Expanded(
                  child: TextFormField(
                    controller: _km,
                    decoration: const InputDecoration(labelText: 'Kilometraje', suffixText: 'km', border: borde),
                    keyboardType: TextInputType.number,
                    inputFormatters: [FilteringTextInputFormatter.digitsOnly],
                    validator: (v) {
                      final k = int.tryParse(v ?? '');
                      return (k == null || k > 2000000) ? 'Inválido' : null;
                    },
                  ),
                ),
              ],
            ),
            const SizedBox(height: 16),
            Text('¿Qué se hizo?', style: Theme.of(context).textTheme.titleMedium),
            const SizedBox(height: 8),
            Wrap(
              spacing: 8,
              runSpacing: 4,
              children: [
                for (final c in _opciones)
                  FilterChip(
                    label: Text(widget.componentes[c]?.nombre ?? c),
                    selected: _seleccion.contains(c),
                    onSelected: (s) => setState(() => s ? _seleccion.add(c) : _seleccion.remove(c)),
                  ),
              ],
            ),
            const SizedBox(height: 16),
            TextFormField(
              controller: _taller,
              decoration: const InputDecoration(labelText: 'Taller (opcional)', border: borde),
              maxLength: 120,
            ),
            TextFormField(
              controller: _costo,
              decoration: const InputDecoration(labelText: 'Costo (opcional)', prefixText: '\$ ', border: borde),
              keyboardType: const TextInputType.numberWithOptions(decimal: true),
              inputFormatters: [FilteringTextInputFormatter.allow(RegExp(r'[0-9.,]'))],
              validator: (v) {
                if (v == null || v.isEmpty) return null;
                final n = double.tryParse(v.replaceAll(',', '.'));
                return (n == null || n < 0) ? 'Monto inválido' : null;
              },
            ),
            const SizedBox(height: 12),
            TextFormField(
              controller: _notas,
              decoration: const InputDecoration(labelText: 'Notas (opcional)', border: borde),
              maxLines: 3,
              maxLength: 2000,
            ),
            const SizedBox(height: 8),
            FilledButton(
              onPressed: _ocupado ? null : _guardar,
              child: const Text('Guardar'),
            ),
          ],
        ),
      ),
    );
  }
}
