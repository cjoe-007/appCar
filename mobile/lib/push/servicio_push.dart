import 'dart:async';
import 'dart:io' show Platform;

import 'package:firebase_messaging/firebase_messaging.dart';
import 'package:flutter/foundation.dart';
import 'package:flutter_local_notifications/flutter_local_notifications.dart';

import '../auth/servicio_auth.dart';
import '../data/api.dart';

/// Qué abrir cuando el usuario toca una notificación (viene en `data` del push, ver backend/app/recordatorios.py).
class DestinoPush {
  final String tipo; // mantenimiento | pedir_km
  final String? vehiculoId;
  const DestinoPush(this.tipo, this.vehiculoId);

  factory DestinoPush.de(Map<String, dynamic> datos) =>
      DestinoPush(datos['tipo'] as String? ?? 'mantenimiento', datos['vehiculo_id'] as String?);

  /// Las notificaciones locales solo llevan un texto como payload: "tipo|vehiculo_id".
  String get payload => '$tipo|${vehiculoId ?? ''}';

  factory DestinoPush.dePayload(String? payload) {
    final partes = (payload ?? '').split('|');
    final vehiculo = partes.length > 1 && partes[1].isNotEmpty ? partes[1] : null;
    return DestinoPush(partes.first.isEmpty ? 'mantenimiento' : partes.first, vehiculo);
  }
}

abstract class ServicioPush {
  /// Toques en notificaciones (también la que abrió la app estando cerrada).
  Stream<DestinoPush> get toques;

  Future<void> iniciar();

  /// Pide permiso al usuario (Android 13+ e iOS). Llamarlo en un momento con contexto, no al abrir la app.
  Future<void> pedirPermiso();

  /// Envía el token del teléfono al backend para esta cuenta.
  Future<void> registrar();

  /// Al cerrar sesión: el teléfono deja de recibir avisos de la cuenta.
  Future<void> quitar();
}

/// Sin Firebase (modo desarrollo): no hay push, pero la bandeja de la app sigue funcionando.
class ServicioPushInactivo implements ServicioPush {
  @override
  Stream<DestinoPush> get toques => const Stream.empty();
  @override
  Future<void> iniciar() async {}
  @override
  Future<void> pedirPermiso() async {}
  @override
  Future<void> registrar() async {}
  @override
  Future<void> quitar() async {}
}

class ServicioPushFirebase implements ServicioPush {
  final ApiCliente api;
  final ServicioAuth auth;
  final _toques = StreamController<DestinoPush>.broadcast();
  final _locales = FlutterLocalNotificationsPlugin();
  final _fcm = FirebaseMessaging.instance;
  DestinoPush? _inicial;
  StreamSubscription<String>? _refresco;

  static const _canal = AndroidNotificationChannel(
    'recordatorios', // mismo id que envía el backend y declara el AndroidManifest
    'Recordatorios de mantenimiento',
    description: 'Avisos de mantenimientos próximos o vencidos',
    importance: Importance.high,
  );

  ServicioPushFirebase({required this.api, required this.auth});

  @override
  Stream<DestinoPush> get toques async* {
    // La notificación que abrió la app se entrega al primer suscriptor.
    if (_inicial != null) {
      yield _inicial!;
      _inicial = null;
    }
    yield* _toques.stream;
  }

  @override
  Future<void> iniciar() async {
    await _locales.initialize(
      settings: const InitializationSettings(
        android: AndroidInitializationSettings('@mipmap/ic_launcher'),
        iOS: DarwinInitializationSettings(),
      ),
      onDidReceiveNotificationResponse: (r) => _toques.add(DestinoPush.dePayload(r.payload)),
    );
    await _locales
        .resolvePlatformSpecificImplementation<AndroidFlutterLocalNotificationsPlugin>()
        ?.createNotificationChannel(_canal);

    // Con la app abierta, Android no muestra el push por sí solo: se muestra como notificación local.
    FirebaseMessaging.onMessage.listen(_mostrarEnPrimerPlano);
    FirebaseMessaging.onMessageOpenedApp.listen((m) => _toques.add(DestinoPush.de(m.data)));
    final inicial = await _fcm.getInitialMessage();
    if (inicial != null) _inicial = DestinoPush.de(inicial.data);

    _refresco = _fcm.onTokenRefresh.listen((_) => registrar());
  }

  Future<void> _mostrarEnPrimerPlano(RemoteMessage m) async {
    final n = m.notification;
    if (n == null) return;
    await _locales.show(
      id: m.hashCode,
      title: n.title,
      body: n.body,
      notificationDetails: NotificationDetails(
        android: AndroidNotificationDetails(_canal.id, _canal.name, channelDescription: _canal.description,
            importance: Importance.high, priority: Priority.high),
      ),
      payload: DestinoPush.de(m.data).payload,
    );
  }

  @override
  Future<void> pedirPermiso() async {
    await _fcm.requestPermission();
    await registrar();
  }

  @override
  Future<void> registrar() async {
    final sesion = await auth.token();
    if (sesion == null) return;
    try {
      final token = await _fcm.getToken();
      if (token == null) return;
      await api.registrarDispositivo(sesion, token, Platform.isIOS ? 'ios' : 'android');
    } catch (e) {
      debugPrint('No se pudo registrar el dispositivo: $e'); // se reintenta al volver a la app
    }
  }

  @override
  Future<void> quitar() async {
    final sesion = await auth.token();
    final token = await _fcm.getToken();
    if (sesion == null || token == null) return;
    try {
      await api.quitarDispositivo(sesion, token);
    } on ApiError {
      // Sin conexión: el backend lo reasigna si otra cuenta registra el mismo token.
    }
  }

  void cerrar() {
    _refresco?.cancel();
    _toques.close();
  }
}
