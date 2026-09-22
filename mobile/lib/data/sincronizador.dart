import 'package:flutter/foundation.dart';

import '../auth/servicio_auth.dart';
import 'api.dart';
import 'datos_usuario.dart';

/// Envía los cambios locales y trae los del servidor. Si no hay conexión no pasa nada:
/// los cambios quedan pendientes y se envían en el siguiente intento.
class Sincronizador extends ChangeNotifier {
  final DatosUsuario datos;
  final ApiCliente api;
  final ServicioAuth auth;

  Future<void>? _enCurso;
  bool _repetir = false;
  String? ultimoError;

  Sincronizador({required this.datos, required this.api, required this.auth});

  bool get sincronizando => _enCurso != null;

  /// Si ya hay una sincronización en curso, programa otra al terminar (para no perder cambios recientes).
  Future<void> sincronizar() {
    if (_enCurso != null) {
      _repetir = true;
      return _enCurso!;
    }
    _enCurso = _ejecutar().whenComplete(() {
      _enCurso = null;
      notifyListeners();
      if (_repetir) {
        _repetir = false;
        sincronizar();
      }
    });
    notifyListeners();
    return _enCurso!;
  }

  Future<void> _ejecutar() async {
    final token = await auth.token();
    if (token == null) return;
    try {
      final respuesta = await api.sync(token, await datos.cambiosPendientes());
      await datos.aplicarSync(respuesta);
      ultimoError = null;
    } on ApiError catch (e) {
      ultimoError = e.mensaje;
    }
  }

  /// Igual que [sincronizar] pero sin esperar: para llamar después de cada cambio local.
  void enSegundoPlano() => sincronizar();
}
