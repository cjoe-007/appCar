import 'package:flutter/material.dart';
import 'package:flutter/services.dart';

import '../data/api.dart';
import '../models/plan.dart';
import '../models/usuario.dart';
import '../servicios.dart';
import 'busqueda_ia.dart';
import 'campo_sugerido.dart';
import 'elegir_version.dart';

/// Alta o edición de un vehículo. Al guardar busca el plan de mantenimiento (local o en el servidor).
class VehiculoFormScreen extends StatefulWidget {
  final Servicios servicios;
  final Vehiculo? vehiculo;

  const VehiculoFormScreen({super.key, required this.servicios, this.vehiculo});

  @override
  State<VehiculoFormScreen> createState() => _VehiculoFormScreenState();
}

class _VehiculoFormScreenState extends State<VehiculoFormScreen> {
  final _form = GlobalKey<FormState>();
  late final _marca = TextEditingController(text: widget.vehiculo?.marca);
  late final _modelo = TextEditingController(text: widget.vehiculo?.modelo);
  late final _anio = TextEditingController(text: widget.vehiculo?.anio.toString());
  late final _km = TextEditingController(text: widget.vehiculo?.kmActual.toString());
  late final _alias = TextEditingController(text: widget.vehiculo?.alias);
  late final _placa = TextEditingController(text: widget.vehiculo?.placa);
  late bool _usoSevero = widget.vehiculo?.usoSevero ?? false;
  bool _ocupado = false;
  List<String> _marcas = [];
  List<String> _modelos = [];

  bool get _editando => widget.vehiculo != null;

  @override
  void initState() {
    super.initState();
    widget.servicios.repo.local.marcas().then((m) {
      if (mounted) setState(() => _marcas = m);
    });
  }

  @override
  void dispose() {
    for (final c in [_marca, _modelo, _anio, _km, _alias, _placa]) {
      c.dispose();
    }
    super.dispose();
  }

  Future<void> _cargarModelos(String marca) async {
    final m = await widget.servicios.repo.local.modelos(marca);
    if (mounted) setState(() => _modelos = m);
  }

  void _avisar(String m) => ScaffoldMessenger.of(context).showSnackBar(SnackBar(content: Text(m)));

  /// Si marca/modelo/año no cambiaron al editar, se conserva el plan que ya tenía.
  bool get _mismoVehiculo {
    final v = widget.vehiculo;
    return v != null &&
        v.marca.toLowerCase() == _marca.text.trim().toLowerCase() &&
        v.modelo.toLowerCase() == _modelo.text.trim().toLowerCase() &&
        v.anio == int.tryParse(_anio.text);
  }

  Future<void> _guardar() async {
    if (!_form.currentState!.validate()) return;
    setState(() => _ocupado = true);
    try {
      String? planCodigo = widget.vehiculo?.planCodigo;
      if (!_mismoVehiculo) {
        final Plan? plan = await _buscarPlan();
        if (!mounted) return;
        if (plan == null && !await _confirmarSinPlan()) return;
        planCodigo = plan?.codigo;
      }
      await widget.servicios.datos.guardarVehiculo(
        id: widget.vehiculo?.id,
        planCodigo: planCodigo,
        marca: _marca.text,
        modelo: _modelo.text,
        anio: int.parse(_anio.text),
        alias: _alias.text,
        placa: _placa.text,
        kmActual: int.parse(_km.text),
        usoSevero: _usoSevero,
      );
      widget.servicios.sync.enSegundoPlano();
      // Buen momento para pedir permiso de notificaciones: el usuario acaba de agregar algo que recordar.
      if (!_editando) await widget.servicios.push.pedirPermiso();
      if (mounted) Navigator.of(context).pop();
    } finally {
      if (mounted) setState(() => _ocupado = false);
    }
  }

