import 'package:firebase_core/firebase_core.dart';
import 'package:flutter/material.dart';
import 'package:flutter_localizations/flutter_localizations.dart';
import 'package:path/path.dart' as p;
import 'package:sqflite/sqflite.dart';

import 'auth/servicio_auth.dart';
import 'data/api.dart';
import 'data/base_local.dart';
import 'data/datos_usuario.dart';
import 'data/repositorio.dart';
import 'firebase_options.dart';
import 'navegacion.dart';
import 'push/servicio_push.dart';
import 'servicios.dart';
import 'ui/inicio_screen.dart';

Future<void> main() async {
  WidgetsFlutterBinding.ensureInitialized();

  final api = ApiCliente();
  final ServicioAuth auth;
  final ServicioPush push;
  if (authModo == 'dev') {
    auth = DevServicioAuth();
    push = ServicioPushInactivo();
  } else {
    await Firebase.initializeApp(options: DefaultFirebaseOptions.currentPlatform);
    auth = FirebaseServicioAuth();
    push = ServicioPushFirebase(api: api, auth: auth);
  }
  await push.iniciar();

  final base = await BaseLocal.abrir(databaseFactory, p.join(await getDatabasesPath(), 'appcar.db'));
  final repo = Repositorio(base, api);
  await repo.cargarPaqueteBaseSiHaceFalta();

  runApp(AppCar(servicios: Servicios(repo: repo, datos: DatosUsuario(base.db), auth: auth, push: push)));
}

class AppCar extends StatelessWidget {
  final Servicios servicios;

  const AppCar({super.key, required this.servicios});

  @override
  Widget build(BuildContext context) {
    return MaterialApp(
      title: 'AppCar',
      debugShowCheckedModeBanner: false,
      theme: ThemeData(colorSchemeSeed: Colors.indigo, useMaterial3: true),
      locale: const Locale('es'),
      supportedLocales: const [Locale('es')],
      localizationsDelegates: GlobalMaterialLocalizations.delegates,
      navigatorKey: navegador,
      home: InicioScreen(servicios: servicios),
    );
  }
}
