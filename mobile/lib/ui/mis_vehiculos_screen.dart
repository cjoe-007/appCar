import 'package:flutter/material.dart';

import '../auth/servicio_auth.dart';
import '../logic/mantenimiento.dart';
import '../models/usuario.dart';
import '../servicios.dart';
import 'formato.dart' as fmt;
import 'login_screen.dart';
import 'notificaciones_screen.dart';
import 'vehiculo_form_screen.dart';
import 'vehiculo_screen.dart';

class MisVehiculosScreen extends StatelessWidget {
  final Servicios servicios;

  const MisVehiculosScreen({super.key, required this.servicios});

  @override
  Widget build(BuildContext context) {
    return StreamBuilder<Sesion?>(
      stream: servicios.auth.cambios,
      initialData: servicios.auth.actual,
      builder: (context, snap) => snap.data == null ? _SinSesion(servicios) : _Lista(servicios),
    );
  }
}

class _SinSesion extends StatelessWidget {
  final Servicios servicios;
  const _SinSesion(this.servicios);

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(title: const Text('Mis vehículos')),
      body: Center(
        child: Padding(
          padding: const EdgeInsets.all(24),
          child: Column(
            mainAxisSize: MainAxisSize.min,
            children: [
              const Icon(Icons.garage_outlined, size: 64),
              const SizedBox(height: 16),
              const Text(
                'Inicia sesión para guardar tus vehículos, llevar el historial de mantenimientos '
                'y saber exactamente qué te toca.',
                textAlign: TextAlign.center,
              ),
              const SizedBox(height: 16),
              FilledButton(
                onPressed: () => Navigator.of(context)
                    .push(MaterialPageRoute(builder: (_) => LoginScreen(servicios: servicios))),
                child: const Text('Iniciar sesión'),
              ),
            ],
          ),
        ),
      ),
    );
  }
}

class _Lista extends StatelessWidget {
  final Servicios servicios;
  const _Lista(this.servicios);

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(
        title: const Text('Mis vehículos'),
        actions: [
          IconButton(
            tooltip: 'Notificaciones',
            icon: const Icon(Icons.notifications_outlined),
            onPressed: () => Navigator.of(context)
                .push(MaterialPageRoute(builder: (_) => NotificacionesScreen(servicios: servicios))),
          ),
        ],
      ),
      floatingActionButton: FloatingActionButton.extended(
        onPressed: () => Navigator.of(context)
            .push(MaterialPageRoute(builder: (_) => VehiculoFormScreen(servicios: servicios))),
        icon: const Icon(Icons.add),
        label: const Text('Agregar'),
      ),
      body: ListenableBuilder(
        listenable: servicios.datos,
        builder: (context, _) => FutureBuilder<List<Vehiculo>>(
          future: servicios.datos.vehiculos(),
          builder: (context, snap) {
            if (!snap.hasData) return const Center(child: CircularProgressIndicator());
            final vehiculos = snap.data!;
            return RefreshIndicator(
              onRefresh: servicios.sync.sincronizar,
              child: vehiculos.isEmpty
                  ? ListView(
                      padding: const EdgeInsets.all(24),
                      children: const [Text('Aún no agregas vehículos.', textAlign: TextAlign.center)],
                    )
                  : ListView(
                      padding: const EdgeInsets.fromLTRB(12, 12, 12, 88),
                      children: [for (final v in vehiculos) _TarjetaVehiculo(servicios, v)],
                    ),
            );
          },
        ),
      ),
    );
  }
}

class _TarjetaVehiculo extends StatelessWidget {
  final Servicios servicios;
  final Vehiculo vehiculo;
  const _TarjetaVehiculo(this.servicios, this.vehiculo);

  @override
  Widget build(BuildContext context) {
    final v = vehiculo;
    return Card(
      child: ListTile(
        leading: const CircleAvatar(child: Icon(Icons.directions_car)),
        title: Text(v.nombre),
        subtitle: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Text([
              if (v.alias != null) '${v.marca} ${v.modelo}',
              '${v.anio}',
              ?v.placa,
              fmt.km(v.kmActual),
            ].join(' · ')),
            const SizedBox(height: 4),
            FutureBuilder(
              future: servicios.evaluarVehiculo(v),
              builder: (context, snap) {
                if (!snap.hasData) return const SizedBox.shrink();
                final r = snap.data!;
                if (r.plan == null) return const Text('Sin plan de mantenimiento disponible');
                return _Resumen(r.evaluaciones);
              },
            ),
          ],
        ),
        onTap: () => Navigator.of(context).push(
          MaterialPageRoute(builder: (_) => VehiculoScreen(servicios: servicios, vehiculoId: v.id)),
        ),
      ),
    );
  }
}

class _Resumen extends StatelessWidget {
  final List<Evaluacion> evaluaciones;
  const _Resumen(this.evaluaciones);

  @override
  Widget build(BuildContext context) {
    int cuenta(EstadoItem e) => evaluaciones.where((x) => x.estado == e).length;
    final vencidos = cuenta(EstadoItem.vencido);
    final ahora = cuenta(EstadoItem.ahora);
    final proximos = cuenta(EstadoItem.proximo);

    Widget chip(String texto, Color color) => Padding(
          padding: const EdgeInsets.only(right: 6),
          child: Chip(
            label: Text(texto, style: const TextStyle(color: Colors.white, fontSize: 12)),
            backgroundColor: color,
            visualDensity: VisualDensity.compact,
            side: BorderSide.none,
          ),
        );

    if (vencidos + ahora + proximos == 0) {
      return chip('Al día', Colors.green.shade700);
    }
    return Wrap(children: [
      if (vencidos > 0) chip('$vencidos vencido${vencidos == 1 ? '' : 's'}', Colors.red.shade900),
      if (ahora > 0) chip('$ahora ahora', Colors.red.shade600),
      if (proximos > 0) chip('$proximos próximo${proximos == 1 ? '' : 's'}', Colors.orange.shade800),
    ]);
  }
}
