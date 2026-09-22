import 'package:flutter/material.dart';

import '../data/api.dart';
import '../models/usuario.dart';
import '../servicios.dart';
import 'formato.dart' as fmt;
import 'vehiculo_screen.dart';

/// Bandeja de recordatorios. Viene del servidor, así que necesita conexión.
class NotificacionesScreen extends StatefulWidget {
  final Servicios servicios;

  const NotificacionesScreen({super.key, required this.servicios});

  @override
  State<NotificacionesScreen> createState() => _NotificacionesScreenState();
}

class _NotificacionesScreenState extends State<NotificacionesScreen> {
  late Future<List<Notificacion>> _lista = _cargar();

  Future<List<Notificacion>> _cargar() async {
    final token = await widget.servicios.auth.token();
    if (token == null) return [];
    return widget.servicios.api.notificaciones(token);
  }

  Future<void> _recargar() async {
    setState(() => _lista = _cargar());
    await _lista;
  }

  Future<void> _abrir(Notificacion n) async {
    final token = await widget.servicios.auth.token();
    if (token != null && !n.leida) {
      widget.servicios.api.marcarLeida(token, n.id).then((_) => _recargar(), onError: (_) {});
    }
    final vehiculoId = n.vehiculoId;
    if (vehiculoId == null || !mounted) return;
    Navigator.of(context).push(MaterialPageRoute(
      builder: (_) => VehiculoScreen(
        servicios: widget.servicios,
        vehiculoId: vehiculoId,
        pedirKmAlAbrir: n.datos['tipo'] == 'pedir_km',
      ),
    ));
  }

  Future<void> _marcarTodas() async {
    final token = await widget.servicios.auth.token();
    if (token == null) return;
    try {
      await widget.servicios.api.marcarTodasLeidas(token);
      await _recargar();
    } on ApiError catch (e) {
      if (mounted) ScaffoldMessenger.of(context).showSnackBar(SnackBar(content: Text(e.mensaje)));
    }
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(
        title: const Text('Notificaciones'),
        actions: [IconButton(tooltip: 'Marcar todas como leídas', icon: const Icon(Icons.done_all), onPressed: _marcarTodas)],
      ),
      body: FutureBuilder<List<Notificacion>>(
        future: _lista,
        builder: (context, snap) {
          if (snap.connectionState != ConnectionState.done) return const Center(child: CircularProgressIndicator());
          if (snap.hasError) {
            return Center(
              child: Column(mainAxisSize: MainAxisSize.min, children: [
                Text(snap.error is ApiError ? (snap.error as ApiError).mensaje : 'No se pudo cargar.'),
                TextButton(onPressed: _recargar, child: const Text('Reintentar')),
              ]),
            );
          }
          final lista = snap.data!;
          return RefreshIndicator(
            onRefresh: _recargar,
            child: lista.isEmpty
                ? ListView(children: const [
                    Padding(padding: EdgeInsets.all(24), child: Text('No tienes notificaciones.', textAlign: TextAlign.center)),
                  ])
                : ListView.separated(
                    itemCount: lista.length,
                    separatorBuilder: (_, _) => const Divider(height: 1),
                    itemBuilder: (context, i) {
                      final n = lista[i];
                      return ListTile(
                        leading: Icon(
                          n.datos['tipo'] == 'pedir_km' ? Icons.speed : Icons.build_circle_outlined,
                          color: n.leida ? null : Theme.of(context).colorScheme.primary,
                        ),
                        title: Text(n.titulo, style: TextStyle(fontWeight: n.leida ? FontWeight.normal : FontWeight.bold)),
                        subtitle: Text('${n.cuerpo}\n${fmt.fecha(n.creadaEn)}'),
                        isThreeLine: true,
                        onTap: () => _abrir(n),
                      );
                    },
                  ),
          );
        },
      ),
    );
  }
}
