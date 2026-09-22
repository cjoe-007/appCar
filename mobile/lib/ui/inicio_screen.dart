import 'dart:async';

import 'package:flutter/material.dart';

import '../navegacion.dart';
import '../push/servicio_push.dart';
import '../servicios.dart';
import 'consulta_screen.dart';
import 'cuenta_screen.dart';
import 'mis_vehiculos_screen.dart';
import 'talleres_screen.dart';
import 'vehiculo_screen.dart';

class InicioScreen extends StatefulWidget {
  final Servicios servicios;

  const InicioScreen({super.key, required this.servicios});

  @override
  State<InicioScreen> createState() => _InicioScreenState();
}

class _InicioScreenState extends State<InicioScreen> with WidgetsBindingObserver {
  int _pestana = 0;
  bool _visitoTalleres = false;
  StreamSubscription<DestinoPush>? _toques;

  @override
  void initState() {
    super.initState();
    WidgetsBinding.instance.addObserver(this);
    widget.servicios.sync.enSegundoPlano();
    widget.servicios.push.registrar();
    _toques = widget.servicios.push.toques.listen(_abrirDestino);
  }

  @override
  void dispose() {
    _toques?.cancel();
    WidgetsBinding.instance.removeObserver(this);
    super.dispose();
  }

  /// Al tocar un recordatorio se abre el vehículo (y si pedía el km, el diálogo para ingresarlo).
  Future<void> _abrirDestino(DestinoPush d) async {
    final id = d.vehiculoId;
    setState(() => _pestana = 1);
    if (id == null) return;
    await widget.servicios.sync.sincronizar(); // el vehículo puede venir de otro teléfono
    navegador.currentState?.push(MaterialPageRoute(
      builder: (_) => VehiculoScreen(servicios: widget.servicios, vehiculoId: id, pedirKmAlAbrir: d.tipo == 'pedir_km'),
    ));
  }

  /// Al volver a la app se sincroniza (puede haber cambios hechos en otro teléfono o pendientes sin enviar).
  @override
  void didChangeAppLifecycleState(AppLifecycleState state) {
    if (state == AppLifecycleState.resumed) {
      widget.servicios.sync.enSegundoPlano();
      widget.servicios.push.registrar();
    }
  }

  @override
  Widget build(BuildContext context) {
    final s = widget.servicios;
    return Scaffold(
      body: IndexedStack(
        index: _pestana,
        children: [
          ConsultaScreen(repo: s.repo),
          MisVehiculosScreen(servicios: s),
          // El mapa se crea recién al abrir la pestaña: así no pide la ubicación apenas se abre la app.
          if (_visitoTalleres) TalleresScreen(servicios: s) else const SizedBox.shrink(),
          CuentaScreen(servicios: s),
        ],
      ),
      bottomNavigationBar: NavigationBar(
        selectedIndex: _pestana,
        onDestinationSelected: (i) => setState(() {
          _pestana = i;
          if (i == 2) _visitoTalleres = true;
        }),
        destinations: const [
          NavigationDestination(icon: Icon(Icons.search), label: 'Consultar'),
          NavigationDestination(icon: Icon(Icons.garage_outlined), selectedIcon: Icon(Icons.garage), label: 'Mis vehículos'),
          NavigationDestination(icon: Icon(Icons.map_outlined), selectedIcon: Icon(Icons.map), label: 'Talleres'),
          NavigationDestination(icon: Icon(Icons.person_outline), selectedIcon: Icon(Icons.person), label: 'Cuenta'),
        ],
      ),
    );
  }
}
