import 'package:flutter/material.dart';
import 'package:path/path.dart' as p;
import 'package:sqflite/sqflite.dart';

import 'data/api.dart';
import 'data/base_local.dart';
import 'data/repositorio.dart';
import 'ui/consulta_screen.dart';

Future<void> main() async {
  WidgetsFlutterBinding.ensureInitialized();
  final ruta = p.join(await getDatabasesPath(), 'appcar.db');
  final repo = Repositorio(await BaseLocal.abrir(databaseFactory, ruta), ApiCliente());
  await repo.cargarPaqueteBaseSiHaceFalta();
  runApp(AppCar(repo: repo));
}

class AppCar extends StatelessWidget {
  final Repositorio repo;

  const AppCar({super.key, required this.repo});

  @override
  Widget build(BuildContext context) {
    return MaterialApp(
      title: 'AppCar',
      debugShowCheckedModeBanner: false,
      theme: ThemeData(colorSchemeSeed: Colors.indigo, useMaterial3: true),
      home: ConsultaScreen(repo: repo),
    );
  }
}
