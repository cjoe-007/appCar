import 'package:flutter/material.dart';

/// Campo de texto libre con sugerencias. Permite escribir valores que no están en la lista
/// (vehículos que la app todavía no conoce y se buscarán en el servidor).
class CampoSugerido extends StatefulWidget {
  final TextEditingController controller;
  final String etiqueta;
  final List<String> opciones;
  final ValueChanged<String>? onSeleccion;
  final String? Function(String?)? validator;

  const CampoSugerido({
    super.key,
    required this.controller,
    required this.etiqueta,
    required this.opciones,
    this.onSeleccion,
    this.validator,
  });

  @override
  State<CampoSugerido> createState() => _CampoSugeridoState();
}

class _CampoSugeridoState extends State<CampoSugerido> {
  final _foco = FocusNode();

  @override
  void dispose() {
    _foco.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    return RawAutocomplete<String>(
      textEditingController: widget.controller,
      focusNode: _foco,
      optionsBuilder: (valor) {
        final texto = valor.text.trim().toLowerCase();
        return widget.opciones.where((o) => o.toLowerCase().contains(texto));
      },
      onSelected: widget.onSeleccion,
      fieldViewBuilder: (context, controller, foco, alEnviar) => TextFormField(
        controller: controller,
        focusNode: foco,
        textCapitalization: TextCapitalization.words,
        decoration: InputDecoration(labelText: widget.etiqueta, border: const OutlineInputBorder()),
        validator: widget.validator,
        onFieldSubmitted: (_) => alEnviar(),
      ),
      optionsViewBuilder: (context, alElegir, opciones) => Align(
        alignment: Alignment.topLeft,
        child: Material(
          elevation: 4,
          borderRadius: BorderRadius.circular(8),
          child: ConstrainedBox(
            constraints: const BoxConstraints(maxHeight: 240, maxWidth: 360),
            child: ListView(
              padding: EdgeInsets.zero,
              shrinkWrap: true,
              children: [
                for (final o in opciones) ListTile(title: Text(o), onTap: () => alElegir(o)),
              ],
            ),
          ),
        ),
      ),
    );
  }
}
