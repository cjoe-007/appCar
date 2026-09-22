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

/// 350 → "350 m"; 1234 → "1,2 km"
String distancia(int metros) =>
    metros < 1000 ? '$metros m' : '${(metros / 1000).toStringAsFixed(metros < 10000 ? 1 : 0).replaceAll('.', ',')} km';

const _meses = ['ene', 'feb', 'mar', 'abr', 'may', 'jun', 'jul', 'ago', 'sep', 'oct', 'nov', 'dic'];

/// 2026-06-15 → "15 jun 2026"
String fecha(DateTime d) => '${d.day} ${_meses[d.month - 1]} ${d.year}';

/// 45.5 → "$45,50"
String dinero(double valor) => '\$${valor.toStringAsFixed(2).replaceAll('.', ',')}';
