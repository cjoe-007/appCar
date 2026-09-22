import 'package:flutter/material.dart';

import '../models/plan.dart';

/// Cuando un modelo/año tiene varias versiones (motor, transmisión), pide al usuario que elija.
Future<Plan?> elegirVersion(BuildContext context, List<Plan> planes) async {
  if (planes.length == 1) return planes.first;
  return showModalBottomSheet<Plan>(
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
}
