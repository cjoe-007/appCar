import 'package:flutter/material.dart';
import 'package:flutter/services.dart';

import '../data/api.dart';
import '../data/repositorio.dart';
import '../models/plan.dart';
import 'campo_sugerido.dart';
import 'resultado_screen.dart';

class ConsultaScreen extends StatefulWidget {
  final Repositorio repo;

  const ConsultaScreen({super.key, required this.repo});

  @override
  State<ConsultaScreen> createState() => _ConsultaScreenState();
}

class _ConsultaScreenState extends State<ConsultaScreen> {
  final _form = GlobalKey<FormState>();
  final _marca = TextEditingController();
  final _modelo = TextEditingController();
  final _anio = TextEditingController();
  final _km = TextEditingController();
  bool _usoSevero = false;
  bool _ocupado = false;

  List<String> _marcas = [];
  List<String> _modelos = [];

  @override
  void initState() {
    super.initState();
    _cargarMarcas();
  }

  @override
  void dispose() {
    for (final c in [_marca, _modelo, _anio, _km]) {
      c.dispose();
    }
    super.dispose();
  }

  Future<void> _cargarMarcas() async {
    final marcas = await widget.repo.local.marcas();
    if (mounted) setState(() => _marcas = marcas);
  }

  Future<void> _cargarModelos(String marca) async {
    final modelos = await widget.repo.local.modelos(marca);
    if (mounted) setState(() => _modelos = modelos);
  }

  void _avisar(String mensaje) {
    ScaffoldMessenger.of(context).showSnackBar(SnackBar(content: Text(mensaje)));
  }

  Future<void> _sincronizar() async {
    setState(() => _ocupado = true);
    try {
      final n = await widget.repo.sincronizar();
      await _cargarMarcas();
      _avisar(n == 0 ? 'Ya tienes los datos más recientes.' : '$n planes actualizados.');
    } on ApiError catch (e) {
      _avisar(e.mensaje);
    } finally {
      if (mounted) setState(() => _ocupado = false);
    }
  }

  Future<void> _consultar() async {
    if (!_form.currentState!.validate()) return;
    FocusScope.of(context).unfocus();
    setState(() => _ocupado = true);
    try {
      final r = await widget.repo.buscar(_marca.text, _modelo.text, int.parse(_anio.text));
      if (!mounted) return;
      if (r.planes.isEmpty) {
        _avisar('Todavía no tenemos el plan de mantenimiento de este vehículo.');
        return;
      }
      if (r.origen == Origen.servidor) await _cargarMarcas();
      final plan = r.planes.length == 1 ? r.planes.first : await _elegirVersion(r.planes);
      if (plan == null || !mounted) return;
      Navigator.of(context).push(MaterialPageRoute(
        builder: (_) => ResultadoScreen(
          plan: plan,
          kmActual: int.parse(_km.text),
          usoSevero: _usoSevero,
          repo: widget.repo,
        ),
      ));
    } on ApiError catch (e) {
      _avisar(e.mensaje);
    } finally {
      if (mounted) setState(() => _ocupado = false);
    }
  }

  Future<Plan?> _elegirVersion(List<Plan> planes) => showModalBottomSheet<Plan>(
        context: context,
        builder: (context) => SafeArea(
          child: ListView(
            shrinkWrap: true,
            children: [
              const ListTile(title: Text('¿Cuál es tu versión?', style: TextStyle(fontWeight: FontWeight.bold))),
              for (final p in planes)
                ListTile(
                  leading: const Icon(Icons.directions_car),
                  title: Text(p.motor),
                  subtitle: Text(p.descripcionVersion),
                  onTap: () => Navigator.pop(context, p),
                ),
            ],
          ),
        ),
      );

  String? _requerido(String? v) => (v == null || v.trim().isEmpty) ? 'Campo obligatorio' : null;

  String? _validarAnio(String? v) {
    final anio = int.tryParse(v ?? '');
    final max = DateTime.now().year + 1;
    if (anio == null || anio < 1950 || anio > max) return 'Año entre 1950 y $max';
    return null;
  }

  String? _validarKm(String? v) {
    final km = int.tryParse(v ?? '');
    if (km == null || km < 0 || km > 2000000) return 'Kilometraje inválido';
    return null;
  }

  @override
  Widget build(BuildContext context) {
    final soloNumeros = [FilteringTextInputFormatter.digitsOnly];
    return Scaffold(
      appBar: AppBar(
        title: const Text('Mantenimiento de mi auto'),
        actions: [
          IconButton(
            tooltip: 'Actualizar datos',
            icon: const Icon(Icons.sync),
            onPressed: _ocupado ? null : _sincronizar,
          ),
        ],
      ),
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
              onFocusChange: (tieneFoco) {
                if (tieneFoco && _marca.text.isNotEmpty) _cargarModelos(_marca.text);
              },
              child: CampoSugerido(
                controller: _modelo,
                etiqueta: 'Modelo',
                opciones: _modelos,
                validator: _requerido,
              ),
            ),
            const SizedBox(height: 12),
            TextFormField(
              controller: _anio,
              decoration: const InputDecoration(labelText: 'Año', border: OutlineInputBorder()),
              keyboardType: TextInputType.number,
              inputFormatters: soloNumeros,
              validator: _validarAnio,
            ),
            const SizedBox(height: 12),
            TextFormField(
              controller: _km,
              decoration: const InputDecoration(
                labelText: 'Kilometraje actual',
                suffixText: 'km',
                border: OutlineInputBorder(),
              ),
              keyboardType: TextInputType.number,
              inputFormatters: soloNumeros,
              validator: _validarKm,
            ),
            const SizedBox(height: 4),
            SwitchListTile(
              contentPadding: EdgeInsets.zero,
              title: const Text('Uso severo'),
              subtitle: const Text('Mucha ciudad, polvo, altura, carga pesada o uso como taxi'),
              value: _usoSevero,
              onChanged: (v) => setState(() => _usoSevero = v),
            ),
            const SizedBox(height: 16),
            FilledButton.icon(
              onPressed: _ocupado ? null : _consultar,
              icon: _ocupado
                  ? const SizedBox.square(dimension: 18, child: CircularProgressIndicator(strokeWidth: 2))
                  : const Icon(Icons.build),
              label: const Text('Ver mantenimiento'),
            ),
          ],
        ),
      ),
    );
  }
}
