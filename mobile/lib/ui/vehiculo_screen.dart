import 'package:flutter/material.dart';

import '../logic/mantenimiento.dart';
import '../models/plan.dart';
import '../models/usuario.dart';
import '../servicios.dart';
import 'dialogos.dart';
import 'formato.dart' as fmt;
import 'lista_mantenimiento.dart';
import 'recordatorios_screen.dart';
import 'registrar_mantenimiento_screen.dart';
import 'resultado_screen.dart' show AvisoNoVerificado;
import 'talleres_screen.dart';
import 'vehiculo_form_screen.dart';

class VehiculoScreen extends StatefulWidget {
  final Servicios servicios;
  final String vehiculoId;

  /// Al abrir desde el push "¿Cuántos km tiene tu auto?" se muestra de una vez el diálogo.
  final bool pedirKmAlAbrir;

  const VehiculoScreen({super.key, required this.servicios, required this.vehiculoId, this.pedirKmAlAbrir = false});

  @override
  State<VehiculoScreen> createState() => _VehiculoScreenState();
}

class _VehiculoScreenState extends State<VehiculoScreen> {
  Servicios get servicios => widget.servicios;
  String get vehiculoId => widget.vehiculoId;

  @override
  void initState() {
    super.initState();
    if (widget.pedirKmAlAbrir) {
      WidgetsBinding.instance.addPostFrameCallback((_) async {
        final v = await servicios.datos.vehiculo(vehiculoId);
        if (v == null || !mounted) return;
        final km = await pedirKm(context, actual: v.kmActual);
        if (km != null && km != v.kmActual) {
          await servicios.datos.registrarKm(v, km);
          servicios.sync.enSegundoPlano();
        }
      });
    }
  }

  @override
  Widget build(BuildContext context) {
    return ListenableBuilder(
      listenable: servicios.datos,
      builder: (context, _) => FutureBuilder<_Datos?>(
        future: _cargar(),
        builder: (context, snap) {
          if (snap.connectionState != ConnectionState.done && !snap.hasData) {
            return const Scaffold(body: Center(child: CircularProgressIndicator()));
          }
          final d = snap.data;
          if (d == null) {
            return Scaffold(appBar: AppBar(), body: const Center(child: Text('El vehículo ya no existe.')));
          }
          return _Contenido(servicios: servicios, datos: d);
        },
      ),
    );
  }

  Future<_Datos?> _cargar() async {
    final v = await servicios.datos.vehiculo(vehiculoId);
    if (v == null) return null;
    final r = await servicios.evaluarVehiculo(v);
    final lecturas = await servicios.datos.lecturas(v.id);
    return _Datos(
      vehiculo: v,
      plan: r.plan,
      evaluaciones: r.evaluaciones,
      historial: await servicios.datos.mantenimientos(v.id),
      componentes: await servicios.repo.local.componentes(),
      config: await servicios.datos.configRecordatorio(v.id),
      estimacion: estimarKm([for (final l in lecturas) (fecha: l.fecha, km: l.km)], DateTime.now()),
    );
  }
}

class _Datos {
  final Vehiculo vehiculo;
  final Plan? plan;
  final List<Evaluacion> evaluaciones;
  final List<Mantenimiento> historial;
  final Map<String, Componente> componentes;
  final ConfigRecordatorio config;
  final EstimacionKm? estimacion;

  const _Datos({
    required this.vehiculo,
    required this.plan,
    required this.evaluaciones,
    required this.historial,
    required this.componentes,
    required this.config,
    required this.estimacion,
  });
}

class _Contenido extends StatelessWidget {
  final Servicios servicios;
  final _Datos datos;

  const _Contenido({required this.servicios, required this.datos});

  Vehiculo get _v => datos.vehiculo;

  Future<void> _actualizarKm(BuildContext context) async {
    final km = await pedirKm(context, actual: _v.kmActual);
    if (km == null || km == _v.kmActual) return;
    await servicios.datos.registrarKm(_v, km);
    servicios.sync.enSegundoPlano();
  }

  void _registrar(BuildContext context, {List<String> preseleccion = const []}) {
    Navigator.of(context).push(MaterialPageRoute(
      builder: (_) => RegistrarMantenimientoScreen(
        servicios: servicios,
        vehiculo: _v,
        plan: datos.plan,
        componentes: datos.componentes,
        preseleccion: preseleccion,
      ),
    ));
  }

  Future<void> _eliminar(BuildContext context) async {
    final ok = await confirmar(
      context,
      titulo: 'Eliminar vehículo',
      texto: 'Se eliminará "${_v.nombre}" con todo su historial.',
      accion: 'Eliminar',
    );
    if (!ok) return;
    await servicios.datos.eliminarVehiculo(_v);
    servicios.sync.enSegundoPlano();
    if (context.mounted) Navigator.of(context).pop();
  }

