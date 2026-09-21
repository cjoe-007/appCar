/// 45000 → "45.000"
String km(int valor) {
  final s = valor.toString();
  final buffer = StringBuffer();
  for (var i = 0; i < s.length; i++) {
    if (i > 0 && (s.length - i) % 3 == 0) buffer.write('.');
    buffer.write(s[i]);
  }
  return '$buffer km';
}

String accion(String codigo) => switch (codigo) {
      'cambiar' => 'Cambiar',
      'inspeccionar' => 'Inspeccionar',
      'ajustar' => 'Realizar',
      _ => codigo,
    };

String intervalo(int? intervaloKm, int? meses) {
  final partes = [
    if (intervaloKm != null) 'cada ${km(intervaloKm)}',
    if (meses != null) 'cada $meses ${meses == 1 ? 'mes' : 'meses'}',
  ];
  return partes.join(' o ');
}
