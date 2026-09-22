import 'package:flutter/material.dart';

import '../auth/servicio_auth.dart';
import '../data/api.dart';
import '../servicios.dart';
import 'dialogos.dart';
import 'login_screen.dart';

class CuentaScreen extends StatelessWidget {
  final Servicios servicios;

  const CuentaScreen({super.key, required this.servicios});

  Future<void> _salir(BuildContext context) async {
    final ok = await confirmar(
      context,
      titulo: 'Cerrar sesión',
      texto: 'Tus datos quedan guardados en tu cuenta. Los cambios hechos sin conexión que aún no se '
          'hayan enviado se perderán.',
      accion: 'Cerrar sesión',
    );
    if (!ok) return;
    await servicios.sync.sincronizar(); // último intento de enviar pendientes
    await servicios.push.quitar();
    await servicios.auth.salir();
    await servicios.datos.borrarTodo();
  }

  Future<void> _borrarCuenta(BuildContext context) async {
    final ok = await confirmar(
      context,
      titulo: 'Borrar cuenta',
      texto: 'Se borrarán tu cuenta, tus vehículos y todo tu historial de mantenimientos. '
          'Esta acción no se puede deshacer.',
      accion: 'Borrar definitivamente',
    );
    if (!ok || !context.mounted) return;
    final mensajero = ScaffoldMessenger.of(context);
    try {
      final token = await servicios.auth.token();
      if (token != null) await servicios.api.borrarCuenta(token);
      await servicios.auth.salir();
      await servicios.datos.borrarTodo();
      mensajero.showSnackBar(const SnackBar(content: Text('Tu cuenta fue borrada.')));
    } on ApiError catch (e) {
      mensajero.showSnackBar(SnackBar(content: Text(e.mensaje)));
    }
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(title: const Text('Cuenta')),
      body: StreamBuilder<Sesion?>(
        stream: servicios.auth.cambios,
        initialData: servicios.auth.actual,
        builder: (context, snap) {
          final sesion = snap.data;
          if (sesion == null) {
            return ListView(
              padding: const EdgeInsets.all(16),
              children: [
                const Text('No has iniciado sesión.'),
                const SizedBox(height: 12),
                FilledButton(
                  onPressed: () => Navigator.of(context)
                      .push(MaterialPageRoute(builder: (_) => LoginScreen(servicios: servicios))),
                  child: const Text('Iniciar sesión o crear cuenta'),
                ),
              ],
            );
          }
          return ListenableBuilder(
            listenable: servicios.sync,
            builder: (context, _) => ListView(
              children: [
                ListTile(leading: const Icon(Icons.email_outlined), title: Text(sesion.email ?? sesion.uid)),
                ListTile(
                  leading: servicios.sync.sincronizando
                      ? const SizedBox.square(dimension: 24, child: CircularProgressIndicator(strokeWidth: 2))
                      : const Icon(Icons.sync),
                  title: const Text('Sincronizar ahora'),
                  subtitle: servicios.sync.ultimoError == null ? null : Text(servicios.sync.ultimoError!),
                  onTap: servicios.sync.sincronizando ? null : servicios.sync.sincronizar,
                ),
                ListTile(
                  leading: const Icon(Icons.logout),
                  title: const Text('Cerrar sesión'),
                  onTap: () => _salir(context),
                ),
                const Divider(),
                ListTile(
                  leading: Icon(Icons.delete_forever, color: Theme.of(context).colorScheme.error),
                  title: Text('Borrar mi cuenta', style: TextStyle(color: Theme.of(context).colorScheme.error)),
                  onTap: () => _borrarCuenta(context),
                ),
              ],
            ),
          );
        },
      ),
    );
  }
}
