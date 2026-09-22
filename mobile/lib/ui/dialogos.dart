import 'package:flutter/material.dart';
import 'package:flutter/services.dart';

Future<bool> confirmar(
  BuildContext context, {
  required String titulo,
  required String texto,
  required String accion,
}) async {
  final r = await showDialog<bool>(
    context: context,
    builder: (context) => AlertDialog(
      title: Text(titulo),
      content: Text(texto),
      actions: [
        TextButton(onPressed: () => Navigator.pop(context, false), child: const Text('Cancelar')),
        FilledButton(onPressed: () => Navigator.pop(context, true), child: Text(accion)),
      ],
    ),
  );
  return r ?? false;
}

/// Pide el kilometraje actual. Advierte si es menor al anterior (puede ser una corrección).
Future<int?> pedirKm(BuildContext context, {required int actual}) {
  final controlador = TextEditingController(text: '$actual');
  final form = GlobalKey<FormState>();
  return showDialog<int>(
    context: context,
    builder: (context) {
      void aceptar() {
        if (form.currentState!.validate()) Navigator.pop(context, int.parse(controlador.text));
      }

      return AlertDialog(
        title: const Text('¿Cuántos km tiene hoy?'),
        content: Form(
          key: form,
          child: TextFormField(
            controller: controlador,
            autofocus: true,
            keyboardType: TextInputType.number,
            inputFormatters: [FilteringTextInputFormatter.digitsOnly],
            decoration: const InputDecoration(suffixText: 'km', border: OutlineInputBorder()),
            validator: (v) {
              final km = int.tryParse(v ?? '');
              return (km == null || km > 2000000) ? 'Kilometraje inválido' : null;
            },
            onFieldSubmitted: (_) => aceptar(),
          ),
        ),
        actions: [
          TextButton(onPressed: () => Navigator.pop(context), child: const Text('Cancelar')),
          FilledButton(onPressed: aceptar, child: const Text('Guardar')),
        ],
      );
    },
  ).whenComplete(controlador.dispose);
}