  Future<Plan?> _buscarPlan() async {
    try {
      final anio = int.parse(_anio.text);
      final r = await widget.servicios.repo.buscar(_marca.text, _modelo.text, anio);
      if (!mounted) return null;
      var planes = r.planes;
      if (planes.isEmpty) planes = await buscarConIA(context, widget.servicios.repo, _marca.text, _modelo.text, anio);
      if (planes.isEmpty || !mounted) return null;
      return await elegirVersion(context, planes);
    } on ApiError catch (e) {
      _avisar(e.mensaje);
      return null;
    }
  }

  Future<bool> _confirmarSinPlan() async {
    final r = await showDialog<bool>(
      context: context,
      builder: (context) => AlertDialog(
        title: const Text('Sin plan de mantenimiento'),
        content: const Text('Todavía no tenemos el plan de este vehículo. Puedes guardarlo igual y llevar '
            'tu historial; el plan se agregará cuando esté disponible.'),
        actions: [
          TextButton(onPressed: () => Navigator.pop(context, false), child: const Text('Cancelar')),
          FilledButton(onPressed: () => Navigator.pop(context, true), child: const Text('Guardar igual')),
        ],
      ),
    );
    return r ?? false;
  }

  String? _requerido(String? v) => (v == null || v.trim().isEmpty) ? 'Campo obligatorio' : null;

  @override
  Widget build(BuildContext context) {
    final soloNumeros = [FilteringTextInputFormatter.digitsOnly];
    const borde = OutlineInputBorder();
    return Scaffold(
      appBar: AppBar(title: Text(_editando ? 'Editar vehículo' : 'Agregar vehículo')),
      body: Form(
        key: _form,
        child: ListView(
          padding: const EdgeInsets.all(16),
          children: [
            CampoSugerido(
              controller: _marca,
              etiqueta: 'Marca',
              opciones: _marcas,
              validator: _requerido,
              onSeleccion: _cargarModelos,
            ),
            const SizedBox(height: 12),
            Focus(
              onFocusChange: (f) {
                if (f && _marca.text.isNotEmpty) _cargarModelos(_marca.text);
              },
              child: CampoSugerido(controller: _modelo, etiqueta: 'Modelo', opciones: _modelos, validator: _requerido),
            ),
            const SizedBox(height: 12),
            TextFormField(
              controller: _anio,
              decoration: const InputDecoration(labelText: 'Año', border: borde),
              keyboardType: TextInputType.number,
              inputFormatters: soloNumeros,
              validator: (v) {
                final a = int.tryParse(v ?? '');
                final max = DateTime.now().year + 1;
                return (a == null || a < 1950 || a > max) ? 'Año entre 1950 y $max' : null;
              },
            ),
            const SizedBox(height: 12),
            TextFormField(
              controller: _km,
              decoration: const InputDecoration(labelText: 'Kilometraje actual', suffixText: 'km', border: borde),
              keyboardType: TextInputType.number,
              inputFormatters: soloNumeros,
              validator: (v) {
                final k = int.tryParse(v ?? '');
                return (k == null || k > 2000000) ? 'Kilometraje inválido' : null;
              },
            ),
            const SizedBox(height: 12),
            TextFormField(
              controller: _alias,
              decoration: const InputDecoration(labelText: 'Nombre (opcional)', hintText: 'Ej.: El auto de mamá', border: borde),
              maxLength: 80,
            ),
            TextFormField(
              controller: _placa,
              decoration: const InputDecoration(labelText: 'Placa (opcional)', border: borde),
              textCapitalization: TextCapitalization.characters,
              maxLength: 20,
            ),
            SwitchListTile(
              contentPadding: EdgeInsets.zero,
              title: const Text('Uso severo'),
              subtitle: const Text('Mucha ciudad, polvo, altura, carga pesada o uso como taxi'),
              value: _usoSevero,
              onChanged: (v) => setState(() => _usoSevero = v),
            ),
            const SizedBox(height: 16),
            FilledButton(
              onPressed: _ocupado ? null : _guardar,
              child: _ocupado
                  ? const SizedBox.square(dimension: 18, child: CircularProgressIndicator(strokeWidth: 2))
                  : const Text('Guardar'),
            ),
          ],
        ),
      ),
    );
  }
}