  @override
  Widget build(BuildContext context) {
    return DefaultTabController(
      length: 2,
      child: Scaffold(
        appBar: AppBar(
          title: Text(_v.nombre),
          actions: [
            IconButton(
              tooltip: 'Recordatorios',
              icon: Icon(datos.config.activo ? Icons.notifications_active_outlined : Icons.notifications_off_outlined),
              onPressed: () => Navigator.of(context).push(MaterialPageRoute(
                builder: (_) => RecordatoriosScreen(servicios: servicios, vehiculo: _v, plan: datos.plan, componentes: datos.componentes),
              )),
            ),
            IconButton(
              tooltip: 'Editar',
              icon: const Icon(Icons.edit),
              onPressed: () => Navigator.of(context).push(MaterialPageRoute(
                builder: (_) => VehiculoFormScreen(servicios: servicios, vehiculo: _v),
              )),
            ),
            IconButton(tooltip: 'Eliminar', icon: const Icon(Icons.delete_outline), onPressed: () => _eliminar(context)),
          ],
          bottom: const TabBar(tabs: [Tab(text: 'Mantenimiento'), Tab(text: 'Historial')]),
        ),
        floatingActionButton: FloatingActionButton.extended(
          onPressed: () => _registrar(context),
          icon: const Icon(Icons.build),
          label: const Text('Registrar'),
        ),
        body: TabBarView(children: [_pestanaMantenimiento(context), _pestanaHistorial(context)]),
      ),
    );
  }

  /// "Hoy tendría ~45.200 km" cuando el promedio de uso indica que ya pasó bastante desde la última lectura.
  String? get _textoEstimacion {
    final e = datos.estimacion;
    if (e == null || e.kmPorDia == null || e.km - _v.kmActual < 100) return null;
    return 'Según tu promedio (${e.kmPorDia!.round()} km/día), hoy tendría ~${fmt.km(e.km)}';
  }

  Widget _pestanaMantenimiento(BuildContext context) {
    final plan = datos.plan;
    final estimacion = _textoEstimacion;
    return ListView(
      padding: const EdgeInsets.fromLTRB(16, 16, 16, 88),
      children: [
        Card(
          child: ListTile(
            leading: const Icon(Icons.speed),
            title: Text(fmt.km(_v.kmActual)),
            subtitle: Text([
              [
                '${_v.marca} ${_v.modelo} ${_v.anio}',
                ?_v.placa,
                if (_v.usoSevero) 'uso severo',
              ].join(' · '),
              ?estimacion,
            ].join('\n')),
            trailing: TextButton(onPressed: () => _actualizarKm(context), child: const Text('Actualizar km')),
          ),
        ),
        if (plan == null)
          const Padding(
            padding: EdgeInsets.only(top: 16),
            child: Text('Todavía no tenemos el plan de mantenimiento de este vehículo. '
                'Puedes registrar tus mantenimientos igual.'),
          )
        else ...[
          if (!plan.verificado) AvisoNoVerificado(plan: plan),
          if (datos.evaluaciones.any((e) => e.estado == EstadoItem.vencido || e.estado == EstadoItem.ahora))
            Card(
              child: ListTile(
                leading: const Icon(Icons.car_repair),
                title: const Text('¿Necesitas un taller?'),
                subtitle: const Text('Ver talleres cerca de ti'),
                trailing: const Icon(Icons.chevron_right),
                onTap: () => Navigator.of(context).push(MaterialPageRoute(
                  builder: (_) => TalleresScreen(servicios: servicios),
                )),
              ),
            ),
          ListaMantenimiento(
            evaluaciones: datos.evaluaciones,
            componentes: datos.componentes,
            acciones: AccionesItem(
              registrar: (ev) => _registrar(context, preseleccion: [ev.item.componente]),
              posponer: (ev) {
                servicios.datos.posponer(_v.id, ev.item.componente).then((_) => servicios.sync.enSegundoPlano());
                ScaffoldMessenger.of(context)
                    .showSnackBar(const SnackBar(content: Text('Te lo recordaremos en 7 días.')));
              },
              silenciar: (ev, silenciar) => servicios.datos
                  .silenciar(_v.id, ev.item.componente, silenciado: silenciar)
                  .then((_) => servicios.sync.enSegundoPlano()),
              silenciados: datos.config.silenciados.toSet(),
              pospuestos: datos.config.pospuestos,
            ),
          ),
        ],
      ],
    );
  }

  Widget _pestanaHistorial(BuildContext context) {
    if (datos.historial.isEmpty) {
      return const Center(
        child: Padding(
          padding: EdgeInsets.all(24),
          child: Text('Aún no registras mantenimientos.\nToca "Registrar" cuando hagas uno.', textAlign: TextAlign.center),
        ),
      );
    }
    final total = datos.historial.fold<double>(0, (s, m) => s + (m.costo ?? 0));
    return ListView(
      padding: const EdgeInsets.fromLTRB(12, 12, 12, 88),
      children: [
        if (total > 0)
          Padding(
            padding: const EdgeInsets.all(8),
            child: Text('Gasto total registrado: ${fmt.dinero(total)}', style: Theme.of(context).textTheme.titleMedium),
          ),
        for (final m in datos.historial)
          Card(
            child: ListTile(
              title: Text('${fmt.fecha(m.fecha)} · ${fmt.km(m.km)}'),
              subtitle: Text([
                m.componentes.map((c) => datos.componentes[c]?.nombre ?? c).join(', '),
                if (m.taller != null) 'Taller: ${m.taller}',
                if (m.costo != null) 'Costo: ${fmt.dinero(m.costo!)}',
                ?m.notas,
              ].join('\n')),
              isThreeLine: true,
              trailing: IconButton(
                tooltip: 'Eliminar registro',
                icon: const Icon(Icons.delete_outline),
                onPressed: () async {
                  final ok = await confirmar(context,
                      titulo: 'Eliminar registro', texto: '¿Eliminar el mantenimiento del ${fmt.fecha(m.fecha)}?', accion: 'Eliminar');
                  if (!ok) return;
                  await servicios.datos.eliminarMantenimiento(m);
                  servicios.sync.enSegundoPlano();
                },
              ),
            ),
          ),
      ],
    );
  }
}
