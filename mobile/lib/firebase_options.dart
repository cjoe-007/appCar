// MARCADOR DE POSICIÓN. Este archivo lo genera `flutterfire configure` con los datos de tu proyecto de Firebase
// (ver README, sección "Firebase"). Mientras no exista, compila la app con --dart-define=AUTH=dev.

import 'package:firebase_core/firebase_core.dart' show FirebaseOptions;

class DefaultFirebaseOptions {
  static FirebaseOptions get currentPlatform => throw UnsupportedError(
        'Firebase no está configurado. Ejecuta `flutterfire configure` en mobile/ '
        'o usa --dart-define=AUTH=dev para desarrollo.',
      );
}
