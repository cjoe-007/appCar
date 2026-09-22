import 'dart:async';

import 'package:firebase_auth/firebase_auth.dart';

/// Modo de autenticación, elegido al compilar:
///   flutter run                       → Firebase Auth (requiere `flutterfire configure`)
///   flutter run --dart-define=AUTH=dev → sin Firebase; el backend debe tener AUTH_MODO=dev
const authModo = String.fromEnvironment('AUTH', defaultValue: 'firebase');

class Sesion {
  final String uid;
  final String? email;
  const Sesion(this.uid, this.email);
}

class ErrorAuth implements Exception {
  final String mensaje;
  const ErrorAuth(this.mensaje);
  @override
  String toString() => mensaje;
}

abstract class ServicioAuth {
  Sesion? get actual;
  Stream<Sesion?> get cambios;
  Future<void> entrar(String email, String clave);
  Future<void> registrarse(String email, String clave);
  Future<void> restablecerClave(String email);
  Future<void> salir();

  /// Token para `Authorization: Bearer`. Null si no hay sesión.
  Future<String?> token();
}

class FirebaseServicioAuth implements ServicioAuth {
  final FirebaseAuth _auth;

  FirebaseServicioAuth([FirebaseAuth? auth]) : _auth = auth ?? FirebaseAuth.instance;

  static Sesion? _sesion(User? u) => u == null ? null : Sesion(u.uid, u.email);

  @override
  Sesion? get actual => _sesion(_auth.currentUser);

  @override
  Stream<Sesion?> get cambios => _auth.authStateChanges().map(_sesion);

  @override
  Future<void> entrar(String email, String clave) =>
      _traducir(() => _auth.signInWithEmailAndPassword(email: email.trim(), password: clave));

  @override
  Future<void> registrarse(String email, String clave) =>
      _traducir(() => _auth.createUserWithEmailAndPassword(email: email.trim(), password: clave));

  @override
  Future<void> restablecerClave(String email) =>
      _traducir(() => _auth.sendPasswordResetEmail(email: email.trim()));

  @override
  Future<void> salir() => _auth.signOut();

  @override
  Future<String?> token() async => _auth.currentUser?.getIdToken();

  static Future<void> _traducir(Future<Object?> Function() accion) async {
    try {
      await accion();
    } on FirebaseAuthException catch (e) {
      throw ErrorAuth(switch (e.code) {
        'invalid-email' => 'El correo no es válido.',
        'user-disabled' => 'Esta cuenta está deshabilitada.',
        'user-not-found' || 'wrong-password' || 'invalid-credential' => 'Correo o contraseña incorrectos.',
        'email-already-in-use' => 'Ya existe una cuenta con este correo.',
        'weak-password' => 'La contraseña debe tener al menos 6 caracteres.',
        'too-many-requests' => 'Demasiados intentos. Espera un momento.',
        'network-request-failed' => 'Sin conexión a internet.',
        _ => 'No se pudo completar la operación (${e.code}).',
      });
    }
  }
}

/// Solo desarrollo: cualquier correo entra sin contraseña real. El token es `dev:<correo>`.
class DevServicioAuth implements ServicioAuth {
  final _controlador = StreamController<Sesion?>.broadcast();
  Sesion? _actual;

  @override
  Sesion? get actual => _actual;

  @override
  Stream<Sesion?> get cambios => _controlador.stream;

  void _cambiar(Sesion? s) {
    _actual = s;
    _controlador.add(s);
  }

  @override
  Future<void> entrar(String email, String clave) async {
    final correo = email.trim().toLowerCase();
    if (!correo.contains('@')) throw const ErrorAuth('El correo no es válido.');
    _cambiar(Sesion(correo, correo));
  }

  @override
  Future<void> registrarse(String email, String clave) => entrar(email, clave);

  @override
  Future<void> restablecerClave(String email) async {}

  @override
  Future<void> salir() async => _cambiar(null);

  @override
  Future<String?> token() async => _actual == null ? null : 'dev:${_actual!.uid}';
}
