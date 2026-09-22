import 'package:flutter/material.dart';

import '../models/plan.dart';
import '../models/usuario.dart';
import '../servicios.dart';
import 'formato.dart' as fmt;

/// Preferencias de recordatorio de un vehículo. Cada cambio se guarda al instante y se sincroniza.
class RecordatoriosScreen extends StatelessWidget {
  final Servicios servicios;
  final Vehiculo vehiculo;
  final Plan? plan;
  final Map<String, Componente> componentes;

  const RecordatoriosScreen({
    super.key,
    required this.servicios,
    required this.vehiculo,
    required this.plan,
    required this.componentes,
  });

  Future<void> _cambiar(ConfigRecordatorio Function(ConfigRecordatorio c, DateTime ahora) cambio) async {
    await servicios.datos.guardarConfig(vehiculo.id, cambio);
    servicios.sync.enSegundoPlano();
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(title: Text('Recordatorios · ${vehiculo.nombre}')),
      body: ListenableBuilder(
        listenable: servicios.datos,
        builder: (context, _) => FutureBuilder<ConfigRecordatorio>(
          future: servicios.datos.configRecordatorio(vehiculo.id),
          builder: (context, snap) {
            if (!snap.hasData) return const Center(child: CircularProgressIndicator());
            return _Formulario(config: snap.data!, pantalla: this);
          },
        ),
      ),
    );
  }
}

class _Formulario extends StatelessWidget {
  final ConfigRecordatorio config;
  final RecordatoriosScreen pantalla;

  const _Formulario({required this.config, required this.pantalla});

  @override
  Widget build(BuildContext context) {
    final c = config;
    final cambiar = pantalla._cambiar;
    final items = pantalla.plan?.items.map((i) => i.componente).toSet().toList() ?? const <String>[];
    final hoy = DateTime.now();

    Widget opcion<T>(String titulo, String subtitulo, T valor, Map<T, String> opciones, ConfigRecordatorio Function(ConfigRecordatorio, DateTime, T) aplicar) =>
        ListTile(
          enabled: c.activo,
          title: Text(titulo),
          subtitle: Text(subtitulo),
          trailing: DropdownButton<T>(
            value: opciones.containsKey(valor) ? valor : opciones.keys.first,
            onChanged: c.activo ? (v) => cambiar((actual, ahora) => aplicar(actual, ahora, v as T)) : null,
            items: [for (final e in opciones.entries) DropdownMenuItem(value: e.key, child: Text(e.value))],
          ),
        );

    return ListView(
      children: [
        SwitchListTile(
          title: const Text('Recordatorios activos'),
          subtitle: const Text('Recibirás una notificación cuando se acerque un mantenimiento.'),
          value: c.activo,
          onChanged: (v) => cambiar((actual, ahora) => actual.copyWith(activo: v, actualizadoEn: ahora)),
        ),
        const Divider(),
        opcion<int>(
          'Avisar por kilometraje',
          'Cuántos km antes de que toque',
          c.kmAntes,
          {200: '200 km', 500: '500 km', 1000: '1.000 km', 2000: '2.000 km'},
          (actual, ahora, v) => actual.copyWith(kmAntes: v, actualizadoEn: ahora),
        ),
        opcion<int>(
          'Avisar por fecha',
          'Cuántos días antes de la fecha límite',
          c.diasAntes,
          {1: '1 día', 3: '3 días', 7: '1 semana', 15: '15 días', 30: '1 mes'},
          (actual, ahora, v) => actual.copyWith(diasAntes: v, actualizadoEn: ahora),
        ),
        ListTile(
          enabled: c.activo,
          title: const Text('Hora del aviso'),
          subtitle: const Text('Hora de tu zona horaria'),
          trailing: TextButton(
            onPressed: !c.activo
                ? null
                : () async {
                    final hora = await showTimePicker(
                      context: context,
                      initialTime: TimeOfDay(hour: c.hora, minute: 0),
                      helpText: 'Solo se usa la hora',
                    );
                    if (hora != null) await cambiar((actual, ahora) => actual.copyWith(hora: hora.hour, actualizadoEn: ahora));
                  },
            child: Text('${c.hora.toString().padLeft(2, '0')}:00'),
          ),
        ),
        opcion<int>(
          'Si no lo hago',
          'Volver a recordarme cada…',
          c.repetirDias ?? 0,
          {0: 'No repetir', 1: 'Cada día', 3: 'Cada 3 días', 7: 'Cada semana'},
          (actual, ahora, v) => actual.copyWith(repetirDias: () => v == 0 ? null : v, actualizadoEn: ahora),
        ),
        if (items.isNotEmpty) ...[
          const Divider(),
          const Padding(
            padding: EdgeInsets.fromLTRB(16, 8, 16, 0),
            child: Text('Qué recordar', style: TextStyle(fontWeight: FontWeight.bold)),
          ),
          for (final comp in items)
            CheckboxListTile(
              enabled: c.activo,
              title: Text(pantalla.componentes[comp]?.nombre ?? comp),
              subtitle: c.pospuesto(comp, hoy) ? Text('Pospuesto hasta el ${fmt.fecha(c.pospuestos[comp]!)}') : null,
              value: !c.silenciados.contains(comp),
              onChanged: (v) => cambiar((actual, ahora) => actual.copyWith(
                    silenciados: v == true
                        ? actual.silenciados.where((x) => x != comp).toList()
                        : {...actual.silenciados, comp}.toList(),
                    actualizadoEn: ahora,
                  )),
            ),
        ],
      ],
    );
  }
}
